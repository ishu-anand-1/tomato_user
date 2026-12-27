from __future__ import annotations

import uuid
from unittest.mock import AsyncMock, patch

import pytest
from httpx import AsyncClient

from app.core.config import settings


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
