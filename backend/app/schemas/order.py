from __future__ import annotations

import uuid
from datetime import datetime
from decimal import Decimal
from typing import Any

from pydantic import BaseModel, ConfigDict, Field

from app.models.enums import DelayReason, OrderStatus, PaymentStatus


class OrderItemCreate(BaseModel):
    menu_item_id: uuid.UUID
    quantity: int = Field(..., ge=1, le=50)


class OrderCreateRequest(BaseModel):
    restaurant_id: uuid.UUID
    items: list[OrderItemCreate] = Field(..., min_length=1, max_length=50)
    delivery_address: str = Field(default="Customer Delivery Address", min_length=3, max_length=500)
    delivery_lat: float = Field(..., ge=-90, le=90)
    delivery_lng: float = Field(..., ge=-180, le=180)
    special_instructions: str | None = Field(default=None, max_length=500)


class OrderStatusUpdateRequest(BaseModel):
    status: OrderStatus
    note: str | None = Field(default=None, max_length=500)
    estimated_prep_minutes: int | None = Field(default=None, ge=1, le=180)


class OrderItemResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    menu_item_id: uuid.UUID | None
    item_name_snapshot: str
    unit_price_snapshot: Decimal
    quantity: int
    line_total: Decimal


class DeliveryEventResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    actor_role: str
    event_type: str
    from_status: str | None
    to_status: str | None
    note: str | None
    payload: dict[str, Any] | None
    created_at: datetime


class RiderInfoSnippet(BaseModel):
    id: uuid.UUID
    full_name: str | None = None
    vehicle_type: str
    vehicle_number: str | None = None
    current_lat: float | None = None
    current_lng: float | None = None
    rating: Decimal


class OrderResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    order_number: str
    customer_id: uuid.UUID
    restaurant_id: uuid.UUID
    restaurant_name: str | None = None
    assigned_rider_id: uuid.UUID | None
    rider: RiderInfoSnippet | None = None
    status: OrderStatus
    payment_status: PaymentStatus
    subtotal: Decimal
    delivery_fee: Decimal
    tax: Decimal
    surge_multiplier: Decimal
    total: Decimal
    pickup_address: str
    pickup_lat: float
    pickup_lng: float
    delivery_address: str
    delivery_lat: float
    delivery_lng: float
    special_instructions: str | None
    cancellation_reason: str | None
    estimated_prep_minutes: int
    estimated_delivery_at: datetime | None
    delay_reason: DelayReason
    accepted_at: datetime | None
    ready_at: datetime | None
    assigned_at: datetime | None
    picked_up_at: datetime | None
    delivered_at: datetime | None
    cancelled_at: datetime | None
    created_at: datetime
    updated_at: datetime
    items: list[OrderItemResponse] = []
    events: list[DeliveryEventResponse] = []
