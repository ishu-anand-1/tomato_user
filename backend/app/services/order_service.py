from __future__ import annotations

import hashlib
import json
import uuid
from datetime import timedelta
from decimal import Decimal, ROUND_HALF_UP

from fastapi import status
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.core.exceptions import AppError
from app.core.security import utc_now
from app.models.entities import (
    Customer,
    DeliveryEvent,
    IdempotencyKey,
    MenuItem,
    Order,
    OrderItem,
    Payment,
    Restaurant,
    Rider,
    User,
)
from app.models.enums import NotificationType, OrderStatus, PaymentStatus, UserRole
from app.schemas.order import (
    DeliveryEventResponse,
    OrderCreateRequest,
    OrderItemResponse,
    OrderResponse,
    RiderInfoSnippet,
)
from app.services.notification_service import create_notification
from app.services.surge_service import compute_surge_multiplier

TAX_RATE = Decimal("0.05")  # 5% GST


def _quantize_money(value: Decimal) -> Decimal:
    return value.quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)


def _generate_order_number() -> str:
    return f"TL-{uuid.uuid4().hex[:8].upper()}"


def serialize_order(order: Order) -> OrderResponse:
    rider_snippet = None
    if order.assigned_rider is not None:
        r = order.assigned_rider
        rider_snippet = RiderInfoSnippet(
            id=r.id,
            full_name=r.user.full_name if getattr(r, "user", None) else None,
            vehicle_type=r.vehicle_type,
            vehicle_number=r.vehicle_number,
            current_lat=r.current_lat,
            current_lng=r.current_lng,
            rating=r.rating,
        )
    return OrderResponse(
        id=order.id,
        order_number=order.order_number,
        customer_id=order.customer_id,
        restaurant_id=order.restaurant_id,
        restaurant_name=order.restaurant.name if order.restaurant else None,
        assigned_rider_id=order.assigned_rider_id,
        rider=rider_snippet,
        status=order.status,
        payment_status=order.payment_status,
        subtotal=order.subtotal,
        delivery_fee=order.delivery_fee,
        tax=order.tax,
        surge_multiplier=order.surge_multiplier,
        total=order.total,
        pickup_address=order.pickup_address,
        pickup_lat=order.pickup_lat,
        pickup_lng=order.pickup_lng,
        delivery_address=order.delivery_address,
        delivery_lat=order.delivery_lat,
        delivery_lng=order.delivery_lng,
        special_instructions=order.special_instructions,
        cancellation_reason=order.cancellation_reason,
        estimated_prep_minutes=order.estimated_prep_minutes,
        estimated_delivery_at=order.estimated_delivery_at,
        delay_reason=order.delay_reason,
        accepted_at=order.accepted_at,
        ready_at=order.ready_at,
        assigned_at=order.assigned_at,
        picked_up_at=order.picked_up_at,
        delivered_at=order.delivered_at,
        cancelled_at=order.cancelled_at,
        created_at=order.created_at,
        updated_at=order.updated_at,
        items=[OrderItemResponse.model_validate(i) for i in order.items],
        events=[DeliveryEventResponse.model_validate(e) for e in order.events],
    )


async def load_order_full(db: AsyncSession, order_id: uuid.UUID) -> Order | None:
    stmt = (
        select(Order)
        .options(
            selectinload(Order.items),
            selectinload(Order.events),
            selectinload(Order.restaurant),
            selectinload(Order.assigned_rider).selectinload(Rider.user),
        )
        .where(Order.id == order_id)
    )
    return (await db.execute(stmt)).scalar_one_or_none()


def check_order_access(order: Order, user: User) -> None:
    if user.role == UserRole.ADMIN:
        return
    if user.role == UserRole.CUSTOMER and user.customer_profile and order.customer_id == user.customer_profile.id:
        return
    if user.role == UserRole.RESTAURANT and user.restaurant_profile and order.restaurant_id == user.restaurant_profile.id:
        return
    if user.role == UserRole.RIDER and user.rider_profile and order.assigned_rider_id == user.rider_profile.id:
        return
    raise AppError(
        code="FORBIDDEN",
        message="You do not have permission to access this order",
        status_code=status.HTTP_403_FORBIDDEN,
    )


def _hash_request(payload: OrderCreateRequest) -> str:
    canonical = json.dumps(payload.model_dump(mode="json"), sort_keys=True)
    return hashlib.sha256(canonical.encode("utf-8")).hexdigest()


async def create_order_idempotent(
    db: AsyncSession,
    *,
    user: User,
    payload: OrderCreateRequest,
    idempotency_key: str,
) -> tuple[dict, bool]:
    """
    Create an order idempotently using the Idempotency-Key header.
    Returns (response_json_dict, was_replayed).
    """
    if user.role != UserRole.CUSTOMER or not user.customer_profile:
        raise AppError(
            code="FORBIDDEN",
            message="Only customers can place orders",
            status_code=status.HTTP_403_FORBIDDEN,
        )

    scope = f"create_order:{user.id}"
    req_hash = _hash_request(payload)

    # Check existing idempotency key
    existing_stmt = select(IdempotencyKey).where(
        IdempotencyKey.scope == scope,
        IdempotencyKey.key == idempotency_key,
    )
    existing = (await db.execute(existing_stmt)).scalar_one_or_none()
    if existing is not None:
        if existing.request_hash != req_hash:
            raise AppError(
                code="IDEMPOTENCY_CONFLICT",
                message="This Idempotency-Key was already used with a different request payload",
                status_code=status.HTTP_409_CONFLICT,
            )
        return existing.response_body, True

    # Verify restaurant exists and is open
    restaurant = (
        await db.execute(select(Restaurant).where(Restaurant.id == payload.restaurant_id))
    ).scalar_one_or_none()
    if not restaurant:
        raise AppError(
            code="RESTAURANT_NOT_FOUND",
            message="Restaurant not found",
            status_code=status.HTTP_404_NOT_FOUND,
        )
    if not restaurant.is_open:
        raise AppError(
            code="RESTAURANT_CLOSED",
            message="This restaurant is currently closed",
            status_code=status.HTTP_409_CONFLICT,
        )

    # Fetch menu items and compute authoritative totals using Decimal
    item_ids = [i.menu_item_id for i in payload.items]
    menu_rows = (
        await db.execute(
            select(MenuItem).where(
                MenuItem.id.in_(item_ids),
                MenuItem.restaurant_id == restaurant.id,
            )
        )
    ).scalars().all()
    menu_map = {m.id: m for m in menu_rows}

    subtotal = Decimal("0.00")
    order_items: list[OrderItem] = []
    max_prep = restaurant.avg_prep_minutes

    for line in payload.items:
        mi = menu_map.get(line.menu_item_id)
        if not mi:
            raise AppError(
                code="MENU_ITEM_NOT_FOUND",
                message=f"Menu item {line.menu_item_id} does not belong to this restaurant",
                status_code=status.HTTP_400_BAD_REQUEST,
            )
        if not mi.is_available:
            raise AppError(
                code="MENU_ITEM_UNAVAILABLE",
                message=f"Menu item '{mi.name}' is currently out of stock",
                status_code=status.HTTP_409_CONFLICT,
            )
        line_total = _quantize_money(mi.price * line.quantity)
        subtotal = _quantize_money(subtotal + line_total)
        max_prep = max(max_prep, mi.prep_minutes)
        order_items.append(
            OrderItem(
                menu_item_id=mi.id,
                item_name_snapshot=mi.name,
                unit_price_snapshot=_quantize_money(mi.price),
                quantity=line.quantity,
                line_total=line_total,
            )
        )

    surge = await compute_surge_multiplier(db)
    surge_mult: Decimal = surge["multiplier"]
    delivery_fee = _quantize_money(restaurant.delivery_fee * surge_mult)
    tax = _quantize_money(subtotal * TAX_RATE)
    total = _quantize_money(subtotal + delivery_fee + tax)

    order = Order(
        order_number=_generate_order_number(),
        customer_id=user.customer_profile.id,
        restaurant_id=restaurant.id,
        status=OrderStatus.PLACED,
        payment_status=PaymentStatus.PENDING,
        subtotal=subtotal,
        delivery_fee=delivery_fee,
        tax=tax,
        surge_multiplier=surge_mult,
        total=total,
        pickup_address=restaurant.address,
        pickup_lat=restaurant.lat,
        pickup_lng=restaurant.lng,
        delivery_address=payload.delivery_address,
        delivery_lat=payload.delivery_lat,
        delivery_lng=payload.delivery_lng,
        special_instructions=payload.special_instructions,
        estimated_prep_minutes=max_prep,
    )
    order.items = order_items
    db.add(order)
    await db.flush()

    db.add(
        Payment(
            order_id=order.id,
            provider="tomato_pay",
            amount=total,
            currency="INR",
            status=PaymentStatus.PENDING,
        )
    )
    db.add(
        DeliveryEvent(
            order_id=order.id,
            actor_user_id=user.id,
            actor_role=user.role.value,
            event_type="ORDER_PLACED",
            from_status=None,
            to_status=OrderStatus.PLACED.value,
            note="Order created awaiting payment confirmation",
            payload={"total": str(total), "surge_multiplier": str(surge_mult)},
        )
    )
    await create_notification(
        db,
        user_id=user.id,
        order_id=order.id,
        notif_type=NotificationType.ORDER_CREATED,
        title="Order Placed",
        message=f"Order {order.order_number} placed for ₹{total}. Please complete payment.",
    )
    await db.flush()

    full_order = await load_order_full(db, order.id)
    assert full_order is not None
    serialized = serialize_order(full_order).model_dump(mode="json")

    idem_row = IdempotencyKey(
        scope=scope,
        key=idempotency_key,
        user_id=user.id,
        request_hash=req_hash,
        response_status=status.HTTP_201_CREATED,
        response_body=serialized,
        expires_at=utc_now() + timedelta(hours=24),
    )
    db.add(idem_row)

    try:
        await db.commit()
    except IntegrityError:
        await db.rollback()
        # Concurrent duplicate request raced us — return the winning stored response
        existing = (await db.execute(existing_stmt)).scalar_one_or_none()
        if existing is not None:
            if existing.request_hash != req_hash:
                raise AppError(
                    code="IDEMPOTENCY_CONFLICT",
                    message="This Idempotency-Key was already used with a different payload",
                    status_code=status.HTTP_409_CONFLICT,
                )
            return existing.response_body, True
        raise

    return serialized, False
