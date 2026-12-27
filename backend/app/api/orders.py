from __future__ import annotations

import asyncio
import json
import uuid

from fastapi import APIRouter, Depends, Header, Query, Request, status
from fastapi.responses import JSONResponse, StreamingResponse
from pydantic import BaseModel, Field
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.core.config import settings
from app.core.database import get_db
from app.core.deps import get_current_user, rate_limit
from app.core.exceptions import AppError
from app.core.redis import ORDER_CHANNEL_PREFIX, get_pubsub_redis_client
from app.core.security import utc_now
from app.models.entities import Order, OrderReview, Restaurant, Rider, User
from app.models.enums import OrderStatus, UserRole
from app.schemas.order import (
    OrderCreateRequest,
    OrderResponse,
    OrderStatusUpdateRequest,
)
from app.services.routing_service import fetch_route
from app.services.tracking_service import build_tracking_snapshot
from app.services.order_service import (
    check_order_access,
    create_order_idempotent,
    load_order_full,
    serialize_order,
)
from app.services.order_state_machine import transition_order_status
from app.workers.tasks import enqueue_dispatch_job

router = APIRouter(prefix="/api/orders", tags=["Orders"])


@router.post(
    "",
    response_model=OrderResponse,
    status_code=status.HTTP_201_CREATED,
    dependencies=[Depends(rate_limit("create_order", settings.RATE_LIMIT_ORDER_PER_MIN, key_by_user=True))],
)
async def create_order(
    payload: OrderCreateRequest,
    idempotency_key: str | None = Header(default=None, alias="Idempotency-Key"),
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> JSONResponse:
    if not idempotency_key or len(idempotency_key.strip()) < 4:
        raise AppError(
            code="MISSING_IDEMPOTENCY_KEY",
            message="Idempotency-Key header is required to create an order",
            status_code=status.HTTP_400_BAD_REQUEST,
        )

    body, replayed = await create_order_idempotent(
        db,
        user=current_user,
        payload=payload,
        idempotency_key=idempotency_key.strip(),
    )
    headers = {"X-Idempotency-Replayed": "true" if replayed else "false"}
    return JSONResponse(
        status_code=status.HTTP_200_OK if replayed else status.HTTP_201_CREATED,
        content=body,
        headers=headers,
    )


@router.get("", response_model=list[OrderResponse])
async def list_orders(
    status_filter: OrderStatus | None = Query(default=None, alias="status"),
    limit: int = Query(default=50, ge=1, le=200),
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> list[OrderResponse]:
    stmt = (
        select(Order)
        .options(
            selectinload(Order.items),
            selectinload(Order.events),
            selectinload(Order.restaurant),
            selectinload(Order.assigned_rider).selectinload(Rider.user),
        )
        .order_by(Order.created_at.desc())
        .limit(limit)
    )
    if current_user.role == UserRole.CUSTOMER:
        if not current_user.customer_profile:
            return []
        stmt = stmt.where(Order.customer_id == current_user.customer_profile.id)
    elif current_user.role == UserRole.RESTAURANT:
        if not current_user.restaurant_profile:
            return []
        stmt = stmt.where(Order.restaurant_id == current_user.restaurant_profile.id)
    elif current_user.role == UserRole.RIDER:
        if not current_user.rider_profile:
            return []
        stmt = stmt.where(Order.assigned_rider_id == current_user.rider_profile.id)
    # ADMIN sees all orders

    if status_filter is not None:
        stmt = stmt.where(Order.status == status_filter)

    rows = (await db.execute(stmt)).scalars().all()
    return [serialize_order(o) for o in rows]


@router.get("/{order_id}", response_model=OrderResponse)
async def get_order(
    order_id: uuid.UUID,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> OrderResponse:
    order = await load_order_full(db, order_id)
    if not order:
        raise AppError(code="ORDER_NOT_FOUND", message="Order not found", status_code=404)
    check_order_access(order, current_user)
    return serialize_order(order)


@router.post("/{order_id}/status", response_model=OrderResponse)
async def update_order_status(
    order_id: uuid.UUID,
    payload: OrderStatusUpdateRequest,
    request: Request,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> OrderResponse:
    _, should_dispatch = await transition_order_status(
        db,
        order_id=order_id,
        target_status=payload.status,
        actor=current_user,
        note=payload.note,
        estimated_prep_minutes=payload.estimated_prep_minutes,
        ip_address=request.client.host if request.client else None,
    )

    if should_dispatch:
        await enqueue_dispatch_job(order_id)
        # If manual restaurant mode + demo rider sim enabled, launch bike sim once order hits READY
        if settings.demo_rider_sim_active and not settings.demo_auto_accept_active:
            from app.services.demo_simulator_service import schedule_demo_order_lifecycle

            schedule_demo_order_lifecycle(order_id)

    full_order = await load_order_full(db, order_id)
    assert full_order is not None

    # Launch smooth demo bike movement from restaurant -> customer on PICKED_UP confirmation
    if (
        payload.status == OrderStatus.PICKED_UP
        and full_order.assigned_rider_id is not None
        and settings.demo_rider_sim_active
    ):
        from app.services.demo_simulator_service import schedule_pickup_to_delivery_drive

        schedule_pickup_to_delivery_drive(order_id, full_order.assigned_rider_id)

    return serialize_order(full_order)


class OrderReviewCreate(BaseModel):
    restaurant_rating: int = Field(..., ge=1, le=5)
    rider_rating: int | None = Field(default=None, ge=1, le=5)
    comment: str | None = Field(default=None, max_length=1000)


@router.post("/{order_id}/review", status_code=status.HTTP_201_CREATED)
async def create_order_review(
    order_id: uuid.UUID,
    payload: OrderReviewCreate,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> dict:
    """Allow the owning customer to rate a DELIVERED order once."""
    if current_user.role != UserRole.CUSTOMER or not current_user.customer_profile:
        raise AppError(code="FORBIDDEN", message="Only customers can review orders", status_code=403)
    order = (await db.execute(select(Order).where(Order.id == order_id))).scalar_one_or_none()
    if not order:
        raise AppError(code="ORDER_NOT_FOUND", message="Order not found", status_code=404)
    if order.customer_id != current_user.customer_profile.id:
        raise AppError(code="FORBIDDEN", message="Not your order", status_code=403)
    if order.status != OrderStatus.DELIVERED:
        raise AppError(
            code="ORDER_NOT_DELIVERED",
            message="You can only review an order after it has been delivered",
            status_code=status.HTTP_409_CONFLICT,
        )
    existing = (
        await db.execute(select(OrderReview).where(OrderReview.order_id == order.id))
    ).scalar_one_or_none()
    if existing:
        raise AppError(code="ALREADY_REVIEWED", message="Order has already been reviewed", status_code=409)

    review = OrderReview(
        order_id=order.id,
        customer_id=order.customer_id,
        restaurant_id=order.restaurant_id,
        rider_id=order.assigned_rider_id,
        restaurant_rating=payload.restaurant_rating,
        rider_rating=payload.rider_rating,
        comment=payload.comment.strip() if payload.comment else None,
    )
    db.add(review)
    await db.flush()

    # Recalculate SQL average ratings cleanly
    avg_rest = (
        await db.execute(
            select(func.avg(OrderReview.restaurant_rating)).where(OrderReview.restaurant_id == order.restaurant_id)
        )
    ).scalar()
    if avg_rest is not None:
        rest = (await db.execute(select(Restaurant).where(Restaurant.id == order.restaurant_id))).scalar_one_or_none()
        if rest:
            rest.rating = round(float(avg_rest), 2)

    if order.assigned_rider_id and payload.rider_rating is not None:
        avg_rider = (
            await db.execute(
                select(func.avg(OrderReview.rider_rating)).where(
                    OrderReview.rider_id == order.assigned_rider_id,
                    OrderReview.rider_rating.is_not(None),
                )
            )
        ).scalar()
        if avg_rider is not None:
            rider = (await db.execute(select(Rider).where(Rider.id == order.assigned_rider_id))).scalar_one_or_none()
            if rider:
                rider.rating = round(float(avg_rider), 2)

    await db.commit()
    await db.refresh(review)
    return {
        "id": str(review.id),
        "order_id": str(review.order_id),
        "restaurant_rating": review.restaurant_rating,
        "rider_rating": review.rider_rating,
        "comment": review.comment,
        "created_at": review.created_at.isoformat(),
    }


@router.get("/{order_id}/review")
async def get_order_review(
    order_id: uuid.UUID,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> dict | None:
    order = await load_order_full(db, order_id)
    if not order:
        raise AppError(code="ORDER_NOT_FOUND", message="Order not found", status_code=404)
    check_order_access(order, current_user)
    review = (
        await db.execute(select(OrderReview).where(OrderReview.order_id == order.id))
    ).scalar_one_or_none()
    if not review:
        return None
    return {
        "id": str(review.id),
        "order_id": str(review.order_id),
        "restaurant_rating": review.restaurant_rating,
        "rider_rating": review.rider_rating,
        "comment": review.comment,
        "created_at": review.created_at.isoformat(),
    }


@router.get("/{order_id}/route")
async def get_order_route(
    order_id: uuid.UUID,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> dict:
    """Return real OSRM road route (or clearly labeled approximate route) between restaurant & customer."""
    order = await load_order_full(db, order_id)
    if not order:
        raise AppError(code="ORDER_NOT_FOUND", message="Order not found", status_code=404)
    check_order_access(order, current_user)
    route = await fetch_route(
        order.pickup_lat,
        order.pickup_lng,
        order.delivery_lat,
        order.delivery_lng,
        num_steps=16,
    )
    return {
        "order_id": str(order.id),
        "provider": route["provider"],
        "is_road_route": route["is_road_route"],
        "label": route["label"],
        "distance_km": route["distance_km"],
        "duration_minutes": route["duration_minutes"],
        "geometry": route["geometry"],
    }


@router.get("/{order_id}/track")
async def track_order_sse(
    order_id: uuid.UUID,
    request: Request,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> StreamingResponse:
    """
    Server-Sent Events (SSE) live tracking fallback endpoint.
    Primary live tracking channel is WebSocket at /ws/orders/{order_id}/track.
    """
    order = await load_order_full(db, order_id)
    if not order:
        raise AppError(code="ORDER_NOT_FOUND", message="Order not found", status_code=404)
    check_order_access(order, current_user)

    from app.services.demo_simulator_service import is_order_simulated

    initial_snapshot = build_tracking_snapshot(order, is_simulated=is_order_simulated(order.id))

    async def event_generator():
        yield f"data: {json.dumps(initial_snapshot)}\n\n"
        pubsub = None
        try:
            client = get_pubsub_redis_client()
            pubsub = client.pubsub()
            await pubsub.subscribe(f"{ORDER_CHANNEL_PREFIX}{order_id}")
            while True:
                if await request.is_disconnected():
                    break
                msg = await pubsub.get_message(ignore_subscribe_messages=True, timeout=10.0)
                if msg and isinstance(msg.get("data"), str):
                    yield f"data: {msg['data']}\n\n"
                else:
                    yield f": heartbeat {utc_now().isoformat()}\n\n"
                await asyncio.sleep(0.1)
        except Exception:
            pass
        finally:
            if pubsub is not None:
                try:
                    await pubsub.aclose()
                except Exception:
                    pass

    return StreamingResponse(
        event_generator(),
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache",
            "Connection": "keep-alive",
            "X-Accel-Buffering": "no",
        },
    )
