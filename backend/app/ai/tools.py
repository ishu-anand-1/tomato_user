from __future__ import annotations

import uuid
from typing import Any

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.ai.role_tools import (
    tool_get_active_riders,
    tool_get_all_orders,
    tool_get_available_restaurants,
    tool_get_delayed_or_unassigned,
    tool_get_delivery_address,
    tool_get_delivery_issues,
    tool_get_dispatch_metrics,
    tool_get_my_active_deliveries,
    tool_get_my_delivery_history,
    tool_get_my_rider_status,
    tool_get_navigation_details,
    tool_get_order_customer_details,
    tool_get_order_items,
    tool_get_payment_failures,
    tool_get_pending_orders,
    tool_get_platform_overview,
    tool_get_preparation_delays,
    tool_get_preparing_orders,
    tool_get_ready_orders,
    tool_get_restaurant_analytics,
    tool_get_restaurant_details,
    tool_get_restaurant_menu,
    tool_get_restaurant_orders,
    tool_get_restaurant_performance,
    tool_get_support_history,
    tool_get_support_issues,
    tool_get_system_health,
    tool_search_menu_items,
    tool_search_restaurants,
)
from app.core.exceptions import AppError
from app.core.security import ensure_utc, utc_now
from app.models.entities import Order, Rider, User
from app.models.enums import DelayReason, OfferStatus, OrderStatus, PaymentStatus, UserRole
from app.services.eta_service import calculate_order_eta
from app.services.order_service import check_order_access


def _fn(name: str, description: str, props: dict[str, Any] | None = None, required: list[str] | None = None) -> dict[str, Any]:
    return {
        "type": "function",
        "function": {
            "name": name,
            "description": description,
            "parameters": {
                "type": "object",
                "properties": props or {},
                "required": required or [],
            },
        },
    }


_ORDER_ID_PROP = {"order_id": {"type": "string", "description": "UUID of the authorized order"}}

# ==============================================================================
# Role-scoped OpenAI / Groq / Gemini-compatible read-only tool definitions
# Zero arbitrary SQL, shell, or Python execution allowed anywhere.
# ==============================================================================

CUSTOMER_TOOL_DEFINITIONS: list[dict[str, Any]] = [
    _fn("get_customer_orders", "List the authenticated customer's recent and active orders."),
    _fn("get_order_details", "Retrieve verified order details, items, totals, payment status, and restaurant info.", _ORDER_ID_PROP, ["order_id"]),
    _fn("get_order_status", "Retrieve authoritative order status, payment status, and lifecycle timestamps.", _ORDER_ID_PROP, ["order_id"]),
    _fn("get_restaurant_status", "Check whether the restaurant has accepted, prepared, or marked the order READY.", _ORDER_ID_PROP, ["order_id"]),
    _fn("get_rider_assignment", "Check if a delivery partner is assigned and return their vehicle and name.", _ORDER_ID_PROP, ["order_id"]),
    _fn("get_rider_location", "Retrieve the assigned rider's latest GPS coordinates and freshness timestamp.", _ORDER_ID_PROP, ["order_id"]),
    _fn("get_order_eta", "Calculate an honest approximate coordinate-based ETA.", _ORDER_ID_PROP, ["order_id"]),
    _fn("get_payment_status", "Retrieve verified payment status for the order.", _ORDER_ID_PROP, ["order_id"]),
    _fn("check_cancellation_eligibility", "Check whether the customer may currently cancel this order.", _ORDER_ID_PROP, ["order_id"]),
    _fn("get_delivery_timeline", "Fetch chronological immutable delivery events for the order.", _ORDER_ID_PROP, ["order_id"]),
    _fn("classify_delivery_delay", "Analyze timestamps, offers, and rider GPS freshness to classify any delay.", _ORDER_ID_PROP, ["order_id"]),
    _fn("get_available_restaurants", "List approved open restaurants on Tomato Live.", {"open_only": {"type": "boolean"}}),
    _fn("search_restaurants", "Search restaurants by name, cuisine, dish name, veg preference, or budget.", {"query": {"type": "string"}, "max_price": {"type": "number"}, "veg_only": {"type": "boolean"}}),
    _fn("get_restaurant_details", "Get details about a restaurant by restaurant_id or order_id.", {"restaurant_id": {"type": "string"}, "order_id": {"type": "string"}}),
    _fn("get_restaurant_menu", "Get menu items and prices for a restaurant.", {"restaurant_id": {"type": "string"}}, ["restaurant_id"]),
    _fn("search_menu_items", "Search available dishes across restaurants by keyword, max price, or veg filter.", {"query": {"type": "string"}, "max_price": {"type": "number"}, "veg_only": {"type": "boolean"}}),
    _fn("get_delivery_address", "Get the authenticated customer's saved default delivery address."),
    _fn("get_support_history", "List the user's recent support conversations."),
]

RESTAURANT_TOOL_DEFINITIONS: list[dict[str, Any]] = [
    _fn("get_restaurant_orders", "List orders belonging to the authenticated restaurant, optionally filtered by status.", {"status": {"type": "string"}, "limit": {"type": "integer"}}),
    _fn("get_pending_orders", "List incoming PLACED orders awaiting restaurant acceptance."),
    _fn("get_preparing_orders", "List ACCEPTED orders currently being prepared."),
    _fn("get_ready_orders", "List READY orders awaiting rider pickup."),
    _fn("get_order_details", "Retrieve details for one of this restaurant's orders.", _ORDER_ID_PROP, ["order_id"]),
    _fn("get_order_items", "List items and quantities for one of this restaurant's orders.", _ORDER_ID_PROP, ["order_id"]),
    _fn("get_order_customer_details", "Get delivery address and instructions for one of this restaurant's orders.", _ORDER_ID_PROP, ["order_id"]),
    _fn("get_restaurant_analytics", "Compute SQL-aggregated order counts, revenue, and top-selling dishes.", {"days": {"type": "integer"}}),
    _fn("get_preparation_delays", "Identify preparing orders that exceeded estimated prep time."),
    _fn("get_rider_assignment", "Check the assigned rider for one of this restaurant's orders.", _ORDER_ID_PROP, ["order_id"]),
    _fn("get_restaurant_menu", "List menu items and stock availability for this restaurant."),
    _fn("get_restaurant_details", "Get profile details for this restaurant."),
]

RIDER_TOOL_DEFINITIONS: list[dict[str, Any]] = [
    _fn("get_my_active_deliveries", "List active READY or PICKED_UP deliveries assigned to the authenticated rider."),
    _fn("get_order_details", "Retrieve details for an assigned delivery order.", _ORDER_ID_PROP, ["order_id"]),
    _fn("get_order_customer_details", "Get customer delivery address and instructions for an assigned delivery.", _ORDER_ID_PROP, ["order_id"]),
    _fn("get_navigation_details", "Get pickup/drop coordinates, distance, ETA, and 100m geofence confirmation status.", _ORDER_ID_PROP, ["order_id"]),
    _fn("get_my_availability", "Check online status, vehicle, active load, capacity, GPS freshness, and earnings."),
    _fn("get_my_delivery_history", "Get completed deliveries and earnings summary for the authenticated rider."),
    _fn("get_delivery_issues", "Check for offline status, stale GPS, full capacity, or expired offers."),
]

ADMIN_TOOL_DEFINITIONS: list[dict[str, Any]] = [
    _fn("get_platform_overview", "Get SQL-aggregated platform KPIs, orders, revenue, delays, and rider fleet totals.", {"days": {"type": "integer"}}),
    _fn("get_all_orders", "List recent platform orders optionally filtered by status.", {"status": {"type": "string"}, "limit": {"type": "integer"}}),
    _fn("get_order_details", "Inspect full details for any order.", _ORDER_ID_PROP, ["order_id"]),
    _fn("get_active_riders", "List currently online riders and their live load/capacity."),
    _fn("get_restaurant_performance", "Get top restaurants ranked by order count and paid revenue."),
    _fn("get_dispatch_metrics", "Get offer acceptance/expiry/rejection metrics and outbox queue depth."),
    _fn("get_delayed_orders", "List orders with recorded delay reasons."),
    _fn("get_unassigned_orders", "List paid READY orders currently waiting for rider assignment."),
    _fn("get_payment_failures", "List failed payment records and count."),
    _fn("get_support_issues", "List recent support conversations across users."),
    _fn("get_system_health", "Check PostgreSQL, Redis, Celery queue depth, and AI provider status."),
]

# Legacy export kept for backwards compatibility
TOOL_DEFINITIONS = CUSTOMER_TOOL_DEFINITIONS


def get_tool_definitions_for_role(role: UserRole) -> list[dict[str, Any]]:
    if role == UserRole.RESTAURANT:
        return RESTAURANT_TOOL_DEFINITIONS
    if role == UserRole.RIDER:
        return RIDER_TOOL_DEFINITIONS
    if role == UserRole.ADMIN:
        return ADMIN_TOOL_DEFINITIONS
    return CUSTOMER_TOOL_DEFINITIONS


# ==============================================================================
# Core order-scoped tools (with ownership enforcement)
# ==============================================================================

async def _load_authorized_order(db: AsyncSession, raw_order_id: str, user: User) -> Order:
    try:
        oid = uuid.UUID(str(raw_order_id))
    except ValueError:
        raise AppError(code="INVALID_ORDER_ID", message="Invalid order ID format", status_code=400)

    stmt = (
        select(Order)
        .options(
            selectinload(Order.items),
            selectinload(Order.events),
            selectinload(Order.restaurant),
            selectinload(Order.assigned_rider).selectinload(Rider.user),
            selectinload(Order.offers),
        )
        .where(Order.id == oid)
    )
    order = (await db.execute(stmt)).scalar_one_or_none()
    if order is None:
        raise AppError(code="ORDER_NOT_FOUND", message="Order not found", status_code=404)

    check_order_access(order, user)
    return order


async def tool_get_customer_orders(db: AsyncSession, _args: dict[str, Any], user: User) -> dict[str, Any]:
    stmt = (
        select(Order)
        .options(selectinload(Order.restaurant))
        .order_by(Order.created_at.desc())
        .limit(10)
    )
    if user.role == UserRole.CUSTOMER and user.customer_profile:
        stmt = stmt.where(Order.customer_id == user.customer_profile.id)
    elif user.role == UserRole.RESTAURANT and user.restaurant_profile:
        stmt = stmt.where(Order.restaurant_id == user.restaurant_profile.id)
    elif user.role == UserRole.RIDER and user.rider_profile:
        stmt = stmt.where(Order.assigned_rider_id == user.rider_profile.id)
    rows = (await db.execute(stmt)).scalars().all()
    return {
        "orders": [
            {
                "order_id": str(o.id),
                "order_number": o.order_number,
                "restaurant_name": o.restaurant.name if o.restaurant else None,
                "status": o.status.value,
                "payment_status": o.payment_status.value,
                "total": str(o.total),
                "created_at": o.created_at.isoformat(),
            }
            for o in rows
        ]
    }


async def tool_get_order_details(db: AsyncSession, args: dict[str, Any], user: User) -> dict[str, Any]:
    order = await _load_authorized_order(db, args.get("order_id", ""), user)
    return {
        "order_id": str(order.id),
        "order_number": order.order_number,
        "restaurant_name": order.restaurant.name if order.restaurant else None,
        "status": order.status.value,
        "payment_status": order.payment_status.value,
        "subtotal": str(order.subtotal),
        "delivery_fee": str(order.delivery_fee),
        "tax": str(order.tax),
        "total": str(order.total),
        "items": [
            {"name": i.item_name_snapshot, "qty": i.quantity, "line_total": str(i.line_total)}
            for i in order.items
        ],
        "pickup_address": order.pickup_address,
        "delivery_address": order.delivery_address,
        "cancellation_reason": order.cancellation_reason,
        "assigned_rider_id": str(order.assigned_rider_id) if order.assigned_rider_id else None,
        "created_at": order.created_at.isoformat(),
    }


async def tool_get_order_status(db: AsyncSession, args: dict[str, Any], user: User) -> dict[str, Any]:
    order = await _load_authorized_order(db, args.get("order_id", ""), user)
    return {
        "order_id": str(order.id),
        "order_number": order.order_number,
        "restaurant_name": order.restaurant.name if order.restaurant else None,
        "status": order.status.value,
        "payment_status": order.payment_status.value,
        "has_assigned_rider": order.assigned_rider_id is not None,
        "cancellation_reason": order.cancellation_reason,
        "accepted_at": order.accepted_at.isoformat() if order.accepted_at else None,
        "ready_at": order.ready_at.isoformat() if order.ready_at else None,
        "picked_up_at": order.picked_up_at.isoformat() if order.picked_up_at else None,
        "delivered_at": order.delivered_at.isoformat() if order.delivered_at else None,
        "cancelled_at": order.cancelled_at.isoformat() if order.cancelled_at else None,
    }


async def tool_get_restaurant_status(db: AsyncSession, args: dict[str, Any], user: User) -> dict[str, Any]:
    order = await _load_authorized_order(db, args.get("order_id", ""), user)
    stage_map = {
        OrderStatus.PLACED: "Awaiting restaurant acceptance",
        OrderStatus.ACCEPTED: "Restaurant accepted your order and is preparing your food",
        OrderStatus.READY: "Food is ready and packed for pickup",
        OrderStatus.PICKED_UP: "Food has been handed over to the delivery partner",
        OrderStatus.DELIVERED: "Order completed and delivered",
        OrderStatus.CANCELLED: f"Order cancelled ({order.cancellation_reason or 'no reason recorded'})",
    }
    return {
        "order_id": str(order.id),
        "restaurant_name": order.restaurant.name if order.restaurant else None,
        "status": order.status.value,
        "preparation_stage": stage_map.get(order.status, order.status.value),
        "estimated_prep_minutes": order.estimated_prep_minutes,
        "accepted_at": order.accepted_at.isoformat() if order.accepted_at else None,
        "ready_at": order.ready_at.isoformat() if order.ready_at else None,
    }


async def tool_get_rider_assignment(db: AsyncSession, args: dict[str, Any], user: User) -> dict[str, Any]:
    order = await _load_authorized_order(db, args.get("order_id", ""), user)
    rider = order.assigned_rider
    if rider is None:
        return {"assigned": False, "reason": "No delivery partner has been assigned yet."}
    return {
        "assigned": True,
        "rider_id": str(rider.id),
        "rider_name": rider.user.full_name if getattr(rider, "user", None) else "Delivery Partner",
        "vehicle_type": rider.vehicle_type,
        "vehicle_number": rider.vehicle_number,
        "is_online": rider.is_online,
    }


async def tool_get_rider_location(db: AsyncSession, args: dict[str, Any], user: User) -> dict[str, Any]:
    order = await _load_authorized_order(db, args.get("order_id", ""), user)
    rider = order.assigned_rider
    if rider is None:
        return {"available": False, "stale": False, "reason": "No rider is currently assigned to this order."}
    if rider.current_lat is None or rider.current_lng is None:
        return {
            "available": False,
            "stale": True,
            "rider_id": str(rider.id),
            "rider_name": rider.user.full_name if getattr(rider, "user", None) else "Delivery Partner",
            "reason": "Rider location coordinates are currently unavailable.",
        }
    age_seconds = None
    is_stale = False
    if rider.last_seen_at:
        age_seconds = max(0, int((utc_now() - ensure_utc(rider.last_seen_at)).total_seconds()))
        is_stale = age_seconds > 60
    return {
        "available": True,
        "stale": is_stale,
        "rider_id": str(rider.id),
        "rider_name": rider.user.full_name if getattr(rider, "user", None) else "Delivery Partner",
        "vehicle_type": rider.vehicle_type,
        "lat": rider.current_lat,
        "lng": rider.current_lng,
        "last_seen_at": rider.last_seen_at.isoformat() if rider.last_seen_at else None,
        "location_age_seconds": age_seconds,
        "is_online": rider.is_online,
    }


async def tool_get_order_eta(db: AsyncSession, args: dict[str, Any], user: User) -> dict[str, Any]:
    order = await _load_authorized_order(db, args.get("order_id", ""), user)
    eta = calculate_order_eta(order, order.assigned_rider)
    return {"order_id": str(order.id), "order_status": order.status.value, **eta}


async def tool_get_payment_status(db: AsyncSession, args: dict[str, Any], user: User) -> dict[str, Any]:
    order = await _load_authorized_order(db, args.get("order_id", ""), user)
    return {
        "order_id": str(order.id),
        "order_number": order.order_number,
        "payment_status": order.payment_status.value,
        "order_status": order.status.value,
        "total": str(order.total),
        "awaiting_restaurant_confirmation": (
            order.payment_status == PaymentStatus.SUCCEEDED and order.status == OrderStatus.PLACED
        ),
    }


async def tool_check_cancellation_eligibility(db: AsyncSession, args: dict[str, Any], user: User) -> dict[str, Any]:
    order = await _load_authorized_order(db, args.get("order_id", ""), user)
    can_cancel = order.status == OrderStatus.PLACED
    if can_cancel:
        reason = "Your order has not been accepted by the restaurant yet, so you can cancel it from Order Details."
    elif order.status == OrderStatus.CANCELLED:
        reason = f"This order is already cancelled ({order.cancellation_reason or 'no reason recorded'})."
    elif order.status == OrderStatus.DELIVERED:
        reason = "Delivered orders cannot be cancelled."
    else:
        reason = f"This order is already {order.status.value}, so self-service cancellation is no longer permitted."
    return {"order_id": str(order.id), "can_cancel": can_cancel, "status": order.status.value, "reason": reason}


async def tool_get_delivery_timeline(db: AsyncSession, args: dict[str, Any], user: User) -> dict[str, Any]:
    order = await _load_authorized_order(db, args.get("order_id", ""), user)
    return {
        "order_id": str(order.id),
        "order_number": order.order_number,
        "events": [
            {
                "event_type": e.event_type,
                "actor_role": e.actor_role,
                "from_status": e.from_status,
                "to_status": e.to_status,
                "note": e.note,
                "timestamp": e.created_at.isoformat(),
            }
            for e in order.events
        ],
    }


async def tool_classify_delivery_delay(db: AsyncSession, args: dict[str, Any], user: User) -> dict[str, Any]:
    order = await _load_authorized_order(db, args.get("order_id", ""), user)
    now = utc_now()

    if order.status in {OrderStatus.DELIVERED, OrderStatus.CANCELLED}:
        return {
            "classification": order.delay_reason.value if order.delay_reason != DelayReason.NONE else "UNKNOWN",
            "is_currently_delayed": False,
            "evidence": f"Order is already {order.status.value}.",
        }
    if order.payment_status != PaymentStatus.SUCCEEDED:
        age_min = (now - ensure_utc(order.created_at)).total_seconds() / 60.0
        return {
            "classification": DelayReason.PAYMENT_DELAY.value,
            "is_currently_delayed": age_min > 5,
            "evidence": f"Payment status is {order.payment_status.value} ({age_min:.1f} min since order placement).",
        }
    if order.status == OrderStatus.ACCEPTED and order.accepted_at:
        prep_elapsed = (now - ensure_utc(order.accepted_at)).total_seconds() / 60.0
        if prep_elapsed > order.estimated_prep_minutes:
            return {
                "classification": DelayReason.RESTAURANT_PREPARATION_DELAY.value,
                "is_currently_delayed": True,
                "evidence": f"Restaurant has been preparing for {prep_elapsed:.1f} min (estimate: {order.estimated_prep_minutes} min).",
            }
        return {
            "classification": DelayReason.UNKNOWN.value,
            "is_currently_delayed": False,
            "evidence": f"Order is within restaurant preparation estimate ({prep_elapsed:.1f} / {order.estimated_prep_minutes} min).",
        }
    if order.status == OrderStatus.READY and order.assigned_rider_id is None:
        wait_min = ((now - ensure_utc(order.ready_at)).total_seconds() / 60.0) if order.ready_at else 0.0
        expired_count = sum(1 for o in order.offers if o.status == OfferStatus.EXPIRED)
        rejected_count = sum(1 for o in order.offers if o.status == OfferStatus.REJECTED)
        if not order.offers or order.delay_reason == DelayReason.RIDER_UNAVAILABLE:
            return {
                "classification": DelayReason.RIDER_UNAVAILABLE.value,
                "is_currently_delayed": wait_min > 2,
                "evidence": f"Order has been READY for {wait_min:.1f} min with no rider available ({len(order.offers)} offers sent).",
            }
        return {
            "classification": DelayReason.RIDER_ASSIGNMENT_DELAY.value,
            "is_currently_delayed": wait_min > 2,
            "evidence": f"Order has been READY for {wait_min:.1f} min awaiting rider acceptance ({expired_count} expired, {rejected_count} rejected).",
        }
    if order.status == OrderStatus.PICKED_UP and order.picked_up_at:
        transit_min = (now - ensure_utc(order.picked_up_at)).total_seconds() / 60.0
        rider = order.assigned_rider
        if rider and rider.last_seen_at and (now - ensure_utc(rider.last_seen_at)).total_seconds() > 60:
            age_s = int((now - ensure_utc(rider.last_seen_at)).total_seconds())
            return {
                "classification": "RIDER_GPS_STALE",
                "is_currently_delayed": True,
                "evidence": f"No fresh GPS ping received from the rider for {age_s} seconds.",
            }
        eta = calculate_order_eta(order, rider)
        if transit_min > 35:
            return {
                "classification": DelayReason.TRAFFIC_OR_ROUTE_DELAY.value,
                "is_currently_delayed": True,
                "evidence": f"Order has been in transit for {transit_min:.1f} min (approx. remaining ETA: {eta.get('eta_minutes')} min).",
            }
        return {
            "classification": DelayReason.UNKNOWN.value,
            "is_currently_delayed": False,
            "evidence": f"Order is in transit ({transit_min:.1f} min elapsed; approx. remaining ETA: {eta.get('eta_minutes')} min).",
        }
    return {
        "classification": DelayReason.UNKNOWN.value,
        "is_currently_delayed": False,
        "evidence": f"Current status is {order.status.value}; payment confirmed and awaiting restaurant confirmation.",
    }


# ==============================================================================
# Strict RBAC Tool Dispatch Registry: (handler, allowed_roles)
# ==============================================================================

_ALL_ROLES = {UserRole.CUSTOMER, UserRole.RESTAURANT, UserRole.RIDER, UserRole.ADMIN}

TOOL_REGISTRY: dict[str, tuple[Any, set[UserRole]]] = {
    # Shared order tools (ownership enforced inside _load_authorized_order)
    "get_customer_orders": (tool_get_customer_orders, _ALL_ROLES),
    "get_my_orders": (tool_get_customer_orders, _ALL_ROLES),
    "get_order_details": (tool_get_order_details, _ALL_ROLES),
    "get_order_status": (tool_get_order_status, _ALL_ROLES),
    "get_restaurant_status": (tool_get_restaurant_status, _ALL_ROLES),
    "get_rider_assignment": (tool_get_rider_assignment, _ALL_ROLES),
    "get_assigned_rider": (tool_get_rider_assignment, _ALL_ROLES),
    "get_rider_location": (tool_get_rider_location, _ALL_ROLES),
    "get_live_rider_location": (tool_get_rider_location, _ALL_ROLES),
    "get_order_eta": (tool_get_order_eta, _ALL_ROLES),
    "calculate_delivery_eta": (tool_get_order_eta, _ALL_ROLES),
    "get_payment_status": (tool_get_payment_status, _ALL_ROLES),
    "check_cancellation_eligibility": (tool_check_cancellation_eligibility, {UserRole.CUSTOMER, UserRole.ADMIN}),
    "get_delivery_timeline": (tool_get_delivery_timeline, _ALL_ROLES),
    "classify_delivery_delay": (tool_classify_delivery_delay, _ALL_ROLES),
    "get_order_delay_reason": (tool_classify_delivery_delay, _ALL_ROLES),
    "get_order_items": (tool_get_order_items, _ALL_ROLES),
    # Customer discovery
    "get_available_restaurants": (tool_get_available_restaurants, {UserRole.CUSTOMER, UserRole.ADMIN}),
    "search_restaurants": (tool_search_restaurants, {UserRole.CUSTOMER, UserRole.ADMIN}),
    "get_restaurant_details": (tool_get_restaurant_details, {UserRole.CUSTOMER, UserRole.RESTAURANT, UserRole.ADMIN}),
    "get_restaurant_menu": (tool_get_restaurant_menu, {UserRole.CUSTOMER, UserRole.RESTAURANT, UserRole.ADMIN}),
    "search_menu_items": (tool_search_menu_items, {UserRole.CUSTOMER, UserRole.ADMIN}),
    "get_delivery_address": (tool_get_delivery_address, {UserRole.CUSTOMER, UserRole.ADMIN}),
    "get_support_history": (tool_get_support_history, _ALL_ROLES),
    # Restaurant tools
    "get_restaurant_orders": (tool_get_restaurant_orders, {UserRole.RESTAURANT, UserRole.ADMIN}),
    "get_restaurant_order_details": (tool_get_order_details, {UserRole.RESTAURANT, UserRole.ADMIN}),
    "get_pending_orders": (tool_get_pending_orders, {UserRole.RESTAURANT, UserRole.ADMIN}),
    "get_preparing_orders": (tool_get_preparing_orders, {UserRole.RESTAURANT, UserRole.ADMIN}),
    "get_ready_orders": (tool_get_ready_orders, {UserRole.RESTAURANT, UserRole.ADMIN}),
    "get_order_customer_details": (tool_get_order_customer_details, {UserRole.RESTAURANT, UserRole.RIDER, UserRole.ADMIN}),
    "get_restaurant_analytics": (tool_get_restaurant_analytics, {UserRole.RESTAURANT, UserRole.ADMIN}),
    "get_restaurant_revenue": (tool_get_restaurant_analytics, {UserRole.RESTAURANT, UserRole.ADMIN}),
    "get_preparation_delays": (tool_get_preparation_delays, {UserRole.RESTAURANT, UserRole.ADMIN}),
    # Rider tools
    "get_my_active_deliveries": (tool_get_my_active_deliveries, {UserRole.RIDER}),
    "get_delivery_details": (tool_get_order_details, {UserRole.RIDER, UserRole.ADMIN}),
    "get_customer_delivery_address": (tool_get_order_customer_details, {UserRole.RIDER, UserRole.ADMIN}),
    "get_restaurant_pickup_location": (tool_get_navigation_details, {UserRole.RIDER}),
    "get_my_current_location": (tool_get_my_rider_status, {UserRole.RIDER}),
    "get_my_availability": (tool_get_my_rider_status, {UserRole.RIDER}),
    "get_my_capacity": (tool_get_my_rider_status, {UserRole.RIDER}),
    "get_my_earnings": (tool_get_my_delivery_history, {UserRole.RIDER}),
    "get_my_delivery_history": (tool_get_my_delivery_history, {UserRole.RIDER}),
    "get_navigation_details": (tool_get_navigation_details, {UserRole.RIDER}),
    "get_delivery_issues": (tool_get_delivery_issues, {UserRole.RIDER}),
    # Admin tools (strictly ADMIN only)
    "get_platform_overview": (tool_get_platform_overview, {UserRole.ADMIN}),
    "get_all_orders": (tool_get_all_orders, {UserRole.ADMIN}),
    "get_active_riders": (tool_get_active_riders, {UserRole.ADMIN}),
    "get_restaurant_performance": (tool_get_restaurant_performance, {UserRole.ADMIN}),
    "get_platform_revenue": (tool_get_platform_overview, {UserRole.ADMIN}),
    "get_dispatch_metrics": (tool_get_dispatch_metrics, {UserRole.ADMIN}),
    "get_delayed_orders": (lambda db, a, u: tool_get_delayed_or_unassigned(db, mode="delayed", user=u), {UserRole.ADMIN}),
    "get_unassigned_orders": (lambda db, a, u: tool_get_delayed_or_unassigned(db, mode="unassigned", user=u), {UserRole.ADMIN}),
    "get_payment_failures": (tool_get_payment_failures, {UserRole.ADMIN}),
    "get_support_issues": (tool_get_support_issues, {UserRole.ADMIN}),
    "get_system_health": (tool_get_system_health, {UserRole.ADMIN}),
}


async def execute_tool(
    db: AsyncSession,
    tool_name: str,
    arguments: dict[str, Any],
    user: User,
) -> dict[str, Any]:
    entry = TOOL_REGISTRY.get(tool_name)
    if entry is None:
        return {"error": f"Unknown tool: {tool_name}"}
    func, allowed_roles = entry
    if user.role not in allowed_roles:
        return {
            "error": f"Role {user.role.value} is not authorized to execute this action.",
            "code": "FORBIDDEN_TOOL",
        }
    try:
        return await func(db, arguments or {}, user)
    except AppError as exc:
        return {"error": exc.message, "code": exc.code}
