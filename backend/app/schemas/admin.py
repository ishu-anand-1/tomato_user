from __future__ import annotations

import uuid
from datetime import datetime
from decimal import Decimal
from typing import Any

from pydantic import BaseModel, ConfigDict, Field


class AdminUserToggleRequest(BaseModel):
    is_active: bool


class AdminMetricsResponse(BaseModel):
    total_orders: int
    active_orders: int
    completed_orders: int
    cancelled_orders: int
    delayed_orders: int
    active_riders: int
    offline_riders: int
    available_riders: int
    total_restaurants: int
    total_customers: int
    revenue: Decimal
    avg_delivery_minutes: float | None
    dispatch_success_rate: float | None
    surge_info: dict[str, Any]
    status_distribution: list[dict[str, Any]]
    delay_distribution: list[dict[str, Any]]
    orders_over_time: list[dict[str, Any]]
    revenue_over_time: list[dict[str, Any]]
    system_health: dict[str, Any]


class AuditLogResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    actor_user_id: uuid.UUID | None
    actor_role: str | None
    action: str
    resource_type: str
    resource_id: str | None
    ip_address: str | None
    details: dict[str, Any] | None
    created_at: datetime
