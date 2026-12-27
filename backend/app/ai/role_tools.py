from __future__ import annotations

import uuid
from datetime import timedelta
from decimal import Decimal
from typing import Any

from sqlalchemy import case, func, or_, select, text
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.core.config import settings
from app.core.exceptions import AppError
from app.core.redis import get_redis_client, ping_redis
from app.core.security import ensure_utc, utc_now
from app.models.entities import (
    Customer,
    MenuItem,
    Order,
    OrderItem,
    OutboxEvent,
    Payment,
    Restaurant,
    Rider,
    RiderOffer,
    SupportConversation,
    User,
)
from app.models.enums import (
    DelayReason,
    OfferStatus,
    OrderStatus,
    PaymentStatus,
    UserRole,
)
from app.services.eta_service import estimate_travel_minutes, haversine_km
from app.services.order_service import check_order_access


def _require_role(user: User, *allowed: UserRole) -> None:
    if user.role not in allowed:
        raise AppError(
            code="FORBIDDEN_TOOL",
            message=f"Role {user.role.value} is not authorized to use this assistant tool.",
            status_code=403,
        )


def _require_uuid(raw: Any, label: str = "order_id") -> uuid.UUID:
    if not raw:
        raise AppError(code="INVALID_ID", message=f"Missing required argument: {label}", status_code=400)
    try:
        return uuid.UUID(str(raw))
    except ValueError:
        raise AppError(code="INVALID_ID", message=f"Invalid {label} format", status_code=400)


# ==============================================================================
# CUSTOMER — Discovery, Menu, Address, Support History
# ==============================================================================

async def tool_get_available_restaurants(db: AsyncSession, args: dict[str, Any], user: User) -> dict[str, Any]:
    _require_role(user, UserRole.CUSTOMER, UserRole.ADMIN)
    open_only = bool(args.get("open_only", True))
    limit = min(max(int(args.get("limit", 10)), 1), 20)
    stmt = select(Restaurant).where(Restaurant.is_approved.is_(True))
    if open_only:
        stmt = stmt.where(Restaurant.is_open.is_(True))
    stmt = stmt.order_by(Restaurant.rating.desc(), Restaurant.name.asc()).limit(limit)
    rows = (await db.execute(stmt)).scalars().all()
    return {
        "count": len(rows),
        "restaurants": [
            {
                "restaurant_id": str(r.id),
                "name": r.name,
                "cuisine_type": r.cuisine_type,
                "rating": str(r.rating),
                "avg_prep_minutes": r.avg_prep_minutes,
                "delivery_fee": str(r.delivery_fee),
                "is_open": r.is_open,
                "address": r.address,
            }
            for r in rows
        ],
    }


async def tool_search_restaurants(db: AsyncSession, args: dict[str, Any], user: User) -> dict[str, Any]:
    _require_role(user, UserRole.CUSTOMER, UserRole.ADMIN)
    query = str(args.get("query") or "").strip()
    max_price = args.get("max_price")
    veg_only = bool(args.get("veg_only", False))
    stmt = select(Restaurant).options(selectinload(Restaurant.menu_items)).where(Restaurant.is_approved.is_(True))
    if query:
        pat = f"%{query}%"
        item_exists = (
            select(MenuItem.id)
            .where(
                MenuItem.restaurant_id == Restaurant.id,
                or_(MenuItem.name.ilike(pat), MenuItem.description.ilike(pat)),
            )
            .exists()
        )
        stmt = stmt.where(
            or_(
                Restaurant.name.ilike(pat),
                Restaurant.cuisine_type.ilike(pat),
                Restaurant.description.ilike(pat),
                item_exists,
            )
        )
    if veg_only:
        stmt = stmt.where(
            select(MenuItem.id)
            .where(MenuItem.restaurant_id == Restaurant.id, MenuItem.is_veg.is_(True), MenuItem.is_available.is_(True))
            .exists()
        )
    if max_price is not None:
        mp = Decimal(str(max_price))
        stmt = stmt.where(
            select(MenuItem.id)
            .where(MenuItem.restaurant_id == Restaurant.id, MenuItem.is_available.is_(True), MenuItem.price <= mp)
            .exists()
        )
    rows = (await db.execute(stmt.order_by(Restaurant.rating.desc()).limit(10))).scalars().all()
    q_low = query.lower()
    results = []
    for r in rows:
        matches = [
            {"name": m.name, "price": str(m.price), "is_veg": m.is_veg}
            for m in r.menu_items
            if m.is_available
            and (not q_low or q_low in m.name.lower() or (m.description and q_low in m.description.lower()))
            and (max_price is None or m.price <= Decimal(str(max_price)))
            and (not veg_only or m.is_veg)
        ][:4]
        results.append(
            {
                "restaurant_id": str(r.id),
                "name": r.name,
                "cuisine_type": r.cuisine_type,
                "rating": str(r.rating),
                "is_open": r.is_open,
                "avg_prep_minutes": r.avg_prep_minutes,
                "delivery_fee": str(r.delivery_fee),
                "matching_items": matches,
            }
        )
    return {"query": query, "count": len(results), "restaurants": results}


async def tool_get_restaurant_details(db: AsyncSession, args: dict[str, Any], user: User) -> dict[str, Any]:
    _require_role(user, UserRole.CUSTOMER, UserRole.RESTAURANT, UserRole.ADMIN)
    rest_id_raw = args.get("restaurant_id")
    order_id_raw = args.get("order_id")
    rest: Restaurant | None = None
    if rest_id_raw:
        rid = _require_uuid(rest_id_raw, "restaurant_id")
        rest = (await db.execute(select(Restaurant).where(Restaurant.id == rid))).scalar_one_or_none()
    elif order_id_raw:
        oid = _require_uuid(order_id_raw, "order_id")
        ord_row = (
            await db.execute(select(Order).options(selectinload(Order.restaurant)).where(Order.id == oid))
        ).scalar_one_or_none()
        if ord_row:
            check_order_access(ord_row, user)
            rest = ord_row.restaurant
    elif user.role == UserRole.RESTAURANT and user.restaurant_profile:
        rest = (
            await db.execute(select(Restaurant).where(Restaurant.id == user.restaurant_profile.id))
        ).scalar_one_or_none()
    if not rest:
        return {"error": "Restaurant not found"}
    return {
        "restaurant_id": str(rest.id),
        "name": rest.name,
        "cuisine_type": rest.cuisine_type,
        "description": rest.description,
        "address": rest.address,
        "rating": str(rest.rating),
        "avg_prep_minutes": rest.avg_prep_minutes,
        "delivery_fee": str(rest.delivery_fee),
        "is_open": rest.is_open,
    }


async def tool_get_restaurant_menu(db: AsyncSession, args: dict[str, Any], user: User) -> dict[str, Any]:
    _require_role(user, UserRole.CUSTOMER, UserRole.RESTAURANT, UserRole.ADMIN)
    if args.get("restaurant_id"):
        rid = _require_uuid(args["restaurant_id"], "restaurant_id")
    elif user.role == UserRole.RESTAURANT and user.restaurant_profile:
        rid = user.restaurant_profile.id
    else:
        return {"error": "Missing required argument: restaurant_id"}
    rest = (
        await db.execute(select(Restaurant).options(selectinload(Restaurant.menu_items)).where(Restaurant.id == rid))
    ).scalar_one_or_none()
    if not rest:
        return {"error": "Restaurant not found"}
    items = [
        {
            "item_id": str(m.id),
            "name": m.name,
            "price": str(m.price),
            "is_veg": m.is_veg,
            "is_available": m.is_available,
            "prep_minutes": m.prep_minutes,
            "description": m.description,
        }
        for m in rest.menu_items
    ]
    return {"restaurant_id": str(rest.id), "restaurant_name": rest.name, "count": len(items), "items": items[:40]}


async def tool_search_menu_items(db: AsyncSession, args: dict[str, Any], user: User) -> dict[str, Any]:
    _require_role(user, UserRole.CUSTOMER, UserRole.ADMIN)
    query = str(args.get("query") or "").strip()
    max_price = args.get("max_price")
    veg_only = bool(args.get("veg_only", False))
    stmt = (
        select(MenuItem, Restaurant)
        .join(Restaurant, MenuItem.restaurant_id == Restaurant.id)
        .where(Restaurant.is_approved.is_(True), MenuItem.is_available.is_(True))
    )
    if query:
        pat = f"%{query}%"
        stmt = stmt.where(
            or_(MenuItem.name.ilike(pat), MenuItem.description.ilike(pat), Restaurant.cuisine_type.ilike(pat))
        )
    if max_price is not None:
        stmt = stmt.where(MenuItem.price <= Decimal(str(max_price)))
    if veg_only:
        stmt = stmt.where(MenuItem.is_veg.is_(True))
    rows = (await db.execute(stmt.order_by(MenuItem.price.asc()).limit(15))).all()
    return {
        "query": query,
        "max_price": str(max_price) if max_price is not None else None,
        "count": len(rows),
        "items": [
            {
                "item_id": str(m.id),
                "name": m.name,
                "price": str(m.price),
                "is_veg": m.is_veg,
                "restaurant_id": str(r.id),
                "restaurant_name": r.name,
                "restaurant_open": r.is_open,
                "delivery_fee": str(r.delivery_fee),
            }
            for m, r in rows
        ],
    }


async def tool_get_delivery_address(db: AsyncSession, args: dict[str, Any], user: User) -> dict[str, Any]:
    _require_role(user, UserRole.CUSTOMER, UserRole.ADMIN)
    if not user.customer_profile:
        return {"error": "No customer profile found."}
    c = (await db.execute(select(Customer).where(Customer.id == user.customer_profile.id))).scalar_one_or_none()
    if not c:
        return {"error": "Customer profile unavailable."}
    return {
        "default_address": c.default_address,
        "default_lat": c.default_lat,
        "default_lng": c.default_lng,
    }


async def tool_get_support_history(db: AsyncSession, _args: dict[str, Any], user: User) -> dict[str, Any]:
    rows = (
        await db.execute(
            select(SupportConversation)
            .where(SupportConversation.user_id == user.id)
            .order_by(SupportConversation.updated_at.desc())
            .limit(10)
        )
    ).scalars().all()
    return {
        "count": len(rows),
        "conversations": [
            {
                "conversation_id": str(c.id),
                "title": c.title,
                "order_id": str(c.order_id) if c.order_id else None,
                "updated_at": c.updated_at.isoformat(),
            }
            for c in rows
        ],
    }


# ==============================================================================
# RESTAURANT — Orders, Analytics, Revenue, Delays, Rider, Menu
# ==============================================================================

async def _get_my_restaurant_id(user: User) -> uuid.UUID:
    _require_role(user, UserRole.RESTAURANT, UserRole.ADMIN)
    if user.role == UserRole.RESTAURANT:
        if not user.restaurant_profile:
            raise AppError(code="NOT_FOUND", message="Restaurant profile not found", status_code=404)
        return user.restaurant_profile.id
    raise AppError(code="MISSING_CONTEXT", message="Restaurant context required", status_code=400)


async def _list_restaurant_orders_by_status(
    db: AsyncSession, user: User, status_filter: OrderStatus | None = None, limit: int = 20
) -> dict[str, Any]:
    _require_role(user, UserRole.RESTAURANT, UserRole.ADMIN)
    stmt = (
        select(Order)
        .options(selectinload(Order.items), selectinload(Order.assigned_rider).selectinload(Rider.user))
        .order_by(Order.created_at.desc())
        .limit(min(max(limit, 1), 50))
    )
    if user.role == UserRole.RESTAURANT:
        rid = await _get_my_restaurant_id(user)
        stmt = stmt.where(Order.restaurant_id == rid)
    if status_filter is not None:
        stmt = stmt.where(Order.status == status_filter)
    rows = (await db.execute(stmt)).scalars().all()
    return {
        "status_filter": status_filter.value if status_filter else "ALL",
        "count": len(rows),
        "orders": [
            {
                "order_id": str(o.id),
                "order_number": o.order_number,
                "status": o.status.value,
                "payment_status": o.payment_status.value,
                "total": str(o.total),
                "items_summary": ", ".join(f"{i.quantity}x {i.item_name_snapshot}" for i in o.items),
                "assigned_rider": (
                    o.assigned_rider.user.full_name
                    if o.assigned_rider and getattr(o.assigned_rider, "user", None)
                    else None
                ),
                "created_at": o.created_at.isoformat(),
                "accepted_at": o.accepted_at.isoformat() if o.accepted_at else None,
                "ready_at": o.ready_at.isoformat() if o.ready_at else None,
            }
            for o in rows
        ],
    }


async def tool_get_restaurant_orders(db: AsyncSession, args: dict[str, Any], user: User) -> dict[str, Any]:
    st_raw = str(args.get("status") or "").strip().upper()
    st = OrderStatus(st_raw) if st_raw in OrderStatus._value2member_map_ else None
    return await _list_restaurant_orders_by_status(db, user, st, int(args.get("limit", 20)))


async def tool_get_pending_orders(db: AsyncSession, _args: dict[str, Any], user: User) -> dict[str, Any]:
    return await _list_restaurant_orders_by_status(db, user, OrderStatus.PLACED, 20)


async def tool_get_preparing_orders(db: AsyncSession, _args: dict[str, Any], user: User) -> dict[str, Any]:
    return await _list_restaurant_orders_by_status(db, user, OrderStatus.ACCEPTED, 20)


async def tool_get_ready_orders(db: AsyncSession, _args: dict[str, Any], user: User) -> dict[str, Any]:
    return await _list_restaurant_orders_by_status(db, user, OrderStatus.READY, 20)


async def tool_get_order_items(db: AsyncSession, args: dict[str, Any], user: User) -> dict[str, Any]:
    _require_role(user, UserRole.CUSTOMER, UserRole.RESTAURANT, UserRole.RIDER, UserRole.ADMIN)
    oid = _require_uuid(args.get("order_id"))
    order = (
        await db.execute(select(Order).options(selectinload(Order.items)).where(Order.id == oid))
    ).scalar_one_or_none()
    if not order:
        return {"error": "Order not found"}
    check_order_access(order, user)
    return {
        "order_id": str(order.id),
        "order_number": order.order_number,
        "items": [
            {"name": i.item_name_snapshot, "qty": i.quantity, "unit_price": str(i.unit_price_snapshot), "line_total": str(i.line_total)}
            for i in order.items
        ],
    }


async def tool_get_order_customer_details(db: AsyncSession, args: dict[str, Any], user: User) -> dict[str, Any]:
    _require_role(user, UserRole.RESTAURANT, UserRole.RIDER, UserRole.ADMIN)
    oid = _require_uuid(args.get("order_id"))
    order = (
        await db.execute(
            select(Order).options(selectinload(Order.customer).selectinload(Customer.user)).where(Order.id == oid)
        )
    ).scalar_one_or_none()
    if not order:
        return {"error": "Order not found"}
    check_order_access(order, user)
    cust_user = order.customer.user if order.customer else None
    return {
        "order_id": str(order.id),
        "order_number": order.order_number,
        "customer_name": cust_user.full_name if cust_user else "Customer",
        "delivery_address": order.delivery_address,
        "special_instructions": order.special_instructions,
    }


async def tool_get_restaurant_analytics(db: AsyncSession, args: dict[str, Any], user: User) -> dict[str, Any]:
    _require_role(user, UserRole.RESTAURANT, UserRole.ADMIN)
    days = min(max(int(args.get("days", 30)), 1), 90)
    cutoff = utc_now() - timedelta(days=days)
    conds = [Order.created_at >= cutoff]
    if user.role == UserRole.RESTAURANT:
        conds.append(Order.restaurant_id == await _get_my_restaurant_id(user))

    kpi = (
        await db.execute(
            select(
                func.count(Order.id).label("total"),
                func.count(Order.id).filter(Order.status == OrderStatus.PLACED).label("pending"),
                func.count(Order.id).filter(Order.status == OrderStatus.ACCEPTED).label("preparing"),
                func.count(Order.id).filter(Order.status == OrderStatus.READY).label("ready"),
                func.count(Order.id).filter(Order.status == OrderStatus.DELIVERED).label("delivered"),
                func.count(Order.id).filter(Order.status == OrderStatus.CANCELLED).label("cancelled"),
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
                ).label("revenue"),
            ).where(*conds)
        )
    ).one()

    top_stmt = (
        select(
            OrderItem.item_name_snapshot.label("name"),
            func.sum(OrderItem.quantity).label("qty"),
            func.sum(OrderItem.line_total).label("rev"),
        )
        .join(Order, OrderItem.order_id == Order.id)
        .where(*conds, Order.payment_status == PaymentStatus.SUCCEEDED, Order.status != OrderStatus.CANCELLED)
        .group_by(OrderItem.item_name_snapshot)
        .order_by(func.sum(OrderItem.quantity).desc())
        .limit(5)
    )
    top_rows = (await db.execute(top_stmt)).all()
    return {
        "days": days,
        "total_orders": int(kpi.total or 0),
        "pending_orders": int(kpi.pending or 0),
        "preparing_orders": int(kpi.preparing or 0),
        "ready_orders": int(kpi.ready or 0),
        "delivered_orders": int(kpi.delivered or 0),
        "cancelled_orders": int(kpi.cancelled or 0),
        "paid_revenue": str(Decimal(str(kpi.revenue or "0.00")).quantize(Decimal("0.01"))),
        "top_items": [
            {"name": r.name, "quantity_sold": int(r.qty or 0), "revenue": str(Decimal(str(r.rev or "0.00")).quantize(Decimal("0.01")))}
            for r in top_rows
        ],
    }


async def tool_get_preparation_delays(db: AsyncSession, _args: dict[str, Any], user: User) -> dict[str, Any]:
    _require_role(user, UserRole.RESTAURANT, UserRole.ADMIN)
    now = utc_now()
    stmt = select(Order).where(Order.status == OrderStatus.ACCEPTED).order_by(Order.accepted_at.asc()).limit(30)
    if user.role == UserRole.RESTAURANT:
        stmt = stmt.where(Order.restaurant_id == await _get_my_restaurant_id(user))
    rows = (await db.execute(stmt)).scalars().all()
    delayed = []
    for o in rows:
        if not o.accepted_at:
            continue
        elapsed = (now - ensure_utc(o.accepted_at)).total_seconds() / 60.0
        if elapsed > o.estimated_prep_minutes:
            delayed.append(
                {
                    "order_id": str(o.id),
                    "order_number": o.order_number,
                    "elapsed_minutes": round(elapsed, 1),
                    "estimated_prep_minutes": o.estimated_prep_minutes,
                    "overdue_minutes": round(elapsed - o.estimated_prep_minutes, 1),
                }
            )
    return {"preparing_total": len(rows), "delayed_count": len(delayed), "delayed_orders": delayed}


# ==============================================================================
# RIDER — Active Deliveries, Pickup/Drop, GPS, Capacity, Earnings, History
# ==============================================================================

async def _get_my_rider(db: AsyncSession, user: User) -> Rider:
    _require_role(user, UserRole.RIDER)
    if not user.rider_profile:
        raise AppError(code="NOT_FOUND", message="Rider profile not found", status_code=404)
    return (await db.execute(select(Rider).where(Rider.id == user.rider_profile.id))).scalar_one()


async def tool_get_my_active_deliveries(db: AsyncSession, _args: dict[str, Any], user: User) -> dict[str, Any]:
    rider = await _get_my_rider(db, user)
    rows = (
        await db.execute(
            select(Order)
            .options(selectinload(Order.restaurant))
            .where(
                Order.assigned_rider_id == rider.id,
                Order.status.in_([OrderStatus.READY, OrderStatus.PICKED_UP]),
            )
            .order_by(Order.assigned_at.desc())
        )
    ).scalars().all()
    return {
        "count": len(rows),
        "deliveries": [
            {
                "order_id": str(o.id),
                "order_number": o.order_number,
                "status": o.status.value,
                "restaurant_name": o.restaurant.name if o.restaurant else "Restaurant",
                "pickup_address": o.pickup_address,
                "delivery_address": o.delivery_address,
                "order_total": str(o.total),
                "payout_estimate": str(max(o.delivery_fee, Decimal("25.00"))),
            }
            for o in rows
        ],
    }


async def tool_get_my_rider_status(db: AsyncSession, _args: dict[str, Any], user: User) -> dict[str, Any]:
    rider = await _get_my_rider(db, user)
    age_s = None
    if rider.last_seen_at:
        age_s = max(0, int((utc_now() - ensure_utc(rider.last_seen_at)).total_seconds()))
    return {
        "rider_id": str(rider.id),
        "is_online": rider.is_online,
        "is_available": rider.is_available,
        "vehicle_type": rider.vehicle_type,
        "vehicle_number": rider.vehicle_number,
        "capacity": rider.capacity,
        "active_orders_count": rider.active_orders_count,
        "reserved_capacity_count": rider.reserved_capacity_count,
        "remaining_capacity": rider.remaining_capacity,
        "current_lat": rider.current_lat,
        "current_lng": rider.current_lng,
        "last_seen_age_seconds": age_s,
        "total_deliveries": rider.total_deliveries,
        "total_earnings": str(rider.total_earnings),
    }


async def tool_get_my_delivery_history(db: AsyncSession, _args: dict[str, Any], user: User) -> dict[str, Any]:
    rider = await _get_my_rider(db, user)
    rows = (
        await db.execute(
            select(Order)
            .options(selectinload(Order.restaurant))
            .where(Order.assigned_rider_id == rider.id, Order.status == OrderStatus.DELIVERED)
            .order_by(Order.delivered_at.desc())
            .limit(15)
        )
    ).scalars().all()
    return {
        "total_deliveries": rider.total_deliveries,
        "total_earnings": str(rider.total_earnings),
        "recent": [
            {
                "order_number": o.order_number,
                "restaurant_name": o.restaurant.name if o.restaurant else "Restaurant",
                "payout": str(max(o.delivery_fee, Decimal("25.00"))),
                "delivered_at": o.delivered_at.isoformat() if o.delivered_at else None,
            }
            for o in rows
        ],
    }


async def tool_get_navigation_details(db: AsyncSession, args: dict[str, Any], user: User) -> dict[str, Any]:
    rider = await _get_my_rider(db, user)
    oid = _require_uuid(args.get("order_id"))
    order = (
        await db.execute(select(Order).options(selectinload(Order.restaurant)).where(Order.id == oid))
    ).scalar_one_or_none()
    if not order:
        return {"error": "Order not found"}
    check_order_access(order, user)
    target_lat = order.pickup_lat if order.status == OrderStatus.READY else order.delivery_lat
    target_lng = order.pickup_lng if order.status == OrderStatus.READY else order.delivery_lng
    target_label = order.pickup_address if order.status == OrderStatus.READY else order.delivery_address
    dist_km = None
    eta_min = None
    if rider.current_lat is not None and rider.current_lng is not None:
        dist_km = round(haversine_km(rider.current_lat, rider.current_lng, target_lat, target_lng), 2)
        road_km, eta_min = estimate_travel_minutes(
            rider.current_lat,
            rider.current_lng,
            target_lat,
            target_lng,
        )
        dist_km = round(road_km, 2)
    return {
        "order_id": str(order.id),
        "order_number": order.order_number,
        "status": order.status.value,
        "next_stop": "PICKUP" if order.status == OrderStatus.READY else "CUSTOMER_DROP",
        "destination_address": target_label,
        "destination_lat": target_lat,
        "destination_lng": target_lng,
        "pickup_address": order.pickup_address,
        "delivery_address": order.delivery_address,
        "distance_km": dist_km,
        "distance_meters": int(round(dist_km * 1000)) if dist_km is not None else None,
        "delivery_confirm_radius_m": settings.DELIVERY_CONFIRM_RADIUS_METERS,
        "within_confirm_radius": (dist_km is not None and dist_km * 1000 <= settings.DELIVERY_CONFIRM_RADIUS_METERS),
        "eta_minutes": eta_min,
    }


async def tool_get_delivery_issues(db: AsyncSession, _args: dict[str, Any], user: User) -> dict[str, Any]:
    rider = await _get_my_rider(db, user)
    now = utc_now()
    stale_gps = bool(rider.last_seen_at and (now - ensure_utc(rider.last_seen_at)).total_seconds() > 60)
    expired_offers = int(
        (
            await db.execute(
                select(func.count(RiderOffer.id)).where(
                    RiderOffer.rider_id == rider.id, RiderOffer.status == OfferStatus.EXPIRED
                )
            )
        ).scalar()
        or 0
    )
    issues = []
    if not rider.is_online:
        issues.append("You are currently offline. Toggle Go Online to receive new offers.")
    if stale_gps:
        issues.append("Your last GPS ping is older than 60 seconds.")
    if rider.remaining_capacity <= 0:
        issues.append("Your carrying capacity is currently full.")
    return {
        "issues_found": len(issues),
        "issues": issues,
        "expired_offers_count": expired_offers,
        "remaining_capacity": rider.remaining_capacity,
    }


# ==============================================================================
# ADMIN — SQL-Aggregated Platform Intelligence
# ==============================================================================

async def tool_get_platform_overview(db: AsyncSession, args: dict[str, Any], user: User) -> dict[str, Any]:
    _require_role(user, UserRole.ADMIN)
    days = min(max(int(args.get("days", 30)), 1), 365)
    cutoff = utc_now() - timedelta(days=days)
    kpi = (
        await db.execute(
            select(
                func.count(Order.id).label("total"),
                func.count(Order.id).filter(Order.status == OrderStatus.DELIVERED).label("delivered"),
                func.count(Order.id).filter(Order.status == OrderStatus.CANCELLED).label("cancelled"),
                func.count(Order.id).filter(Order.delay_reason != DelayReason.NONE).label("delayed"),
                func.count(Order.id)
                .filter(Order.status == OrderStatus.READY, Order.assigned_rider_id.is_(None), Order.payment_status == PaymentStatus.SUCCEEDED)
                .label("unassigned_ready"),
                func.coalesce(
                    func.sum(
                        case(
                            ((Order.payment_status == PaymentStatus.SUCCEEDED) & (Order.status != OrderStatus.CANCELLED), Order.total),
                            else_=Decimal("0.00"),
                        )
                    ),
                    Decimal("0.00"),
                ).label("revenue"),
            ).where(Order.created_at >= cutoff)
        )
    ).one()
    rkpi = (
        await db.execute(
            select(
                func.count(Rider.id).label("total_riders"),
                func.count(Rider.id).filter(Rider.is_online.is_(True)).label("online_riders"),
                func.count(Rider.id)
                .filter(Rider.is_online.is_(True), (Rider.active_orders_count + Rider.reserved_capacity_count) < Rider.capacity)
                .label("avail_riders"),
            )
        )
    ).one()
    return {
        "days": days,
        "total_orders": int(kpi.total or 0),
        "active_orders": max(0, int(kpi.total or 0) - int(kpi.delivered or 0) - int(kpi.cancelled or 0)),
        "delivered_orders": int(kpi.delivered or 0),
        "cancelled_orders": int(kpi.cancelled or 0),
        "delayed_orders": int(kpi.delayed or 0),
        "unassigned_ready_orders": int(kpi.unassigned_ready or 0),
        "paid_revenue": str(Decimal(str(kpi.revenue or "0.00")).quantize(Decimal("0.01"))),
        "total_riders": int(rkpi.total_riders or 0),
        "online_riders": int(rkpi.online_riders or 0),
        "available_riders": int(rkpi.avail_riders or 0),
    }


async def tool_get_all_orders(db: AsyncSession, args: dict[str, Any], user: User) -> dict[str, Any]:
    _require_role(user, UserRole.ADMIN)
    st_raw = str(args.get("status") or "").strip().upper()
    limit = min(max(int(args.get("limit", 15)), 1), 50)
    stmt = select(Order).options(selectinload(Order.restaurant)).order_by(Order.created_at.desc()).limit(limit)
    if st_raw in OrderStatus._value2member_map_:
        stmt = stmt.where(Order.status == OrderStatus(st_raw))
    rows = (await db.execute(stmt)).scalars().all()
    return {
        "count": len(rows),
        "orders": [
            {
                "order_id": str(o.id),
                "order_number": o.order_number,
                "restaurant": o.restaurant.name if o.restaurant else None,
                "status": o.status.value,
                "payment_status": o.payment_status.value,
                "total": str(o.total),
                "delay_reason": o.delay_reason.value,
                "assigned_rider_id": str(o.assigned_rider_id) if o.assigned_rider_id else None,
            }
            for o in rows
        ],
    }


async def tool_get_active_riders(db: AsyncSession, _args: dict[str, Any], user: User) -> dict[str, Any]:
    _require_role(user, UserRole.ADMIN)
    rows = (
        await db.execute(
            select(Rider).options(selectinload(Rider.user)).where(Rider.is_online.is_(True)).limit(30)
        )
    ).scalars().all()
    return {
        "online_count": len(rows),
        "riders": [
            {
                "rider_id": str(r.id),
                "name": r.user.full_name if r.user else "Rider",
                "vehicle_type": r.vehicle_type,
                "load": f"{r.active_orders_count}+{r.reserved_capacity_count}/{r.capacity}",
                "is_available": r.is_available,
            }
            for r in rows
        ],
    }


async def tool_get_restaurant_performance(db: AsyncSession, _args: dict[str, Any], user: User) -> dict[str, Any]:
    _require_role(user, UserRole.ADMIN)
    rows = (
        await db.execute(
            select(
                Restaurant.name,
                Restaurant.rating,
                func.count(Order.id).label("orders"),
                func.coalesce(
                    func.sum(
                        case(
                            ((Order.payment_status == PaymentStatus.SUCCEEDED) & (Order.status != OrderStatus.CANCELLED), Order.total),
                            else_=Decimal("0.00"),
                        )
                    ),
                    Decimal("0.00"),
                ).label("revenue"),
            )
            .outerjoin(Order, Order.restaurant_id == Restaurant.id)
            .group_by(Restaurant.id, Restaurant.name, Restaurant.rating)
            .order_by(func.count(Order.id).desc())
            .limit(10)
        )
    ).all()
    return {
        "restaurants": [
            {
                "name": name,
                "rating": str(rating),
                "orders": int(cnt or 0),
                "revenue": str(Decimal(str(rev or "0.00")).quantize(Decimal("0.01"))),
            }
            for name, rating, cnt, rev in rows
        ]
    }


async def tool_get_dispatch_metrics(db: AsyncSession, _args: dict[str, Any], user: User) -> dict[str, Any]:
    _require_role(user, UserRole.ADMIN)
    now = utc_now()
    offer_stats = (
        await db.execute(
            select(
                func.count(RiderOffer.id).label("total"),
                func.count(RiderOffer.id).filter(RiderOffer.status == OfferStatus.ACCEPTED).label("accepted"),
                func.count(RiderOffer.id).filter(RiderOffer.status == OfferStatus.EXPIRED).label("expired"),
                func.count(RiderOffer.id).filter(RiderOffer.status == OfferStatus.REJECTED).label("rejected"),
                func.count(RiderOffer.id)
                .filter(RiderOffer.status == OfferStatus.PENDING, RiderOffer.expires_at > now)
                .label("pending_live"),
            )
        )
    ).one()
    outbox_pending = int(
        (await db.execute(select(func.count(OutboxEvent.id)).where(OutboxEvent.status == "PENDING"))).scalar() or 0
    )
    outbox_failed = int(
        (await db.execute(select(func.count(OutboxEvent.id)).where(OutboxEvent.status == "FAILED"))).scalar() or 0
    )
    total = int(offer_stats.total or 0)
    accepted = int(offer_stats.accepted or 0)
    return {
        "total_offers": total,
        "accepted_offers": accepted,
        "expired_offers": int(offer_stats.expired or 0),
        "rejected_offers": int(offer_stats.rejected or 0),
        "pending_live_offers": int(offer_stats.pending_live or 0),
        "acceptance_rate_pct": round((accepted / total) * 100, 1) if total else None,
        "outbox_pending": outbox_pending,
        "outbox_failed": outbox_failed,
    }


async def tool_get_delayed_or_unassigned(db: AsyncSession, *, mode: str, user: User) -> dict[str, Any]:
    _require_role(user, UserRole.ADMIN)
    stmt = select(Order).options(selectinload(Order.restaurant)).order_by(Order.created_at.desc()).limit(20)
    if mode == "unassigned":
        stmt = stmt.where(
            Order.status == OrderStatus.READY,
            Order.payment_status == PaymentStatus.SUCCEEDED,
            Order.assigned_rider_id.is_(None),
        )
    else:
        stmt = stmt.where(Order.delay_reason != DelayReason.NONE)
    rows = (await db.execute(stmt)).scalars().all()
    return {
        "mode": mode,
        "count": len(rows),
        "orders": [
            {
                "order_number": o.order_number,
                "restaurant": o.restaurant.name if o.restaurant else None,
                "status": o.status.value,
                "delay_reason": o.delay_reason.value,
                "total": str(o.total),
            }
            for o in rows
        ],
    }


async def tool_get_payment_failures(db: AsyncSession, _args: dict[str, Any], user: User) -> dict[str, Any]:
    _require_role(user, UserRole.ADMIN)
    rows = (
        await db.execute(
            select(Payment).where(Payment.status == PaymentStatus.FAILED).order_by(Payment.created_at.desc()).limit(20)
        )
    ).scalars().all()
    total_failed = int(
        (await db.execute(select(func.count(Payment.id)).where(Payment.status == PaymentStatus.FAILED))).scalar() or 0
    )
    return {
        "total_failed_payments": total_failed,
        "recent": [
            {"payment_id": str(p.id), "order_id": str(p.order_id), "amount": str(p.amount), "provider": p.provider, "created_at": p.created_at.isoformat()}
            for p in rows
        ],
    }


async def tool_get_support_issues(db: AsyncSession, _args: dict[str, Any], user: User) -> dict[str, Any]:
    _require_role(user, UserRole.ADMIN)
    rows = (
        await db.execute(select(SupportConversation).order_by(SupportConversation.updated_at.desc()).limit(15))
    ).scalars().all()
    total_convs = int((await db.execute(select(func.count(SupportConversation.id)))).scalar() or 0)
    return {
        "total_conversations": total_convs,
        "recent": [
            {"title": c.title, "order_id": str(c.order_id) if c.order_id else None, "updated_at": c.updated_at.isoformat()}
            for c in rows
        ],
    }


async def tool_get_system_health(db: AsyncSession, _args: dict[str, Any], user: User) -> dict[str, Any]:
    _require_role(user, UserRole.ADMIN)
    pg_ok = False
    try:
        await db.execute(text("SELECT 1"))
        pg_ok = True
    except Exception:
        pass
    redis_ok = await ping_redis()
    celery_depth = None
    try:
        celery_depth = int(await get_redis_client().llen("celery"))
    except Exception:
        pass
    return {
        "postgresql": "up" if pg_ok else "down",
        "redis": "up" if redis_ok else "down",
        "celery_queue_depth": celery_depth,
        "ai_provider": settings.effective_ai_provider,
        "ai_model": settings.effective_ai_model,
        "ai_key_configured": settings.active_ai_key_configured,
        "eval_mode": settings.EVAL_MODE,
    }
