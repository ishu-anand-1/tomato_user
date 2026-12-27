from __future__ import annotations

import uuid
from datetime import datetime
from decimal import Decimal

from pydantic import BaseModel, ConfigDict, Field

from app.models.enums import OfferStatus, OrderStatus


class RiderLocationPing(BaseModel):
    lat: float = Field(..., ge=-90, le=90)
    lng: float = Field(..., ge=-180, le=180)
    heading: float | None = Field(default=None, ge=0, le=360)
    speed: float | None = Field(default=None, ge=0, le=200)
    accuracy: float | None = Field(default=None, ge=0, le=5000)
    recorded_at: datetime | None = Field(default=None)


class RiderOnlineToggle(BaseModel):
    is_online: bool
    lat: float | None = Field(default=None, ge=-90, le=90)
    lng: float | None = Field(default=None, ge=-180, le=180)


class RiderOfferRejectRequest(BaseModel):
    reason: str | None = Field(default="Rider declined", max_length=255)


class RiderOfferItem(BaseModel):
    # Challenge-required exact field names first:
    offer_id: str
    order_id: str
    # Rich metadata for UI dashboards:
    status: OfferStatus
    distance_km: float
    estimated_pickup_minutes: int
    payout_estimate: Decimal
    pickup_address: str | None = None
    pickup_lat: float | None = None
    pickup_lng: float | None = None
    delivery_address: str | None = None
    delivery_lat: float | None = None
    delivery_lng: float | None = None
    restaurant_name: str | None = None
    order_total: Decimal | None = None
    expires_at: datetime
    remaining_seconds: int


class RiderOffersResponse(BaseModel):
    offers: list[RiderOfferItem]


class RiderProfileResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    user_id: uuid.UUID
    full_name: str | None = None
    email: str | None = None
    vehicle_type: str
    vehicle_number: str | None
    capacity: int
    active_orders_count: int
    reserved_capacity_count: int
    remaining_capacity: int
    is_online: bool
    is_available: bool
    current_lat: float | None
    current_lng: float | None
    last_seen_at: datetime | None
    total_deliveries: int
    total_earnings: Decimal
    rating: Decimal


class RiderActiveOrderItem(BaseModel):
    id: uuid.UUID
    order_number: str
    status: OrderStatus
    restaurant_name: str
    pickup_address: str
    pickup_lat: float
    pickup_lng: float
    delivery_address: str
    delivery_lat: float
    delivery_lng: float
    total: Decimal
    assigned_at: datetime | None
    picked_up_at: datetime | None
    distance_to_drop_m: int | None = None
    delivery_radius_m: int = 100
    within_delivery_radius: bool = False


class AvailableReadyOrderItem(BaseModel):
    order_id: uuid.UUID
    order_number: str
    status: OrderStatus
    restaurant_name: str
    pickup_address: str
    pickup_lat: float
    pickup_lng: float
    delivery_address: str
    delivery_lat: float
    delivery_lng: float
    order_total: Decimal
    payout_estimate: Decimal
    distance_km: float | None = None
    estimated_pickup_minutes: int | None = None
    my_offer_id: str | None = None
    ready_at: datetime | None = None
    can_accept: bool
    reason_cannot_accept: str | None = None
