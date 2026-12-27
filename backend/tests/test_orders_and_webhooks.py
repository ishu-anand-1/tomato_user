from __future__ import annotations

import json
import time

import pytest
from httpx import AsyncClient

from app.core.security import compute_webhook_signature

WEBHOOK_SECRET = "whsec_test_secret_tomato_live"


async def _setup_actors_and_order(client: AsyncClient):
    actors_resp = await client.post(
        "/api/eval/actors",
        json={
            "riders": 2,
            "restaurants": 1,
            "customers": 1,
            "near": {"lat": 25.5941, "lng": 85.1376},
            "rider_capacity": 1,
        },
    )
    assert actors_resp.status_code == 200, actors_resp.text
    actors = actors_resp.json()
    rest = actors["restaurants"][0]
    cust = actors["customers"][0]
    rider = actors["riders"][0]

    r_detail = await client.get(f"/api/restaurants/{rest['id']}")
    menu_item_id = r_detail.json()["menu_items"][0]["id"]

    order_payload = {
        "restaurant_id": rest["id"],
        "items": [{"menu_item_id": menu_item_id, "quantity": 1}],
        "delivery_address": "Test Street 42",
        "delivery_lat": 25.6000,
        "delivery_lng": 85.1400,
    }
    order_resp = await client.post(
        "/api/orders",
        headers={"Authorization": f"Bearer {cust['token']}", "Idempotency-Key": "idem-key-12345"},
        json=order_payload,
    )
    assert order_resp.status_code == 201, order_resp.text
    return actors, rest, cust, rider, order_resp.json(), order_payload


@pytest.mark.asyncio
async def test_order_idempotency_and_fsm_gates(client: AsyncClient) -> None:
    _actors, rest, cust, _rider, order, order_payload = await _setup_actors_and_order(client)

    # Duplicate request with same Idempotency-Key returns same order without duplicating
    replay = await client.post(
        "/api/orders",
        headers={"Authorization": f"Bearer {cust['token']}", "Idempotency-Key": "idem-key-12345"},
        json=order_payload,
    )
    assert replay.status_code == 200
    assert replay.headers.get("X-Idempotency-Replayed") == "true"
    assert replay.json()["id"] == order["id"]

    # Unpaid order cannot be ACCEPTED -> HTTP 409
    unpaid_accept = await client.post(
        f"/api/orders/{order['id']}/status",
        headers={"Authorization": f"Bearer {rest['token']}"},
        json={"status": "ACCEPTED"},
    )
    assert unpaid_accept.status_code == 409

    # Pay via valid signed webhook
    raw = json.dumps(
        {
            "id": "evt_ok_001",
            "type": "payment.succeeded",
            "data": {"order_id": order["id"], "amount": float(order["total"])},
        }
    ).encode("utf-8")
    sig = compute_webhook_signature(WEBHOOK_SECRET, int(time.time()), raw)
    wh = await client.post(
        "/api/payments/webhook",
        content=raw,
        headers={"Content-Type": "application/json", "X-Signature": sig},
    )
    assert wh.status_code == 200, wh.text
    assert wh.json()["payment_status"] == "SUCCEEDED"

    # Replayed webhook is safely idempotent
    wh_replay = await client.post(
        "/api/payments/webhook",
        content=raw,
        headers={"Content-Type": "application/json", "X-Signature": sig},
    )
    assert wh_replay.status_code == 200
    assert wh_replay.json()["status"] == "already_processed"

    # Illegal transition PLACED -> READY -> HTTP 409
    skip_ready = await client.post(
        f"/api/orders/{order['id']}/status",
        headers={"Authorization": f"Bearer {rest['token']}"},
        json={"status": "READY"},
    )
    assert skip_ready.status_code == 409

    # Legal transitions: PLACED -> ACCEPTED -> READY
    acc = await client.post(
        f"/api/orders/{order['id']}/status",
        headers={"Authorization": f"Bearer {rest['token']}"},
        json={"status": "ACCEPTED"},
    )
    assert acc.status_code == 200
    assert acc.json()["status"] == "ACCEPTED"

    ready = await client.post(
        f"/api/orders/{order['id']}/status",
        headers={"Authorization": f"Bearer {rest['token']}"},
        json={"status": "READY"},
    )
    assert ready.status_code == 200
    assert ready.json()["status"] == "READY"


@pytest.mark.asyncio
async def test_webhook_rejects_invalid_and_stale_signatures(client: AsyncClient) -> None:
    _actors, _rest, _cust, _rider, order, _ = await _setup_actors_and_order(client)
    raw = json.dumps(
        {
            "id": "evt_bad_001",
            "type": "payment.succeeded",
            "data": {"order_id": order["id"], "amount": float(order["total"])},
        }
    ).encode("utf-8")

    # Wrong signature
    bad = await client.post(
        "/api/payments/webhook",
        content=raw,
        headers={"Content-Type": "application/json", "X-Signature": f"t={int(time.time())},v1=deadbeef"},
    )
    assert bad.status_code == 401

    # Stale timestamp
    old_ts = int(time.time()) - 3600
    old_sig = compute_webhook_signature(WEBHOOK_SECRET, old_ts, raw)
    stale = await client.post(
        "/api/payments/webhook",
        content=raw,
        headers={"Content-Type": "application/json", "X-Signature": old_sig},
    )
    assert stale.status_code == 401
