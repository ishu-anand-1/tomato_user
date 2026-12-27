from __future__ import annotations

import uuid

from fastapi import APIRouter, Depends, Query, status
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.ai.food_intent import parse_food_intent
from app.ai.food_search import hybrid_search_menu_items
from app.ai.providers import detect_language, get_ai_provider_health
from app.ai.support_service import handle_support_ask
from app.core.config import settings
from app.core.database import get_db
from app.core.deps import get_current_user, rate_limit
from app.core.exceptions import AppError
from app.models.entities import SupportConversation, SupportMessage, User
from app.schemas.support import (
    AIHealthResponse,
    FoodIntentOut,
    FoodRecommendationSearchRequest,
    FoodRecommendationSearchResponse,
    RecommendedDishCard,
    SupportAskRequest,
    SupportAskResponse,
    SupportConversationSummary,
    SupportMessageOut,
)

router = APIRouter(prefix="/api/support", tags=["AI Support"])


@router.get("/health", response_model=AIHealthResponse)
async def ai_support_health() -> AIHealthResponse:
    """Safe AI provider readiness & fallback status (never exposes API keys)."""
    return AIHealthResponse(**get_ai_provider_health())


@router.post("/recommendations/search", response_model=FoodRecommendationSearchResponse)
async def search_food_recommendations(
    payload: FoodRecommendationSearchRequest,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> FoodRecommendationSearchResponse:
    """Hybrid semantic food search powered by Gemini/local intent parsing + PostgreSQL menu records."""
    lang = detect_language(payload.query, "auto")
    intent, _ = await parse_food_intent(payload.query, language=lang)
    if payload.max_price is not None:
        intent.budget_max = payload.max_price
    if payload.veg_only:
        intent.dietary_preference = "vegetarian"
    bundle = await hybrid_search_menu_items(
        db,
        intent=intent,
        user=current_user,
        limit=payload.limit,
        include_closed=payload.include_closed,
    )
    return FoodRecommendationSearchResponse(
        query=payload.query,
        parsed_intent=FoodIntentOut(**intent.to_out_dict()),
        total_matches=bundle.total_matches,
        used_alternatives=bundle.used_alternatives,
        location_used=bundle.location_used,
        items=[RecommendedDishCard(**it) for it in bundle.items],
    )


@router.post(
    "/ask",
    response_model=SupportAskResponse,
    dependencies=[Depends(rate_limit("ai_support", settings.RATE_LIMIT_AI_PER_MIN, key_by_user=True))],
)
async def ask_support(
    payload: SupportAskRequest,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> SupportAskResponse:
    return await handle_support_ask(
        db,
        user=current_user,
        message=payload.message,
        order_id=payload.order_id,
        conversation_id=payload.conversation_id,
        language=payload.language,
        confirm_action=payload.confirm_action,
    )


@router.get("/conversations", response_model=list[SupportConversationSummary])
async def list_conversations(
    limit: int = Query(default=30, ge=1, le=100),
    offset: int = Query(default=0, ge=0),
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> list[SupportConversationSummary]:
    rows = (
        await db.execute(
            select(SupportConversation)
            .where(SupportConversation.user_id == current_user.id)
            .order_by(SupportConversation.updated_at.desc())
            .offset(offset)
            .limit(limit)
        )
    ).scalars().all()
    return [SupportConversationSummary.model_validate(c) for c in rows]


@router.get("/conversations/{conversation_id}/messages", response_model=list[SupportMessageOut])
async def get_conversation_messages(
    conversation_id: uuid.UUID,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> list[SupportMessageOut]:
    conv = (
        await db.execute(
            select(SupportConversation).where(
                SupportConversation.id == conversation_id,
                SupportConversation.user_id == current_user.id,
            )
        )
    ).scalar_one_or_none()
    if not conv:
        raise AppError(code="NOT_FOUND", message="Conversation not found", status_code=404)
    msgs = (
        await db.execute(
            select(SupportMessage)
            .where(SupportMessage.conversation_id == conversation_id)
            .order_by(SupportMessage.created_at.asc())
        )
    ).scalars().all()
    return [SupportMessageOut.model_validate(m) for m in msgs]


@router.delete("/conversations/{conversation_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_conversation(
    conversation_id: uuid.UUID,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> None:
    conv = (
        await db.execute(
            select(SupportConversation).where(
                SupportConversation.id == conversation_id,
                SupportConversation.user_id == current_user.id,
            )
        )
    ).scalar_one_or_none()
    if not conv:
        raise AppError(code="NOT_FOUND", message="Conversation not found", status_code=404)
    await db.delete(conv)
    await db.commit()
