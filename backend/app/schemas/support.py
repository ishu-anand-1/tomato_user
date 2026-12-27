from __future__ import annotations

import uuid
from datetime import datetime
from typing import Any

from pydantic import BaseModel, ConfigDict, Field


class NotificationResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    order_id: uuid.UUID | None
    type: str
    title: str
    message: str
    is_read: bool
    data: dict[str, Any] | None
    created_at: datetime


class ConfirmActionPayload(BaseModel):
    action: str = Field(..., pattern="^(mark_order_ready|confirm_order_pickup)$")
    order_id: uuid.UUID


class SupportAskRequest(BaseModel):
    message: str = Field(..., min_length=1, max_length=2000)
    order_id: uuid.UUID | None = None
    conversation_id: uuid.UUID | None = None
    language: str = Field(default="auto", max_length=16)
    confirm_action: ConfirmActionPayload | None = None


class ToolCallTrace(BaseModel):
    tool: str
    arguments: dict[str, Any]
    result: dict[str, Any]


class SupportOrderCard(BaseModel):
    id: uuid.UUID
    order_number: str
    restaurant_name: str | None = None
    status: str
    payment_status: str
    total: str
    created_at: datetime


class PendingAction(BaseModel):
    action: str  # mark_order_ready | confirm_order_pickup
    order_id: uuid.UUID
    order_number: str
    label: str
    target_status: str
    description: str


class RecommendedDishCard(BaseModel):
    menu_item_id: uuid.UUID
    name: str
    description: str | None = None
    price: str
    image_url: str | None = None
    is_veg: bool
    is_available: bool
    prep_minutes: int = 15
    restaurant_id: uuid.UUID
    restaurant_name: str
    restaurant_open: bool = True
    restaurant_rating: str | None = None
    delivery_fee: str = "0.00"
    distance_km: float | None = None
    tags: list[str] = []
    match_reason: str = ""
    relevance_score: float = 0.0
    is_alternative: bool = False


class CartActionPayload(BaseModel):
    menu_item_id: uuid.UUID
    restaurant_id: uuid.UUID
    restaurant_name: str
    delivery_fee: float
    quantity: int = Field(default=1, ge=1, le=20)
    requires_confirmation: bool = False
    item: RecommendedDishCard


class FoodIntentOut(BaseModel):
    intent: str = "general_help"
    food_category: str | None = None
    main_ingredient: str | None = None
    cuisine: str | None = None
    flavor_preferences: list[str] = []
    texture_preferences: list[str] = []
    cooking_style: str | None = None
    spice_level: str | None = None
    dietary_preference: str | None = None
    budget_max: float | None = None
    meal_type: str | None = None
    excluded_ingredients: list[str] = []
    language: str = "en"
    needs_clarification: bool = False


class SupportAskResponse(BaseModel):
    conversation_id: uuid.UUID
    answer: str
    order_id: uuid.UUID | None = None
    order_number: str | None = None
    order_context_mode: str = "none"  # auto_detected | user_selected | matched_order_number | multiple_active | general | food_recommendation | none
    data_source: str = "PostgreSQL / Redis"
    ambiguous_orders: list[SupportOrderCard] = []
    recommendations: list[RecommendedDishCard] = []
    cart_action: CartActionPayload | None = None
    parsed_intent: FoodIntentOut | None = None
    pending_action: PendingAction | None = None
    delay_classification: str | None = None
    language_detected: str = "en"
    provider: str
    provider_status: str = "fallback"  # live | fallback | disabled | error
    assistant_role: str = "CUSTOMER"
    grounded: bool = True
    tool_calls: list[ToolCallTrace] = []
    created_at: datetime


class FoodRecommendationSearchRequest(BaseModel):
    query: str = Field(..., min_length=1, max_length=500)
    max_price: float | None = Field(default=None, ge=0)
    veg_only: bool = False
    include_closed: bool = False
    limit: int = Field(default=8, ge=1, le=20)


class FoodRecommendationSearchResponse(BaseModel):
    query: str
    parsed_intent: FoodIntentOut
    total_matches: int
    used_alternatives: bool = False
    location_used: bool = False
    items: list[RecommendedDishCard] = []


class SupportConversationSummary(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    order_id: uuid.UUID | None
    title: str
    updated_at: datetime


class SupportMessageOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    role: str
    content: str
    tool_calls: list[dict[str, Any]] | None
    provider: str | None
    delay_classification: str | None
    created_at: datetime


class AIHealthResponse(BaseModel):
    ai_enabled: bool
    provider: str
    model: str
    key_configured: bool
    fallback_enabled: bool
    timeout_seconds: int
    max_retries: int
    status: str  # ready | fallback_mode | disabled | degraded
    status_label: str
    last_error_code: str | None = None
