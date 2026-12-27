from __future__ import annotations

import json
import time
import uuid

from fastapi import APIRouter, Depends, Header, Request, status
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import settings
from app.core.database import get_db
from app.core.deps import get_current_user
from app.core.exceptions import AppError
from app.core.security import compute_webhook_signature
from app.models.entities import Order, User
from app.models.enums import UserRole
from app.schemas.payment import PaymentSimulationResponse, SimulatePaymentRequest
from app.services.payment_service import process_payment_webhook

router = APIRouter(prefix="/api/payments", tags=["Payments"])


@router.post("/webhook")
async def payment_webhook(
    request: Request,
    x_signature: str | None = Header(default=None, alias="X-Signature"),
    db: AsyncSession = Depends(get_db),
) -> dict:
    """
    Signed, idempotent payment webhook endpoint.
    Header: X-Signature: t=<unix-seconds>,v1=<hex-hmac>
    Algorithm: HMAC-SHA256(PAYMENT_WEBHOOK_SECRET, "<t>.<raw body>")
    """
    raw_body = await request.body()
    return await process_payment_webhook(
        db,
        raw_body=raw_body,
        signature_header=x_signature,
    )


@router.post("/simulate", response_model=PaymentSimulationResponse)
async def simulate_local_payment(
    payload: SimulatePaymentRequest,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> PaymentSimulationResponse:
    """
    Local development payment simulator that signs and invokes the exact
    same HMAC-SHA256 idempotent webhook processor used in production.
    Disabled in unrestricted production deployments.
    """
    if settings.is_production and not settings.EVAL_MODE:
        raise AppError(
            code="SIMULATOR_DISABLED",
            message="Payment simulator is disabled in production mode",
            status_code=status.HTTP_403_FORBIDDEN,
        )

    order = (await db.execute(select(Order).where(Order.id == payload.order_id))).scalar_one_or_none()
    if not order:
        raise AppError(code="ORDER_NOT_FOUND", message="Order not found", status_code=404)

    if current_user.role != UserRole.ADMIN:
        if not current_user.customer_profile or order.customer_id != current_user.customer_profile.id:
            raise AppError(code="FORBIDDEN", message="Not your order", status_code=403)

    if not settings.PAYMENT_WEBHOOK_SECRET:
        raise AppError(
            code="WEBHOOK_SECRET_NOT_CONFIGURED",
            message="PAYMENT_WEBHOOK_SECRET must be set in environment to run the payment simulator",
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
        )

    event_id = f"sim_evt_{uuid.uuid4().hex}"
    event_body = {
        "id": event_id,
        "type": payload.outcome,
        "data": {
            "order_id": str(order.id),
            "amount": float(order.total),
        },
    }
    raw_bytes = json.dumps(event_body).encode("utf-8")
    sig_header = compute_webhook_signature(
        settings.PAYMENT_WEBHOOK_SECRET,
        int(time.time()),
        raw_bytes,
    )
    result = await process_payment_webhook(
        db,
        raw_body=raw_bytes,
        signature_header=sig_header,
    )
    return PaymentSimulationResponse(
        event_id=event_id,
        order_id=str(order.id),
        status=result.get("payment_status", result.get("status", "processed")),
        webhook_result=result,
    )
