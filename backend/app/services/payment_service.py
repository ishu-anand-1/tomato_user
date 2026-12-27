from __future__ import annotations

import json
import uuid
from decimal import Decimal, ROUND_HALF_UP
from typing import Any

from fastapi import status
from pydantic import ValidationError
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import settings
from app.core.exceptions import AppError
from app.core.redis import ORDER_CHANNEL_PREFIX, publish_event
from app.core.security import utc_now, verify_webhook_signature
from app.models.entities import (
    Customer,
    DeliveryEvent,
    Order,
    Payment,
    Restaurant,
    WebhookEvent,
)
from app.models.enums import NotificationType, PaymentStatus
from app.schemas.payment import PaymentWebhookPayload
from app.services.notification_service import create_notification
from app.services.outbox_service import enqueue_outbox_event


def _q(val: Decimal) -> Decimal:
    return val.quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)


async def apply_payment_succeeded(
    db: AsyncSession,
    *,
    order: Order,
    payment: Payment | None,
    amount: Decimal,
    event_id: str,
    provider: str,
    actor_role: str,
    raw_metadata: dict[str, Any] | None = None,
    note: str | None = None,
) -> tuple[Payment, bool]:
    """
    Single centralized internal payment-success handler used by BOTH:
      - Real HMAC-SHA256 verified payment webhooks
      - DEMO_MODE simulated payments

    Caller must hold a row lock on `order` (SELECT ... FOR UPDATE).
    Returns (payment_row, newly_marked_paid).
    """
    webhook_amount = _q(amount)
    order_total = _q(order.total)
    if webhook_amount != order_total:
        raise AppError(
            code="AMOUNT_MISMATCH",
            message=f"Payment amount {webhook_amount} does not match order total {order_total}",
            status_code=status.HTTP_400_BAD_REQUEST,
        )

    if order.payment_status == PaymentStatus.SUCCEEDED:
        # Idempotent: already settled
        if payment is not None:
            return payment, False
        existing_paid = (
            await db.execute(
                select(Payment)
                .where(Payment.order_id == order.id, Payment.status == PaymentStatus.SUCCEEDED)
                .limit(1)
            )
        ).scalar_one_or_none()
        if existing_paid is not None:
            return existing_paid, False

    order.payment_status = PaymentStatus.SUCCEEDED
    if payment is not None:
        payment.status = PaymentStatus.SUCCEEDED
        payment.provider = provider
        payment.provider_event_id = payment.provider_event_id or event_id
        payment.amount = webhook_amount
        merged = dict(payment.raw_metadata or {})
        if raw_metadata:
            merged.update(raw_metadata)
        payment.raw_metadata = merged
    else:
        payment = Payment(
            order_id=order.id,
            provider=provider,
            provider_event_id=event_id,
            amount=webhook_amount,
            currency="INR",
            status=PaymentStatus.SUCCEEDED,
            raw_metadata=raw_metadata,
        )
        db.add(payment)
        await db.flush()

    db.add(
        DeliveryEvent(
            order_id=order.id,
            actor_role=actor_role,
            event_type="PAYMENT_SUCCEEDED",
            from_status=order.status.value,
            to_status=order.status.value,
            note=note or f"Payment verified via {actor_role} event {event_id}",
            payload={
                "event_id": event_id,
                "provider": provider,
                "amount": str(webhook_amount),
                "is_demo": provider.startswith("demo_"),
            },
        )
    )

    # Notify customer & restaurant
    customer_user_id = (
        await db.execute(select(Customer.user_id).where(Customer.id == order.customer_id))
    ).scalar_one_or_none()
    rest_user_id = (
        await db.execute(select(Restaurant.user_id).where(Restaurant.id == order.restaurant_id))
    ).scalar_one_or_none()
    if customer_user_id:
        await create_notification(
            db,
            user_id=customer_user_id,
            order_id=order.id,
            notif_type=NotificationType.PAYMENT_SUCCESS,
            title="Payment Confirmed",
            message=f"Payment of ₹{webhook_amount} succeeded for order {order.order_number}.",
        )
    if rest_user_id:
        await create_notification(
            db,
            user_id=rest_user_id,
            order_id=order.id,
            notif_type=NotificationType.ORDER_CREATED,
            title="New Paid Order",
            message=f"Order {order.order_number} is paid and ready for acceptance.",
        )

    enqueue_outbox_event(
        db,
        aggregate_type="payment",
        aggregate_id=str(order.id),
        event_type="payment.succeeded",
        channel=f"{ORDER_CHANNEL_PREFIX}{order.id}",
        payload={
            "type": "payment.succeeded",
            "event_type": "payment.succeeded",
            "order_id": str(order.id),
            "payment_status": PaymentStatus.SUCCEEDED.value,
            "amount": str(webhook_amount),
            "is_demo": provider.startswith("demo_"),
            "status_message": "Payment successful.",
            "timestamp": utc_now().isoformat(),
        },
    )

    return payment, True


async def apply_payment_failed(
    db: AsyncSession,
    *,
    order: Order,
    payment: Payment | None,
    amount: Decimal,
    event_id: str,
    provider: str,
    actor_role: str,
    reason: str | None = None,
    raw_metadata: dict[str, Any] | None = None,
) -> Payment | None:
    """Centralized failure handler. NEVER marks an already-paid order failed."""
    if order.payment_status == PaymentStatus.SUCCEEDED:
        return payment

    order.payment_status = PaymentStatus.FAILED
    if payment is not None:
        payment.status = PaymentStatus.FAILED
        payment.provider_event_id = payment.provider_event_id or event_id
        merged = dict(payment.raw_metadata or {})
        if raw_metadata:
            merged.update(raw_metadata)
        if reason:
            merged["failure_reason"] = reason
        payment.raw_metadata = merged
    else:
        payment = Payment(
            order_id=order.id,
            provider=provider,
            provider_event_id=event_id,
            amount=_q(amount),
            currency="INR",
            status=PaymentStatus.FAILED,
            raw_metadata={**(raw_metadata or {}), **({"failure_reason": reason} if reason else {})},
        )
        db.add(payment)
        await db.flush()

    db.add(
        DeliveryEvent(
            order_id=order.id,
            actor_role=actor_role,
            event_type="PAYMENT_FAILED",
            from_status=order.status.value,
            to_status=order.status.value,
            note=reason or f"Payment failed via {actor_role} event {event_id}",
            payload={"event_id": event_id, "amount": str(_q(amount)), "provider": provider},
        )
    )
    return payment


async def publish_payment_event(order_id: uuid.UUID, payment_status: str, *, is_demo: bool = False) -> None:
    now_iso = utc_now().isoformat()
    evt_type = "payment.succeeded" if payment_status == PaymentStatus.SUCCEEDED.value else "payment.failed"
    await publish_event(
        f"{ORDER_CHANNEL_PREFIX}{order_id}",
        {
            "type": evt_type,
            "event_type": evt_type,
            "order_id": str(order_id),
            "payment_status": payment_status,
            "is_demo": is_demo,
            "status_message": (
                "Payment successful."
                if payment_status == PaymentStatus.SUCCEEDED.value
                else "Payment failed. You can retry payment."
            ),
            "timestamp": now_iso,
        },
    )


async def process_payment_webhook(
    db: AsyncSession,
    *,
    raw_body: bytes,
    signature_header: str | None,
) -> dict[str, Any]:
    """
    Verify HMAC-SHA256 signature against raw body, guard against replay attacks,
    verify order & amount against PostgreSQL, and process idempotently inside a transaction.
    """
    is_valid, reason = verify_webhook_signature(
        settings.PAYMENT_WEBHOOK_SECRET,
        signature_header,
        raw_body,
        tolerance_seconds=settings.WEBHOOK_TOLERANCE_SECONDS,
    )
    if not is_valid:
        raise AppError(
            code="INVALID_WEBHOOK_SIGNATURE",
            message=reason,
            status_code=status.HTTP_401_UNAUTHORIZED,
        )

    try:
        raw_json = json.loads(raw_body.decode("utf-8"))
        event = PaymentWebhookPayload.model_validate(raw_json)
    except (UnicodeDecodeError, json.JSONDecodeError, ValidationError) as exc:
        raise AppError(
            code="MALFORMED_WEBHOOK_PAYLOAD",
            message="Webhook payload could not be parsed or validated",
            status_code=status.HTTP_400_BAD_REQUEST,
            details=str(exc),
        )

    # Idempotency check
    existing_evt = (
        await db.execute(select(WebhookEvent).where(WebhookEvent.event_id == event.id))
    ).scalar_one_or_none()
    if existing_evt is not None:
        return {
            "status": "already_processed",
            "event_id": event.id,
            "order_id": str(event.data.order_id),
        }

    # Lock order row inside transaction
    order = (
        await db.execute(select(Order).where(Order.id == event.data.order_id).with_for_update())
    ).scalar_one_or_none()
    if order is None:
        raise AppError(
            code="ORDER_NOT_FOUND",
            message="Order referenced by payment webhook does not exist",
            status_code=status.HTTP_404_NOT_FOUND,
        )

    webhook_amount = _q(event.data.amount)
    if webhook_amount != _q(order.total):
        raise AppError(
            code="AMOUNT_MISMATCH",
            message=f"Payment amount {webhook_amount} does not match order total {_q(order.total)}",
            status_code=status.HTTP_400_BAD_REQUEST,
        )

    # Persist webhook event first (unique constraint blocks concurrent replays)
    db.add(
        WebhookEvent(
            event_id=event.id,
            event_type=event.type,
            provider="tomato_pay",
            signature_header=(signature_header or "")[:500],
            payload=raw_json,
            processing_status="PROCESSED",
        )
    )

    payment = (
        await db.execute(
            select(Payment)
            .where(Payment.order_id == order.id)
            .order_by(Payment.created_at.desc())
            .with_for_update()
        )
    ).scalar_one_or_none()

    if event.type == "payment.succeeded":
        await apply_payment_succeeded(
            db,
            order=order,
            payment=payment,
            amount=webhook_amount,
            event_id=event.id,
            provider="tomato_pay",
            actor_role="PAYMENT_WEBHOOK",
            raw_metadata=raw_json,
            note=f"Payment verified via signed webhook event {event.id}",
        )
    elif event.type == "payment.failed":
        await apply_payment_failed(
            db,
            order=order,
            payment=payment,
            amount=webhook_amount,
            event_id=event.id,
            provider="tomato_pay",
            actor_role="PAYMENT_WEBHOOK",
            raw_metadata=raw_json,
            reason=f"Payment failed via webhook event {event.id}",
        )

    try:
        await db.commit()
    except IntegrityError:
        await db.rollback()
        return {
            "status": "already_processed",
            "event_id": event.id,
            "order_id": str(event.data.order_id),
        }

    await publish_payment_event(order.id, order.payment_status.value, is_demo=False)

    return {
        "status": "processed",
        "event_id": event.id,
        "order_id": str(order.id),
        "payment_status": order.payment_status.value,
    }
