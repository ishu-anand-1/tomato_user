from __future__ import annotations

import uuid

from decimal import Decimal

from fastapi import APIRouter, Depends, status
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.core.config import settings
from app.core.database import get_db
from app.core.deps import get_current_user, rate_limit, require_roles
from app.core.exceptions import AppError
from app.core.security import utc_now
from app.models.entities import Order, Rider, RiderOffer, User
from app.models.enums import OfferStatus, OrderStatus, PaymentStatus, UserRole
from app.schemas.rider import (
    AvailableReadyOrderItem,
    RiderActiveOrderItem,
    RiderLocationPing,
    RiderOfferItem,
    RiderOfferRejectRequest,
    RiderOffersResponse,
    RiderOnlineToggle,
    RiderProfileResponse,
)
from app.services.dispatch_service import (
    accept_rider_offer,
    claim_ready_order,
    dispatch_next_rider_for_order,
    reject_rider_offer,
)
from app.services.eta_service import estimate_travel_minutes, haversine_km
from app.services.location_service import ingest_rider_location, set_rider_online_status

router = APIRouter(prefix="/api/riders", tags=["Riders & Dispatch"])


@router.get("/me", response_model=RiderProfileResponse)
async def get_my_rider_profile(
    user: User = Depends(require_roles(UserRole.RIDER)),
    db: AsyncSession = Depends(get_db),
) -> RiderProfileResponse:
    if not user.rider_profile:
        raise AppError(code="NOT_FOUND", message="Rider profile not found", status_code=404)
    rider = (
        await db.execute(
            select(Rider).options(selectinload(Rider.user)).where(Rider.id == user.rider_profile.id)
        )
    ).scalar_one()
    return RiderProfileResponse(
        id=rider.id,
        user_id=rider.user_id,
        full_name=rider.user.full_name,
        email=rider.user.email,
        vehicle_type=rider.vehicle_type,
        vehicle_number=rider.vehicle_number,
        capacity=rider.capacity,
        active_orders_count=rider.active_orders_count,
        reserved_capacity_count=rider.reserved_capacity_count,
        remaining_capacity=rider.remaining_capacity,
        is_online=rider.is_online,
        is_available=rider.is_available,
        current_lat=rider.current_lat,
        current_lng=rider.current_lng,
        last_seen_at=rider.last_seen_at,
        total_deliveries=rider.total_deliveries,
        total_earnings=rider.total_earnings,
        rating=rider.rating,
    )


@router.post("/{rider_id}/status", response_model=RiderProfileResponse)
async def toggle_rider_online(
    rider_id: uuid.UUID,
    payload: RiderOnlineToggle,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> RiderProfileResponse:
    rider = await set_rider_online_status(
        db,
        rider_id=rider_id,
        is_online=payload.is_online,
        lat=payload.lat,
        lng=payload.lng,
        actor=current_user,
    )
    user_row = (await db.execute(select(User).where(User.id == rider.user_id))).scalar_one()
    return RiderProfileResponse(
        id=rider.id,
        user_id=rider.user_id,
        full_name=user_row.full_name,
        email=user_row.email,
        vehicle_type=rider.vehicle_type,
        vehicle_number=rider.vehicle_number,
        capacity=rider.capacity,
        active_orders_count=rider.active_orders_count,
        reserved_capacity_count=rider.reserved_capacity_count,
        remaining_capacity=rider.remaining_capacity,
        is_online=rider.is_online,
        is_available=rider.is_available,
        current_lat=rider.current_lat,
        current_lng=rider.current_lng,
        last_seen_at=rider.last_seen_at,
        total_deliveries=rider.total_deliveries,
        total_earnings=rider.total_earnings,
        rating=rider.rating,
    )


@router.post(
    "/{rider_id}/location",
    dependencies=[
        Depends(
            rate_limit(
                "rider_location",
                settings.RATE_LIMIT_LOCATION_PER_MIN,
                key_by_path_param="rider_id",
            )
        )
    ],
)
async def update_rider_location(
    rider_id: uuid.UUID,
    payload: RiderLocationPing,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> dict:
    return await ingest_rider_location(
        db,
        rider_id=rider_id,
        ping=payload,
        actor=current_user,
    )


@router.get("/{rider_id}/offers", response_model=RiderOffersResponse)
async def get_rider_offers(
    rider_id: uuid.UUID,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> RiderOffersResponse:
    if current_user.role != UserRole.ADMIN:
        if (
            current_user.role != UserRole.RIDER
            or not current_user.rider_profile
            or current_user.rider_profile.id != rider_id
        ):
            raise AppError(code="FORBIDDEN", message="Cannot inspect another rider's offers", status_code=403)

    now = utc_now()
    stmt = (
        select(RiderOffer)
        .options(selectinload(RiderOffer.order).selectinload(Order.restaurant))
        .where(
            RiderOffer.rider_id == rider_id,
            RiderOffer.status == OfferStatus.PENDING,
            RiderOffer.expires_at > now,
        )
        .order_by(RiderOffer.expires_at.asc())
    )
    rows = (await db.execute(stmt)).scalars().all()
    items = []
    for off in rows:
        order = off.order
        rem = max(0, int((off.expires_at - now).total_seconds()))
        items.append(
            RiderOfferItem(
                offer_id=str(off.id),
                order_id=str(off.order_id),
                status=off.status,
                distance_km=off.distance_km,
                estimated_pickup_minutes=off.estimated_pickup_minutes,
                payout_estimate=off.payout_estimate,
                pickup_address=order.pickup_address if order else None,
                pickup_lat=order.pickup_lat if order else None,
                pickup_lng=order.pickup_lng if order else None,
                delivery_address=order.delivery_address if order else None,
                delivery_lat=order.delivery_lat if order else None,
                delivery_lng=order.delivery_lng if order else None,
                restaurant_name=order.restaurant.name if (order and order.restaurant) else None,
                order_total=order.total if order else None,
                expires_at=off.expires_at,
                remaining_seconds=rem,
            )
        )
    return RiderOffersResponse(offers=items)


@router.post("/{rider_id}/offers/{offer_id}/accept")
async def accept_offer(
    rider_id: uuid.UUID,
    offer_id: uuid.UUID,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> dict:
    return await accept_rider_offer(
        db,
        rider_id=rider_id,
        offer_id=offer_id,
        actor=current_user,
    )


@router.post("/{rider_id}/offers/{offer_id}/reject")
async def reject_offer(
    rider_id: uuid.UUID,
    offer_id: uuid.UUID,
    payload: RiderOfferRejectRequest | None = None,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> dict:
    res, order_id = await reject_rider_offer(
        db,
        rider_id=rider_id,
        offer_id=offer_id,
        reason=payload.reason if payload else None,
        actor=current_user,
    )
    # Immediately try next eligible rider
    await dispatch_next_rider_for_order(db, order_id)
    return res


@router.get("/{rider_id}/available-orders", response_model=list[AvailableReadyOrderItem])
async def get_available_ready_orders(
    rider_id: uuid.UUID,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> list[AvailableReadyOrderItem]:
    """
    List all paid, unassigned READY orders that any online rider with capacity can claim.
    """
    if current_user.role != UserRole.ADMIN:
        if (
            current_user.role != UserRole.RIDER
            or not current_user.rider_profile
            or current_user.rider_profile.id != rider_id
        ):
            raise AppError(code="FORBIDDEN", message="Cannot inspect another rider's available orders", status_code=403)

    rider = (await db.execute(select(Rider).where(Rider.id == rider_id))).scalar_one_or_none()
    if rider is None:
        raise AppError(code="RIDER_NOT_FOUND", message="Rider not found", status_code=404)

    now = utc_now()
    orders = (
        await db.execute(
            select(Order)
            .options(selectinload(Order.restaurant))
            .where(
                Order.status == OrderStatus.READY,
                Order.payment_status == PaymentStatus.SUCCEEDED,
                Order.assigned_rider_id.is_(None),
            )
            .order_by(Order.ready_at.desc(), Order.created_at.desc())
        )
    ).scalars().all()

    my_offers_rows = (
        await db.execute(
            select(RiderOffer).where(
                RiderOffer.rider_id == rider_id,
                RiderOffer.status == OfferStatus.PENDING,
                RiderOffer.expires_at > now,
            )
        )
    ).scalars().all()
    my_offer_by_order = {off.order_id: str(off.id) for off in my_offers_rows}

    items: list[AvailableReadyOrderItem] = []
    for o in orders:
        dist_km: float | None = None
        pickup_mins: int | None = None
        if rider.current_lat is not None and rider.current_lng is not None:
            dist_km, pickup_mins = estimate_travel_minutes(
                rider.current_lat, rider.current_lng, o.pickup_lat, o.pickup_lng
            )

        has_my_offer = o.id in my_offer_by_order
        can_accept = True
        reason: str | None = None
        if not rider.is_online:
            can_accept = False
            reason = "Go online to accept orders"
        elif has_my_offer:
            if rider.active_orders_count + 1 > rider.capacity:
                can_accept = False
                reason = f"Capacity full ({rider.active_orders_count}/{rider.capacity})"
        elif rider.active_orders_count + rider.reserved_capacity_count + 1 > rider.capacity:
            can_accept = False
            reason = f"Capacity full ({rider.active_orders_count + rider.reserved_capacity_count}/{rider.capacity})"

        items.append(
            AvailableReadyOrderItem(
                order_id=o.id,
                order_number=o.order_number,
                status=o.status,
                restaurant_name=o.restaurant.name if o.restaurant else "Restaurant",
                pickup_address=o.pickup_address,
                pickup_lat=o.pickup_lat,
                pickup_lng=o.pickup_lng,
                delivery_address=o.delivery_address,
                delivery_lat=o.delivery_lat,
                delivery_lng=o.delivery_lng,
                order_total=o.total,
                payout_estimate=max(o.delivery_fee, Decimal("25.00")),
                distance_km=dist_km,
                estimated_pickup_minutes=pickup_mins,
                my_offer_id=my_offer_by_order.get(o.id),
                ready_at=o.ready_at,
                can_accept=can_accept,
                reason_cannot_accept=reason,
            )
        )

    items.sort(key=lambda x: (x.distance_km is None, x.distance_km if x.distance_km is not None else 0.0))
    return items


@router.post("/{rider_id}/orders/{order_id}/accept")
async def accept_available_order(
    rider_id: uuid.UUID,
    order_id: uuid.UUID,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> dict:
    """Directly claim any paid, unassigned READY order (concurrency-safe)."""
    if not settings.ALLOW_DIRECT_RIDER_CLAIM:
        raise AppError(
            code="DIRECT_CLAIM_DISABLED",
            message="Direct order claiming is disabled; accept dispatched offers instead.",
            status_code=status.HTTP_403_FORBIDDEN,
        )
    return await claim_ready_order(
        db,
        rider_id=rider_id,
        order_id=order_id,
        actor=current_user,
    )


@router.get("/{rider_id}/assignments", response_model=list[RiderActiveOrderItem])
async def get_rider_assignments(
    rider_id: uuid.UUID,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> list[RiderActiveOrderItem]:
    if current_user.role != UserRole.ADMIN:
        if (
            current_user.role != UserRole.RIDER
            or not current_user.rider_profile
            or current_user.rider_profile.id != rider_id
        ):
            raise AppError(code="FORBIDDEN", message="Forbidden", status_code=403)

    rider_row = (await db.execute(select(Rider).where(Rider.id == rider_id))).scalar_one_or_none()
    radius_m = settings.DELIVERY_CONFIRM_RADIUS_METERS

    stmt = (
        select(Order)
        .options(selectinload(Order.restaurant))
        .where(
            Order.assigned_rider_id == rider_id,
            Order.status.in_([OrderStatus.READY, OrderStatus.PICKED_UP]),
        )
        .order_by(Order.assigned_at.desc())
    )
    orders = (await db.execute(stmt)).scalars().all()
    out: list[RiderActiveOrderItem] = []
    for o in orders:
        dist_m: int | None = None
        within = False
        if (
            rider_row is not None
            and rider_row.current_lat is not None
            and rider_row.current_lng is not None
        ):
            dist_m = int(
                round(haversine_km(rider_row.current_lat, rider_row.current_lng, o.delivery_lat, o.delivery_lng) * 1000.0)
            )
            within = dist_m <= radius_m
        out.append(
            RiderActiveOrderItem(
                id=o.id,
                order_number=o.order_number,
                status=o.status,
                restaurant_name=o.restaurant.name if o.restaurant else "Restaurant",
                pickup_address=o.pickup_address,
                pickup_lat=o.pickup_lat,
                pickup_lng=o.pickup_lng,
                delivery_address=o.delivery_address,
                delivery_lat=o.delivery_lat,
                delivery_lng=o.delivery_lng,
                total=o.total,
                assigned_at=o.assigned_at,
                picked_up_at=o.picked_up_at,
                distance_to_drop_m=dist_m,
                delivery_radius_m=radius_m,
                within_delivery_radius=within,
            )
        )
    return out


@router.get("/{rider_id}/history")
async def get_rider_delivery_history(
    rider_id: uuid.UUID,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> list[dict]:
    """Completed deliveries and per-trip payout history for a rider."""
    if current_user.role != UserRole.ADMIN:
        if (
            current_user.role != UserRole.RIDER
            or not current_user.rider_profile
            or current_user.rider_profile.id != rider_id
        ):
            raise AppError(code="FORBIDDEN", message="Forbidden", status_code=403)

    rows = (
        await db.execute(
            select(Order)
            .options(selectinload(Order.restaurant))
            .where(Order.assigned_rider_id == rider_id, Order.status == OrderStatus.DELIVERED)
            .order_by(Order.delivered_at.desc())
            .limit(50)
        )
    ).scalars().all()
    return [
        {
            "order_id": str(o.id),
            "order_number": o.order_number,
            "restaurant_name": o.restaurant.name if o.restaurant else "Restaurant",
            "delivery_address": o.delivery_address,
            "payout": str(max(o.delivery_fee, Decimal("25.00"))),
            "delivered_at": o.delivered_at.isoformat() if o.delivered_at else None,
        }
        for o in rows
    ]
