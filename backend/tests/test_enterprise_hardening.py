from __future__ import annotations

import uuid
from datetime import timedelta
from unittest.mock import AsyncMock, patch

import pytest
from httpx import AsyncClient
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import Settings, settings
from app.core.security import utc_now
from app.models.entities import Order, OutboxEvent, Rider
from app.models.enums import OrderStatus, PaymentStatus


def test_production_config_rejects_unsafe_defaults() -> None:
    base_prod = dict(
        _env_file=None,  # type: ignore[call-arg]
        APP_ENV="production",
        DATABASE_URL="postgresql+asyncpg://ci_user:ci_pass@db.example.com:5432/tomato_live",
        REDIS_URL="redis://redis.example.com:6379/0",
        CELERY_BROKER_URL="redis://redis.example.com:6379/1",
        CELERY_RESULT_BACKEND="redis://redis.example.com:6379/2",
        FRONTEND_URL="https://tomatolive.example.com",
        CORS_ORIGINS="https://tomatolive.example.com",
        OSRM_BASE_URL="https://osrm.example.com",
        DEBUG=False,
        COOKIE_SECURE=True,
    )

    # Missing required JWT secret must fail closed
    with pytest.raises(ValueError):
        Settings(
            **{**base_prod, "JWT_SECRET_KEY": "short", "JWT_REFRESH_SECRET_KEY": "b" * 40, "PAYMENT_WEBHOOK_SECRET": "c" * 32, "EVAL_MODE": False}
        )

    # DEMO_MODE=true rejected in production
    with pytest.raises(ValueError):
        Settings(
            **{**base_prod, "JWT_SECRET_KEY": "a" * 40, "JWT_REFRESH_SECRET_KEY": "b" * 40, "PAYMENT_WEBHOOK_SECRET": "c" * 32, "DEMO_MODE": True, "EVAL_MODE": False}
        )

    # EVAL_MODE=true rejected in production without explicit ALLOW_EVAL_IN_PRODUCTION=true
    with pytest.raises(ValueError):
        Settings(
            **{**base_prod, "JWT_SECRET_KEY": "a" * 40, "JWT_REFRESH_SECRET_KEY": "b" * 40, "PAYMENT_WEBHOOK_SECRET": "c" * 32, "DEMO_MODE": False, "EVAL_MODE": True, "ALLOW_EVAL_IN_PRODUCTION": False}
        )

    # EVAL_MODE=true allowed in production when ALLOW_EVAL_IN_PRODUCTION=true
    valid_eval = Settings(
        **{**base_prod, "JWT_SECRET_KEY": "a" * 40, "JWT_REFRESH_SECRET_KEY": "b" * 40, "PAYMENT_WEBHOOK_SECRET": "c" * 32, "DEMO_MODE": False, "EVAL_MODE": True, "ALLOW_EVAL_IN_PRODUCTION": True}
    )
    assert valid_eval.is_production is True
    assert valid_eval.EVAL_MODE is True

    valid = Settings(
        **{**base_prod, "JWT_SECRET_KEY": "a" * 40, "JWT_REFRESH_SECRET_KEY": "b" * 40, "PAYMENT_WEBHOOK_SECRET": "c" * 32, "DEMO_MODE": False, "EVAL_MODE": False}
    )
    assert valid.is_production is True
    assert valid.demo_mode_active is False


@pytest.mark.asyncio
async def test_stale_gps_and_impossible_jump_rejected(
    client: AsyncClient, db_session: AsyncSession
) -> None:
    actors = (
        await client.post(
            "/api/eval/actors",
            json={"riders": 1, "restaurants": 1, "customers": 1, "near": {"lat": 25.5941, "lng": 85.1376}, "rider_capacity": 2},
        )
    ).json()
    rider = actors["riders"][0]
    rid = uuid.UUID(rider["id"])
    hdr = {"Authorization": f"Bearer {rider['token']}"}

    now = utc_now()
    # Position rider near baseline coords & backdate last_seen_at so baseline ping is realistic and strictly newer
    rider_row = (await db_session.execute(select(Rider).where(Rider.id == rid))).scalar_one()
    rider_row.current_lat = 25.5995
    rider_row.current_lng = 85.1395
    rider_row.last_seen_at = now - timedelta(seconds=15)
    await db_session.commit()

    # First valid ping (5s ago so subsequent jump ping has deterministic dt ~5s > 0.5s)
    ok = await client.post(
        f"/api/riders/{rider['id']}/location",
        headers=hdr,
        json={"lat": 25.6000, "lng": 85.1400, "recorded_at": (now - timedelta(seconds=5)).isoformat()},
    )
    assert ok.status_code == 200

    # Stale out-of-order ping (older by 20s) MUST NOT overwrite PostgreSQL location
    stale = await client.post(
        f"/api/riders/{rider['id']}/location",
        headers=hdr,
        json={"lat": 25.5500, "lng": 85.1000, "recorded_at": (now - timedelta(seconds=20)).isoformat()},
    )
    assert stale.status_code == 200
    assert stale.json().get("accepted") is False

    rider_row = (await db_session.execute(select(Rider).where(Rider.id == rid))).scalar_one()
    assert abs((rider_row.current_lat or 0) - 25.6000) < 1e-4

    # Impossible movement jump (50+ km in ~5s) MUST return HTTP 422
    jump = await client.post(
        f"/api/riders/{rider['id']}/location",
        headers=hdr,
        json={"lat": 26.2000, "lng": 85.9000},
    )
    assert jump.status_code == 422
    assert jump.json()["error"]["code"] == "IMPOSSIBLE_GPS_JUMP"


@pytest.mark.asyncio
async def test_cancelled_order_payment_blocked_and_outbox_written(
    client: AsyncClient, db_session: AsyncSession
) -> None:
    actors = (
        await client.post(
            "/api/eval/actors",
            json={"riders": 1, "restaurants": 1, "customers": 1, "near": {"lat": 25.5941, "lng": 85.1376}, "rider_capacity": 2},
        )
    ).json()
    rest = actors["restaurants"][0]
    cust = actors["customers"][0]
    menu_id = (await client.get(f"/api/restaurants/{rest['id']}")).json()["menu_items"][0]["id"]

    order = (
        await client.post(
            "/api/orders",
            headers={"Authorization": f"Bearer {cust['token']}", "Idempotency-Key": f"c-{uuid.uuid4().hex}"},
            json={
                "restaurant_id": rest["id"],
                "items": [{"menu_item_id": menu_id, "quantity": 1}],
                "delivery_address": "Test Lane",
                "delivery_lat": 25.605,
                "delivery_lng": 85.145,
            },
        )
    ).json()

    # Cancel order -> must write durable outbox_events row
    cancel = await client.post(
        f"/api/orders/{order['id']}/status",
        headers={"Authorization": f"Bearer {cust['token']}"},
        json={"status": "CANCELLED", "note": "Changed mind"},
    )
    assert cancel.status_code == 200
    outbox_rows = (
        await db_session.execute(select(OutboxEvent).where(OutboxEvent.aggregate_id == order["id"]))
    ).scalars().all()
    assert len(outbox_rows) >= 1
    assert outbox_rows[-1].event_type == "order.cancelled"

    # Demo payment creation MUST fail with 409 on cancelled order
    with patch.object(settings, "DEMO_MODE", True), patch.object(settings, "DEMO_PAYMENT_ENABLED", True):
        pay = await client.post(
            "/api/demo/payments/create",
            headers={"Authorization": f"Bearer {cust['token']}"},
            json={"order_id": order["id"], "method": "DEMO_UPI"},
        )
        assert pay.status_code == 409
        assert pay.json()["error"]["code"] == "ORDER_CANCELLED"


@pytest.mark.asyncio
async def test_direct_claim_and_post_delivery_review(
    client: AsyncClient, db_session: AsyncSession
) -> None:
    actors = (
        await client.post(
            "/api/eval/actors",
            json={"riders": 2, "restaurants": 1, "customers": 1, "near": {"lat": 25.5941, "lng": 85.1376}, "rider_capacity": 1},
        )
    ).json()
    rest = actors["restaurants"][0]
    cust = actors["customers"][0]
    r1, r2 = actors["riders"][0], actors["riders"][1]
    menu_id = (await client.get(f"/api/restaurants/{rest['id']}")).json()["menu_items"][0]["id"]

    order = (
        await client.post(
            "/api/orders",
            headers={"Authorization": f"Bearer {cust['token']}", "Idempotency-Key": f"rev-{uuid.uuid4().hex}"},
            json={
                "restaurant_id": rest["id"],
                "items": [{"menu_item_id": menu_id, "quantity": 1}],
                "delivery_address": "Review Lane",
                "delivery_lat": 25.605,
                "delivery_lng": 85.145,
            },
        )
    ).json()

    # Mark paid + READY
    row = (await db_session.execute(select(Order).where(Order.id == uuid.UUID(order["id"])))).scalar_one()
    row.payment_status = PaymentStatus.SUCCEEDED
    row.status = OrderStatus.READY
    row.ready_at = utc_now()
    await db_session.commit()

    # Review before delivery MUST return 409
    early_rev = await client.post(
        f"/api/orders/{order['id']}/review",
        headers={"Authorization": f"Bearer {cust['token']}"},
        json={"restaurant_rating": 5},
    )
    assert early_rev.status_code == 409

    # Rider 1 claims READY order; Rider 2 MUST get 409
    c1 = await client.post(
        f"/api/riders/{r1['id']}/orders/{order['id']}/accept",
        headers={"Authorization": f"Bearer {r1['token']}"},
    )
    assert c1.status_code == 200
    c2 = await client.post(
        f"/api/riders/{r2['id']}/orders/{order['id']}/accept",
        headers={"Authorization": f"Bearer {r2['token']}"},
    )
    assert c2.status_code == 409

    # Complete pickup -> verify geofence blocks far-away delivery -> arrive at drop -> deliver
    await client.post(
        f"/api/orders/{order['id']}/status",
        headers={"Authorization": f"Bearer {r1['token']}"},
        json={"status": "PICKED_UP"},
    )
    too_far = await client.post(
        f"/api/orders/{order['id']}/status",
        headers={"Authorization": f"Bearer {r1['token']}"},
        json={"status": "DELIVERED"},
    )
    assert too_far.status_code == 409
    assert too_far.json()["error"]["code"] == "OUTSIDE_DELIVERY_RADIUS"

    r1_row = (await db_session.execute(select(Rider).where(Rider.id == uuid.UUID(r1["id"])))).scalar_one()
    r1_row.current_lat = 25.605
    r1_row.current_lng = 85.145
    await db_session.commit()

    delivered = await client.post(
        f"/api/orders/{order['id']}/status",
        headers={"Authorization": f"Bearer {r1['token']}"},
        json={"status": "DELIVERED"},
    )
    assert delivered.status_code == 200, delivered.text

    # Review succeeds once, duplicate returns 409
    ok_rev = await client.post(
        f"/api/orders/{order['id']}/review",
        headers={"Authorization": f"Bearer {cust['token']}"},
        json={"restaurant_rating": 5, "rider_rating": 5, "comment": "Super fast!"},
    )
    assert ok_rev.status_code == 201
    dup_rev = await client.post(
        f"/api/orders/{order['id']}/review",
        headers={"Authorization": f"Bearer {cust['token']}"},
        json={"restaurant_rating": 4},
    )
    assert dup_rev.status_code == 409


@pytest.mark.asyncio
async def test_prometheus_metrics_endpoint(client: AsyncClient) -> None:
    res = await client.get("/metrics")
    assert res.status_code == 200
    assert "tomato_http_requests_total" in res.text
    assert "tomato_ws_connections_active" in res.text
