from __future__ import annotations

import logging
from typing import Any

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import settings
from app.core.redis import publish_event
from app.core.security import utc_now
from app.models.entities import OutboxEvent

logger = logging.getLogger(__name__)

MAX_OUTBOX_ATTEMPTS = 5


def enqueue_outbox_event(
    db: AsyncSession,
    *,
    aggregate_type: str,
    aggregate_id: str,
    event_type: str,
    channel: str,
    payload: dict[str, Any],
) -> OutboxEvent:
    """
    Add a durable outbox record inside the caller's active PostgreSQL transaction.
    Caller must commit the transaction atomically with the business state change.
    """
    evt = OutboxEvent(
        aggregate_type=aggregate_type,
        aggregate_id=aggregate_id,
        event_type=event_type,
        channel=channel,
        payload=payload,
        status="PENDING",
        attempts=0,
    )
    db.add(evt)
    return evt


async def publish_pending_outbox_events(db: AsyncSession, batch_size: int | None = None) -> dict[str, int]:
    """
    Publish pending outbox events to Redis Pub/Sub with retry & dead-letter protection.
    Safe to run concurrently across multiple workers via FOR UPDATE SKIP LOCKED on PG.
    """
    limit = batch_size or settings.OUTBOX_PUBLISH_BATCH_SIZE
    stmt = (
        select(OutboxEvent)
        .where(OutboxEvent.status == "PENDING")
        .order_by(OutboxEvent.created_at.asc())
        .limit(limit)
        .with_for_update(skip_locked=True)
    )
    rows = (await db.execute(stmt)).scalars().all()
    if not rows:
        return {"published": 0, "failed": 0, "dead_lettered": 0}

    published = 0
    failed = 0
    dead_lettered = 0
    now = utc_now()

    for evt in rows:
        evt.attempts += 1
        try:
            await publish_event(evt.channel, evt.payload)
            evt.status = "PUBLISHED"
            evt.published_at = now
            evt.last_error = None
            published += 1
        except Exception as exc:
            evt.last_error = str(exc)[:480]
            if evt.attempts >= MAX_OUTBOX_ATTEMPTS:
                evt.status = "FAILED"
                dead_lettered += 1
            else:
                failed += 1
            logger.warning("Outbox publish failed id=%s attempt=%s: %s", evt.id, evt.attempts, exc)

    await db.commit()
    return {"published": published, "failed": failed, "dead_lettered": dead_lettered}
