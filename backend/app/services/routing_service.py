from __future__ import annotations

import logging
import math
from typing import Any

import httpx

from app.core.config import settings
from app.services.eta_service import haversine_km

logger = logging.getLogger(__name__)


def compute_bearing_deg(lat1: float, lng1: float, lat2: float, lng2: float) -> float:
    """Compute compass bearing (0-360°) from point 1 to point 2 for bike marker rotation."""
    phi1 = math.radians(lat1)
    phi2 = math.radians(lat2)
    dlambda = math.radians(lng2 - lng1)
    y = math.sin(dlambda) * math.cos(phi2)
    x = math.cos(phi1) * math.sin(phi2) - math.sin(phi1) * math.cos(phi2) * math.cos(dlambda)
    deg = math.degrees(math.atan2(y, x))
    return round((deg + 360.0) % 360.0, 2)


def _interpolate_waypoints(
    points: list[tuple[float, float]],
    target_steps: int = 24,
) -> list[tuple[float, float]]:
    """Resample a polyline into roughly evenly-spaced steps for smooth 5s GPS movement."""
    if len(points) < 2:
        return points
    if len(points) >= target_steps:
        # Downsample evenly while always preserving start and end
        idxs = [int(round(i * (len(points) - 1) / (target_steps - 1))) for i in range(target_steps)]
        return [points[i] for i in idxs]

    cum_dist = [0.0]
    for i in range(1, len(points)):
        d = haversine_km(points[i - 1][0], points[i - 1][1], points[i][0], points[i][1])
        cum_dist.append(cum_dist[-1] + d)
    total = cum_dist[-1]
    if total <= 0.001:
        return [points[0], points[-1]]

    sampled: list[tuple[float, float]] = []
    for step in range(target_steps):
        target_d = total * (step / (target_steps - 1))
        seg_idx = 0
        while seg_idx < len(cum_dist) - 2 and cum_dist[seg_idx + 1] < target_d:
            seg_idx += 1
        d0, d1 = cum_dist[seg_idx], cum_dist[seg_idx + 1]
        frac = 0.0 if d1 == d0 else (target_d - d0) / (d1 - d0)
        lat = points[seg_idx][0] + frac * (points[seg_idx + 1][0] - points[seg_idx][0])
        lng = points[seg_idx][1] + frac * (points[seg_idx + 1][1] - points[seg_idx][1])
        sampled.append((round(lat, 6), round(lng, 6)))
    return sampled


async def fetch_route(
    start_lat: float,
    start_lng: float,
    end_lat: float,
    end_lng: float,
    *,
    num_steps: int = 16,
) -> dict[str, Any]:
    """
    Fetch route geometry between actual pickup & delivery coordinates.
    Tries OSRM public router first when DEMO_ROUTE_PROVIDER='osrm'.
    Falls back cleanly to a clearly labeled approximate interpolated demo route
    if routing is unavailable. Never fabricates road claims.
    """
    if settings.DEMO_ROUTE_PROVIDER.lower() == "osrm":
        osrm_base = settings.OSRM_BASE_URL.rstrip("/")
        url = (
            f"{osrm_base}/route/v1/driving/"
            f"{start_lng},{start_lat};{end_lng},{end_lat}"
            f"?overview=full&geometries=geojson"
        )
        try:
            async with httpx.AsyncClient(timeout=4.5) as client:
                resp = await client.get(url)
                resp.raise_for_status()
                data = resp.json()
            routes = data.get("routes") or []
            if routes:
                r0 = routes[0]
                raw_coords = r0.get("geometry", {}).get("coordinates") or []
                if len(raw_coords) >= 2:
                    # OSRM returns [lng, lat] -> convert to (lat, lng)
                    latlngs = [(round(float(c[1]), 6), round(float(c[0]), 6)) for c in raw_coords]
                    distance_km = round(float(r0.get("distance", 0.0)) / 1000.0, 2)
                    duration_min = max(1, int(math.ceil(float(r0.get("duration", 60.0)) / 60.0)))
                    waypoints = _interpolate_waypoints(latlngs, target_steps=max(6, num_steps))
                    return {
                        "provider": "osrm",
                        "is_road_route": True,
                        "label": "Road route via OSRM",
                        "distance_km": distance_km,
                        "duration_minutes": duration_min,
                        "geometry": [[lat, lng] for lat, lng in latlngs],
                        "waypoints": waypoints,
                    }
        except Exception as exc:
            logger.warning("OSRM routing unavailable (%s); using clearly labeled approximate demo route.", exc)

    # Approximate curved demo route between REAL start & end coordinates
    straight_km = haversine_km(start_lat, start_lng, end_lat, end_lng)
    approx_km = round(straight_km * 1.32, 2)
    speed_kmh = max(10.0, settings.DEMO_RIDER_SPEED_KMH)
    duration_min = max(1, int(math.ceil((approx_km / speed_kmh) * 60.0)))

    # Add subtle deterministic midpoint curve offset so it isn't a jarring flat line
    mid_lat = (start_lat + end_lat) / 2.0 + (end_lng - start_lng) * 0.10
    mid_lng = (start_lng + end_lng) / 2.0 - (end_lat - start_lat) * 0.10
    bezier_pts: list[tuple[float, float]] = []
    steps = max(8, num_steps)
    for i in range(steps):
        t = i / (steps - 1)
        lat = (1 - t) ** 2 * start_lat + 2 * (1 - t) * t * mid_lat + t**2 * end_lat
        lng = (1 - t) ** 2 * start_lng + 2 * (1 - t) * t * mid_lng + t**2 * end_lng
        bezier_pts.append((round(lat, 6), round(lng, 6)))

    return {
        "provider": "approximate_demo",
        "is_road_route": False,
        "label": "Approximate demo route (OSRM unavailable — straight-line interpolation)",
        "distance_km": approx_km,
        "duration_minutes": duration_min,
        "geometry": [[lat, lng] for lat, lng in bezier_pts],
        "waypoints": bezier_pts,
    }
