from __future__ import annotations

import asyncio
import json
import uuid

import jwt
from fastapi import APIRouter, Query, WebSocket, WebSocketDisconnect, status
from sqlalchemy import select
from sqlalchemy.orm import selectinload

from app.core.database import AsyncSessionLocal
from app.core.redis import ADMIN_CHANNEL, ORDER_CHANNEL_PREFIX, USER_CHANNEL_PREFIX, consume_ws_ticket
from app.core.security import decode_access_token, utc_now
from app.models.entities import Order, Rider, User
from app.models.enums import UserRole
from app.realtime.ws_manager import ws_manager
from app.services.tracking_service import build_tracking_snapshot

router = APIRouter(tags=["WebSockets"])


async def _authenticate_ws(
    websocket: WebSocket,
    token: str | None,
    ticket: str | None = None,
) -> User | None:
    user_id: uuid.UUID | None = None
    if ticket:
        raw_uid = await consume_ws_ticket(ticket)
        if raw_uid:
            try:
                user_id = uuid.UUID(raw_uid)
            except ValueError:
                return None
    if user_id is None:
        raw = token
        if not raw:
            auth_header = websocket.headers.get("authorization", "")
            if auth_header.lower().startswith("bearer "):
                raw = auth_header[7:].strip()
        if not raw:
            return None
        try:
            payload = decode_access_token(raw)
            user_id = uuid.UUID(str(payload["sub"]))
        except (jwt.InvalidTokenError, ValueError, KeyError):
            return None

    async with AsyncSessionLocal() as db:
        stmt = (
            select(User)
            .options(
                selectinload(User.customer_profile),
                selectinload(User.restaurant_profile),
                selectinload(User.rider_profile),
            )
            .where(User.id == user_id)
        )
        user = (await db.execute(stmt)).scalar_one_or_none()
        if not user or not user.is_active:
            return None
        return user


@router.websocket("/ws/orders/{order_id}/track")
async def ws_track_order(
    websocket: WebSocket,
    order_id: uuid.UUID,
    token: str | None = Query(default=None),
    ticket: str | None = Query(default=None),
) -> None:
    """
    Primary authenticated live tracking WebSocket.
    Accepts single-use ?ticket=<ws-ticket> (preferred), ?token=<jwt>, or Authorization header.
    Only the order's customer, assigned rider, owning restaurant, or admin may connect.
    """
    user = await _authenticate_ws(websocket, token, ticket)
    if user is None:
        await websocket.close(code=status.WS_1008_POLICY_VIOLATION, reason="Unauthorized")
        return

    async with AsyncSessionLocal() as db:
        order = (
            await db.execute(
                select(Order)
                .options(
                    selectinload(Order.assigned_rider).selectinload(Rider.user),
                    selectinload(Order.restaurant),
                )
                .where(Order.id == order_id)
            )
        ).scalar_one_or_none()
        if order is None:
            await websocket.close(code=status.WS_1008_POLICY_VIOLATION, reason="Order not found")
            return

        allowed = (
            user.role == UserRole.ADMIN
            or (user.role == UserRole.CUSTOMER and user.customer_profile and order.customer_id == user.customer_profile.id)
            or (user.role == UserRole.RESTAURANT and user.restaurant_profile and order.restaurant_id == user.restaurant_profile.id)
            or (user.role == UserRole.RIDER and user.rider_profile and order.assigned_rider_id == user.rider_profile.id)
        )
        if not allowed:
            await websocket.close(code=status.WS_1008_POLICY_VIOLATION, reason="Forbidden")
            return

        from app.services.demo_simulator_service import is_order_simulated

        snapshot = build_tracking_snapshot(order, is_simulated=is_order_simulated(order.id))

    channel = f"{ORDER_CHANNEL_PREFIX}{order_id}"
    await websocket.accept()
    if not await ws_manager.connect(channel, websocket):
        await websocket.close(code=1013, reason="Server busy")
        return

    try:
        await websocket.send_text(json.dumps(snapshot, default=str))
        while True:
            try:
                msg = await asyncio.wait_for(websocket.receive_text(), timeout=25.0)
                if msg == "ping":
                    await websocket.send_text(json.dumps({"type": "pong", "timestamp": utc_now().isoformat()}))
            except asyncio.TimeoutError:
                await websocket.send_text(json.dumps({"type": "ping", "timestamp": utc_now().isoformat()}))
    except WebSocketDisconnect:
        pass
    except Exception:
        pass
    finally:
        await ws_manager.disconnect(channel, websocket)


@router.websocket("/ws/notifications")
async def ws_notifications(
    websocket: WebSocket,
    token: str | None = Query(default=None),
    ticket: str | None = Query(default=None),
) -> None:
    user = await _authenticate_ws(websocket, token, ticket)
    if user is None:
        await websocket.close(code=status.WS_1008_POLICY_VIOLATION, reason="Unauthorized")
        return

    channel = f"{USER_CHANNEL_PREFIX}{user.id}"
    await websocket.accept()
    if not await ws_manager.connect(channel, websocket):
        await websocket.close(code=1013, reason="Server busy")
        return

    try:
        await websocket.send_text(json.dumps({"type": "connected", "user_id": str(user.id)}))
        while True:
            try:
                msg = await asyncio.wait_for(websocket.receive_text(), timeout=25.0)
                if msg == "ping":
                    await websocket.send_text(json.dumps({"type": "pong"}))
            except asyncio.TimeoutError:
                await websocket.send_text(json.dumps({"type": "ping"}))
    except (WebSocketDisconnect, Exception):
        pass
    finally:
        await ws_manager.disconnect(channel, websocket)


@router.websocket("/ws/admin/live")
async def ws_admin_live(
    websocket: WebSocket,
    token: str | None = Query(default=None),
    ticket: str | None = Query(default=None),
) -> None:
    user = await _authenticate_ws(websocket, token, ticket)
    if user is None or user.role != UserRole.ADMIN:
        await websocket.close(code=status.WS_1008_POLICY_VIOLATION, reason="Admin access required")
        return

    await websocket.accept()
    if not await ws_manager.connect(ADMIN_CHANNEL, websocket):
        await websocket.close(code=1013, reason="Server busy")
        return

    try:
        await websocket.send_text(json.dumps({"type": "connected", "channel": "admin_live"}))
        while True:
            try:
                msg = await asyncio.wait_for(websocket.receive_text(), timeout=25.0)
                if msg == "ping":
                    await websocket.send_text(json.dumps({"type": "pong"}))
            except asyncio.TimeoutError:
                await websocket.send_text(json.dumps({"type": "ping"}))
    except (WebSocketDisconnect, Exception):
        pass
    finally:
        await ws_manager.disconnect(ADMIN_CHANNEL, websocket)
