from __future__ import annotations

import asyncio
import json
import logging
from collections import defaultdict
from typing import Any

from fastapi import WebSocket

from app.core.redis import (
    ADMIN_CHANNEL,
    ORDER_CHANNEL_PREFIX,
    USER_CHANNEL_PREFIX,
    get_pubsub_redis_client,
)

logger = logging.getLogger(__name__)

MAX_CONNECTIONS_PER_CHANNEL = 200
MAX_TOTAL_CONNECTIONS = 5000


class ConnectionManager:
    """
    Manages authenticated WebSocket connections grouped by Redis Pub/Sub channel.
    Uses a background Redis listener to bridge events across horizontally scaled workers.
    """

    def __init__(self) -> None:
        self._channels: dict[str, set[WebSocket]] = defaultdict(set)
        self._total = 0
        self._listener_task: asyncio.Task | None = None
        self._lock = asyncio.Lock()

    async def start(self) -> None:
        if self._listener_task is None or self._listener_task.done():
            self._listener_task = asyncio.create_task(self._pubsub_loop())

    async def stop(self) -> None:
        if self._listener_task and not self._listener_task.done():
            self._listener_task.cancel()
            try:
                await self._listener_task
            except asyncio.CancelledError:
                pass
        self._listener_task = None

    async def connect(self, channel: str, websocket: WebSocket) -> bool:
        async with self._lock:
            if self._total >= MAX_TOTAL_CONNECTIONS:
                return False
            if len(self._channels[channel]) >= MAX_CONNECTIONS_PER_CHANNEL:
                return False
            self._channels[channel].add(websocket)
            self._total += 1
        return True

    async def disconnect(self, channel: str, websocket: WebSocket) -> None:
        async with self._lock:
            conns = self._channels.get(channel)
            if conns and websocket in conns:
                conns.discard(websocket)
                self._total = max(0, self._total - 1)
                if not conns:
                    del self._channels[channel]

    async def broadcast_local(self, channel: str, message: dict[str, Any]) -> None:
        conns = list(self._channels.get(channel, ()))
        if not conns:
            return
        payload = json.dumps(message, default=str)
        dead: list[WebSocket] = []
        for ws in conns:
            try:
                await asyncio.wait_for(ws.send_text(payload), timeout=3.0)
            except Exception:
                dead.append(ws)
        for ws in dead:
            await self.disconnect(channel, ws)

    async def _pubsub_loop(self) -> None:
        """Subscribe to all tomato:ws:* channels and fan out messages to local sockets."""
        while True:
            pubsub = None
            try:
                client = get_pubsub_redis_client()
                pubsub = client.pubsub()
                await pubsub.psubscribe(
                    f"{ORDER_CHANNEL_PREFIX}*",
                    f"{USER_CHANNEL_PREFIX}*",
                    ADMIN_CHANNEL,
                )
                logger.info("WebSocket Redis Pub/Sub listener subscribed")
                async for msg in pubsub.listen():
                    if msg.get("type") not in {"pmessage", "message"}:
                        continue
                    channel = msg.get("channel")
                    raw_data = msg.get("data")
                    if not isinstance(channel, str) or not isinstance(raw_data, str):
                        continue
                    try:
                        parsed = json.loads(raw_data)
                    except json.JSONDecodeError:
                        continue
                    await self.broadcast_local(channel, parsed)
            except asyncio.CancelledError:
                break
            except Exception as exc:
                logger.warning("Redis Pub/Sub loop unavailable (retrying in 10s): %s", exc)
                await asyncio.sleep(10.0)
            finally:
                if pubsub is not None:
                    try:
                        await pubsub.aclose()
                    except Exception:
                        pass


ws_manager = ConnectionManager()
