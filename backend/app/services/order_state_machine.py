from __future__ import annotations

import uuid
from decimal import Decimal
from typing import Any

from fastapi import status
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import settings
from app.core.exceptions import AppError
from app.core.redis import ORDER_CHANNEL_PREFIX, publish_event, sync_rider_capacity_redis
from app.core.security import utc_now
from app.models.entities import (
    DeliveryEvent,
    DispatchAssignment,
    Order,
    Restaurant,
    Rider,
    RiderOffer,
    User,
)
from app.models.enums import (
    NotificationType,
    OfferStatus,
    OrderStatus,
    PaymentStatus,
    UserRole,
)
from app.services.audit_service import record_audit
from app.services.eta_service import calculate_order_eta, haversine_km
from app.services.notification_service import create_notification
from app.services.outbox_service import enqueue_outbox_event
from app.services.tracking_service import publish_order_tracking_event

# Strict legal forward lifecycle transitions
LEGAL_TRANSITIONS: dict[OrderStatus, set[OrderStatus]] = {
    OrderStatus.PLACED: {OrderStatus.ACCEPTED, OrderStatus.CANCELLED},
    OrderStatus.ACCEPTED: {OrderStatus.READY, OrderStatus.CANCELLED},
    OrderStatus.READY: {OrderStatus.PICKED_UP, OrderStatus.CANCELLED},
    OrderStatus.PICKED_UP: {OrderStatus.DELIVERED, OrderStatus.CANCELLED},
    OrderStatus.DELIVERED: set(),
    OrderStatus.CANCELLED: set(),
}

# Which roles may trigger each transition
ALLOWED_ROLES_FOR_STATUS: dict[OrderStatus, set[UserRole]] = {
    OrderStatus.ACCEPTED: {UserRole.RESTAURANT, UserRole.ADMIN},
    OrderStatus.READY: {UserRole.RESTAURANT, UserRole.ADMIN},
    OrderStatus.PICKED_UP: {UserRole.RIDER, UserRole.ADMIN},
    OrderStatus.DELIVERED: {UserRole.RIDER, UserRole.ADMIN},
    OrderStatus.CANCELLED: {UserRole.CUSTOMER, UserRole.RESTAURANT, UserRole.ADMIN},
}


async def transition_order_status(
    db: AsyncSession,
    *,
    order_id: uuid.UUID,
    target_status: OrderStatus,
    actor: User,
    note: str | None = None,
    estimated_prep_minutes: int | None = None,
    ip_address: str | None = None,
) -> tuple[Order, bool]:
    """
    Centralized, transaction-safe order state machine.
    Returns (updated_order, should_trigger_dispatch).
    Raises AppError(409) on any illegal transition or unmet invariant.
    """
    stmt = select(Order).where(Order.id == order_id).with_for_update()
    order = (await db.execute(stmt)).scalar_one_or_none()
    if order is None:
        raise AppError(
            code="ORDER_NOT_FOUND",
            message="Order not found",
            status_code=status.HTTP_404_NOT_FOUND,
        )

    # Authorization / ownership checks
    if target_status not in ALLOWED_ROLES_FOR_STATUS or actor.role not in ALLOWED_ROLES_FOR_STATUS[target_status]:
        raise AppError(
            code="FORBIDDEN_TRANSITION",
            message=f"Role {actor.role.value} is not permitted to transition order to {target_status.value}",
            status_code=status.HTTP_403_FORBIDDEN,
        )

    if actor.role == UserRole.CUSTOMER:
        if not actor.customer_profile or order.customer_id != actor.customer_profile.id:
            raise AppError(code="FORBIDDEN", message="Not your order", status_code=status.HTTP_403_FORBIDDEN)
        # Customers can cancel ONLY before restaurant acceptance
        if target_status == OrderStatus.CANCELLED and order.status != OrderStatus.PLACED:
            raise AppError(
                code="CANNOT_CANCEL_ORDER",
                message="Customers can only cancel an order before the restaurant accepts it",
                status_code=status.HTTP_409_CONFLICT,
            )

    elif actor.role == UserRole.RESTAURANT:
        if not actor.restaurant_profile or order.restaurant_id != actor.restaurant_profile.id:
            raise AppError(code="FORBIDDEN", message="Not your restaurant's order", status_code=status.HTTP_403_FORBIDDEN)
        # Restaurant may reject/cancel while PLACED or ACCEPTED
        if target_status == OrderStatus.CANCELLED and order.status not in {OrderStatus.PLACED, OrderStatus.ACCEPTED}:
            raise AppError(
                code="CANNOT_CANCEL_ORDER",
                message="Restaurant cannot cancel an order once it is ready or picked up",
                status_code=status.HTTP_409_CONFLICT,
            )

    elif actor.role == UserRole.RIDER:
        if not actor.rider_profile or order.assigned_rider_id != actor.rider_profile.id:
            raise AppError(
                code="FORBIDDEN",
                message="Only the assigned rider can mark this order picked up or delivered",
                status_code=status.HTTP_403_FORBIDDEN,
            )

    current_status = order.status
    if target_status == current_status:
        raise AppError(
            code="INVALID_STATE_TRANSITION",
            message=f"Order is already in status {current_status.value}",
            status_code=status.HTTP_409_CONFLICT,
        )

    if target_status not in LEGAL_TRANSITIONS.get(current_status, set()):
        raise AppError(
            code="INVALID_STATE_TRANSITION",
            message=f"Cannot transition order from {current_status.value} to {target_status.value}",
            status_code=status.HTTP_409_CONFLICT,
        )

    # Mandatory business invariant: unpaid orders cannot proceed to acceptance
    if target_status == OrderStatus.ACCEPTED and order.payment_status != PaymentStatus.SUCCEEDED:
        raise AppError(
            code="PAYMENT_REQUIRED",
            message="Order cannot be accepted until payment has succeeded",
            status_code=status.HTTP_409_CONFLICT,
        )

    # Mandatory invariant: cannot pick up without an assigned rider
    if target_status == OrderStatus.PICKED_UP and order.assigned_rider_id is None:
        raise AppError(
            code="NO_RIDER_ASSIGNED",
            message="Order cannot be marked PICKED_UP before a rider is assigned",
            status_code=status.HTTP_409_CONFLICT,
        )

    # Server-side 100m delivery geofence enforcement BEFORE mutating order.status!
    if target_status == OrderStatus.DELIVERED and actor.role == UserRole.RIDER and order.assigned_rider_id:
        geo_rider = (
            await db.execute(select(Rider).where(Rider.id == order.assigned_rider_id).with_for_update())
        ).scalar_one_or_none()
        if (
            geo_rider is not None
            and geo_rider.current_lat is not None
            and geo_rider.current_lng is not None
        ):
            dist_m = (
                haversine_km(geo_rider.current_lat, geo_rider.current_lng, order.delivery_lat, order.delivery_lng)
                * 1000.0
            )
            if dist_m > settings.DELIVERY_CONFIRM_RADIUS_METERS:
                raise AppError(
                    code="OUTSIDE_DELIVERY_RADIUS",
                    message=(
                        f"Move within {settings.DELIVERY_CONFIRM_RADIUS_METERS}m of the customer "
                        f"to confirm delivery (currently {int(round(dist_m))}m away)."
                    ),
                    status_code=status.HTTP_409_CONFLICT,
                )

    now = utc_now()
    should_dispatch = False
    rider_to_sync: Rider | None = None

    order.status = target_status
    if target_status == OrderStatus.ACCEPTED:
        order.accepted_at = now
        if estimated_prep_minutes is not None:
            order.estimated_prep_minutes = estimated_prep_minutes
    elif target_status == OrderStatus.READY:
        order.ready_at = now
        if order.assigned_rider_id is None:
            should_dispatch = True
    elif target_status == OrderStatus.PICKED_UP:
        order.picked_up_at = now
    elif target_status == OrderStatus.DELIVERED:
        order.delivered_at = now
        # Release active assignment & update rider stats atomically
        assign_stmt = (
            select(DispatchAssignment)
            .where(DispatchAssignment.order_id == order.id, DispatchAssignment.is_active.is_(True))
            .with_for_update()
        )
        assignment = (await db.execute(assign_stmt)).scalar_one_or_none()
        if assignment:
            assignment.is_active = False
            assignment.completed_at = now

        if order.assigned_rider_id:
            r_stmt = select(Rider).where(Rider.id == order.assigned_rider_id).with_for_update()
            rider = (await db.execute(r_stmt)).scalar_one_or_none()
            if rider:
                rider.active_orders_count = max(0, rider.active_orders_count - 1)
                rider.total_deliveries += 1
                rider.total_earnings = (rider.total_earnings + max(order.delivery_fee, Decimal("25.00"))).quantize(
                    Decimal("0.01")
                )
                rider.is_available = (rider.active_orders_count + rider.reserved_capacity_count) < rider.capacity
                rider_to_sync = rider

    elif target_status == OrderStatus.CANCELLED:
        order.cancelled_at = now
        order.cancellation_reason = note or f"Cancelled by {actor.role.value}"
        # Release any pending offers & reservations
        pending_offers = (
            await db.execute(
                select(RiderOffer)
                .where(RiderOffer.order_id == order.id, RiderOffer.status == OfferStatus.PENDING)
                .with_for_update()
            )
        ).scalars().all()
        for off in pending_offers:
            off.status = OfferStatus.CANCELLED
            off.responded_at = now
            if not off.reservation_released:
                r = (await db.execute(select(Rider).where(Rider.id == off.rider_id).with_for_update())).scalar_one_or_none()
                if r:
                    r.reserved_capacity_count = max(0, r.reserved_capacity_count - 1)
                    r.is_available = (r.active_orders_count + r.reserved_capacity_count) < r.capacity
                    rider_to_sync = r
                off.reservation_released = True

        # Release active assignment if one exists
        assign_stmt = (
            select(DispatchAssignment)
            .where(DispatchAssignment.order_id == order.id, DispatchAssignment.is_active.is_(True))
            .with_for_update()
        )
        assignment = (await db.execute(assign_stmt)).scalar_one_or_none()
        if assignment:
            assignment.is_active = False
            assignment.released_at = now
            r = (await db.execute(select(Rider).where(Rider.id == assignment.rider_id).with_for_update())).scalar_one_or_none()
            if r:
                r.active_orders_count = max(0, r.active_orders_count - 1)
                r.is_available = (r.active_orders_count + r.reserved_capacity_count) < r.capacity
                rider_to_sync = r

    # Record immutable delivery event
    event_payload: dict[str, Any] = {"actor_role": actor.role.value}
    if estimated_prep_minutes is not None:
        event_payload["estimated_prep_minutes"] = estimated_prep_minutes
    db.add(
        DeliveryEvent(
            order_id=order.id,
            actor_user_id=actor.id,
            actor_role=actor.role.value,
            event_type=f"ORDER_{target_status.value}",
            from_status=current_status.value,
            to_status=target_status.value,
            note=note,
            payload=event_payload,
        )
    )

    if actor.role == UserRole.ADMIN:
        await record_audit(
            db,
            action="ADMIN_ORDER_STATUS_OVERRIDE",
            resource_type="order",
            resource_id=str(order.id),
            actor_user_id=actor.id,
            actor_role=actor.role.value,
            ip_address=ip_address,
            details={"from": current_status.value, "to": target_status.value, "note": note},
        )

    # Notify customer & relevant parties
    cust_user_id = (
        await db.execute(
            select(Restaurant.user_id).where(Restaurant.id == order.restaurant_id)
        )
    ).scalar_one_or_none()
    from app.models.entities import Customer

    customer_user_id = (
        await db.execute(select(Customer.user_id).where(Customer.id == order.customer_id))
    ).scalar_one_or_none()

    notif_map = {
        OrderStatus.ACCEPTED: (NotificationType.RESTAURANT_ACCEPTED, "Order Accepted", f"Order {order.order_number} is now being prepared."),
        OrderStatus.READY: (NotificationType.FOOD_READY, "Food Ready", f"Order {order.order_number} is packed and waiting for a rider."),
        OrderStatus.PICKED_UP: (NotificationType.ORDER_PICKED_UP, "Order Picked Up", f"Your rider has picked up order {order.order_number}."),
        OrderStatus.DELIVERED: (NotificationType.ORDER_DELIVERED, "Order Delivered", f"Order {order.order_number} has been delivered. Enjoy!"),
        OrderStatus.CANCELLED: (NotificationType.ORDER_CANCELLED, "Order Cancelled", f"Order {order.order_number} was cancelled."),
    }
    if customer_user_id and target_status in notif_map:
        nt, title, msg = notif_map[target_status]
        await create_notification(
            db,
            user_id=customer_user_id,
            order_id=order.id,
            notif_type=nt,
            title=title,
            message=msg,
        )
    if cust_user_id and target_status == OrderStatus.CANCELLED and actor.role != UserRole.RESTAURANT:
        await create_notification(
            db,
            user_id=cust_user_id,
            order_id=order.id,
            notif_type=NotificationType.ORDER_CANCELLED,
            title="Order Cancelled",
            message=f"Order {order.order_number} was cancelled by {actor.role.value}.",
        )

    event_type_map = {
        OrderStatus.ACCEPTED: "order.accepted",
        OrderStatus.READY: "order.ready",
        OrderStatus.PICKED_UP: "rider.picked_up",
        OrderStatus.DELIVERED: "order.delivered",
        OrderStatus.CANCELLED: "order.cancelled",
    }
    status_msg_map = {
        OrderStatus.ACCEPTED: "Restaurant accepted your order.",
        OrderStatus.READY: "Your food is ready. Finding a nearby delivery rider.",
        OrderStatus.PICKED_UP: "Rider picked up your order and is on the way.",
        OrderStatus.DELIVERED: "Your order has been delivered.",
        OrderStatus.CANCELLED: "Your order has been cancelled.",
    }
    # Fetch assigned rider explicitly (no lazy load) for honest ETA broadcast
    rider_for_eta: Rider | None = None
    if order.assigned_rider_id is not None:
        rider_for_eta = (
            await db.execute(select(Rider).where(Rider.id == order.assigned_rider_id))
        ).scalar_one_or_none()
    eta_info = calculate_order_eta(order, rider_for_eta)
    evt_type = event_type_map.get(target_status, "order.status_updated")
    event_payload = {
        "type": evt_type,
        "event_type": evt_type,
        "order_id": str(order.id),
        "from_status": current_status.value,
        "status": target_status.value,
        "status_message": status_msg_map.get(target_status),
        "distance_km": eta_info["distance_km"],
        "eta_minutes": eta_info["eta_minutes"],
        "eta_is_approximate": eta_info["is_approximate"],
        "eta_status": eta_info["eta_status"],
        "eta_note": eta_info["note"],
    }
    # Persist transactional outbox record INSIDE the same DB commit
    enqueue_outbox_event(
        db,
        aggregate_type="order",
        aggregate_id=str(order.id),
        event_type=evt_type,
        channel=f"{ORDER_CHANNEL_PREFIX}{order.id}",
        payload={**event_payload, "timestamp": now.isoformat()},
    )

    await db.commit()
    await db.refresh(order)

    if rider_to_sync is not None:
        await sync_rider_capacity_redis(
            str(rider_to_sync.id),
            active_orders=rider_to_sync.active_orders_count,
            reserved_capacity=rider_to_sync.reserved_capacity_count,
            capacity=rider_to_sync.capacity,
            is_available=rider_to_sync.is_available,
        )

    if target_status == OrderStatus.CANCELLED:
        try:
            from app.services.demo_simulator_service import stop_simulation

            stop_simulation(order.id)
        except Exception:
            pass

    # Immediate best-effort Pub/Sub push with sequence number (outbox guarantees durability)
    await publish_order_tracking_event(
        order.id,
        event_type=evt_type,
        payload=event_payload,
    )

    return order, should_dispatch
