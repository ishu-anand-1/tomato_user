from __future__ import annotations

import asyncio
from datetime import timedelta
import logging
import os
import uuid

from sqlalchemy import delete

from app.core.config import settings
from app.core.database import AsyncSessionLocal
from app.core.security import utc_now
from app.models.entities import IdempotencyKey, RefreshToken, RiderLocation
from app.services.dispatch_service import (
    cleanup_expired_offers,
    dispatch_next_rider_for_order,
)
from app.services.location_service import mark_stale_riders_offline
from app.services.outbox_service import publish_pending_outbox_events
from app.workers.celery_app import celery_app

logger = logging.getLogger(__name__)

# Reuse a single persistent event loop per worker process PID so SQLAlchemy asyncpg
# pooled connections and redis.asyncio clients never collide with a closed loop.
_worker_loops: dict[int, asyncio.AbstractEventLoop] = {}


def _get_worker_loop() -> asyncio.AbstractEventLoop:
    pid = os.getpid()
    loop = _worker_loops.get(pid)
    if loop is None or loop.is_closed():
        loop = asyncio.new_event_loop()
        asyncio.set_event_loop(loop)
        _worker_loops[pid] = loop
    return loop


def _run_async(coro):
    """Run an async coroutine safely on the worker's persistent event loop."""
    loop = _get_worker_loop()
    return loop.run_until_complete(coro)


async def _dispatch_order_async(order_id_str: str) -> dict:
    order_id = uuid.UUID(order_id_str)
    async with AsyncSessionLocal() as db:
        offer = await dispatch_next_rider_for_order(db, order_id)
        if offer is None:
            return {"order_id": order_id_str, "dispatched": False}
        return {
            "order_id": order_id_str,
            "dispatched": True,
            "offer_id": str(offer.id),
            "rider_id": str(offer.rider_id),
            "expires_at": offer.expires_at.isoformat(),
        }


async def _cleanup_offers_async() -> dict:
    async with AsyncSessionLocal() as db:
        order_ids = await cleanup_expired_offers(db)
        redispatched = 0
        for oid in order_ids:
            offer = await dispatch_next_rider_for_order(db, oid)
            if offer is not None:
                redispatched += 1
        return {"expired_orders": len(order_ids), "redispatched": redispatched}


async def _mark_offline_async() -> dict:
    async with AsyncSessionLocal() as db:
        count = await mark_stale_riders_offline(db)
        return {"riders_marked_offline": count}


async def _publish_outbox_async() -> dict:
    async with AsyncSessionLocal() as db:
        return await publish_pending_outbox_events(db)


async def _cleanup_retention_async() -> dict:
    now = utc_now()
    async with AsyncSessionLocal() as db:
        loc_cutoff = now - timedelta(days=settings.RIDER_LOCATION_RETENTION_DAYS)
        idem_cutoff = now - timedelta(days=settings.IDEMPOTENCY_RETENTION_DAYS)
        rt_cutoff = now - timedelta(days=settings.REFRESH_TOKEN_RETENTION_DAYS)

        loc_res = await db.execute(delete(RiderLocation).where(RiderLocation.recorded_at < loc_cutoff))
        idem_res = await db.execute(delete(IdempotencyKey).where(IdempotencyKey.expires_at < idem_cutoff))
        rt_res = await db.execute(
            delete(RefreshToken).where(RefreshToken.expires_at < rt_cutoff)
        )
        await db.commit()
        return {
            "rider_locations_deleted": loc_res.rowcount or 0,
            "idempotency_keys_deleted": idem_res.rowcount or 0,
            "refresh_tokens_deleted": rt_res.rowcount or 0,
        }


@celery_app.task(name="tomato.publish_outbox")
def publish_outbox_task() -> dict:
    result = _run_async(_publish_outbox_async())
    if result["published"] > 0 or result["failed"] > 0:
        logger.info("Outbox sweep: %s", result)
    return result


@celery_app.task(name="tomato.cleanup_retention")
def cleanup_retention_task() -> dict:
    result = _run_async(_cleanup_retention_async())
    logger.info("Retention cleanup completed: %s", result)
    return result


@celery_app.task(
    name="tomato.dispatch_order",
    bind=True,
    autoretry_for=(Exception,),
    retry_backoff=True,
    retry_backoff_max=30,
    max_retries=3,
)
def dispatch_order_task(self, order_id: str) -> dict:
    logger.info("Running dispatch_order_task for order=%s", order_id)
    return _run_async(_dispatch_order_async(order_id))


@celery_app.task(name="tomato.cleanup_stale_offers")
def cleanup_stale_offers_task() -> dict:
    result = _run_async(_cleanup_offers_async())
    if result["expired_orders"] > 0:
        logger.info("Cleaned stale offers: %s", result)
    return result


@celery_app.task(name="tomato.mark_stale_riders_offline")
def mark_stale_riders_offline_task() -> dict:
    result = _run_async(_mark_offline_async())
    if result["riders_marked_offline"] > 0:
        logger.info("Marked stale riders offline: %s", result)
    return result


async def enqueue_dispatch_job(order_id: uuid.UUID) -> None:
    """
    Publish dispatch job to Celery queue (never blocks HTTP request on full dispatch).
    If broker is unreachable in local dev and DISPATCH_WORKER_INLINE_FALLBACK=true,
    schedules a non-blocking background asyncio task so local testing still works.
    """
    order_id_str = str(order_id)
    try:
        dispatch_order_task.delay(order_id_str)
        logger.info("Enqueued Celery dispatch job for order=%s", order_id_str)
        return
    except Exception as exc:
        logger.warning("Celery broker enqueue failed for order=%s: %s", order_id_str, exc)

    if settings.DISPATCH_WORKER_INLINE_FALLBACK:
        logger.info("Scheduling non-blocking fallback dispatch task for order=%s", order_id_str)
        asyncio.create_task(_safe_inline_dispatch(order_id_str))


async def _safe_inline_dispatch(order_id_str: str) -> None:
    try:
        await _dispatch_order_async(order_id_str)
    except Exception as exc:
        logger.exception("Fallback inline dispatch failed for order=%s: %s", order_id_str, exc)
