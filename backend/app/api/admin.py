from __future__ import annotations

import uuid
from collections import defaultdict
from datetime import timedelta
from decimal import Decimal

from fastapi import APIRouter, Depends, Query
from pydantic import BaseModel
from sqlalchemy import case, func, select, text
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.core.config import settings
from app.core.database import get_db
from app.core.deps import require_roles
from app.core.exceptions import AppError
from app.core.redis import get_redis_client, ping_redis
from app.core.security import utc_now
from app.models.entities import (
    AuditLog,
    Customer,
    Order,
    OutboxEvent,
    Payment,
    Restaurant,
    Rider,
    RiderOffer,
    User,
)
from app.models.enums import DelayReason, OfferStatus, OrderStatus, PaymentStatus, UserRole
from app.schemas.admin import AdminMetricsResponse, AdminUserToggleRequest, AuditLogResponse
from app.services.audit_service import record_audit
from app.services.surge_service import compute_surge_multiplier

router = APIRouter(
    prefix="/api/admin",
    tags=["Admin Operations"],
    dependencies=[Depends(require_roles(UserRole.ADMIN))],
)


@router.get("/metrics", response_model=AdminMetricsResponse)
async def get_admin_metrics(
    days: int = Query(default=30, ge=1, le=365),
    db: AsyncSession = Depends(get_db),
) -> AdminMetricsResponse:
    """SQL-aggregated operational metrics (never loads all orders into Python memory)."""
    cutoff = utc_now() - timedelta(days=days)

    # Order KPIs computed directly inside SQL
    kpi_stmt = select(
        func.count(Order.id).label("total_orders"),
        func.count(Order.id).filter(Order.status == OrderStatus.DELIVERED).label("completed_orders"),
        func.count(Order.id).filter(Order.status == OrderStatus.CANCELLED).label("cancelled_orders"),
        func.count(Order.id).filter(Order.delay_reason != DelayReason.NONE).label("delayed_orders"),
        func.coalesce(
            func.sum(Order.total).filter(
                Order.payment_status == PaymentStatus.SUCCEEDED,
                Order.status != OrderStatus.CANCELLED,
            ),
            Decimal("0.00"),
        ).label("revenue"),
    ).where(Order.created_at >= cutoff)
    kpi = (await db.execute(kpi_stmt)).one()

    total_orders = int(kpi.total_orders or 0)
    completed_orders = int(kpi.completed_orders or 0)
    cancelled_orders = int(kpi.cancelled_orders or 0)
    active_orders = max(0, total_orders - completed_orders - cancelled_orders)
    delayed_orders = int(kpi.delayed_orders or 0)
    revenue = Decimal(str(kpi.revenue or "0.00")).quantize(Decimal("0.01"))

    # Average delivery time (computed only on delivered timestamps, portable across PG/SQLite)
    avg_delivery_minutes: float | None = None
    delivered_pairs = (
        await db.execute(
            select(Order.created_at, Order.delivered_at)
            .where(Order.delivered_at.is_not(None), Order.created_at >= cutoff)
            .limit(5000)
        )
    ).all()
    if delivered_pairs:
        durs = [(d - c).total_seconds() / 60.0 for c, d in delivered_pairs if d and c]
        if durs:
            avg_delivery_minutes = round(sum(durs) / len(durs), 1)

    # Rider fleet KPIs computed in SQL
    rider_kpi = (
        await db.execute(
            select(
                func.count(Rider.id).label("total_riders"),
                func.count(Rider.id).filter(Rider.is_online.is_(True)).label("active_riders"),
                func.count(Rider.id)
                .filter(
                    Rider.is_online.is_(True),
                    (Rider.active_orders_count + Rider.reserved_capacity_count) < Rider.capacity,
                )
                .label("available_riders"),
            )
        )
    ).one()
    total_riders = int(rider_kpi.total_riders or 0)
    active_riders = int(rider_kpi.active_riders or 0)
    offline_riders = max(0, total_riders - active_riders)
    available_riders = int(rider_kpi.available_riders or 0)

    total_restaurants = int((await db.execute(select(func.count(Restaurant.id)))).scalar() or 0)
    total_customers = int((await db.execute(select(func.count(Customer.id)))).scalar() or 0)

    offer_kpi = (
        await db.execute(
            select(
                func.count(RiderOffer.id).label("total_offers"),
                func.count(RiderOffer.id).filter(RiderOffer.status == OfferStatus.ACCEPTED).label("accepted"),
            ).where(RiderOffer.created_at >= cutoff)
        )
    ).one()
    total_offers = int(offer_kpi.total_offers or 0)
    accepted_offers = int(offer_kpi.accepted or 0)
    dispatch_success_rate = round((accepted_offers / total_offers) * 100.0, 1) if total_offers else None

    # Status distribution via SQL GROUP BY
    status_rows = (
        await db.execute(
            select(Order.status, func.count(Order.id))
            .where(Order.created_at >= cutoff)
            .group_by(Order.status)
            .order_by(Order.status)
        )
    ).all()
    status_distribution = [{"status": s.value, "count": int(c)} for s, c in status_rows]

    # Delay distribution via SQL GROUP BY
    delay_rows = (
        await db.execute(
            select(Order.delay_reason, func.count(Order.id))
            .where(Order.created_at >= cutoff, Order.delay_reason != DelayReason.NONE)
            .group_by(Order.delay_reason)
            .order_by(Order.delay_reason)
        )
    ).all()
    delay_distribution = [{"reason": r.value, "count": int(c)} for r, c in delay_rows]

    # Time-series orders & revenue via SQL DATE grouping (PG-native & SQLite-safe)
    day_expr = func.date(Order.created_at)
    series_rows = (
        await db.execute(
            select(
                day_expr.label("day"),
                func.count(Order.id).label("orders"),
                func.coalesce(
                    func.sum(
                        case(
                            (
                                (Order.payment_status == PaymentStatus.SUCCEEDED)
                                & (Order.status != OrderStatus.CANCELLED),
                                Order.total,
                            ),
                            else_=Decimal("0.00"),
                        )
                    ),
                    Decimal("0.00"),
                ).label("rev"),
            )
            .where(Order.created_at >= cutoff)
            .group_by(day_expr)
            .order_by(day_expr)
        )
    ).all()
    orders_over_time = [{"date": str(d), "orders": int(cnt)} for d, cnt, _rev in series_rows]
    revenue_over_time = [{"date": str(d), "revenue": float(rev)} for d, _cnt, rev in series_rows]

    pg_ok = False
    try:
        await db.execute(text("SELECT 1"))
        pg_ok = True
    except Exception:
        pass
    redis_ok = await ping_redis()
    surge = await compute_surge_multiplier(db)
    surge_out = {**surge, "multiplier": float(surge["multiplier"])}

    return AdminMetricsResponse(
        total_orders=total_orders,
        active_orders=active_orders,
        completed_orders=completed_orders,
        cancelled_orders=cancelled_orders,
        delayed_orders=delayed_orders,
        active_riders=active_riders,
        offline_riders=offline_riders,
        available_riders=available_riders,
        total_restaurants=total_restaurants,
        total_customers=total_customers,
        revenue=revenue,
        avg_delivery_minutes=avg_delivery_minutes,
        dispatch_success_rate=dispatch_success_rate,
        surge_info=surge_out,
        status_distribution=status_distribution,
        delay_distribution=delay_distribution,
        orders_over_time=orders_over_time,
        revenue_over_time=revenue_over_time,
        system_health={
            "postgresql": "up" if pg_ok else "down",
            "redis": "up" if redis_ok else "down",
            "ai_provider": settings.effective_ai_provider,
            "eval_mode": settings.EVAL_MODE,
        },
    )


class AdminRestaurantToggleRequest(BaseModel):
    is_approved: bool | None = None
    is_open: bool | None = None


@router.get("/restaurants")
async def list_all_restaurants(db: AsyncSession = Depends(get_db)) -> list[dict]:
    rows = (
        await db.execute(select(Restaurant).options(selectinload(Restaurant.user)).order_by(Restaurant.created_at.desc()))
    ).scalars().all()
    return [
        {
            "id": str(r.id),
            "name": r.name,
            "owner_name": r.user.full_name if r.user else "",
            "cuisine_type": r.cuisine_type,
            "address": r.address,
            "is_open": r.is_open,
            "is_approved": r.is_approved,
            "rating": str(r.rating),
            "avg_prep_minutes": r.avg_prep_minutes,
            "delivery_fee": str(r.delivery_fee),
        }
        for r in rows
    ]


@router.patch("/restaurants/{restaurant_id}")
async def update_restaurant_status(
    restaurant_id: uuid.UUID,
    payload: AdminRestaurantToggleRequest,
    admin: User = Depends(require_roles(UserRole.ADMIN)),
    db: AsyncSession = Depends(get_db),
) -> dict:
    rest = (await db.execute(select(Restaurant).where(Restaurant.id == restaurant_id))).scalar_one_or_none()
    if not rest:
        raise AppError(code="NOT_FOUND", message="Restaurant not found", status_code=404)
    if payload.is_approved is not None:
        rest.is_approved = payload.is_approved
    if payload.is_open is not None:
        rest.is_open = payload.is_open
    await record_audit(
        db,
        action="ADMIN_RESTAURANT_UPDATED",
        resource_type="restaurant",
        resource_id=str(rest.id),
        actor_user_id=admin.id,
        actor_role=admin.role.value,
        details=payload.model_dump(exclude_none=True),
    )
    await db.commit()
    return {"id": str(rest.id), "is_approved": rest.is_approved, "is_open": rest.is_open}


@router.get("/dispatch-overview")
async def get_dispatch_overview(db: AsyncSession = Depends(get_db)) -> dict:
    now = utc_now()
    awaiting_dispatch = int(
        (
            await db.execute(
                select(func.count(Order.id)).where(
                    Order.status == OrderStatus.READY,
                    Order.payment_status == PaymentStatus.SUCCEEDED,
                    Order.assigned_rider_id.is_(None),
                )
            )
        ).scalar()
        or 0
    )
    pending_offers = int(
        (
            await db.execute(
                select(func.count(RiderOffer.id)).where(
                    RiderOffer.status == OfferStatus.PENDING,
                    RiderOffer.expires_at > now,
                )
            )
        ).scalar()
        or 0
    )
    expired_offers = int(
        (await db.execute(select(func.count(RiderOffer.id)).where(RiderOffer.status == OfferStatus.EXPIRED))).scalar()
        or 0
    )
    outbox_pending = int(
        (await db.execute(select(func.count(OutboxEvent.id)).where(OutboxEvent.status == "PENDING"))).scalar()
        or 0
    )
    outbox_failed = int(
        (await db.execute(select(func.count(OutboxEvent.id)).where(OutboxEvent.status == "FAILED"))).scalar()
        or 0
    )
    celery_queue_depth: int | None = None
    try:
        r = get_redis_client()
        celery_queue_depth = int(await r.llen("celery"))
    except Exception:
        pass
    return {
        "awaiting_dispatch_orders": awaiting_dispatch,
        "active_pending_offers": pending_offers,
        "expired_offers_total": expired_offers,
        "outbox_pending": outbox_pending,
        "outbox_failed": outbox_failed,
        "celery_queue_depth": celery_queue_depth,
        "timestamp": now.isoformat(),
    }


@router.get("/riders")
async def list_all_riders(db: AsyncSession = Depends(get_db)) -> list[dict]:
    rows = (
        await db.execute(select(Rider).options(selectinload(Rider.user)).order_by(Rider.is_online.desc()))
    ).scalars().all()
    return [
        {
            "id": str(r.id),
            "full_name": r.user.full_name if r.user else "Rider",
            "email": r.user.email if r.user else "",
            "vehicle_type": r.vehicle_type,
            "vehicle_number": r.vehicle_number,
            "capacity": r.capacity,
            "active_orders_count": r.active_orders_count,
            "reserved_capacity_count": r.reserved_capacity_count,
            "is_online": r.is_online,
            "is_available": r.is_available,
            "current_lat": r.current_lat,
            "current_lng": r.current_lng,
            "last_seen_at": r.last_seen_at.isoformat() if r.last_seen_at else None,
            "total_deliveries": r.total_deliveries,
            "total_earnings": str(r.total_earnings),
        }
        for r in rows
    ]


@router.get("/users")
async def list_all_users(
    role: UserRole | None = Query(default=None),
    limit: int = Query(default=100, ge=1, le=500),
    db: AsyncSession = Depends(get_db),
) -> list[dict]:
    stmt = select(User).order_by(User.created_at.desc()).limit(limit)
    if role:
        stmt = stmt.where(User.role == role)
    users = (await db.execute(stmt)).scalars().all()
    return [
        {
            "id": str(u.id),
            "email": u.email,
            "full_name": u.full_name,
            "role": u.role.value,
            "is_active": u.is_active,
            "created_at": u.created_at.isoformat(),
        }
        for u in users
    ]


@router.patch("/users/{user_id}")
async def toggle_user_active(
    user_id: uuid.UUID,
    payload: AdminUserToggleRequest,
    admin: User = Depends(require_roles(UserRole.ADMIN)),
    db: AsyncSession = Depends(get_db),
) -> dict:
    user = (await db.execute(select(User).where(User.id == user_id))).scalar_one_or_none()
    if not user:
        raise AppError(code="NOT_FOUND", message="User not found", status_code=404)
    user.is_active = payload.is_active
    await record_audit(
        db,
        action="ADMIN_USER_STATUS_UPDATED",
        resource_type="user",
        resource_id=str(user.id),
        actor_user_id=admin.id,
        actor_role=admin.role.value,
        details={"is_active": payload.is_active},
    )
    await db.commit()
    return {"id": str(user.id), "is_active": user.is_active}


@router.get("/payments")
async def list_payments(
    limit: int = Query(default=100, ge=1, le=300),
    db: AsyncSession = Depends(get_db),
) -> list[dict]:
    rows = (
        await db.execute(select(Payment).order_by(Payment.created_at.desc()).limit(limit))
    ).scalars().all()
    return [
        {
            "id": str(p.id),
            "order_id": str(p.order_id),
            "provider": p.provider,
            "provider_event_id": p.provider_event_id,
            "amount": str(p.amount),
            "currency": p.currency,
            "status": p.status.value,
            "created_at": p.created_at.isoformat(),
        }
        for p in rows
    ]


@router.get("/audit-logs", response_model=list[AuditLogResponse])
async def list_audit_logs(
    limit: int = Query(default=100, ge=1, le=300),
    db: AsyncSession = Depends(get_db),
) -> list[AuditLogResponse]:
    rows = (
        await db.execute(select(AuditLog).order_by(AuditLog.created_at.desc()).limit(limit))
    ).scalars().all()
    return [AuditLogResponse.model_validate(a) for a in rows]
