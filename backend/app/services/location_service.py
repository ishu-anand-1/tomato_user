from __future__ import annotations

import uuid
from datetime import timedelta, timezone

from fastapi import status
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import settings
from app.core.exceptions import AppError
from app.core.metrics import inc_counter
from app.core.redis import (
    ADMIN_CHANNEL,
    ORDER_CHANNEL_PREFIX,
    claim_location_db_sample_slot,
    publish_event,
    remove_rider_online,
    update_rider_geo,
)
from app.core.security import ensure_utc, utc_now
from app.models.entities import Order, Rider, RiderLocation, User
from app.models.enums import OrderStatus, UserRole
from app.schemas.rider import RiderLocationPing
from app.services.eta_service import calculate_order_eta, haversine_km
from app.services.tracking_service import publish_order_tracking_event


async def ingest_rider_location(
    db: AsyncSession,
    *,
    rider_id: uuid.UUID,
    ping: RiderLocationPing,
    actor: User,
) -> dict:
    """
    Authenticate & validate rider GPS ping, update Redis GEO + last-seen timestamp,
    sample historical location into PostgreSQL, and publish live updates to active orders.
    """
    if actor.role != UserRole.ADMIN:
        if actor.role != UserRole.RIDER or not actor.rider_profile or actor.rider_profile.id != rider_id:
            raise AppError(
                code="FORBIDDEN",
                message="You cannot publish location updates for another rider",
                status_code=status.HTTP_403_FORBIDDEN,
            )

    rider = (await db.execute(select(Rider).where(Rider.id == rider_id))).scalar_one_or_none()
    if rider is None:
        raise AppError(
            code="RIDER_NOT_FOUND",
            message="Rider not found",
            status_code=status.HTTP_404_NOT_FOUND,
        )

    now = utc_now()
    # Normalize client timestamp if provided, clamped to <= server receipt time (never trust future client clocks)
    effective_ts = now
    if ping.recorded_at is not None:
        client_ts = ping.recorded_at
        if client_ts.tzinfo is None:
            client_ts = client_ts.replace(tzinfo=timezone.utc)
        effective_ts = min(client_ts, now)

    # Monotonicity guard in PostgreSQL: reject stale out-of-order GPS pings
    last_seen_utc = ensure_utc(rider.last_seen_at) if rider.last_seen_at is not None else None
    if last_seen_utc is not None and effective_ts < last_seen_utc:
        inc_counter("gps_pings_stale_rejected")
        return {
            "rider_id": str(rider.id),
            "lat": rider.current_lat,
            "lng": rider.current_lng,
            "is_online": rider.is_online,
            "is_available": rider.is_available,
            "accepted": False,
            "reason": "stale_out_of_order_ping",
            "active_orders_notified": 0,
            "timestamp": last_seen_utc.isoformat(),
        }

    # Impossible movement jump guard (protects against spoofed/corrupted GPS spikes)
    if (
        rider.current_lat is not None
        and rider.current_lng is not None
        and last_seen_utc is not None
    ):
        dt_seconds = (effective_ts - last_seen_utc).total_seconds()
        if dt_seconds > 0.5:
            jump_km = haversine_km(rider.current_lat, rider.current_lng, ping.lat, ping.lng)
            implied_speed_kmh = (jump_km / dt_seconds) * 3600.0
            if jump_km > 2.0 and implied_speed_kmh > settings.MAX_RIDER_JUMP_SPEED_KMH:
                inc_counter("gps_pings_jump_rejected")
                raise AppError(
                    code="IMPOSSIBLE_GPS_JUMP",
                    message=(
                        f"GPS update rejected: implied speed {implied_speed_kmh:.0f} km/h "
                        f"over {jump_km:.2f} km exceeds threshold"
                    ),
                    status_code=422,
                )

    rider.current_lat = ping.lat
    rider.current_lng = ping.lng
    rider.last_heading = ping.heading
    rider.last_speed = ping.speed
    rider.last_seen_at = effective_ts
    rider.is_online = True
    rider.is_available = (rider.active_orders_count + rider.reserved_capacity_count) < rider.capacity
    inc_counter("gps_pings_accepted")

    # Sample location into PostgreSQL at most once every LOCATION_DB_SAMPLE_SECONDS.
    # Uses Redis SET NX EX fast-path to avoid a SELECT MAX(recorded_at) query on every 5s ping.
    should_sample = await claim_location_db_sample_slot(str(rider.id), settings.LOCATION_DB_SAMPLE_SECONDS)
    if should_sample is None:
        latest_loc = (
            await db.execute(
                select(RiderLocation.recorded_at)
                .where(RiderLocation.rider_id == rider.id)
                .order_by(RiderLocation.recorded_at.desc())
                .limit(1)
            )
        ).scalar_one_or_none()
        should_sample = latest_loc is None or (now - ensure_utc(latest_loc)) >= timedelta(
            seconds=settings.LOCATION_DB_SAMPLE_SECONDS
        )

    if should_sample:
        db.add(
            RiderLocation(
                rider_id=rider.id,
                lat=ping.lat,
                lng=ping.lng,
                heading=ping.heading,
                speed=ping.speed,
                accuracy=ping.accuracy,
                recorded_at=now,
            )
        )

    await db.commit()

    # Update Redis GEO & freshness metadata (for fast dispatch queries)
    await update_rider_geo(
        str(rider.id),
        ping.lat,
        ping.lng,
        is_online=True,
        is_available=rider.is_available,
        active_orders=rider.active_orders_count,
        reserved_capacity=rider.reserved_capacity_count,
        capacity=rider.capacity,
        heading=ping.heading,
        speed=ping.speed,
        accuracy=ping.accuracy,
        ts_unix=effective_ts.timestamp(),
    )

    # Fast-path: skip Order lookup entirely for idle riders (saves 1 DB round-trip per ping)
    active_orders: list[Order] = []
    if rider.active_orders_count > 0:
        active_orders = list(
            (
                await db.execute(
                    select(Order).where(
                        Order.assigned_rider_id == rider.id,
                        Order.status.in_([OrderStatus.READY, OrderStatus.PICKED_UP]),
                    )
                )
            )
            .scalars()
            .all()
        )

    for order in active_orders:
        eta_info = calculate_order_eta(order, rider)
        await publish_order_tracking_event(
            order.id,
            event_type="rider.location_updated",
            payload={
                "type": "location.updated",
                "rider": {
                    "id": str(rider.id),
                    "full_name": actor.full_name,
                    "vehicle_type": rider.vehicle_type,
                    "vehicle_number": rider.vehicle_number,
                    "lat": ping.lat,
                    "lng": ping.lng,
                    "heading": ping.heading,
                    "speed": ping.speed,
                    "last_seen_at": effective_ts.isoformat(),
                },
                "distance_km": eta_info["distance_km"],
                "eta_minutes": eta_info["eta_minutes"],
                "eta_is_approximate": eta_info["is_approximate"],
                "eta_status": eta_info["eta_status"],
                "eta_note": eta_info["note"],
            },
            occurred_at=effective_ts.isoformat(),
        )

    # Broadcast to admin live fleet map channel
    await publish_event(
        ADMIN_CHANNEL,
        {
            "type": "rider.location_updated",
            "rider_id": str(rider.id),
            "lat": ping.lat,
            "lng": ping.lng,
            "is_online": True,
            "is_available": rider.is_available,
            "active_orders": rider.active_orders_count,
            "timestamp": now.isoformat(),
        },
    )

    return {
        "rider_id": str(rider.id),
        "lat": ping.lat,
        "lng": ping.lng,
        "is_online": True,
        "is_available": rider.is_available,
        "active_orders_notified": len(active_orders),
        "timestamp": now.isoformat(),
    }


async def set_rider_online_status(
    db: AsyncSession,
    *,
    rider_id: uuid.UUID,
    is_online: bool,
    lat: float | None,
    lng: float | None,
    actor: User,
) -> Rider:
    if actor.role != UserRole.ADMIN:
        if actor.role != UserRole.RIDER or not actor.rider_profile or actor.rider_profile.id != rider_id:
            raise AppError(
                code="FORBIDDEN",
                message="You cannot change another rider's online status",
                status_code=status.HTTP_403_FORBIDDEN,
            )

    rider = (await db.execute(select(Rider).where(Rider.id == rider_id))).scalar_one_or_none()
    if not rider:
        raise AppError(code="RIDER_NOT_FOUND", message="Rider not found", status_code=status.HTTP_404_NOT_FOUND)

    now = utc_now()
    rider.is_online = is_online
    if is_online:
        rider.last_seen_at = now
        if lat is not None and lng is not None:
            rider.current_lat = lat
            rider.current_lng = lng
        rider.is_available = (rider.active_orders_count + rider.reserved_capacity_count) < rider.capacity
    else:
        rider.is_available = False

    await db.commit()
    await db.refresh(rider)

    if is_online and rider.current_lat is not None and rider.current_lng is not None:
        await update_rider_geo(
            str(rider.id),
            rider.current_lat,
            rider.current_lng,
            is_online=True,
            is_available=rider.is_available,
            active_orders=rider.active_orders_count,
            reserved_capacity=rider.reserved_capacity_count,
            capacity=rider.capacity,
            ts_unix=now.timestamp(),
        )
    elif not is_online:
        await remove_rider_online(str(rider.id))

    return rider


async def mark_stale_riders_offline(db: AsyncSession) -> int:
    """Mark any rider silent longer than RIDER_OFFLINE_TIMEOUT_SECONDS offline."""
    cutoff = utc_now() - timedelta(seconds=settings.RIDER_OFFLINE_TIMEOUT_SECONDS)
    stale_riders = (
        await db.execute(
            select(Rider).where(
                Rider.is_online.is_(True),
                (Rider.last_seen_at.is_(None)) | (Rider.last_seen_at < cutoff),
            )
        )
    ).scalars().all()

    count = 0
    for rider in stale_riders:
        rider.is_online = False
        rider.is_available = False
        await remove_rider_online(str(rider.id))
        count += 1

    if count > 0:
        await db.commit()
    return count
