from __future__ import annotations

from celery import Celery

from app.core.config import settings

celery_app = Celery(
    "tomato_live",
    broker=settings.CELERY_BROKER_URL,
    backend=settings.CELERY_RESULT_BACKEND,
    include=["app.workers.tasks"],
)

celery_app.conf.update(
    task_serializer="json",
    accept_content=["json"],
    result_serializer="json",
    timezone="UTC",
    enable_utc=True,
    task_track_started=True,
    task_acks_late=True,
    worker_prefetch_multiplier=1,
    broker_connection_retry_on_startup=True,
    beat_schedule={
        "cleanup-stale-offers-every-5s": {
            "task": "tomato.cleanup_stale_offers",
            "schedule": 5.0,
        },
        "mark-stale-riders-offline-every-15s": {
            "task": "tomato.mark_stale_riders_offline",
            "schedule": 15.0,
        },
        "publish-outbox-every-5s": {
            "task": "tomato.publish_outbox",
            "schedule": 5.0,
        },
        "cleanup-retention-daily": {
            "task": "tomato.cleanup_retention",
            "schedule": 86400.0,
        },
    },
)
