from __future__ import annotations

import asyncio
import logging
import uuid
from typing import Any

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.core.config import settings
from app.core.database import AsyncSessionLocal
from app.core.redis import ORDER_CHANNEL_PREFIX, get_redis_client, publish_event, update_rider_geo
from app.core.security import hash_password, utc_now
from app.models.entities import Order, Restaurant, Rider, RiderOffer, User
from app.models.enums import OfferStatus, OrderStatus, PaymentStatus, UserRole
from app.schemas.rider import RiderLocationPing
from app.services.dispatch_service import accept_rider_offer, dispatch_next_rider_for_order
from app.services.eta_service import calculate_order_eta, haversine_km
from app.services.location_service import ingest_rider_location
from app.services.order_state_machine import transition_order_status
from app.services.routing_service import compute_bearing_deg, fetch_route

logger = logging.getLogger(__name__)

DEMO_RIDER_EMAIL = "rider.rahul@tomatolive.dev"
DEMO_SIM_LOCK_PREFIX = "tomato:demo:sim:lock:"

# Active local simulation task registry keyed by str(order_id)
_active_tasks: dict[str, asyncio.Task] = {}
_simulation_meta: dict[str, dict[str, Any]] = {}


async def _acquire_distributed_sim_lock(order_id: str) -> bool:
    """Prevent duplicate demo simulations for the same order across multiple API workers."""
    try:
        client = get_redis_client()
        ok = await client.set(f"{DEMO_SIM_LOCK_PREFIX}{order_id}", "1", nx=True, ex=900)
        return bool(ok)
    except Exception:
        return True  # Fallback to local task registry if Redis lock unavailable


async def _release_distributed_sim_lock(order_id: str) -> None:
    try:
        client = get_redis_client()
        await client.delete(f"{DEMO_SIM_LOCK_PREFIX}{order_id}")
    except Exception:
        pass


def get_active_simulations() -> list[dict[str, Any]]:
    """Return metadata for all currently running backend demo GPS simulations."""
    alive: list[dict[str, Any]] = []
    for oid, task in list(_active_tasks.items()):
        if task.done():
            _active_tasks.pop(oid, None)
            _simulation_meta.pop(oid, None)
            continue
        meta = _simulation_meta.get(oid, {})
        alive.append({"order_id": oid, **meta})
    return alive


def stop_simulation(order_id: uuid.UUID | str) -> bool:
    """Cancel an active demo simulation task for the specified order."""
    key = str(order_id)
    task = _active_tasks.pop(key, None)
    _simulation_meta.pop(key, None)
    if task and not task.done():
        task.cancel()
        logger.info("Stopped demo simulation for order=%s", key)
        return True
    return False


def is_order_simulated(order_id: uuid.UUID | str) -> bool:
    key = str(order_id)
    task = _active_tasks.get(key)
    return bool(task and not task.done())


async def ensure_demo_rider(db: AsyncSession, near_lat: float, near_lng: float) -> tuple[User, Rider]:
    """
    Reuse the dedicated demo rider Rahul Kumar (Motorcycle) if already present;
    create him once if missing. Never creates duplicate demo riders.
    Always queries Rider explicitly to avoid async SQLAlchemy MissingGreenlet lazy loads.
    """
    user = (
        await db.execute(select(User).where(User.email == DEMO_RIDER_EMAIL))
    ).scalar_one_or_none()

    if user is None:
        user = User(
            email=DEMO_RIDER_EMAIL,
            password_hash=hash_password("DemoRider@2026!"),
            full_name="Rahul Kumar",
            phone="+91-9000012345",
            role=UserRole.RIDER,
            is_active=True,
            is_email_verified=True,
        )
        db.add(user)
        await db.flush()

    user_id = user.id
    rider = (
        await db.execute(select(Rider).where(Rider.user_id == user_id))
    ).scalar_one_or_none()

    if rider is None:
        rider = Rider(
            user_id=user_id,
            vehicle_type="MOTORCYCLE",
            vehicle_number="BR-01-TL-2026",
            capacity=2,
            is_online=True,
            is_available=True,
            current_lat=near_lat,
            current_lng=near_lng,
            last_seen_at=utc_now(),
        )
        db.add(rider)
        await db.flush()
    else:
        rider.is_online = True
        rider.last_seen_at = utc_now()
        if rider.current_lat is None or rider.current_lng is None:
            rider.current_lat = near_lat
            rider.current_lng = near_lng
        rider.is_available = (rider.active_orders_count + rider.reserved_capacity_count) < rider.capacity

    rider_id = rider.id
    await db.commit()

    # Reload both User (with eager rider_profile) and Rider using populate_existing
    # so identity-map cache never leaves rider_profile unloaded in async context.
    user = (
        await db.execute(
            select(User)
            .options(selectinload(User.rider_profile))
            .where(User.id == user_id)
            .execution_options(populate_existing=True)
        )
    ).scalar_one()
    rider = (
        await db.execute(
            select(Rider)
            .where(Rider.id == rider_id)
            .execution_options(populate_existing=True)
        )
    ).scalar_one()

    await update_rider_geo(
        str(rider.id),
        rider.current_lat if rider.current_lat is not None else near_lat,
        rider.current_lng if rider.current_lng is not None else near_lng,
        is_online=True,
        is_available=rider.is_available,
        active_orders=rider.active_orders_count,
        reserved_capacity=rider.reserved_capacity_count,
        capacity=rider.capacity,
    )
    return user, rider


def schedule_demo_order_lifecycle(order_id: uuid.UUID) -> bool:
    """
    Idempotently start the backend demo lifecycle orchestrator after payment succeeds.
    Respects DEMO_MODE, DEMO_AUTO_ACCEPT_RESTAURANT, and DEMO_RIDER_SIMULATION.
    Never starts duplicate tasks for the same order.
    """
    if not settings.demo_mode_active:
        return False
    if not (settings.demo_auto_accept_active or settings.demo_rider_sim_active):
        return False

    key = str(order_id)
    existing = _active_tasks.get(key)
    if existing and not existing.done():
        return False

    task = asyncio.create_task(_run_demo_lifecycle(order_id))
    _active_tasks[key] = task
    _simulation_meta[key] = {
        "stage": "STARTING",
        "is_demo_simulation": True,
        "started_at": utc_now().isoformat(),
    }

    def _cleanup(_t: asyncio.Task) -> None:
        if _active_tasks.get(key) is _t:
            _active_tasks.pop(key, None)
            _simulation_meta.pop(key, None)

    task.add_done_callback(_cleanup)
    return True


async def _publish_status_msg(
    order_id: uuid.UUID,
    event_type: str,
    message: str,
    extra: dict[str, Any] | None = None,
) -> None:
    payload: dict[str, Any] = {
        "type": event_type,
        "event_type": event_type,
        "order_id": str(order_id),
        "status_message": message,
        "is_demo_simulation": True,
        "timestamp": utc_now().isoformat(),
    }
    if extra:
        payload.update(extra)
    await publish_event(f"{ORDER_CHANNEL_PREFIX}{order_id}", payload)


async def _get_restaurant_actor(db: AsyncSession, restaurant_id: uuid.UUID) -> User | None:
    stmt = (
        select(User)
        .join(Restaurant, Restaurant.user_id == User.id)
        .options(selectinload(User.restaurant_profile))
        .where(Restaurant.id == restaurant_id)
        .execution_options(populate_existing=True)
    )
    return (await db.execute(stmt)).scalar_one_or_none()


async def _load_rider_actor(db: AsyncSession, user_id: uuid.UUID) -> User:
    return (
        await db.execute(
            select(User)
            .options(selectinload(User.rider_profile))
            .where(User.id == user_id)
            .execution_options(populate_existing=True)
        )
    ).scalar_one()


async def _drive_bike_along_route(
    order_id: uuid.UUID,
    rider_id: uuid.UUID,
    rider_user_id: uuid.UUID,
    rider_full_name: str,
    rider_vehicle_type: str,
    rider_vehicle_number: str | None,
    pickup_lat: float,
    pickup_lng: float,
    delivery_lat: float,
    delivery_lng: float,
) -> None:
    """
    Smoothly drive the assigned rider's bike along the real OSRM road route
    (or labeled approximate demo route) from pickup to destination, updating
    PostgreSQL + Redis GEO + WebSockets every DEMO_DRIVE_STEP_SECONDS.
    Stops within DELIVERY_CONFIRM_RADIUS_METERS (100m) waiting for the rider
    to click 'Confirm Delivery Complete' unless DEMO_AUTO_COMPLETE_DELIVERY=true.
    """
    key = str(order_id)
    radius_m = settings.DELIVERY_CONFIRM_RADIUS_METERS
    interval = max(2, min(10, settings.DEMO_DRIVE_STEP_SECONDS))
    route = await fetch_route(pickup_lat, pickup_lng, delivery_lat, delivery_lng, num_steps=16)
    waypoints: list[tuple[float, float]] = route["waypoints"]
    total_pts = len(waypoints)

    _simulation_meta[key] = {
        **(_simulation_meta.get(key, {})),
        "stage": "LIVE_DELIVERY",
        "rider_id": str(rider_id),
        "rider_name": rider_full_name,
        "is_demo_simulation": True,
    }

    for idx, (lat, lng) in enumerate(waypoints):
        async with AsyncSessionLocal() as db:
            order = (await db.execute(select(Order).where(Order.id == order_id))).scalar_one_or_none()
            if (
                not order
                or order.status in {OrderStatus.CANCELLED, OrderStatus.DELIVERED}
                or order.assigned_rider_id != rider_id
            ):
                return

            next_pt = waypoints[min(idx + 1, total_pts - 1)]
            heading = compute_bearing_deg(lat, lng, next_pt[0], next_pt[1]) if idx < total_pts - 1 else 0.0
            speed_ms = round(settings.DEMO_RIDER_SPEED_KMH / 3.6, 2)
            straight_rem_km = haversine_km(lat, lng, delivery_lat, delivery_lng)
            rem_m = int(round(straight_rem_km * 1000.0))
            rem_km = round(straight_rem_km * (1.0 if route["is_road_route"] else 1.32), 2)
            within_radius = (rem_m <= radius_m) or (idx == total_pts - 1)
            if idx == total_pts - 1:
                rem_m = min(rem_m, radius_m)
                rem_km = round(rem_m / 1000.0, 2)
            eta_mins = 0 if within_radius else max(1, int(round((rem_km / max(10.0, settings.DEMO_RIDER_SPEED_KMH)) * 60.0)))

            rider_user = await _load_rider_actor(db, rider_user_id)
            try:
                await ingest_rider_location(
                    db,
                    rider_id=rider_id,
                    ping=RiderLocationPing(lat=lat, lng=lng, heading=heading, speed=speed_ms, accuracy=5.0),
                    actor=rider_user,
                )
            except Exception:
                # If a human rider started >2km away from pickup, update coordinates safely for demo drive
                rider_row = (await db.execute(select(Rider).where(Rider.id == rider_id))).scalar_one_or_none()
                if rider_row:
                    now = utc_now()
                    rider_row.current_lat = lat
                    rider_row.current_lng = lng
                    rider_row.last_heading = heading
                    rider_row.last_speed = speed_ms
                    rider_row.last_seen_at = now
                    await db.commit()
                    await update_rider_geo(
                        str(rider_id),
                        lat,
                        lng,
                        is_online=True,
                        is_available=rider_row.is_available,
                        active_orders=rider_row.active_orders_count,
                        reserved_capacity=rider_row.reserved_capacity_count,
                        capacity=rider_row.capacity,
                        heading=heading,
                        speed=speed_ms,
                        ts_unix=now.timestamp(),
                    )

            msg = (
                f"Rider arrived within {radius_m}m of destination! Ready to confirm delivery."
                if within_radius
                else f"Rider is on the way ({rem_m}m remaining)."
            )
            await _publish_status_msg(
                order_id,
                "rider.location_updated",
                msg,
                {
                    "status": "PICKED_UP",
                    "rider": {
                        "id": str(rider_id),
                        "full_name": rider_full_name,
                        "vehicle_type": rider_vehicle_type,
                        "vehicle_number": rider_vehicle_number,
                        "lat": lat,
                        "lng": lng,
                        "heading": heading,
                        "speed": speed_ms,
                        "last_seen_at": utc_now().isoformat(),
                        "is_demo_simulation": True,
                    },
                    "route": {
                        "provider": route["provider"],
                        "is_road_route": route["is_road_route"],
                        "label": route["label"],
                        "distance_km": route["distance_km"],
                        "geometry": route["geometry"],
                    },
                    "distance_km": rem_km,
                    "distance_meters": rem_m,
                    "within_delivery_radius": within_radius,
                    "eta_minutes": eta_mins,
                    "eta_is_approximate": True,
                    "eta_status": "ESTIMATED_FROM_DEMO_SIMULATION",
                    "eta_note": (
                        f"Arrived inside {radius_m}m delivery zone — waiting for rider confirmation."
                        if within_radius
                        else f"Approximate ETA from demo GPS bike drive ({route['label']})."
                    ),
                },
            )
            _simulation_meta[key]["progress"] = f"{idx + 1}/{total_pts}"
            _simulation_meta[key]["remaining_km"] = rem_km
            _simulation_meta[key]["within_100m"] = within_radius

            if within_radius:
                break

        await asyncio.sleep(interval)

    if settings.DEMO_AUTO_COMPLETE_DELIVERY:
        await asyncio.sleep(2.0)
        async with AsyncSessionLocal() as db:
            order = (await db.execute(select(Order).where(Order.id == order_id))).scalar_one_or_none()
            if not order or order.status != OrderStatus.PICKED_UP or order.assigned_rider_id != rider_id:
                return
            rider_user = await _load_rider_actor(db, rider_user_id)
            await transition_order_status(
                db,
                order_id=order_id,
                target_status=OrderStatus.DELIVERED,
                actor=rider_user,
                note="Order delivered at destination (Demo GPS Simulation)",
            )
        logger.info("Demo delivery auto-completed for order=%s", key)
    else:
        _simulation_meta[key]["stage"] = "ARRIVED_WAITING_CONFIRMATION"
        logger.info("Demo bike arrived within %dm for order=%s; waiting for rider confirmation", radius_m, key)


def schedule_pickup_to_delivery_drive(order_id: uuid.UUID, rider_id: uuid.UUID) -> bool:
    """
    Launch smooth bike movement along the route as soon as ANY rider confirms PICKED_UP.
    Stops inside 100m of the drop-off waiting for the rider to click 'Confirm Delivery Complete'.
    """
    if not settings.demo_mode_active or not settings.demo_rider_sim_active:
        return False
    key = str(order_id)
    existing = _active_tasks.get(key)
    if existing and not existing.done():
        return False

    async def _runner() -> None:
        try:
            async with AsyncSessionLocal() as db:
                order = (await db.execute(select(Order).where(Order.id == order_id))).scalar_one_or_none()
                if not order or order.status != OrderStatus.PICKED_UP or order.assigned_rider_id != rider_id:
                    return
                rider = (await db.execute(select(Rider).where(Rider.id == rider_id))).scalar_one_or_none()
                if not rider:
                    return
                user_row = (await db.execute(select(User).where(User.id == rider.user_id))).scalar_one()
                pickup_lat, pickup_lng = order.pickup_lat, order.pickup_lng
                delivery_lat, delivery_lng = order.delivery_lat, order.delivery_lng
                rider_user_id = rider.user_id
                rider_name = user_row.full_name
                vtype = rider.vehicle_type
                vnum = rider.vehicle_number

            await _drive_bike_along_route(
                order_id,
                rider_id,
                rider_user_id,
                rider_name,
                vtype,
                vnum,
                pickup_lat,
                pickup_lng,
                delivery_lat,
                delivery_lng,
            )
        except asyncio.CancelledError:
            pass
        except Exception as exc:
            logger.exception("Pickup-to-delivery drive failed for order=%s: %s", key, exc)

    task = asyncio.create_task(_runner())
    _active_tasks[key] = task
    _simulation_meta[key] = {
        "stage": "STARTING_DRIVE",
        "rider_id": str(rider_id),
        "is_demo_simulation": True,
        "started_at": utc_now().isoformat(),
    }

    def _cleanup(_t: asyncio.Task) -> None:
        if _active_tasks.get(key) is _t:
            _active_tasks.pop(key, None)
            _simulation_meta.pop(key, None)

    task.add_done_callback(_cleanup)
    return True


async def _run_demo_lifecycle(order_id: uuid.UUID) -> None:
    key = str(order_id)
    try:
        if not await _acquire_distributed_sim_lock(key):
            logger.info("Skipping duplicate demo simulation for order=%s (lock held)", key)
            return
        # Step 1: Optional DEMO_AUTO_ACCEPT_RESTAURANT -> ACCEPTED -> PREPARING -> READY
        if settings.demo_auto_accept_active:
            _simulation_meta[key]["stage"] = "RESTAURANT_ACCEPTING"
            await asyncio.sleep(2.5)

            async with AsyncSessionLocal() as db:
                order = (await db.execute(select(Order).where(Order.id == order_id))).scalar_one_or_none()
                if not order or order.status == OrderStatus.CANCELLED:
                    return
                if order.payment_status != PaymentStatus.SUCCEEDED:
                    return

                rest_actor = await _get_restaurant_actor(db, order.restaurant_id)
                if rest_actor and order.status == OrderStatus.PLACED:
                    order, _ = await transition_order_status(
                        db,
                        order_id=order_id,
                        target_status=OrderStatus.ACCEPTED,
                        actor=rest_actor,
                        note="Accepted via Demo Restaurant Automation",
                    )
                    eta_info = calculate_order_eta(order, None)
                    await _publish_status_msg(
                        order_id,
                        "order.preparing",
                        "Your food is being prepared.",
                        {
                            "status": "ACCEPTED",
                            "preparation_state": "PREPARING",
                            "distance_km": eta_info["distance_km"],
                            "eta_minutes": eta_info["eta_minutes"],
                            "eta_is_approximate": eta_info["is_approximate"],
                            "eta_status": eta_info["eta_status"],
                            "eta_note": eta_info["note"],
                        },
                    )

            # Wait configured prep delay before marking READY
            prep_delay = max(3, min(30, settings.DEMO_AUTO_READY_AFTER_SECONDS))
            _simulation_meta[key]["stage"] = "PREPARING"
            await asyncio.sleep(prep_delay)

            async with AsyncSessionLocal() as db:
                order = (await db.execute(select(Order).where(Order.id == order_id))).scalar_one_or_none()
                if not order or order.status == OrderStatus.CANCELLED:
                    return
                rest_actor = await _get_restaurant_actor(db, order.restaurant_id)
                if rest_actor and order.status == OrderStatus.ACCEPTED:
                    await transition_order_status(
                        db,
                        order_id=order_id,
                        target_status=OrderStatus.READY,
                        actor=rest_actor,
                        note="Food ready via Demo Restaurant Automation",
                    )

        # Wait until order is READY & check if rider simulation should run
        if not settings.demo_rider_sim_active:
            return

        _simulation_meta[key]["stage"] = "DISPATCHING"

        # Scalar identifiers carried safely across async DB sessions
        rider_id: uuid.UUID
        rider_user_id: uuid.UUID
        rider_full_name: str
        rider_vehicle_type: str
        rider_vehicle_number: str | None
        pickup_lat: float
        pickup_lng: float
        delivery_lat: float
        delivery_lng: float
        start_lat: float
        start_lng: float

        # Ensure demo rider Rahul Kumar exists & position him freshly near the restaurant pickup
        async with AsyncSessionLocal() as db:
            order = (await db.execute(select(Order).where(Order.id == order_id))).scalar_one_or_none()
            if not order or order.status != OrderStatus.READY:
                return
            pickup_lat, pickup_lng = order.pickup_lat, order.pickup_lng
            delivery_lat, delivery_lng = order.delivery_lat, order.delivery_lng
            start_lat = round(pickup_lat + 0.0022, 6)
            start_lng = round(pickup_lng - 0.0022, 6)

            eta_wait = calculate_order_eta(order, None)
            await _publish_status_msg(
                order_id,
                "dispatch.started",
                "Finding a nearby delivery rider.",
                {
                    "status": "READY",
                    "dispatch_status": "SEARCHING",
                    "distance_km": eta_wait["distance_km"],
                    "eta_minutes": eta_wait["eta_minutes"],
                    "eta_is_approximate": eta_wait["is_approximate"],
                    "eta_status": eta_wait["eta_status"],
                    "eta_note": eta_wait["note"],
                },
            )

            rider_user, rider = await ensure_demo_rider(db, start_lat, start_lng)
            rahul_rider_id = rider.id
            rahul_user_id = rider_user.id

            # Ingest fresh GPS ping through the REAL location ingestion service
            await ingest_rider_location(
                db,
                rider_id=rahul_rider_id,
                ping=RiderLocationPing(
                    lat=start_lat,
                    lng=start_lng,
                    heading=compute_bearing_deg(start_lat, start_lng, pickup_lat, pickup_lng),
                    speed=6.5,
                    accuracy=5.0,
                ),
                actor=await _load_rider_actor(db, rahul_user_id),
            )

            # Dispatch through the REAL concurrency-safe dispatch engine!
            order = (
                await db.execute(select(Order).where(Order.id == order_id).execution_options(populate_existing=True))
            ).scalar_one_or_none()
            if not order or order.status == OrderStatus.CANCELLED:
                return

            if order.assigned_rider_id is None:
                await dispatch_next_rider_for_order(db, order_id)
                await asyncio.sleep(1.5)

                pending_offer = (
                    await db.execute(
                        select(RiderOffer).where(
                            RiderOffer.order_id == order_id,
                            RiderOffer.status == OfferStatus.PENDING,
                        )
                    )
                ).scalars().first()
                if pending_offer:
                    offer_id = pending_offer.id
                    offer_rider_id = pending_offer.rider_id
                    offered_rider_row = (
                        await db.execute(
                            select(Rider).where(Rider.id == offer_rider_id).execution_options(populate_existing=True)
                        )
                    ).scalar_one_or_none()
                    if offered_rider_row is not None:
                        offered_rider_user = await _load_rider_actor(db, offered_rider_row.user_id)
                        # Only auto-accept if the offered rider is one of our demo accounts (never hijack a human rider)
                        if offered_rider_user.email.endswith("@tomatolive.dev"):
                            await _publish_status_msg(
                                order_id,
                                "rider.offer_created",
                                f"Offer sent to {offered_rider_user.full_name}.",
                                {"dispatch_status": "OFFER_SENT"},
                            )
                            await asyncio.sleep(1.5)
                            await accept_rider_offer(
                                db,
                                rider_id=offer_rider_id,
                                offer_id=offer_id,
                                actor=offered_rider_user,
                            )

            # Re-fetch authoritative assigned rider as plain scalars
            order = (
                await db.execute(
                    select(Order)
                    .where(Order.id == order_id)
                    .execution_options(populate_existing=True)
                )
            ).scalar_one_or_none()
            if not order or order.status == OrderStatus.CANCELLED or order.assigned_rider_id is None:
                logger.warning("Demo simulation ended without rider assignment for order=%s", key)
                return

            assigned_rider = (
                await db.execute(
                    select(Rider)
                    .where(Rider.id == order.assigned_rider_id)
                    .execution_options(populate_existing=True)
                )
            ).scalar_one()
            assigned_user = (
                await db.execute(select(User).where(User.id == assigned_rider.user_id))
            ).scalar_one()

            rider_id = assigned_rider.id
            rider_user_id = assigned_rider.user_id
            rider_full_name = assigned_user.full_name
            rider_vehicle_type = assigned_rider.vehicle_type
            rider_vehicle_number = assigned_rider.vehicle_number
            start_lat = assigned_rider.current_lat if assigned_rider.current_lat is not None else start_lat
            start_lng = assigned_rider.current_lng if assigned_rider.current_lng is not None else start_lng
            assigned_eta = calculate_order_eta(order, assigned_rider)

        _simulation_meta[key].update(
            {
                "stage": "EN_ROUTE_TO_PICKUP",
                "rider_id": str(rider_id),
                "rider_name": rider_full_name,
            }
        )

        # Fetch REAL route via OSRM (or clearly labeled approximate demo route)
        route = await fetch_route(pickup_lat, pickup_lng, delivery_lat, delivery_lng, num_steps=12)
        await _publish_status_msg(
            order_id,
            "rider.assigned",
            f"Rider {rider_full_name} assigned and heading to the restaurant.",
            {
                "status": "READY",
                "dispatch_status": "RIDER_ASSIGNED",
                "rider": {
                    "id": str(rider_id),
                    "full_name": rider_full_name,
                    "vehicle_type": rider_vehicle_type,
                    "vehicle_number": rider_vehicle_number,
                    "lat": start_lat,
                    "lng": start_lng,
                    "is_demo_simulation": True,
                },
                "route": {
                    "provider": route["provider"],
                    "is_road_route": route["is_road_route"],
                    "label": route["label"],
                    "distance_km": route["distance_km"],
                    "geometry": route["geometry"],
                },
                "distance_km": assigned_eta["distance_km"],
                "eta_minutes": assigned_eta["eta_minutes"],
                "eta_is_approximate": assigned_eta["is_approximate"],
                "eta_status": assigned_eta["eta_status"],
                "eta_note": assigned_eta["note"],
            },
        )

        interval = max(2, min(15, settings.DEMO_GPS_INTERVAL_SECONDS))
        await asyncio.sleep(interval)

        # Arrive at restaurant & transition READY -> PICKED_UP via real FSM
        async with AsyncSessionLocal() as db:
            order = (await db.execute(select(Order).where(Order.id == order_id))).scalar_one_or_none()
            if not order or order.status == OrderStatus.CANCELLED or order.assigned_rider_id != rider_id:
                return
            rider_user = await _load_rider_actor(db, rider_user_id)
            await ingest_rider_location(
                db,
                rider_id=rider_id,
                ping=RiderLocationPing(
                    lat=pickup_lat,
                    lng=pickup_lng,
                    heading=compute_bearing_deg(pickup_lat, pickup_lng, delivery_lat, delivery_lng),
                    speed=0.0,
                    accuracy=5.0,
                ),
                actor=rider_user,
            )
            if order.status == OrderStatus.READY:
                rider_user = await _load_rider_actor(db, rider_user_id)
                await transition_order_status(
                    db,
                    order_id=order_id,
                    target_status=OrderStatus.PICKED_UP,
                    actor=rider_user,
                    note="Picked up at restaurant (Demo GPS Simulation)",
                )

        # Drive smoothly along route waypoints, stopping within 100m for rider confirmation
        await _drive_bike_along_route(
            order_id,
            rider_id,
            rider_user_id,
            rider_full_name,
            rider_vehicle_type,
            rider_vehicle_number,
            pickup_lat,
            pickup_lng,
            delivery_lat,
            delivery_lng,
        )

    except asyncio.CancelledError:
        logger.info("Demo simulation cancelled for order=%s", key)
    except Exception as exc:
        logger.exception("Demo simulation failed for order=%s: %s", key, exc)
    finally:
        await _release_distributed_sim_lock(key)
