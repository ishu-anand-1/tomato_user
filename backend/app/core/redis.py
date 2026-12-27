from __future__ import annotations

import json
import logging
import time
from typing import Any

import redis.asyncio as aioredis
from redis.asyncio import Redis

from app.core.config import settings

logger = logging.getLogger(__name__)

# Redis key namespaces
RIDERS_GEO_KEY = "tomato:riders:geo"
RIDER_META_PREFIX = "tomato:rider:meta:"
RIDER_ONLINE_SET = "tomato:riders:online"
ORDER_CHANNEL_PREFIX = "tomato:ws:order:"
USER_CHANNEL_PREFIX = "tomato:ws:user:"
ADMIN_CHANNEL = "tomato:ws:admin"
RATE_LIMIT_PREFIX = "tomato:rl:"

_redis_client: Redis | None = None
_pubsub_redis_client: Redis | None = None


def get_redis_client() -> Redis:
    """Return a singleton async Redis client for short-lived commands."""
    global _redis_client
    if _redis_client is None:
        _redis_client = aioredis.from_url(
            settings.REDIS_URL,
            encoding="utf-8",
            decode_responses=True,
            max_connections=50,
            socket_connect_timeout=5,
            socket_timeout=5,
        )
    return _redis_client


def get_pubsub_redis_client() -> Redis:
    """Return a dedicated async Redis client for long-lived Pub/Sub streams (no read timeout)."""
    global _pubsub_redis_client
    if _pubsub_redis_client is None:
        _pubsub_redis_client = aioredis.from_url(
            settings.REDIS_URL,
            encoding="utf-8",
            decode_responses=True,
            max_connections=20,
            socket_connect_timeout=5,
            socket_timeout=None,
            health_check_interval=30,
        )
    return _pubsub_redis_client


async def close_redis() -> None:
    global _redis_client, _pubsub_redis_client
    if _redis_client is not None:
        await _redis_client.aclose()
        _redis_client = None
    if _pubsub_redis_client is not None:
        await _pubsub_redis_client.aclose()
        _pubsub_redis_client = None


async def ping_redis() -> bool:
    try:
        client = get_redis_client()
        return bool(await client.ping())
    except Exception as exc:
        logger.warning("Redis ping failed: %s", exc)
        return False


async def update_rider_geo(
    rider_id: str,
    lat: float,
    lng: float,
    *,
    is_online: bool = True,
    is_available: bool = True,
    active_orders: int = 0,
    reserved_capacity: int = 0,
    capacity: int = 2,
    heading: float | None = None,
    speed: float | None = None,
    accuracy: float | None = None,
    ts_unix: float | None = None,
) -> bool:
    """Update rider coordinates, metadata, and online set in Redis."""
    try:
        client = get_redis_client()
        now_ts = ts_unix if ts_unix is not None else time.time()
        meta_key = f"{RIDER_META_PREFIX}{rider_id}"

        # Ignore stale pings older than the stored last_seen timestamp
        existing_ts_raw = await client.hget(meta_key, "last_seen")
        if existing_ts_raw is not None:
            try:
                if now_ts < float(existing_ts_raw):
                    return False
            except ValueError:
                pass

        pipe = client.pipeline(transaction=True)
        if is_online:
            # Redis GEO uses (longitude, latitude) ordering
            pipe.geoadd(RIDERS_GEO_KEY, (lng, lat, rider_id))
            pipe.sadd(RIDER_ONLINE_SET, rider_id)
        else:
            pipe.zrem(RIDERS_GEO_KEY, rider_id)
            pipe.srem(RIDER_ONLINE_SET, rider_id)

        mapping: dict[str, Any] = {
            "lat": f"{lat:.7f}",
            "lng": f"{lng:.7f}",
            "last_seen": f"{now_ts:.3f}",
            "is_online": "1" if is_online else "0",
            "is_available": "1" if is_available else "0",
            "active_orders": str(active_orders),
            "reserved_capacity": str(reserved_capacity),
            "capacity": str(capacity),
        }
        if heading is not None:
            mapping["heading"] = f"{heading:.2f}"
        if speed is not None:
            mapping["speed"] = f"{speed:.2f}"
        if accuracy is not None:
            mapping["accuracy"] = f"{accuracy:.2f}"

        pipe.hset(meta_key, mapping=mapping)
        pipe.expire(meta_key, max(settings.RIDER_OFFLINE_TIMEOUT_SECONDS * 10, 600))
        await pipe.execute()
        return True
    except Exception as exc:
        logger.warning("Redis GEO update skipped (is Redis running?): %s", exc)
        return False


async def remove_rider_online(rider_id: str) -> None:
    try:
        client = get_redis_client()
        meta_key = f"{RIDER_META_PREFIX}{rider_id}"
        pipe = client.pipeline(transaction=True)
        pipe.zrem(RIDERS_GEO_KEY, rider_id)
        pipe.srem(RIDER_ONLINE_SET, rider_id)
        pipe.hset(meta_key, mapping={"is_online": "0", "is_available": "0"})
        await pipe.execute()
    except Exception as exc:
        logger.warning("Redis remove_rider_online skipped: %s", exc)


async def get_rider_meta(rider_id: str) -> dict[str, str] | None:
    client = get_redis_client()
    data = await client.hgetall(f"{RIDER_META_PREFIX}{rider_id}")
    return data if data else None


async def is_rider_fresh(rider_id: str, timeout_seconds: int | None = None) -> bool:
    meta = await get_rider_meta(rider_id)
    if not meta or meta.get("is_online") != "1":
        return False
    timeout = timeout_seconds or settings.RIDER_OFFLINE_TIMEOUT_SECONDS
    try:
        last_seen = float(meta.get("last_seen", "0"))
    except ValueError:
        return False
    return (time.time() - last_seen) <= timeout


async def find_nearby_riders(
    lat: float,
    lng: float,
    radius_km: float,
    count: int = 50,
) -> list[dict[str, Any]]:
    """Query Redis GEO for riders within radius_km sorted by ascending distance."""
    client = get_redis_client()
    results = await client.geosearch(
        RIDERS_GEO_KEY,
        longitude=lng,
        latitude=lat,
        radius=radius_km,
        unit="km",
        withdist=True,
        withcoord=True,
        sort="ASC",
        count=count,
    )
    now = time.time()
    timeout = settings.RIDER_OFFLINE_TIMEOUT_SECONDS
    candidates: list[dict[str, Any]] = []
    for entry in results:
        rider_id = entry[0]
        dist_km = float(entry[1])
        coords = entry[2]
        meta = await client.hgetall(f"{RIDER_META_PREFIX}{rider_id}")
        if not meta:
            continue
        if meta.get("is_online") != "1":
            continue
        try:
            last_seen = float(meta.get("last_seen", "0"))
        except ValueError:
            continue
        if (now - last_seen) > timeout:
            continue
        candidates.append(
            {
                "rider_id": rider_id,
                "distance_km": dist_km,
                "lng": float(coords[0]),
                "lat": float(coords[1]),
                "last_seen": last_seen,
                "is_available": meta.get("is_available") == "1",
                "active_orders": int(meta.get("active_orders", "0")),
                "reserved_capacity": int(meta.get("reserved_capacity", "0")),
                "capacity": int(meta.get("capacity", "2")),
            }
        )
    return candidates


async def sync_rider_capacity_redis(
    rider_id: str,
    *,
    active_orders: int,
    reserved_capacity: int,
    capacity: int,
    is_available: bool,
) -> None:
    try:
        client = get_redis_client()
        meta_key = f"{RIDER_META_PREFIX}{rider_id}"
        exists = await client.exists(meta_key)
        if exists:
            await client.hset(
                meta_key,
                mapping={
                    "active_orders": str(active_orders),
                    "reserved_capacity": str(reserved_capacity),
                    "capacity": str(capacity),
                    "is_available": "1" if is_available else "0",
                },
            )
    except Exception as exc:
        logger.warning("Redis sync_rider_capacity skipped: %s", exc)


async def publish_event(channel: str, payload: dict[str, Any]) -> None:
    """Publish JSON event to Redis Pub/Sub channel."""
    try:
        client = get_redis_client()
        await client.publish(channel, json.dumps(payload, default=str))
    except Exception as exc:
        logger.warning("Failed to publish Redis event on %s: %s", channel, exc)


async def check_rate_limit(key: str, limit: int, window_seconds: int = 60) -> tuple[bool, int]:
    """Fixed-window atomic Redis rate limiter. Returns (allowed, remaining)."""
    try:
        client = get_redis_client()
        now_window = int(time.time()) // window_seconds
        rl_key = f"{RATE_LIMIT_PREFIX}{key}:{now_window}"
        count = await client.incr(rl_key)
        if count == 1:
            await client.expire(rl_key, window_seconds + 5)
        remaining = max(0, limit - int(count))
        return int(count) <= limit, remaining
    except Exception as exc:
        # Fail open softly with warning if Redis briefly blips during dev
        logger.warning("Rate limit check degraded for %s: %s", key, exc)
        return True, limit


WS_TICKET_PREFIX = "tomato:ws:ticket:"
LOC_SAMPLE_PREFIX = "tomato:rider:dbsample:"


async def create_ws_ticket(user_id: str, ttl_seconds: int = 30) -> str:
    """Create a short-lived, single-use WebSocket auth ticket (avoids long-lived JWT in URLs)."""
    import secrets

    ticket = secrets.token_urlsafe(24)
    client = get_redis_client()
    await client.set(f"{WS_TICKET_PREFIX}{ticket}", user_id, ex=ttl_seconds)
    return ticket


async def consume_ws_ticket(ticket: str) -> str | None:
    """Atomically consume a single-use WS ticket and return the associated user_id."""
    if not ticket:
        return None
    try:
        client = get_redis_client()
        key = f"{WS_TICKET_PREFIX}{ticket}"
        user_id = await client.getdel(key)
        return str(user_id) if user_id else None
    except Exception:
        return None


async def claim_location_db_sample_slot(rider_id: str, interval_seconds: int) -> bool | None:
    """
    Use Redis SET NX EX to throttle historical PostgreSQL RiderLocation inserts without
    issuing a SELECT MAX(recorded_at) query on every 5-second ping.
    Returns None if Redis is unavailable (caller falls back to DB check).
    """
    try:
        client = get_redis_client()
        ok = await client.set(
            f"{LOC_SAMPLE_PREFIX}{rider_id}",
            "1",
            nx=True,
            ex=max(1, interval_seconds),
        )
        return bool(ok)
    except Exception:
        return None
