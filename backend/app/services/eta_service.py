from __future__ import annotations

import math
from typing import Any

from app.core.config import settings
from app.models.entities import Order, Rider
from app.models.enums import OrderStatus

EARTH_RADIUS_KM = 6371.0
# Urban road distance approximation factor over straight-line Haversine distance
ROAD_DISTANCE_FACTOR = 1.32


def haversine_km(lat1: float, lng1: float, lat2: float, lng2: float) -> float:
    """Compute great-circle distance in kilometers between two WGS84 coordinates."""
    phi1 = math.radians(lat1)
    phi2 = math.radians(lat2)
    dphi = math.radians(lat2 - lat1)
    dlambda = math.radians(lng2 - lng1)
    a = (
        math.sin(dphi / 2.0) ** 2
        + math.cos(phi1) * math.cos(phi2) * math.sin(dlambda / 2.0) ** 2
    )
    c = 2.0 * math.atan2(math.sqrt(a), math.sqrt(max(0.0, 1.0 - a)))
    return EARTH_RADIUS_KM * c


def estimate_travel_minutes(
    lat1: float,
    lng1: float,
    lat2: float,
    lng2: float,
    *,
    speed_kmh: float | None = None,
) -> tuple[float, int]:
    """Return (estimated_road_km, estimated_minutes)."""
    straight_km = haversine_km(lat1, lng1, lat2, lng2)
    road_km = straight_km * ROAD_DISTANCE_FACTOR
    effective_speed = speed_kmh if (speed_kmh and speed_kmh >= 5.0) else settings.AVG_RIDER_SPEED_KMH
    # Clamp realistic urban bike speed to [8, 45] km/h
    effective_speed = max(8.0, min(45.0, effective_speed))
    minutes = max(1, int(math.ceil((road_km / effective_speed) * 60.0)))
    return round(road_km, 2), minutes


def calculate_order_eta(order: Order, rider: Rider | None = None) -> dict[str, Any]:
    """
    Calculate an honest, coordinate-based approximate ETA for an order.
    Never fabricates live traffic or missing GPS coordinates.
    """
    if order.status == OrderStatus.DELIVERED:
        return {
            "eta_minutes": 0,
            "distance_km": 0.0,
            "is_approximate": False,
            "eta_status": "DELIVERED",
            "note": "Order has already been delivered.",
        }

    if order.status == OrderStatus.CANCELLED:
        return {
            "eta_minutes": None,
            "distance_km": None,
            "is_approximate": False,
            "eta_status": "CANCELLED",
            "note": "Order was cancelled.",
        }

    # If rider is assigned and has live coordinates
    if rider and rider.current_lat is not None and rider.current_lng is not None:
        speed_kmh = (rider.last_speed * 3.6) if (rider.last_speed and rider.last_speed > 1.0) else None
        if order.status == OrderStatus.PICKED_UP:
            dist_km, mins = estimate_travel_minutes(
                rider.current_lat,
                rider.current_lng,
                order.delivery_lat,
                order.delivery_lng,
                speed_kmh=speed_kmh,
            )
            return {
                "eta_minutes": mins,
                "distance_km": dist_km,
                "is_approximate": True,
                "eta_status": "ESTIMATED_FROM_RIDER_GPS",
                "note": "Approximate urban travel estimate from live rider GPS (no live traffic feed).",
            }

        # Rider en route to restaurant + restaurant to customer
        pickup_km, to_pickup_mins = estimate_travel_minutes(
            rider.current_lat,
            rider.current_lng,
            order.pickup_lat,
            order.pickup_lng,
            speed_kmh=speed_kmh,
        )
        drop_km, to_drop_mins = estimate_travel_minutes(
            order.pickup_lat,
            order.pickup_lng,
            order.delivery_lat,
            order.delivery_lng,
        )
        handover_buffer = 3
        return {
            "eta_minutes": to_pickup_mins + handover_buffer + to_drop_mins,
            "distance_km": round(pickup_km + drop_km, 2),
            "is_approximate": True,
            "eta_status": "ESTIMATED_PICKUP_AND_DELIVERY",
            "note": "Approximate estimate combining rider-to-restaurant distance, handover buffer, and delivery distance.",
        }

    # Before rider assignment: estimate from restaurant prep + pickup-to-drop distance
    drop_km, to_drop_mins = estimate_travel_minutes(
        order.pickup_lat,
        order.pickup_lng,
        order.delivery_lat,
        order.delivery_lng,
    )
    if order.status == OrderStatus.READY:
        return {
            "eta_minutes": 5 + to_drop_mins,
            "distance_km": drop_km,
            "is_approximate": True,
            "eta_status": "ESTIMATED_AWAITING_RIDER",
            "note": "Awaiting rider assignment; includes a 5-minute dispatch estimate.",
        }
    if order.status == OrderStatus.ACCEPTED:
        return {
            "eta_minutes": order.estimated_prep_minutes + to_drop_mins,
            "distance_km": drop_km,
            "is_approximate": True,
            "eta_status": "ESTIMATED_PREPARING",
            "note": "Approximate estimate from restaurant preparation time and delivery distance.",
        }
    return {
        "eta_minutes": None,
        "distance_km": drop_km,
        "is_approximate": True,
        "eta_status": "UNAVAILABLE_PENDING_CONFIRMATION",
        "note": "ETA will be available once payment is confirmed and the restaurant accepts the order.",
    }
