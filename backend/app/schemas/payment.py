from __future__ import annotations

import uuid
from datetime import datetime
from decimal import Decimal
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field


class WebhookDataPayload(BaseModel):
    order_id: uuid.UUID
    amount: Decimal = Field(..., ge=0)


class PaymentWebhookPayload(BaseModel):
    id: str = Field(..., min_length=1, max_length=255)
    type: str = Field(..., min_length=1, max_length=120)
    data: WebhookDataPayload


class SimulatePaymentRequest(BaseModel):
    order_id: uuid.UUID
    outcome: str = Field(default="payment.succeeded", pattern="^(payment\\.succeeded|payment\\.failed)$")


class PaymentSimulationResponse(BaseModel):
    event_id: str
    order_id: str
    status: str
    webhook_result: dict[str, Any]


DemoPaymentMethod = Literal["DEMO_UPI", "DEMO_CARD", "DEMO_COD"]


class DemoPaymentCreateRequest(BaseModel):
    order_id: uuid.UUID
    method: DemoPaymentMethod = "DEMO_UPI"


class DemoPaymentActionRequest(BaseModel):
    reason: str | None = Field(default=None, max_length=255)


class PaymentDetailResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    order_id: uuid.UUID
    provider: str
    provider_event_id: str | None
    amount: Decimal
    currency: str
    status: str
    payment_method: str | None = None
    is_demo: bool = False
    raw_metadata: dict[str, Any] | None = None
    created_at: datetime
    updated_at: datetime


class DemoPaymentActionResponse(BaseModel):
    payment_id: str
    transaction_ref: str
    order_id: str
    order_number: str
    amount: Decimal
    currency: str
    method: str
    payment_status: str
    is_demo: bool = True
    message: str
    automation_started: bool = False
    timestamp: datetime
