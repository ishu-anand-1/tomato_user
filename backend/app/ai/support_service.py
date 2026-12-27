from __future__ import annotations

import logging
import re
import uuid
from typing import Any

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.ai.providers import (
    detect_language,
    is_general_or_discovery_query,
    run_gemini_with_tools,
    run_grounded_fallback,
    run_groq_with_tools,
    classify_provider_error,
    set_last_provider_error,
)
from app.ai.recommendation_service import handle_customer_food_flow
from app.ai.tools import execute_tool
from app.core.config import settings
from app.core.exceptions import AppError
from app.core.security import utc_now
from app.models.entities import Order, SupportConversation, SupportMessage, User
from app.models.enums import OrderStatus, UserRole
from app.schemas.support import (
    CartActionPayload,
    ConfirmActionPayload,
    FoodIntentOut,
    PendingAction,
    RecommendedDishCard,
    SupportAskResponse,
    SupportOrderCard,
    ToolCallTrace,
)
from app.services.dispatch_service import dispatch_next_rider_for_order
from app.services.order_state_machine import transition_order_status

logger = logging.getLogger(__name__)

ACTIVE_STATUSES = {
    OrderStatus.PLACED,
    OrderStatus.ACCEPTED,
    OrderStatus.READY,
    OrderStatus.PICKED_UP,
}
ORDER_NUM_RE = re.compile(r"\b(TL-[A-Z0-9]{4,16})\b", re.IGNORECASE)


def _to_order_card(o: Order) -> SupportOrderCard:
    return SupportOrderCard(
        id=o.id,
        order_number=o.order_number,
        restaurant_name=o.restaurant.name if getattr(o, "restaurant", None) else None,
        status=o.status.value,
        payment_status=o.payment_status.value,
        total=str(o.total),
        created_at=o.created_at,
    )


async def _fetch_user_orders(db: AsyncSession, user: User) -> list[Order]:
    stmt = (
        select(Order)
        .options(selectinload(Order.restaurant))
        .order_by(Order.created_at.desc())
        .limit(12)
    )
    if user.role == UserRole.CUSTOMER and user.customer_profile:
        stmt = stmt.where(Order.customer_id == user.customer_profile.id)
    elif user.role == UserRole.RESTAURANT and user.restaurant_profile:
        stmt = stmt.where(Order.restaurant_id == user.restaurant_profile.id)
    elif user.role == UserRole.RIDER and user.rider_profile:
        stmt = stmt.where(Order.assigned_rider_id == user.rider_profile.id)
    # ADMIN sees recent platform orders
    return list((await db.execute(stmt)).scalars().all())


def _is_order_owned_by_user(order: Order, user: User) -> bool:
    if user.role == UserRole.ADMIN:
        return True
    if user.role == UserRole.CUSTOMER and user.customer_profile:
        return order.customer_id == user.customer_profile.id
    if user.role == UserRole.RESTAURANT and user.restaurant_profile:
        return order.restaurant_id == user.restaurant_profile.id
    if user.role == UserRole.RIDER and user.rider_profile:
        return order.assigned_rider_id == user.rider_profile.id
    return False


async def _resolve_order_context(
    db: AsyncSession,
    user: User,
    message: str,
    explicit_order_id: uuid.UUID | None,
    conversation_order_id: uuid.UUID | None,
) -> tuple[uuid.UUID | None, str | None, str, list[SupportOrderCard]]:
    # For Admin / Restaurant / Rider general dashboards, only resolve explicit order IDs or TL- numbers
    if explicit_order_id is not None:
        o = (await db.execute(select(Order).where(Order.id == explicit_order_id))).scalar_one_or_none()
        if o is None or not _is_order_owned_by_user(o, user):
            return explicit_order_id, None, "user_selected", []
        return explicit_order_id, o.order_number, "user_selected", []

    # Skip disambiguation on general/how-to/food-search queries
    if user.role == UserRole.CUSTOMER and is_general_or_discovery_query(message):
        return None, None, "general", []

    user_orders = await _fetch_user_orders(db, user)

    match = ORDER_NUM_RE.search(message)
    if match:
        target_num = match.group(1).upper()
        for o in user_orders:
            if o.order_number.upper() == target_num:
                return o.id, o.order_number, "matched_order_number", []

    if user.role != UserRole.CUSTOMER:
        if conversation_order_id is not None:
            for o in user_orders:
                if o.id == conversation_order_id:
                    return o.id, o.order_number, "auto_detected", []
        return None, None, "none", []

    if conversation_order_id is not None:
        for o in user_orders:
            if o.id == conversation_order_id:
                return o.id, o.order_number, "auto_detected", []

    active = [o for o in user_orders if o.status in ACTIVE_STATUSES]
    if len(active) == 1:
        return active[0].id, active[0].order_number, "auto_detected", []
    if len(active) > 1:
        return None, None, "multiple_active", [_to_order_card(o) for o in active[:5]]
    if user_orders:
        return user_orders[0].id, user_orders[0].order_number, "auto_detected", []
    return None, None, "none", []


async def _execute_confirmed_action(
    db: AsyncSession, user: User, confirm_action: ConfirmActionPayload
) -> tuple[str, uuid.UUID | None, str | None]:
    target = (
        OrderStatus.READY
        if confirm_action.action == "mark_order_ready"
        else OrderStatus.PICKED_UP
    )
    updated, should_dispatch = await transition_order_status(
        db,
        order_id=confirm_action.order_id,
        target_status=target,
        actor=user,
        note=f"Confirmed via AI {user.role.value.title()} Assistant",
    )
    await db.commit()
    if should_dispatch:
        try:
            await dispatch_next_rider_for_order(db, order_id=updated.id)
        except Exception as exc:
            logger.warning("Dispatch trigger after AI-confirmed READY failed: %s", exc)
    return (
        f"Done! Order **{updated.order_number}** has been updated to **{updated.status.value}**."
        + (" Dispatching the nearest available rider now." if should_dispatch else ""),
        updated.id,
        updated.order_number,
    )


async def handle_support_ask(
    db: AsyncSession,
    *,
    user: User,
    message: str,
    order_id: uuid.UUID | None,
    conversation_id: uuid.UUID | None,
    language: str = "auto",
    confirm_action: ConfirmActionPayload | None = None,
) -> SupportAskResponse:
    if not settings.AI_ENABLED:
        raise AppError(
            code="AI_DISABLED",
            message="AI Support is currently disabled by administrator configuration.",
            status_code=503,
        )

    lang = detect_language(message, language)
    conversation: SupportConversation | None = None
    if conversation_id is not None:
        conversation = (
            await db.execute(
                select(SupportConversation).where(
                    SupportConversation.id == conversation_id,
                    SupportConversation.user_id == user.id,
                )
            )
        ).scalar_one_or_none()
        if conversation is None:
            raise AppError(code="NOT_FOUND", message="Support conversation not found", status_code=404)

    resolved_order_id, resolved_order_no, context_mode, ambiguous_orders = await _resolve_order_context(
        db,
        user,
        message,
        confirm_action.order_id if confirm_action else order_id,
        conversation.order_id if conversation else None,
    )

    if conversation is None:
        conversation = SupportConversation(
            user_id=user.id,
            order_id=resolved_order_id,
            title=message.strip()[:80] or "Support Chat",
        )
        db.add(conversation)
        await db.flush()
    elif resolved_order_id and conversation.order_id != resolved_order_id:
        conversation.order_id = resolved_order_id

    db.add(SupportMessage(conversation_id=conversation.id, role="user", content=message))
    await db.flush()

    trace: list[dict[str, Any]] = []
    delay_classification: str | None = None
    pending_action: PendingAction | None = None
    recommendations: list[RecommendedDishCard] = []
    cart_action: CartActionPayload | None = None
    parsed_intent_out: FoodIntentOut | None = None
    provider_used = "Local Assistant"
    provider_status = "fallback"

    # Path 0: Customer Smart Food Recommendation / Memory Follow-up / Cart Integration
    # (Safe even when an order_id is selected — order questions return None and proceed normally)
    if confirm_action is None and user.role == UserRole.CUSTOMER:
        food_result = await handle_customer_food_flow(
            db,
            user=user,
            conversation=conversation,
            message=message,
            language=lang,
        )
        if food_result is not None:
            answer = food_result["answer"]
            context_mode = food_result["context_mode"]
            recommendations = food_result["recommendations"]
            cart_action = food_result["cart_action"]
            parsed_intent_out = food_result["parsed_intent"]
            provider_used = food_result["provider"]
            provider_status = food_result["provider_status"]
            trace = food_result["trace"]
            resolved_order_id = None
            resolved_order_no = None
            ambiguous_orders = []
            now = utc_now()
            db.add(
                SupportMessage(
                    conversation_id=conversation.id,
                    role="assistant",
                    content=answer,
                    tool_calls=trace,
                    provider=provider_used,
                    delay_classification=None,
                )
            )
            await db.commit()
            return SupportAskResponse(
                conversation_id=conversation.id,
                answer=answer,
                order_id=None,
                order_number=None,
                order_context_mode=context_mode,
                data_source="PostgreSQL Menu Search",
                ambiguous_orders=[],
                recommendations=recommendations,
                cart_action=cart_action,
                parsed_intent=parsed_intent_out,
                pending_action=None,
                delay_classification=None,
                language_detected=lang,
                provider=provider_used,
                provider_status=provider_status,
                assistant_role=user.role.value,
                grounded=True,
                tool_calls=[ToolCallTrace(**t) for t in trace],
                created_at=now,
            )

    # Path 1: Safe explicitly confirmed state-changing action (Restaurant READY / Rider PICKED_UP)
    if confirm_action is not None:
        try:
            answer, oid, ono = await _execute_confirmed_action(db, user, confirm_action)
            resolved_order_id, resolved_order_no = oid, ono
            provider_used = "Confirmed Action (FSM)"
            provider_status = "live"
            trace.append(
                {
                    "tool": confirm_action.action,
                    "arguments": {"order_id": str(confirm_action.order_id)},
                    "result": {"success": True, "order_number": ono},
                }
            )
        except AppError as exc:
            answer = f"Could not complete that action: {exc.message}"
            provider_used = "Confirmed Action (FSM)"
            provider_status = "error"
    # Path 2: Customer has multiple active orders on an order-status query -> return picker cards
    elif context_mode == "multiple_active" and ambiguous_orders:
        answer = (
            f"I found **{len(ambiguous_orders)} active orders** on your account. "
            "Tap the order you'd like me to check, or mention its order number (e.g. `TL-...`)."
        )
    else:
        history_rows = (
            await db.execute(
                select(SupportMessage)
                .where(SupportMessage.conversation_id == conversation.id)
                .order_by(SupportMessage.created_at.desc())
                .limit(10)
            )
        ).scalars().all()
        history_rows = list(reversed(history_rows))
        llm_messages = [{"role": m.role, "content": m.content} for m in history_rows if m.role in {"user", "assistant"}]
        if resolved_order_id:
            llm_messages[-1]["content"] = (
                f"{llm_messages[-1]['content']}\n\n[Authorized context order_id={resolved_order_id}]"
            )

        async def _executor(tool_name: str, args: dict[str, Any]) -> dict[str, Any]:
            if (
                tool_name
                in {
                    "get_order_details",
                    "get_order_status",
                    "get_restaurant_status",
                    "get_rider_assignment",
                    "get_assigned_rider",
                    "get_rider_location",
                    "get_live_rider_location",
                    "get_order_eta",
                    "calculate_delivery_eta",
                    "get_payment_status",
                    "check_cancellation_eligibility",
                    "get_delivery_timeline",
                    "classify_delivery_delay",
                    "get_order_delay_reason",
                    "get_order_items",
                    "get_order_customer_details",
                    "get_navigation_details",
                }
                and "order_id" not in args
                and resolved_order_id is not None
            ):
                args["order_id"] = str(resolved_order_id)
            return await execute_tool(db, tool_name, args, user)

        # If user explicitly asks for state-changing confirmation action, handle deterministically so UI renders confirmation button
        low_msg = message.lower()
        wants_confirm_button = (
            (user.role == UserRole.RESTAURANT and any(k in low_msg for k in ("mark ready", "mark order ready", "food ready", "set ready", "ready kar")))
            or (user.role == UserRole.RIDER and any(k in low_msg for k in ("confirm pickup", "pickup confirm", "mark picked")))
        )

        active_provider = settings.effective_ai_provider
        try:
            if wants_confirm_button:
                provider_used = "Smart Grounded Assistant"
                provider_status = "fallback"
                answer, delay_classification, pending_action = await run_grounded_fallback(
                    message,
                    str(resolved_order_id) if resolved_order_id else None,
                    _executor,
                    trace,
                    role=user.role,
                    language=lang,
                )
            elif active_provider == "gemini" and settings.GEMINI_API_KEY:
                provider_used = f"Gemini ({settings.GEMINI_MODEL})"
                provider_status = "live"
                answer = await run_gemini_with_tools(llm_messages, _executor, trace, user.role, lang)
            elif active_provider == "groq" and settings.GROQ_API_KEY:
                provider_used = f"Groq ({settings.GROQ_MODEL})"
                provider_status = "live"
                answer = await run_groq_with_tools(llm_messages, _executor, trace, user.role, lang)
            else:
                set_last_provider_error(None)
                if not settings.AI_FALLBACK_ENABLED:
                    raise AppError(
                        code="AI_UNAVAILABLE",
                        message="External AI provider is not configured and fallback is disabled.",
                        status_code=503,
                    )
                provider_used = "Smart Grounded Assistant"
                provider_status = "fallback"
                answer, delay_classification, pending_action = await run_grounded_fallback(
                    message,
                    str(resolved_order_id) if resolved_order_id else None,
                    _executor,
                    trace,
                    role=user.role,
                    language=lang,
                )
        except AppError:
            raise
        except Exception as exc:
            err_code, _ = classify_provider_error(exc)
            set_last_provider_error(err_code)
            logger.warning("AI provider %s failed (code=%s); switching to grounded fallback", active_provider, err_code)
            if not settings.AI_FALLBACK_ENABLED:
                raise AppError(
                    code="AI_PROVIDER_ERROR",
                    message=f"AI service is temporarily unavailable ({err_code}).",
                    status_code=502,
                )
            trace.clear()
            answer, delay_classification, pending_action = await run_grounded_fallback(
                message,
                str(resolved_order_id) if resolved_order_id else None,
                _executor,
                trace,
                role=user.role,
                language=lang,
            )
            provider_used = "Smart Grounded Assistant"
            provider_status = "fallback"

    if delay_classification is None:
        for t in trace:
            if t["tool"] in {"classify_delivery_delay", "get_order_delay_reason"} and isinstance(t["result"], dict):
                delay_classification = t["result"].get("classification")

    now = utc_now()
    db.add(
        SupportMessage(
            conversation_id=conversation.id,
            role="assistant",
            content=answer,
            tool_calls=trace,
            provider=provider_used,
            delay_classification=delay_classification,
        )
    )
    await db.commit()

    return SupportAskResponse(
        conversation_id=conversation.id,
        answer=answer,
        order_id=resolved_order_id,
        order_number=resolved_order_no,
        order_context_mode=context_mode,
        data_source="PostgreSQL / Redis",
        ambiguous_orders=ambiguous_orders,
        pending_action=pending_action,
        delay_classification=delay_classification,
        language_detected=lang,
        provider=provider_used,
        provider_status=provider_status,
        assistant_role=user.role.value,
        grounded=True,
        tool_calls=[ToolCallTrace(**t) for t in trace],
        created_at=now,
    )
