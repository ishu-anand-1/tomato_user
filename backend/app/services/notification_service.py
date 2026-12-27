from __future__ import annotations

import uuid
from typing import Any

from sqlalchemy.ext.asyncio import AsyncSession

from app.core.redis import USER_CHANNEL_PREFIX, publish_event
from app.models.entities import Notification
from app.models.enums import NotificationType


async def create_notification(
    db: AsyncSession,
    *,
    user_id: uuid.UUID,
    notif_type: NotificationType,
    title: str,
    message: str,
    order_id: uuid.UUID | None = None,
    data: dict[str, Any] | None = None,
    publish: bool = True,
) -> Notification:
    notif = Notification(
        user_id=user_id,
        order_id=order_id,
        type=notif_type,
        title=title,
        message=message,
        data=data or {},
    )
    db.add(notif)
    await db.flush()

    if publish:
        await publish_event(
            f"{USER_CHANNEL_PREFIX}{user_id}",
            {
                "type": "notification.created",
                "notification": {
                    "id": str(notif.id),
                    "order_id": str(order_id) if order_id else None,
                    "type": notif_type.value,
                    "title": title,
                    "message": message,
                    "is_read": False,
                    "data": data or {},
                    "created_at": notif.created_at.isoformat(),
                },
            },
        )
    return notif
