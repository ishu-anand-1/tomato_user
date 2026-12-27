from __future__ import annotations

import json
import time
import uuid
from datetime import timedelta
from decimal import Decimal
from unittest.mock import AsyncMock, patch

import pytest
from httpx import AsyncClient
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.security import compute_webhook_signature, utc_now
from app.models.entities import Order, Rider, RiderOffer
from app.models.enums import OfferStatus, OrderStatus, PaymentStatus

WEBHOOK_SECRET = "whsec_test_secret_tomato_live"


async def _provision(client: AsyncClient, riders: int = 2, restaurants: int = 2, customers: int = 2):
    resp = await client.post(
        "/api/eval/actors",
        json={
            "riders": riders,
            "restaurants": restaurants,
            "customers": customers,
            "near": {"lat": 20.2961, "lng": 85.8245},
            "rider_capacity": 2,
        },
    )
    assert resp.status_code == 200, resp.text
    return resp.json()


async def _create_order(client: AsyncClient, cust: dict, rest: dict):
    menu_id = (await client.get(f"/api/restaurants/{rest['id']}")).json()["menu_items"][0]["id"]
    res = await client.post(
        "/api/orders",
        headers={"Authorization": f"Bearer {cust['token']}", "Idempotency-Key": f"cc-{uuid.uuid4().hex}"},
        json={
            "restaurant_id": rest["id"],
            "items": [{"menu_item_id": menu_id, "quantity": 1}],
            "delivery_address": "Bhubaneswar Evaluation St",
            "delivery_lat": 20.305,
            "delivery_lng": 85.832,
        },
    )
    assert res.status_code == 201, res.text
    return res.json()


@pytest.mark.asyncio
async def test_offer_accept_idempotent_retry_and_exact_offers_shape(
    client: AsyncClient, db_session: AsyncSession
) -> None:
    actors = await _provision(client, riders=2, restaurants=1, customers=1)
    r1, r2 = actors["riders"][0], actors["riders"][1]
    order = await _create_order(client, actors["customers"][0], actors["restaurants"][0])

    row = (await db_session.execute(select(Order).where(Order.id == uuid.UUID(order["id"])))).scalar_one()
    row.payment_status = PaymentStatus.SUCCEEDED
    row.status = OrderStatus.READY
    row.ready_at = utc_now()

    rider_row = (await db_session.execute(select(Rider).where(Rider.id == uuid.UUID(r1["id"])))).scalar_one()
    rider_row.reserved_capacity_count = 1
    offer = RiderOffer(
        order_id=row.id,
        rider_id=rider_row.id,
        attempt_number=1,
        distance_km=0.5,
        estimated_pickup_minutes=2,
        payout_estimate=Decimal("40.00"),
        status=OfferStatus.PENDING,
        expires_at=utc_now() + timedelta(seconds=30),
    )
    db_session.add(offer)
    await db_session.commit()

    # Exact GET /api/riders/{id}/offers contract
    list_res = await client.get(f"/api/riders/{r1['id']}/offers", headers={"Authorization": f"Bearer {r1['token']}"})
    assert list_res.status_code == 200
    offers = list_res.json()["offers"]
    assert len(offers) == 1
    assert offers[0]["offer_id"] == str(offer.id)
    assert offers[0]["order_id"] == order["id"]

    # Another rider cannot inspect or accept r1's offer
    assert (await client.get(f"/api/riders/{r1['id']}/offers", headers={"Authorization": f"Bearer {r2['token']}"})).status_code == 403
    assert (await client.post(f"/api/riders/{r1['id']}/offers/{offer.id}/accept", headers={"Authorization": f"Bearer {r2['token']}"})).status_code == 403

    # First acceptance succeeds
    a1 = await client.post(f"/api/riders/{r1['id']}/offers/{offer.id}/accept", headers={"Authorization": f"Bearer {r1['token']}"})
    assert a1.status_code == 200

    # Idempotent retry by SAME rider returns 200 OK with same assignment (no double assign!)
    a2 = await client.post(f"/api/riders/{r1['id']}/offers/{offer.id}/accept", headers={"Authorization": f"Bearer {r1['token']}"})
    assert a2.status_code == 200
    assert a2.json()["assignment_id"] == a1.json()["assignment_id"]
    assert a2.json().get("idempotent_replay") is True


@pytest.mark.asyncio
async def test_offline_rider_cannot_accept_and_rbac_isolation(
    client: AsyncClient, db_session: AsyncSession
) -> None:
    actors = await _provision(client, riders=2, restaurants=2, customers=2)
    r1, r2 = actors["riders"][0], actors["riders"][1]
    rest1, rest2 = actors["restaurants"][0], actors["restaurants"][1]
    cust1, cust2 = actors["customers"][0], actors["customers"][1]
    order = await _create_order(client, cust1, rest1)

    # Cross-customer, cross-restaurant, cross-rider order reads blocked (403)
    assert (await client.get(f"/api/orders/{order['id']}", headers={"Authorization": f"Bearer {cust2['token']}"})).status_code == 403
    assert (await client.get(f"/api/orders/{order['id']}", headers={"Authorization": f"Bearer {rest2['token']}"})).status_code == 403
    assert (await client.post(f"/api/orders/{order['id']}/status", headers={"Authorization": f"Bearer {rest2['token']}", "Content-Type": "application/json"}, json={"status": "CANCELLED"})).status_code == 403
    assert (await client.get("/api/admin/metrics", headers={"Authorization": f"Bearer {cust1['token']}"})).status_code == 403
    assert (await client.post(f"/api/riders/{r1['id']}/location", headers={"Authorization": f"Bearer {r2['token']}"}, json={"lat": 20.296, "lng": 85.825})).status_code == 403

    # Offline rider cannot accept offer -> 409
    row = (await db_session.execute(select(Order).where(Order.id == uuid.UUID(order["id"])))).scalar_one()
    row.payment_status = PaymentStatus.SUCCEEDED
    row.status = OrderStatus.READY
    rider_row = (await db_session.execute(select(Rider).where(Rider.id == uuid.UUID(r1["id"])))).scalar_one()
    rider_row.is_online = False
    rider_row.reserved_capacity_count = 1
    offer = RiderOffer(
        order_id=row.id,
        rider_id=rider_row.id,
        attempt_number=1,
        distance_km=0.5,
        estimated_pickup_minutes=2,
        payout_estimate=Decimal("40.00"),
        status=OfferStatus.PENDING,
        expires_at=utc_now() + timedelta(seconds=30),
    )
    db_session.add(offer)
    await db_session.commit()

    off_acc = await client.post(f"/api/riders/{r1['id']}/offers/{offer.id}/accept", headers={"Authorization": f"Bearer {r1['token']}"})
    assert off_acc.status_code == 409
    assert off_acc.json()["error"]["code"] == "RIDER_OFFLINE"


@pytest.mark.asyncio
async def test_payment_webhook_edge_cases(client: AsyncClient) -> None:
    actors = await _provision(client, riders=1, restaurants=1, customers=1)
    order = await _create_order(client, actors["customers"][0], actors["restaurants"][0])

    raw_valid = json.dumps(
        {"id": f"wh_{uuid.uuid4().hex}", "type": "payment.succeeded", "data": {"order_id": order["id"], "amount": float(order["total"])}}
    ).encode("utf-8")

    # Missing signature -> 401
    assert (await client.post("/api/payments/webhook", content=raw_valid, headers={"Content-Type": "application/json"})).status_code == 401

    # Wrong amount -> 400
    raw_wrong_amt = json.dumps(
        {"id": f"wh_{uuid.uuid4().hex}", "type": "payment.succeeded", "data": {"order_id": order["id"], "amount": 1.0}}
    ).encode("utf-8")
    sig_amt = compute_webhook_signature(WEBHOOK_SECRET, int(time.time()), raw_wrong_amt)
    assert (await client.post("/api/payments/webhook", content=raw_wrong_amt, headers={"Content-Type": "application/json", "X-Signature": sig_amt})).status_code == 400

    # Wrong order ID -> 404
    raw_bad_oid = json.dumps(
        {"id": f"wh_{uuid.uuid4().hex}", "type": "payment.succeeded", "data": {"order_id": str(uuid.uuid4()), "amount": 100.0}}
    ).encode("utf-8")
    sig_oid = compute_webhook_signature(WEBHOOK_SECRET, int(time.time()), raw_bad_oid)
    assert (await client.post("/api/payments/webhook", content=raw_bad_oid, headers={"Content-Type": "application/json", "X-Signature": sig_oid})).status_code == 404


@pytest.mark.asyncio
async def test_readiness_ws_ticket_and_ai_grounding(client: AsyncClient) -> None:
    actors = await _provision(client, riders=1, restaurants=1, customers=1)
    cust = actors["customers"][0]
    order = await _create_order(client, cust, actors["restaurants"][0])

    # /ready returns 200 when DB & mocked Redis are up
    with patch("app.api.health.ping_redis", new=AsyncMock(return_value=True)):
        rdy = await client.get("/ready")
        assert rdy.status_code == 200
        assert rdy.json()["ready"] is True

    # Single-use WS ticket endpoint
    with patch("app.api.auth.create_ws_ticket", new=AsyncMock(return_value="tkt_test_abc")):
        tk = await client.post("/api/auth/ws-ticket", headers={"Authorization": f"Bearer {cust['token']}"})
        assert tk.status_code == 200
        assert tk.json()["ticket"] == "tkt_test_abc"
        assert tk.json()["expires_in"] == 30

    # AI Support grounded answer matches actual DB order status & payment state
    ai_res = await client.post(
        "/api/support/ask",
        headers={"Authorization": f"Bearer {cust['token']}"},
        json={"message": "Where is my order and why is it late?", "order_id": order["id"]},
    )
    assert ai_res.status_code == 200
    body = ai_res.json()
    assert body["grounded"] is True
    assert "PLACED" in body["answer"]
    assert "PENDING" in body["answer"]
