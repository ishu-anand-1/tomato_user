from __future__ import annotations

import uuid

from fastapi import APIRouter, Depends, status
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import settings
from app.core.database import get_db
from app.core.deps import get_current_user, require_roles
from app.core.exceptions import AppError
from app.core.security import utc_now
from app.models.entities import Order, Payment, User
from app.models.enums import OrderStatus, PaymentStatus, UserRole
from app.schemas.payment import (
    DemoPaymentActionRequest,
    DemoPaymentActionResponse,
    DemoPaymentCreateRequest,
    PaymentDetailResponse,
)
from app.services.demo_simulator_service import (
    get_active_simulations,
    schedule_demo_order_lifecycle,
    stop_simulation,
)
from app.services.payment_service import (
    apply_payment_failed,
    apply_payment_succeeded,
    publish_payment_event,
)

router = APIRouter(tags=["Demo Payments & Simulation"])


def _require_demo_payment() -> None:
    if not settings.demo_payment_active:
        raise AppError(
            code="DEMO_PAYMENT_DISABLED",
            message="Demo payment endpoints are disabled in this environment",
            status_code=status.HTTP_403_FORBIDDEN,
        )


def _check_order_owner(order: Order, user: User) -> None:
    if user.role == UserRole.ADMIN:
        return
    if user.role == UserRole.CUSTOMER and user.customer_profile and order.customer_id == user.customer_profile.id:
        return
    raise AppError(
        code="FORBIDDEN",
        message="You do not have permission to pay for this order",
        status_code=status.HTTP_403_FORBIDDEN,
    )


@router.get("/api/demo/status")
async def get_demo_status() -> dict:
    """Public capability flags so the UI displays honest DEMO / SIMULATED banners."""
    return {
        "demo_mode": settings.demo_mode_active,
        "demo_payment_enabled": settings.demo_payment_active,
        "demo_auto_accept_restaurant": settings.demo_auto_accept_active,
        "demo_auto_ready_after_seconds": settings.DEMO_AUTO_READY_AFTER_SECONDS,
        "demo_rider_simulation": settings.demo_rider_sim_active,
        "demo_gps_interval_seconds": settings.DEMO_GPS_INTERVAL_SECONDS,
        "demo_route_provider": settings.DEMO_ROUTE_PROVIDER,
    }


@router.post("/api/demo/payments/create", response_model=DemoPaymentActionResponse)
async def create_demo_payment(
    payload: DemoPaymentCreateRequest,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> DemoPaymentActionResponse:
    """
    Create (or idempotently return) a demo payment transaction in PostgreSQL.
    NEVER trusts frontend amounts — always reads authoritative order.total from DB.
    """
    _require_demo_payment()

    order = (
        await db.execute(select(Order).where(Order.id == payload.order_id).with_for_update())
    ).scalar_one_or_none()
    if not order:
        raise AppError(code="ORDER_NOT_FOUND", message="Order not found", status_code=404)
    _check_order_owner(order, current_user)
    if order.status == OrderStatus.CANCELLED:
        raise AppError(
            code="ORDER_CANCELLED",
            message="Cannot initiate payment for a cancelled order",
            status_code=status.HTTP_409_CONFLICT,
        )

    # Check existing succeeded payment (idempotent protection)
    paid = (
        await db.execute(
            select(Payment)
            .where(Payment.order_id == order.id, Payment.status == PaymentStatus.SUCCEEDED)
            .limit(1)
        )
    ).scalar_one_or_none()
    if paid:
        meta = dict(paid.raw_metadata or {})
        return DemoPaymentActionResponse(
            payment_id=str(paid.id),
            transaction_ref=paid.provider_event_id or str(paid.id),
            order_id=str(order.id),
            order_number=order.order_number,
            amount=paid.amount,
            currency=paid.currency,
            method=str(meta.get("method", payload.method)),
            payment_status=paid.status.value,
            is_demo=True,
            message="Order is already paid.",
            automation_started=False,
            timestamp=utc_now(),
        )

    # Reuse existing pending payment if present
    payment = (
        await db.execute(
            select(Payment)
            .where(Payment.order_id == order.id, Payment.status == PaymentStatus.PENDING)
            .order_by(Payment.created_at.desc())
            .with_for_update()
        )
    ).scalar_one_or_none()

    tx_ref = f"DEMO-TXN-{uuid.uuid4().hex[:10].upper()}"
    if payment is None:
        payment = Payment(
            order_id=order.id,
            provider="demo_tomato_pay",
            provider_event_id=tx_ref,
            amount=order.total,
            currency="INR",
            status=PaymentStatus.PENDING,
            raw_metadata={"method": payload.method, "is_demo": True, "transaction_ref": tx_ref},
        )
        db.add(payment)
    else:
        meta = dict(payment.raw_metadata or {})
        meta.update({"method": payload.method, "is_demo": True})
        tx_ref = str(meta.get("transaction_ref") or payment.provider_event_id or tx_ref)
        meta["transaction_ref"] = tx_ref
        payment.provider = "demo_tomato_pay"
        payment.amount = order.total
        payment.raw_metadata = meta

    await db.commit()
    await db.refresh(payment)

    return DemoPaymentActionResponse(
        payment_id=str(payment.id),
        transaction_ref=tx_ref,
        order_id=str(order.id),
        order_number=order.order_number,
        amount=payment.amount,
        currency=payment.currency,
        method=payload.method,
        payment_status=payment.status.value,
        is_demo=True,
        message="Demo payment session created (SIMULATED — no real money).",
        automation_started=False,
        timestamp=utc_now(),
    )


@router.post("/api/demo/payments/{payment_id}/simulate-success", response_model=DemoPaymentActionResponse)
async def simulate_demo_payment_success(
    payment_id: uuid.UUID,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> DemoPaymentActionResponse:
    """
    Settle a demo payment using the EXACT same shared internal payment-success
    handler used by verified HMAC webhooks, then start demo restaurant/rider
    automation if enabled.
    """
    _require_demo_payment()

    payment = (
        await db.execute(select(Payment).where(Payment.id == payment_id).with_for_update())
    ).scalar_one_or_none()
    if not payment:
        raise AppError(code="PAYMENT_NOT_FOUND", message="Payment not found", status_code=404)

    order = (
        await db.execute(select(Order).where(Order.id == payment.order_id).with_for_update())
    ).scalar_one_or_none()
    if not order:
        raise AppError(code="ORDER_NOT_FOUND", message="Order not found", status_code=404)
    _check_order_owner(order, current_user)
    if order.status == OrderStatus.CANCELLED:
        raise AppError(
            code="ORDER_CANCELLED",
            message="Cannot complete payment for a cancelled order",
            status_code=status.HTTP_409_CONFLICT,
        )

    meta = dict(payment.raw_metadata or {})
    method = str(meta.get("method", "DEMO_UPI"))
    tx_ref = str(meta.get("transaction_ref") or f"DEMO-TXN-{uuid.uuid4().hex[:10].upper()}")
    meta.update({"transaction_ref": tx_ref, "is_demo": True, "method": method})

    payment, newly_paid = await apply_payment_succeeded(
        db,
        order=order,
        payment=payment,
        amount=order.total,  # authoritative DB total
        event_id=tx_ref,
        provider="demo_tomato_pay",
        actor_role="DEMO_PAYMENT",
        raw_metadata=meta,
        note=f"Simulated {method} payment succeeded ({tx_ref})",
    )
    await db.commit()
    await publish_payment_event(order.id, order.payment_status.value, is_demo=True)

    automation_started = False
    if newly_paid or order.status == OrderStatus.PLACED:
        automation_started = schedule_demo_order_lifecycle(order.id)

    return DemoPaymentActionResponse(
        payment_id=str(payment.id),
        transaction_ref=tx_ref,
        order_id=str(order.id),
        order_number=order.order_number,
        amount=payment.amount,
        currency=payment.currency,
        method=method,
        payment_status=payment.status.value,
        is_demo=True,
        message="Payment Successful! (Demo / Simulated transaction)",
        automation_started=automation_started,
        timestamp=utc_now(),
    )


@router.post("/api/demo/payments/{payment_id}/simulate-failure", response_model=DemoPaymentActionResponse)
async def simulate_demo_payment_failure(
    payment_id: uuid.UUID,
    payload: DemoPaymentActionRequest | None = None,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> DemoPaymentActionResponse:
    _require_demo_payment()

    payment = (
        await db.execute(select(Payment).where(Payment.id == payment_id).with_for_update())
    ).scalar_one_or_none()
    if not payment:
        raise AppError(code="PAYMENT_NOT_FOUND", message="Payment not found", status_code=404)

    order = (
        await db.execute(select(Order).where(Order.id == payment.order_id).with_for_update())
    ).scalar_one_or_none()
    if not order:
        raise AppError(code="ORDER_NOT_FOUND", message="Order not found", status_code=404)
    _check_order_owner(order, current_user)
    if order.status == OrderStatus.CANCELLED:
        raise AppError(
            code="ORDER_CANCELLED",
            message="Cannot complete payment for a cancelled order",
            status_code=status.HTTP_409_CONFLICT,
        )

    if order.payment_status == PaymentStatus.SUCCEEDED:
        raise AppError(
            code="ORDER_ALREADY_PAID",
            message="Cannot fail a payment for an order that is already paid",
            status_code=status.HTTP_409_CONFLICT,
        )

    meta = dict(payment.raw_metadata or {})
    method = str(meta.get("method", "DEMO_UPI"))
    tx_ref = str(meta.get("transaction_ref") or f"DEMO-FAIL-{uuid.uuid4().hex[:8].upper()}")
    reason = (payload.reason if payload and payload.reason else None) or "Simulated bank decline (Demo Mode)"

    await apply_payment_failed(
        db,
        order=order,
        payment=payment,
        amount=order.total,
        event_id=tx_ref,
        provider="demo_tomato_pay",
        actor_role="DEMO_PAYMENT",
        reason=reason,
        raw_metadata={**meta, "is_demo": True, "transaction_ref": tx_ref},
    )
    await db.commit()
    await publish_payment_event(order.id, PaymentStatus.FAILED.value, is_demo=True)

    return DemoPaymentActionResponse(
        payment_id=str(payment.id),
        transaction_ref=tx_ref,
        order_id=str(order.id),
        order_number=order.order_number,
        amount=payment.amount,
        currency=payment.currency,
        method=method,
        payment_status=PaymentStatus.FAILED.value,
        is_demo=True,
        message=reason,
        automation_started=False,
        timestamp=utc_now(),
    )


@router.get("/api/payments/{payment_id}", response_model=PaymentDetailResponse)
async def get_payment_detail(
    payment_id: uuid.UUID,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> PaymentDetailResponse:
    payment = (await db.execute(select(Payment).where(Payment.id == payment_id))).scalar_one_or_none()
    if not payment:
        raise AppError(code="PAYMENT_NOT_FOUND", message="Payment not found", status_code=404)
    order = (await db.execute(select(Order).where(Order.id == payment.order_id))).scalar_one_or_none()
    if not order:
        raise AppError(code="ORDER_NOT_FOUND", message="Order not found", status_code=404)
    _check_order_owner(order, current_user)

    meta = dict(payment.raw_metadata or {})
    return PaymentDetailResponse(
        id=payment.id,
        order_id=payment.order_id,
        provider=payment.provider,
        provider_event_id=payment.provider_event_id,
        amount=payment.amount,
        currency=payment.currency,
        status=payment.status.value,
        payment_method=str(meta.get("method")) if meta.get("method") else None,
        is_demo=bool(meta.get("is_demo") or payment.provider.startswith("demo_")),
        raw_metadata=payment.raw_metadata,
        created_at=payment.created_at,
        updated_at=payment.updated_at,
    )


@router.get("/api/demo/simulations", dependencies=[Depends(require_roles(UserRole.ADMIN))])
async def list_demo_simulations() -> dict:
    return {
        "demo_mode": settings.demo_mode_active,
        "simulations": get_active_simulations(),
    }


@router.post("/api/demo/simulations/{order_id}/stop", dependencies=[Depends(require_roles(UserRole.ADMIN))])
async def stop_demo_simulation(order_id: uuid.UUID) -> dict:
    stopped = stop_simulation(order_id)
    return {"order_id": str(order_id), "stopped": stopped}
