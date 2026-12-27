from __future__ import annotations

import uuid
from unittest.mock import AsyncMock, patch

import pytest
from httpx import AsyncClient
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import Settings, settings
from app.models.entities import DeliveryEvent, OutboxEvent, Payment


async def _create_order(client: AsyncClient):
    actors = (
        await client.post(
            "/api/eval/actors",
            json={
                "riders": 1,
                "restaurants": 1,
                "customers": 2,
                "near": {"lat": 25.5941, "lng": 85.1376},
                "rider_capacity": 2,
            },
        )
    ).json()
    rest = actors["restaurants"][0]
    cust1, cust2 = actors["customers"][0], actors["customers"][1]
    rider = actors["riders"][0]
    menu_item_id = (await client.get(f"/api/restaurants/{rest['id']}")).json()["menu_items"][0]["id"]

    order = (
        await client.post(
            "/api/orders",
            headers={"Authorization": f"Bearer {cust1['token']}", "Idempotency-Key": f"demo-{uuid.uuid4().hex}"},
            json={
                "restaurant_id": rest["id"],
                "items": [{"menu_item_id": menu_item_id, "quantity": 1}],
                "delivery_address": "Demo Destination",
                "delivery_lat": 25.605,
                "delivery_lng": 85.145,
            },
        )
    ).json()
    return cust1, cust2, rest, rider, order


@pytest.mark.asyncio
async def test_demo_payment_failure_retry_and_idempotent_success(client: AsyncClient) -> None:
    cust1, cust2, rest, _rider, order = await _create_order(client)

    with (
        patch.object(settings, "DEMO_MODE", True),
        patch.object(settings, "DEMO_PAYMENT_ENABLED", True),
        patch.object(settings, "DEMO_AUTO_ACCEPT_RESTAURANT", False),
        patch.object(settings, "DEMO_RIDER_SIMULATION", False),
        patch("app.services.payment_service.publish_event", new=AsyncMock()),
    ):
        # Another customer CANNOT create a demo payment for cust1's order
        forbid = await client.post(
            "/api/demo/payments/create",
            headers={"Authorization": f"Bearer {cust2['token']}"},
            json={"order_id": order["id"], "method": "DEMO_UPI"},
        )
        assert forbid.status_code == 403

        # Owner creates demo payment
        create_res = await client.post(
            "/api/demo/payments/create",
            headers={"Authorization": f"Bearer {cust1['token']}"},
            json={"order_id": order["id"], "method": "DEMO_UPI"},
        )
        assert create_res.status_code == 200, create_res.text
        pay_id = create_res.json()["payment_id"]
        assert create_res.json()["payment_status"] == "PENDING"

        # Simulate failure -> order MUST remain unpaid (not SUCCEEDED)
        fail_res = await client.post(
            f"/api/demo/payments/{pay_id}/simulate-failure",
            headers={"Authorization": f"Bearer {cust1['token']}"},
            json={"reason": "Test decline"},
        )
        assert fail_res.status_code == 200
        assert fail_res.json()["payment_status"] == "FAILED"

        order_after_fail = (
            await client.get(f"/api/orders/{order['id']}", headers={"Authorization": f"Bearer {cust1['token']}"})
        ).json()
        assert order_after_fail["payment_status"] == "FAILED"

        # Retry succeeds through shared internal payment-success handler
        ok_res = await client.post(
            f"/api/demo/payments/{pay_id}/simulate-success",
            headers={"Authorization": f"Bearer {cust1['token']}"},
        )
        assert ok_res.status_code == 200
        assert ok_res.json()["payment_status"] == "SUCCEEDED"

        # Duplicate success call is safely idempotent
        dup_res = await client.post(
            f"/api/demo/payments/{pay_id}/simulate-success",
            headers={"Authorization": f"Bearer {cust1['token']}"},
        )
        assert dup_res.status_code == 200
        assert dup_res.json()["payment_status"] == "SUCCEEDED"

        # Payment detail endpoint blocks other customer (IDOR protection)
        other_get = await client.get(
            f"/api/payments/{pay_id}",
            headers={"Authorization": f"Bearer {cust2['token']}"},
        )
        assert other_get.status_code == 403

        # Restaurant can now accept paid order
        acc = await client.post(
            f"/api/orders/{order['id']}/status",
            headers={"Authorization": f"Bearer {rest['token']}"},
            json={"status": "ACCEPTED"},
        )
        assert acc.status_code == 200
        assert acc.json()["status"] == "ACCEPTED"


@pytest.mark.asyncio
async def test_demo_payment_blocked_when_demo_mode_disabled(client: AsyncClient) -> None:
    cust1, _cust2, _rest, _rider, order = await _create_order(client)

    with patch.object(settings, "DEMO_MODE", False):
        res = await client.post(
            "/api/demo/payments/create",
            headers={"Authorization": f"Bearer {cust1['token']}"},
            json={"order_id": order["id"], "method": "DEMO_CARD"},
        )
        assert res.status_code == 403
        assert res.json()["error"]["code"] == "DEMO_PAYMENT_DISABLED"


@pytest.mark.asyncio
async def test_order_route_endpoint_returns_geometry(client: AsyncClient) -> None:
    cust1, _cust2, _rest, _rider, order = await _create_order(client)
    with patch.object(settings, "DEMO_ROUTE_PROVIDER", "approximate"):
        res = await client.get(
            f"/api/orders/{order['id']}/route",
            headers={"Authorization": f"Bearer {cust1['token']}"},
        )
        assert res.status_code == 200, res.text
        data = res.json()
        assert data["provider"] == "approximate_demo"
        assert data["is_road_route"] is False
        assert len(data["geometry"]) >= 2


@pytest.mark.asyncio
async def test_demo_payment_rejects_other_customer_and_double_pay_is_noop(
    client: AsyncClient, db_session: AsyncSession
) -> None:
    cust1, cust2, _rest, _rider, order = await _create_order(client)

    with (
        patch.object(settings, "DEMO_MODE", True),
        patch.object(settings, "DEMO_PAYMENT_ENABLED", True),
        patch.object(settings, "DEMO_AUTO_ACCEPT_RESTAURANT", False),
        patch.object(settings, "DEMO_RIDER_SIMULATION", False),
        patch("app.services.payment_service.publish_event", new=AsyncMock()),
    ):
        # Unauthenticated request must be rejected
        unauth = await client.post("/api/demo/payments/create", json={"order_id": order["id"], "method": "DEMO_UPI"})
        assert unauth.status_code == 401

        # Owner creates demo payment
        create_res = await client.post(
            "/api/demo/payments/create",
            headers={"Authorization": f"Bearer {cust1['token']}"},
            json={"order_id": order["id"], "method": "DEMO_CARD"},
        )
        assert create_res.status_code == 200, create_res.text
        pay_id = create_res.json()["payment_id"]
        assert str(create_res.json()["amount"]) == str(order["total"])

        # Another customer CANNOT create, succeed, fail, or inspect cust1's payment
        assert (
            await client.post(
                "/api/demo/payments/create",
                headers={"Authorization": f"Bearer {cust2['token']}"},
                json={"order_id": order["id"], "method": "DEMO_CARD"},
            )
        ).status_code == 403
        assert (
            await client.post(
                f"/api/demo/payments/{pay_id}/simulate-success",
                headers={"Authorization": f"Bearer {cust2['token']}"},
            )
        ).status_code == 403
        assert (
            await client.post(
                f"/api/demo/payments/{pay_id}/simulate-failure",
                headers={"Authorization": f"Bearer {cust2['token']}"},
            )
        ).status_code == 403
        assert (
            await client.get(
                f"/api/payments/{pay_id}",
                headers={"Authorization": f"Bearer {cust2['token']}"},
            )
        ).status_code == 403

        # Pay once
        first = await client.post(
            f"/api/demo/payments/{pay_id}/simulate-success",
            headers={"Authorization": f"Bearer {cust1['token']}"},
        )
        assert first.status_code == 200, first.text
        assert first.json()["payment_status"] == "SUCCEEDED"

        order_uuid = uuid.UUID(order["id"])
        pay_events_after_first = int(
            (
                await db_session.execute(
                    select(func.count(DeliveryEvent.id)).where(
                        DeliveryEvent.order_id == order_uuid,
                        DeliveryEvent.event_type == "PAYMENT_SUCCEEDED",
                    )
                )
            ).scalar()
            or 0
        )
        outbox_after_first = int(
            (
                await db_session.execute(
                    select(func.count(OutboxEvent.id)).where(
                        OutboxEvent.aggregate_id == order["id"],
                        OutboxEvent.event_type == "payment.succeeded",
                    )
                )
            ).scalar()
            or 0
        )
        payments_after_first = int(
            (
                await db_session.execute(
                    select(func.count(Payment.id)).where(Payment.order_id == order_uuid)
                )
            ).scalar()
            or 0
        )

        # Pay twice (both create and simulate-success) -> ZERO extra rows or events
        second_create = await client.post(
            "/api/demo/payments/create",
            headers={"Authorization": f"Bearer {cust1['token']}"},
            json={"order_id": order["id"], "method": "DEMO_CARD"},
        )
        assert second_create.status_code == 200
        assert second_create.json()["payment_status"] == "SUCCEEDED"

        second = await client.post(
            f"/api/demo/payments/{pay_id}/simulate-success",
            headers={"Authorization": f"Bearer {cust1['token']}"},
        )
        assert second.status_code == 200
        assert second.json()["payment_status"] == "SUCCEEDED"
        assert second.json()["automation_started"] is False

        pay_events_after_second = int(
            (
                await db_session.execute(
                    select(func.count(DeliveryEvent.id)).where(
                        DeliveryEvent.order_id == order_uuid,
                        DeliveryEvent.event_type == "PAYMENT_SUCCEEDED",
                    )
                )
            ).scalar()
            or 0
        )
        outbox_after_second = int(
            (
                await db_session.execute(
                    select(func.count(OutboxEvent.id)).where(
                        OutboxEvent.aggregate_id == order["id"],
                        OutboxEvent.event_type == "payment.succeeded",
                    )
                )
            ).scalar()
            or 0
        )
        payments_after_second = int(
            (
                await db_session.execute(
                    select(func.count(Payment.id)).where(Payment.order_id == order_uuid)
                )
            ).scalar()
            or 0
        )

        assert pay_events_after_second == pay_events_after_first == 1
        assert outbox_after_second == outbox_after_first == 1
        assert payments_after_second == payments_after_first == 1


def test_allow_demo_payment_in_production_flag() -> None:
    base_prod = dict(
        _env_file=None,  # type: ignore[call-arg]
        APP_ENV="production",
        DATABASE_URL="postgresql+asyncpg://ci_user:ci_pass@db.example.com:5432/tomato_live",
        REDIS_URL="redis://redis.example.com:6379/0",
        CELERY_BROKER_URL="redis://redis.example.com:6379/1",
        CELERY_RESULT_BACKEND="redis://redis.example.com:6379/2",
        JWT_SECRET_KEY="a" * 40,
        JWT_REFRESH_SECRET_KEY="b" * 40,
        PAYMENT_WEBHOOK_SECRET="c" * 32,
        FRONTEND_URL="https://tomatolive.example.com",
        CORS_ORIGINS="https://tomatolive.example.com",
        OSRM_BASE_URL="https://osrm.example.com",
        DEBUG=False,
        EVAL_MODE=False,
        COOKIE_SECURE=True,
    )

    # Flag false (default) keeps current behaviour: rejects DEMO_MODE=true & DEMO_PAYMENT_ENABLED=true
    with pytest.raises(ValueError):
        Settings(**{**base_prod, "DEMO_MODE": True, "DEMO_PAYMENT_ENABLED": True, "ALLOW_DEMO_PAYMENT_IN_PRODUCTION": False})

    # Flag true allows DEMO_MODE=true + DEMO_PAYMENT_ENABLED=true when other demo automation is off
    allowed = Settings(
        **{
            **base_prod,
            "DEMO_MODE": True,
            "DEMO_PAYMENT_ENABLED": True,
            "ALLOW_DEMO_PAYMENT_IN_PRODUCTION": True,
            "DEMO_AUTO_ACCEPT_RESTAURANT": False,
            "DEMO_RIDER_SIMULATION": False,
            "DEMO_AUTO_COMPLETE_DELIVERY": False,
        }
    )
    assert allowed.demo_payment_active is True
    assert allowed.demo_auto_accept_active is False
    assert allowed.demo_rider_sim_active is False

    # Even with flag true, auto-accept, rider simulation, and auto-complete MUST be rejected in production
    with pytest.raises(ValueError):
        Settings(**{**base_prod, "DEMO_MODE": True, "DEMO_PAYMENT_ENABLED": True, "ALLOW_DEMO_PAYMENT_IN_PRODUCTION": True, "DEMO_AUTO_ACCEPT_RESTAURANT": True})
    with pytest.raises(ValueError):
        Settings(**{**base_prod, "DEMO_MODE": True, "DEMO_PAYMENT_ENABLED": True, "ALLOW_DEMO_PAYMENT_IN_PRODUCTION": True, "DEMO_RIDER_SIMULATION": True})
    with pytest.raises(ValueError):
        Settings(**{**base_prod, "DEMO_MODE": True, "DEMO_PAYMENT_ENABLED": True, "ALLOW_DEMO_PAYMENT_IN_PRODUCTION": True, "DEMO_AUTO_COMPLETE_DELIVERY": True})
