from __future__ import annotations

import logging
import uuid
from typing import Any

from app.core.redis import ORDER_CHANNEL_PREFIX, get_redis_client, publish_event
from app.core.security import utc_now
from app.models.entities import Order
from app.services.eta_service import calculate_order_eta

logger = logging.getLogger(__name__)

SEQ_KEY_PREFIX = "tomato:ws:seq:"


async def next_order_sequence(order_id: uuid.UUID | str) -> int:
    """Return a monotonic per-order sequence number via Redis INCR (best-effort fallback to 0)."""
    try:
        client = get_redis_client()
        key = f"{SEQ_KEY_PREFIX}{order_id}"
        seq = int(await client.incr(key))
        if seq == 1:
            await client.expire(key, 7 * 86400)
        return seq
    except Exception as exc:
        logger.debug("Redis sequence counter unavailable for %s: %s", order_id, exc)
        return 0


def build_tracking_snapshot(order: Order, *, is_simulated: bool = False) -> dict[str, Any]:
    """
    Canonical tracking snapshot shared identically by BOTH:
      - WebSocket: /ws/orders/{order_id}/track
      - SSE fallback: GET /api/orders/{order_id}/track
    """
    rider = order.assigned_rider
    eta = calculate_order_eta(order, rider)
    now_iso = utc_now().isoformat()
    return {
        "type": "snapshot",
        "event_id": str(uuid.uuid4()),
        "event_type": "snapshot",
        "order_id": str(order.id),
        "order_number": order.order_number,
        "status": order.status.value,
        "payment_status": order.payment_status.value,
        "restaurant_name": order.restaurant.name if getattr(order, "restaurant", None) else None,
        "pickup": {
            "lat": order.pickup_lat,
            "lng": order.pickup_lng,
            "address": order.pickup_address,
        },
        "delivery": {
            "lat": order.delivery_lat,
            "lng": order.delivery_lng,
            "address": order.delivery_address,
        },
        "rider": (
            {
                "id": str(rider.id),
                "full_name": rider.user.full_name if getattr(rider, "user", None) else None,
                "lat": rider.current_lat,
                "lng": rider.current_lng,
                "heading": rider.last_heading,
                "speed": rider.last_speed,
                "vehicle_type": rider.vehicle_type,
                "vehicle_number": rider.vehicle_number,
                "last_seen_at": rider.last_seen_at.isoformat() if rider.last_seen_at else None,
                "is_demo_simulation": is_simulated,
            }
            if rider is not None
            else None
        ),
        "distance_km": eta["distance_km"],
        "eta_minutes": eta["eta_minutes"],
        "eta_is_approximate": eta["is_approximate"],
        "eta_status": eta["eta_status"],
        "eta_note": eta["note"],
        "is_demo_simulation": is_simulated,
        "occurred_at": now_iso,
        "server_sent_at": now_iso,
        "timestamp": now_iso,
    }


async def publish_order_tracking_event(
    order_id: uuid.UUID,
    *,
    event_type: str,
    payload: dict[str, Any],
    occurred_at: str | None = None,
) -> None:
    """Publish a sequence-numbered, standardized tracking envelope onto Redis Pub/Sub."""
    seq = await next_order_sequence(order_id)
    now_iso = utc_now().isoformat()
    envelope: dict[str, Any] = {
        **payload,
        "type": payload.get("type", event_type),
        "event_id": str(uuid.uuid4()),
        "event_type": event_type,
        "order_id": str(order_id),
        "sequence": seq,
        "occurred_at": occurred_at or now_iso,
        "server_sent_at": now_iso,
        "timestamp": occurred_at or now_iso,
    }
    await publish_event(f"{ORDER_CHANNEL_PREFIX}{order_id}", envelope)
