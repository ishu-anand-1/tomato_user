from __future__ import annotations

import logging
import uuid
from datetime import timedelta
from decimal import Decimal

from fastapi import status
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import settings
from app.core.exceptions import AppError
from app.core.redis import (
    ORDER_CHANNEL_PREFIX,
    USER_CHANNEL_PREFIX,
    find_nearby_riders,
    publish_event,
    sync_rider_capacity_redis,
)
from app.core.security import ensure_utc, utc_now
from app.models.entities import (
    Customer,
    DeliveryEvent,
    DispatchAssignment,
    Order,
    Rider,
    RiderOffer,
    User,
)
from app.models.enums import (
    DelayReason,
    NotificationType,
    OfferStatus,
    OrderStatus,
    PaymentStatus,
    UserRole,
)
from app.services.audit_service import record_audit
from app.services.eta_service import calculate_order_eta, estimate_travel_minutes, haversine_km
from app.services.notification_service import create_notification

logger = logging.getLogger(__name__)


def _is_batch_compatible(order: Order, existing_orders: list[Order]) -> bool:
    """
    Two-order batching compatibility check:
    Only batch orders whose pickup restaurants are <= 1.5 km apart and
    whose customer drop-offs are <= 3.0 km apart.
    """
    if not existing_orders:
        return True
    if len(existing_orders) >= 2:
        return False
    for existing in existing_orders:
        pickup_gap = haversine_km(
            order.pickup_lat, order.pickup_lng, existing.pickup_lat, existing.pickup_lng
        )
        drop_gap = haversine_km(
            order.delivery_lat, order.delivery_lng, existing.delivery_lat, existing.delivery_lng
        )
        if pickup_gap > 1.5 or drop_gap > 3.0:
            return False
    return True


async def _release_rider_reservation(db: AsyncSession, rider_id: uuid.UUID) -> Rider | None:
    rider = (await db.execute(select(Rider).where(Rider.id == rider_id).with_for_update())).scalar_one_or_none()
    if rider:
        rider.reserved_capacity_count = max(0, rider.reserved_capacity_count - 1)
        rider.is_available = (rider.active_orders_count + rider.reserved_capacity_count) < rider.capacity
    return rider


async def dispatch_next_rider_for_order(
    db: AsyncSession,
    order_id: uuid.UUID,
) -> RiderOffer | None:
    """
    Concurrency-safe dispatch algorithm:
    1. Lock the order row; abort if not READY or already assigned or already has a live PENDING offer.
    2. Query nearby online riders via Redis GEO (expanding radius progressively).
    3. Fallback to PostgreSQL fresh online riders if Redis GEO returned empty (resilience).
    4. Skip riders already offered this order, offline/stale riders, and riders at capacity.
    5. Lock candidate rider with SELECT ... FOR UPDATE, verify remaining capacity & batch compatibility.
    6. Reserve capacity atomically BEFORE creating the 30-second PENDING offer.
    7. Persist offer, event, notification, and publish WebSocket event.
    """
    now = utc_now()

    order = (await db.execute(select(Order).where(Order.id == order_id).with_for_update())).scalar_one_or_none()
    if order is None:
        return None
    if order.status != OrderStatus.READY or order.assigned_rider_id is not None:
        return None

    # Check active assignment safety net
    has_active_assign = (
        await db.execute(
            select(DispatchAssignment.id).where(
                DispatchAssignment.order_id == order.id,
                DispatchAssignment.is_active.is_(True),
            )
        )
    ).scalar_one_or_none()
    if has_active_assign is not None:
        return None

    # Check if there is already a non-expired pending offer for this order
    active_offer = (
        await db.execute(
            select(RiderOffer).where(
                RiderOffer.order_id == order.id,
                RiderOffer.status == OfferStatus.PENDING,
                RiderOffer.expires_at > now,
            )
        )
    ).scalar_one_or_none()
    if active_offer is not None:
        return active_offer

    # Collect riders already offered this order & current attempt number
    past_offers = (
        await db.execute(
            select(RiderOffer.rider_id, RiderOffer.attempt_number).where(RiderOffer.order_id == order.id)
        )
    ).all()
    tried_rider_ids = {row[0] for row in past_offers}
    max_attempt = max((row[1] for row in past_offers), default=0)

    if max_attempt >= settings.DISPATCH_MAX_ATTEMPTS:
        order.delay_reason = DelayReason.RIDER_UNAVAILABLE
        db.add(
            DeliveryEvent(
                order_id=order.id,
                actor_role="DISPATCH_ENGINE",
                event_type="DISPATCH_EXHAUSTED",
                from_status=order.status.value,
                to_status=order.status.value,
                note=f"Reached max dispatch attempts ({settings.DISPATCH_MAX_ATTEMPTS}) with no accepting rider.",
            )
        )
        await db.commit()
        return None

    # Progressive radius expansion via Redis GEO
    candidate_ids_ordered: list[tuple[uuid.UUID, float]] = []
    radius = settings.DISPATCH_INITIAL_RADIUS_KM
    seen_ids: set[uuid.UUID] = set()
    freshness_cutoff = now - timedelta(seconds=settings.RIDER_OFFLINE_TIMEOUT_SECONDS)

    while radius <= settings.DISPATCH_MAX_RADIUS_KM:
        try:
            geo_hits = await find_nearby_riders(order.pickup_lat, order.pickup_lng, radius_km=radius, count=100)
        except Exception as exc:
            logger.warning("Redis GEO search failed, falling back to PG: %s", exc)
            geo_hits = []

        for hit in geo_hits:
            try:
                rid = uuid.UUID(hit["rider_id"])
            except ValueError:
                continue
            if rid in tried_rider_ids or rid in seen_ids:
                continue
            if hit["active_orders"] + hit["reserved_capacity"] >= hit["capacity"]:
                continue
            seen_ids.add(rid)
            candidate_ids_ordered.append((rid, float(hit["distance_km"])))

        if candidate_ids_ordered:
            break
        radius += settings.DISPATCH_RADIUS_STEP_KM

    # DB fallback if Redis GEO had no hits (e.g., cold Redis restart)
    if not candidate_ids_ordered:
        db_riders = (
            await db.execute(
                select(Rider).where(
                    Rider.is_online.is_(True),
                    Rider.last_seen_at.is_not(None),
                    Rider.last_seen_at >= freshness_cutoff,
                    Rider.current_lat.is_not(None),
                    Rider.current_lng.is_not(None),
                    Rider.active_orders_count + Rider.reserved_capacity_count < Rider.capacity,
                )
            )
        ).scalars().all()
        scored = []
        for r in db_riders:
            if r.id in tried_rider_ids:
                continue
            d = haversine_km(order.pickup_lat, order.pickup_lng, r.current_lat, r.current_lng)  # type: ignore[arg-type]
            if d <= settings.DISPATCH_MAX_RADIUS_KM:
                scored.append((r.id, d))
        scored.sort(key=lambda item: item[1])
        candidate_ids_ordered = scored

    if not candidate_ids_ordered:
        order.delay_reason = DelayReason.RIDER_UNAVAILABLE
        db.add(
            DeliveryEvent(
                order_id=order.id,
                actor_role="DISPATCH_ENGINE",
                event_type="NO_RIDER_AVAILABLE",
                from_status=order.status.value,
                to_status=order.status.value,
                note="No online eligible riders found within search radius.",
            )
        )
        await db.commit()
        return None

    # Attempt atomic capacity reservation on the best eligible candidate
    chosen_offer: RiderOffer | None = None
    rider_to_sync: Rider | None = None

    for candidate_id, dist_km in candidate_ids_ordered:
        rider = (
            await db.execute(
                select(Rider).where(Rider.id == candidate_id).with_for_update()
            )
        ).scalar_one_or_none()
        if not rider:
            continue
        if not rider.is_online:
            continue
        if rider.last_seen_at is None or ensure_utc(rider.last_seen_at) < freshness_cutoff:
            rider.is_online = False
            rider.is_available = False
            continue
        if (rider.active_orders_count + rider.reserved_capacity_count) >= rider.capacity:
            continue

        # Check batch compatibility if rider already carries an active order
        if rider.active_orders_count > 0:
            existing_orders = (
                await db.execute(
                    select(Order).where(
                        Order.assigned_rider_id == rider.id,
                        Order.status.in_([OrderStatus.READY, OrderStatus.PICKED_UP]),
                    )
                )
            ).scalars().all()
            if not _is_batch_compatible(order, list(existing_orders)):
                continue

        # Reserve 1 capacity unit BEFORE creating offer
        rider.reserved_capacity_count += 1
        rider.is_available = (rider.active_orders_count + rider.reserved_capacity_count) < rider.capacity
        rider_to_sync = rider

        _, pickup_mins = estimate_travel_minutes(
            rider.current_lat or order.pickup_lat,
            rider.current_lng or order.pickup_lng,
            order.pickup_lat,
            order.pickup_lng,
        )
        expires_at = now + timedelta(seconds=settings.OFFER_TTL_SECONDS)
        payout = max(order.delivery_fee, Decimal("25.00"))

        offer = RiderOffer(
            order_id=order.id,
            rider_id=rider.id,
            attempt_number=max_attempt + 1,
            distance_km=round(dist_km, 2),
            estimated_pickup_minutes=pickup_mins,
            payout_estimate=payout,
            status=OfferStatus.PENDING,
            reservation_released=False,
            expires_at=expires_at,
        )
        db.add(offer)
        db.add(
            DeliveryEvent(
                order_id=order.id,
                actor_role="DISPATCH_ENGINE",
                event_type="OFFER_SENT",
                from_status=order.status.value,
                to_status=order.status.value,
                note=f"Offer sent to rider {rider.id} ({dist_km:.2f} km away, expires in {settings.OFFER_TTL_SECONDS}s)",
                payload={
                    "rider_id": str(rider.id),
                    "attempt_number": max_attempt + 1,
                    "distance_km": round(dist_km, 2),
                    "expires_at": expires_at.isoformat(),
                },
            )
        )
        await create_notification(
            db,
            user_id=rider.user_id,
            order_id=order.id,
            notif_type=NotificationType.RIDER_OFFER_RECEIVED,
            title="New Delivery Offer",
            message=f"Pickup {dist_km:.1f} km away • Est. payout ₹{payout} • Accept within {settings.OFFER_TTL_SECONDS}s.",
            data={
                "order_id": str(order.id),
                "distance_km": round(dist_km, 2),
                "expires_at": expires_at.isoformat(),
            },
        )
        chosen_offer = offer
        break

    if chosen_offer is None:
        order.delay_reason = DelayReason.RIDER_UNAVAILABLE
        await db.commit()
        return None

    await db.commit()
    await db.refresh(chosen_offer)

    if rider_to_sync is not None:
        await sync_rider_capacity_redis(
            str(rider_to_sync.id),
            active_orders=rider_to_sync.active_orders_count,
            reserved_capacity=rider_to_sync.reserved_capacity_count,
            capacity=rider_to_sync.capacity,
            is_available=rider_to_sync.is_available,
        )
        await publish_event(
            f"{USER_CHANNEL_PREFIX}{rider_to_sync.user_id}",
            {
                "type": "rider.offer_received",
                "offer_id": str(chosen_offer.id),
                "order_id": str(order.id),
                "distance_km": chosen_offer.distance_km,
                "expires_at": chosen_offer.expires_at.isoformat(),
            },
        )

    return chosen_offer


async def accept_rider_offer(
    db: AsyncSession,
    *,
    rider_id: uuid.UUID,
    offer_id: uuid.UUID,
    actor: User,
) -> dict:
    """
    Transaction-safe offer acceptance with PostgreSQL row-level locks.
    Verifies EVERY invariant:
    - Offer belongs to authenticated rider
    - Offer is still PENDING
    - Offer has not expired (returns HTTP 409 if late)
    - Order is READY
    - Order has no active assignment
    - Rider remains eligible and within capacity
    - Converts reserved capacity -> active order atomically
    """
    if actor.role != UserRole.ADMIN:
        if actor.role != UserRole.RIDER or not actor.rider_profile or actor.rider_profile.id != rider_id:
            raise AppError(
                code="FORBIDDEN",
                message="You cannot accept an offer belonging to another rider",
                status_code=status.HTTP_403_FORBIDDEN,
            )

    now = utc_now()

    # Deterministic lock ordering to avoid deadlocks: Offer -> Order -> Rider
    offer = (
        await db.execute(select(RiderOffer).where(RiderOffer.id == offer_id).with_for_update())
    ).scalar_one_or_none()
    if offer is None:
        raise AppError(
            code="OFFER_NOT_FOUND",
            message="Delivery offer not found",
            status_code=status.HTTP_404_NOT_FOUND,
        )
    if offer.rider_id != rider_id:
        raise AppError(
            code="FORBIDDEN",
            message="This offer does not belong to the specified rider",
            status_code=status.HTTP_403_FORBIDDEN,
        )
    if offer.status == OfferStatus.ACCEPTED:
        # Idempotent retry for the SAME rider if a network timeout caused a duplicate POST
        existing_assign_retry = (
            await db.execute(
                select(DispatchAssignment).where(
                    DispatchAssignment.order_id == offer.order_id,
                    DispatchAssignment.rider_id == rider_id,
                    DispatchAssignment.offer_id == offer.id,
                )
            )
        ).scalar_one_or_none()
        if existing_assign_retry is not None:
            return {
                "assignment_id": str(existing_assign_retry.id),
                "offer_id": str(offer.id),
                "order_id": str(offer.order_id),
                "rider_id": str(rider_id),
                "is_batched": existing_assign_retry.is_batched,
                "status": "ASSIGNED",
                "idempotent_replay": True,
                "assigned_at": existing_assign_retry.assigned_at.isoformat(),
            }
    if offer.status != OfferStatus.PENDING:
        raise AppError(
            code="OFFER_NOT_PENDING",
            message=f"Offer can no longer be accepted (current status: {offer.status.value})",
            status_code=status.HTTP_409_CONFLICT,
        )
    if ensure_utc(offer.expires_at) <= now:
        offer.status = OfferStatus.EXPIRED
        offer.responded_at = now
        if not offer.reservation_released:
            rider_rel = await _release_rider_reservation(db, rider_id)
            offer.reservation_released = True
            await db.commit()
            if rider_rel:
                await sync_rider_capacity_redis(
                    str(rider_rel.id),
                    active_orders=rider_rel.active_orders_count,
                    reserved_capacity=rider_rel.reserved_capacity_count,
                    capacity=rider_rel.capacity,
                    is_available=rider_rel.is_available,
                )
        else:
            await db.commit()
        raise AppError(
            code="OFFER_EXPIRED",
            message="Offer has expired and cannot be accepted",
            status_code=status.HTTP_409_CONFLICT,
        )

    order = (
        await db.execute(select(Order).where(Order.id == offer.order_id).with_for_update())
    ).scalar_one_or_none()
    if order is None:
        raise AppError(code="ORDER_NOT_FOUND", message="Order not found", status_code=status.HTTP_404_NOT_FOUND)

    if order.status != OrderStatus.READY:
        raise AppError(
            code="ORDER_NOT_READY",
            message=f"Order is no longer READY (current status: {order.status.value})",
            status_code=status.HTTP_409_CONFLICT,
        )

    # Check if already assigned (one order cannot be assigned to two riders)
    existing_assign = (
        await db.execute(
            select(DispatchAssignment).where(
                DispatchAssignment.order_id == order.id,
                DispatchAssignment.is_active.is_(True),
            )
        )
    ).scalar_one_or_none()
    if order.assigned_rider_id is not None or existing_assign is not None:
        offer.status = OfferStatus.CANCELLED
        offer.responded_at = now
        if not offer.reservation_released:
            rider_rel = await _release_rider_reservation(db, rider_id)
            offer.reservation_released = True
            await db.commit()
            if rider_rel:
                await sync_rider_capacity_redis(
                    str(rider_rel.id),
                    active_orders=rider_rel.active_orders_count,
                    reserved_capacity=rider_rel.reserved_capacity_count,
                    capacity=rider_rel.capacity,
                    is_available=rider_rel.is_available,
                )
        else:
            await db.commit()
        raise AppError(
            code="ORDER_ALREADY_ASSIGNED",
            message="This order has already been assigned to another rider",
            status_code=status.HTTP_409_CONFLICT,
        )

    rider = (
        await db.execute(select(Rider).where(Rider.id == rider_id).with_for_update())
    ).scalar_one_or_none()
    if rider is None or not rider.is_online:
        raise AppError(
            code="RIDER_OFFLINE",
            message="Rider must be online to accept delivery offers",
            status_code=status.HTTP_409_CONFLICT,
        )

    # Convert reserved capacity slot -> active order slot (strictly enforce capacity)
    if not offer.reservation_released and rider.reserved_capacity_count > 0:
        if rider.active_orders_count + 1 > rider.capacity:
            raise AppError(
                code="RIDER_CAPACITY_EXCEEDED",
                message="Accepting this order would exceed rider carrying capacity",
                status_code=status.HTTP_409_CONFLICT,
            )
        rider.reserved_capacity_count -= 1
    else:
        if rider.active_orders_count + rider.reserved_capacity_count + 1 > rider.capacity:
            raise AppError(
                code="RIDER_CAPACITY_EXCEEDED",
                message="Accepting this order would exceed rider carrying capacity",
                status_code=status.HTTP_409_CONFLICT,
            )

    is_batched = rider.active_orders_count > 0
    rider.active_orders_count += 1
    rider.is_available = (rider.active_orders_count + rider.reserved_capacity_count) < rider.capacity

    offer.status = OfferStatus.ACCEPTED
    offer.responded_at = now
    offer.reservation_released = True

    order.assigned_rider_id = rider.id
    order.assigned_at = now
    order.delay_reason = DelayReason.NONE

    latency_ms = int((now - ensure_utc(order.ready_at)).total_seconds() * 1000) if order.ready_at else None
    assignment = DispatchAssignment(
        order_id=order.id,
        rider_id=rider.id,
        offer_id=offer.id,
        is_active=True,
        is_batched=is_batched,
        assigned_at=now,
        dispatch_latency_ms=latency_ms,
    )
    db.add(assignment)

    # Cancel any other stray pending offers for this order and release their reservations
    other_offers = (
        await db.execute(
            select(RiderOffer)
            .where(
                RiderOffer.order_id == order.id,
                RiderOffer.id != offer.id,
                RiderOffer.status == OfferStatus.PENDING,
            )
            .with_for_update()
        )
    ).scalars().all()
    for other in other_offers:
        other.status = OfferStatus.CANCELLED
        other.responded_at = now
        if not other.reservation_released:
            await _release_rider_reservation(db, other.rider_id)
            other.reservation_released = True

    db.add(
        DeliveryEvent(
            order_id=order.id,
            actor_user_id=actor.id,
            actor_role=actor.role.value,
            event_type="RIDER_ASSIGNED",
            from_status=order.status.value,
            to_status=order.status.value,
            note=f"Rider {rider.id} accepted offer {offer.id}" + (" (batched)" if is_batched else ""),
            payload={
                "rider_id": str(rider.id),
                "offer_id": str(offer.id),
                "is_batched": is_batched,
                "dispatch_latency_ms": latency_ms,
            },
        )
    )

    customer_user_id = (
        await db.execute(select(Customer.user_id).where(Customer.id == order.customer_id))
    ).scalar_one_or_none()
    if customer_user_id:
        await create_notification(
            db,
            user_id=customer_user_id,
            order_id=order.id,
            notif_type=NotificationType.RIDER_ASSIGNED,
            title="Rider Assigned",
            message=f"A delivery partner has accepted order {order.order_number} and is heading to the restaurant.",
        )

    await record_audit(
        db,
        action="OFFER_ACCEPTED",
        resource_type="order",
        resource_id=str(order.id),
        actor_user_id=actor.id,
        actor_role=actor.role.value,
        details={"rider_id": str(rider.id), "offer_id": str(offer.id), "cancelled_other_offers": len(other_offers)},
    )

    try:
        await db.commit()
    except IntegrityError:
        await db.rollback()
        raise AppError(
            code="ORDER_ALREADY_ASSIGNED",
            message="Concurrent conflict: order was already assigned to another rider",
            status_code=status.HTTP_409_CONFLICT,
        )

    await sync_rider_capacity_redis(
        str(rider.id),
        active_orders=rider.active_orders_count,
        reserved_capacity=rider.reserved_capacity_count,
        capacity=rider.capacity,
        is_available=rider.is_available,
    )

    assigned_eta = calculate_order_eta(order, rider)
    assigned_user = (await db.execute(select(User.full_name).where(User.id == rider.user_id))).scalar_one_or_none()
    await publish_event(
        f"{ORDER_CHANNEL_PREFIX}{order.id}",
        {
            "type": "rider.assigned",
            "event_type": "rider.assigned",
            "order_id": str(order.id),
            "dispatch_status": "RIDER_ASSIGNED",
            "status_message": f"Rider {assigned_user or 'Partner'} assigned and heading to the restaurant.",
            "rider": {
                "id": str(rider.id),
                "full_name": assigned_user,
                "lat": rider.current_lat,
                "lng": rider.current_lng,
                "vehicle_type": rider.vehicle_type,
                "vehicle_number": rider.vehicle_number,
                "last_seen_at": rider.last_seen_at.isoformat() if rider.last_seen_at else None,
            },
            "distance_km": assigned_eta["distance_km"],
            "eta_minutes": assigned_eta["eta_minutes"],
            "eta_is_approximate": assigned_eta["is_approximate"],
            "eta_status": assigned_eta["eta_status"],
            "eta_note": assigned_eta["note"],
            "timestamp": now.isoformat(),
        },
    )

    return {
        "assignment_id": str(assignment.id),
        "offer_id": str(offer.id),
        "order_id": str(order.id),
        "rider_id": str(rider.id),
        "is_batched": is_batched,
        "status": "ASSIGNED",
        "assigned_at": now.isoformat(),
    }


async def claim_ready_order(
    db: AsyncSession,
    *,
    rider_id: uuid.UUID,
    order_id: uuid.UUID,
    actor: User,
) -> dict:
    """
    Allow an online rider with available capacity to directly claim any unassigned,
    paid, READY order. Enforces ALL concurrency and safety invariants atomically:
    - Auth/ownership validation
    - Order must be PAID, READY, and unassigned (no double-assignment)
    - Rider must be ONLINE and within carrying capacity
    - Releases any other pending offers & reservations on this order cleanly
    - Stops any background demo simulation for this order
    """
    if actor.role != UserRole.ADMIN:
        if actor.role != UserRole.RIDER or not actor.rider_profile or actor.rider_profile.id != rider_id:
            raise AppError(
                code="FORBIDDEN",
                message="You cannot claim an order on behalf of another rider",
                status_code=status.HTTP_403_FORBIDDEN,
            )

    now = utc_now()

    # Deterministic lock order: Order -> Rider -> Offers
    order = (
        await db.execute(select(Order).where(Order.id == order_id).with_for_update())
    ).scalar_one_or_none()
    if order is None:
        raise AppError(code="ORDER_NOT_FOUND", message="Order not found", status_code=status.HTTP_404_NOT_FOUND)
    if order.payment_status != PaymentStatus.SUCCEEDED:
        raise AppError(
            code="PAYMENT_REQUIRED",
            message="Unpaid orders cannot be accepted by a rider",
            status_code=status.HTTP_409_CONFLICT,
        )
    if order.status != OrderStatus.READY:
        raise AppError(
            code="ORDER_NOT_READY",
            message=f"Only READY orders can be accepted (current status: {order.status.value})",
            status_code=status.HTTP_409_CONFLICT,
        )

    existing_assign = (
        await db.execute(
            select(DispatchAssignment).where(
                DispatchAssignment.order_id == order.id,
                DispatchAssignment.is_active.is_(True),
            )
        )
    ).scalar_one_or_none()
    if order.assigned_rider_id is not None or existing_assign is not None:
        raise AppError(
            code="ORDER_ALREADY_ASSIGNED",
            message="This order has already been accepted by another rider",
            status_code=status.HTTP_409_CONFLICT,
        )

    rider = (
        await db.execute(select(Rider).where(Rider.id == rider_id).with_for_update())
    ).scalar_one_or_none()
    if rider is None:
        raise AppError(code="RIDER_NOT_FOUND", message="Rider not found", status_code=status.HTTP_404_NOT_FOUND)
    if not rider.is_online:
        raise AppError(
            code="RIDER_OFFLINE",
            message="Go online before accepting an order",
            status_code=status.HTTP_409_CONFLICT,
        )

    # Lock all pending offers for this order (avoiding deadlocks)
    pending_offers = (
        await db.execute(
            select(RiderOffer)
            .where(RiderOffer.order_id == order.id, RiderOffer.status == OfferStatus.PENDING)
            .with_for_update()
        )
    ).scalars().all()

    my_pending_offer: RiderOffer | None = None
    other_pending_offers: list[RiderOffer] = []
    for off in pending_offers:
        if off.rider_id == rider.id:
            my_pending_offer = off
        else:
            other_pending_offers.append(off)

    if (
        other_pending_offers
        and not settings.ALLOW_DIRECT_RIDER_CLAIM_WITH_ACTIVE_OFFER
        and any(ensure_utc(o.expires_at) > now for o in other_pending_offers)
    ):
        raise AppError(
            code="ACTIVE_OFFER_EXISTS",
            message="Another eligible rider currently has an active 30-second offer for this order",
            status_code=status.HTTP_409_CONFLICT,
        )

    # Enforce strict carrying capacity
    if my_pending_offer and not my_pending_offer.reservation_released and rider.reserved_capacity_count > 0:
        if rider.active_orders_count + 1 > rider.capacity:
            raise AppError(
                code="RIDER_CAPACITY_EXCEEDED",
                message="Accepting this order would exceed your carrying capacity",
                status_code=status.HTTP_409_CONFLICT,
            )
        rider.reserved_capacity_count -= 1
    else:
        if rider.active_orders_count + rider.reserved_capacity_count + 1 > rider.capacity:
            raise AppError(
                code="RIDER_CAPACITY_EXCEEDED",
                message="Accepting this order would exceed your carrying capacity",
                status_code=status.HTTP_409_CONFLICT,
            )

    is_batched = rider.active_orders_count > 0
    rider.active_orders_count += 1
    rider.is_available = (rider.active_orders_count + rider.reserved_capacity_count) < rider.capacity
    rider.last_seen_at = now

    chosen_offer_id: uuid.UUID | None = None
    if my_pending_offer:
        my_pending_offer.status = OfferStatus.ACCEPTED
        my_pending_offer.responded_at = now
        my_pending_offer.reservation_released = True
        chosen_offer_id = my_pending_offer.id

    riders_to_sync: list[Rider] = [rider]
    for other in other_pending_offers:
        other.status = OfferStatus.CANCELLED
        other.responded_at = now
        if not other.reservation_released:
            rel = await _release_rider_reservation(db, other.rider_id)
            if rel:
                riders_to_sync.append(rel)
            other.reservation_released = True

    order.assigned_rider_id = rider.id
    order.assigned_at = now
    order.delay_reason = DelayReason.NONE

    latency_ms = int((now - ensure_utc(order.ready_at)).total_seconds() * 1000) if order.ready_at else None
    assignment = DispatchAssignment(
        order_id=order.id,
        rider_id=rider.id,
        offer_id=chosen_offer_id,
        is_active=True,
        is_batched=is_batched,
        assigned_at=now,
        dispatch_latency_ms=latency_ms,
    )
    db.add(assignment)

    db.add(
        DeliveryEvent(
            order_id=order.id,
            actor_user_id=actor.id,
            actor_role=actor.role.value,
            event_type="RIDER_ASSIGNED",
            from_status=order.status.value,
            to_status=order.status.value,
            note=f"Rider {rider.id} accepted available order {order.order_number}" + (" (batched)" if is_batched else ""),
            payload={
                "rider_id": str(rider.id),
                "offer_id": str(chosen_offer_id) if chosen_offer_id else None,
                "claim_mode": "DIRECT_CLAIM",
                "is_batched": is_batched,
                "dispatch_latency_ms": latency_ms,
            },
        )
    )

    customer_user_id = (
        await db.execute(select(Customer.user_id).where(Customer.id == order.customer_id))
    ).scalar_one_or_none()
    if customer_user_id:
        await create_notification(
            db,
            user_id=customer_user_id,
            order_id=order.id,
            notif_type=NotificationType.RIDER_ASSIGNED,
            title="Rider Assigned",
            message=f"A delivery partner has accepted order {order.order_number} and is heading to the restaurant.",
        )

    await record_audit(
        db,
        action="RIDER_DIRECT_CLAIM",
        resource_type="order",
        resource_id=str(order.id),
        actor_user_id=actor.id,
        actor_role=actor.role.value,
        details={
            "rider_id": str(rider.id),
            "offer_id": str(chosen_offer_id) if chosen_offer_id else None,
            "cancelled_other_offers": len(other_pending_offers),
        },
    )

    try:
        await db.commit()
    except IntegrityError:
        await db.rollback()
        raise AppError(
            code="ORDER_ALREADY_ASSIGNED",
            message="Concurrent conflict: order was already accepted by another rider",
            status_code=status.HTTP_409_CONFLICT,
        )

    # Stop any background demo GPS simulator so human rider has full control
    try:
        from app.services.demo_simulator_service import stop_simulation

        stop_simulation(order.id)
    except Exception:
        pass

    for r_sync in riders_to_sync:
        await sync_rider_capacity_redis(
            str(r_sync.id),
            active_orders=r_sync.active_orders_count,
            reserved_capacity=r_sync.reserved_capacity_count,
            capacity=r_sync.capacity,
            is_available=r_sync.is_available,
        )

    assigned_eta = calculate_order_eta(order, rider)
    assigned_user = (await db.execute(select(User.full_name).where(User.id == rider.user_id))).scalar_one_or_none()
    await publish_event(
        f"{ORDER_CHANNEL_PREFIX}{order.id}",
        {
            "type": "rider.assigned",
            "event_type": "rider.assigned",
            "order_id": str(order.id),
            "dispatch_status": "RIDER_ASSIGNED",
            "status_message": f"Rider {assigned_user or 'Partner'} assigned and heading to the restaurant.",
            "rider": {
                "id": str(rider.id),
                "full_name": assigned_user,
                "lat": rider.current_lat,
                "lng": rider.current_lng,
                "vehicle_type": rider.vehicle_type,
                "vehicle_number": rider.vehicle_number,
                "last_seen_at": rider.last_seen_at.isoformat() if rider.last_seen_at else None,
            },
            "distance_km": assigned_eta["distance_km"],
            "eta_minutes": assigned_eta["eta_minutes"],
            "eta_is_approximate": assigned_eta["is_approximate"],
            "eta_status": assigned_eta["eta_status"],
            "eta_note": assigned_eta["note"],
            "timestamp": now.isoformat(),
        },
    )

    return {
        "assignment_id": str(assignment.id),
        "offer_id": str(chosen_offer_id) if chosen_offer_id else None,
        "order_id": str(order.id),
        "rider_id": str(rider.id),
        "is_batched": is_batched,
        "status": "ASSIGNED",
        "assigned_at": now.isoformat(),
    }


async def reject_rider_offer(
    db: AsyncSession,
    *,
    rider_id: uuid.UUID,
    offer_id: uuid.UUID,
    reason: str | None,
    actor: User,
) -> tuple[dict, uuid.UUID]:
    """Reject a pending offer, release capacity reservation, and return order_id to redispatch."""
    if actor.role != UserRole.ADMIN:
        if actor.role != UserRole.RIDER or not actor.rider_profile or actor.rider_profile.id != rider_id:
            raise AppError(code="FORBIDDEN", message="Cannot reject another rider's offer", status_code=status.HTTP_403_FORBIDDEN)

    now = utc_now()
    offer = (
        await db.execute(select(RiderOffer).where(RiderOffer.id == offer_id).with_for_update())
    ).scalar_one_or_none()
    if not offer or offer.rider_id != rider_id:
        raise AppError(code="OFFER_NOT_FOUND", message="Offer not found", status_code=status.HTTP_404_NOT_FOUND)
    if offer.status != OfferStatus.PENDING:
        raise AppError(
            code="OFFER_NOT_PENDING",
            message=f"Offer is already {offer.status.value}",
            status_code=status.HTTP_409_CONFLICT,
        )

    offer.status = OfferStatus.REJECTED
    offer.responded_at = now
    offer.rejection_reason = reason or "Rider declined"

    rider_rel = None
    if not offer.reservation_released:
        rider_rel = await _release_rider_reservation(db, rider_id)
        offer.reservation_released = True

    db.add(
        DeliveryEvent(
            order_id=offer.order_id,
            actor_user_id=actor.id,
            actor_role=actor.role.value,
            event_type="OFFER_REJECTED",
            note=offer.rejection_reason,
            payload={"rider_id": str(rider_id), "offer_id": str(offer_id)},
        )
    )
    order_id = offer.order_id
    await db.commit()

    if rider_rel:
        await sync_rider_capacity_redis(
            str(rider_rel.id),
            active_orders=rider_rel.active_orders_count,
            reserved_capacity=rider_rel.reserved_capacity_count,
            capacity=rider_rel.capacity,
            is_available=rider_rel.is_available,
        )

    return {"offer_id": str(offer_id), "status": "REJECTED", "order_id": str(order_id)}, order_id


async def cleanup_expired_offers(db: AsyncSession) -> list[uuid.UUID]:
    """Expire stale PENDING offers, release rider reservations, return order IDs needing redispatch."""
    now = utc_now()
    expired = (
        await db.execute(
            select(RiderOffer)
            .where(RiderOffer.status == OfferStatus.PENDING, RiderOffer.expires_at <= now)
            .with_for_update()
        )
    ).scalars().all()

    orders_to_redispatch: set[uuid.UUID] = set()
    synced_riders: list[Rider] = []

    for offer in expired:
        offer.status = OfferStatus.EXPIRED
        offer.responded_at = now
        if not offer.reservation_released:
            r = await _release_rider_reservation(db, offer.rider_id)
            if r:
                synced_riders.append(r)
                await create_notification(
                    db,
                    user_id=r.user_id,
                    order_id=offer.order_id,
                    notif_type=NotificationType.RIDER_OFFER_EXPIRED,
                    title="Offer Expired",
                    message="A delivery offer expired because it was not accepted within 30 seconds.",
                )
            offer.reservation_released = True
        db.add(
            DeliveryEvent(
                order_id=offer.order_id,
                actor_role="DISPATCH_ENGINE",
                event_type="OFFER_EXPIRED",
                note=f"Offer {offer.id} to rider {offer.rider_id} expired",
                payload={"rider_id": str(offer.rider_id), "offer_id": str(offer.id)},
            )
        )
        orders_to_redispatch.add(offer.order_id)

    if expired:
        await db.commit()

    for r in synced_riders:
        await sync_rider_capacity_redis(
            str(r.id),
            active_orders=r.active_orders_count,
            reserved_capacity=r.reserved_capacity_count,
            capacity=r.capacity,
            is_available=r.is_available,
        )

    return list(orders_to_redispatch)
