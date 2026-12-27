from __future__ import annotations

import uuid
from datetime import timedelta
from decimal import Decimal
from unittest.mock import AsyncMock, patch

import pytest
from httpx import AsyncClient
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.security import utc_now
from app.models.entities import Order, Rider, RiderOffer
from app.models.enums import OfferStatus, OrderStatus, PaymentStatus
from app.services.dispatch_service import accept_rider_offer, dispatch_next_rider_for_order


@pytest.mark.asyncio
async def test_offer_expiration_and_late_acceptance_rejected(
    client: AsyncClient, db_session: AsyncSession
) -> None:
    actors = (
        await client.post(
            "/api/eval/actors",
            json={
                "riders": 1,
                "restaurants": 1,
                "customers": 1,
                "near": {"lat": 25.5941, "lng": 85.1376},
                "rider_capacity": 1,
            },
        )
    ).json()
    rest = actors["restaurants"][0]
    cust = actors["customers"][0]
    rider = actors["riders"][0]

    r_detail = (await client.get(f"/api/restaurants/{rest['id']}")).json()
    menu_item_id = r_detail["menu_items"][0]["id"]

    order = (
        await client.post(
            "/api/orders",
            headers={"Authorization": f"Bearer {cust['token']}", "Idempotency-Key": f"k-{uuid.uuid4().hex}"},
            json={
                "restaurant_id": rest["id"],
                "items": [{"menu_item_id": menu_item_id, "quantity": 1}],
                "delivery_address": "Drop Lane",
                "delivery_lat": 25.60,
                "delivery_lng": 85.14,
            },
        )
    ).json()

    # Force READY & paid state directly for dispatch unit test
    order_row = (await db_session.execute(select(Order).where(Order.id == uuid.UUID(order["id"])))).scalar_one()
    order_row.payment_status = PaymentStatus.SUCCEEDED
    order_row.status = OrderStatus.READY
    order_row.ready_at = utc_now()

    rider_row = (await db_session.execute(select(Rider).where(Rider.id == uuid.UUID(rider["id"])))).scalar_one()
    rider_row.reserved_capacity_count = 1
    expired_offer = RiderOffer(
        order_id=order_row.id,
        rider_id=rider_row.id,
        attempt_number=1,
        distance_km=0.5,
        estimated_pickup_minutes=2,
        payout_estimate=Decimal("40.00"),
        status=OfferStatus.PENDING,
        expires_at=utc_now() - timedelta(seconds=5),
    )
    db_session.add(expired_offer)
    await db_session.commit()

    # Late acceptance must return HTTP 409
    acc = await client.post(
        f"/api/riders/{rider['id']}/offers/{expired_offer.id}/accept",
        headers={"Authorization": f"Bearer {rider['token']}"},
    )
    assert acc.status_code == 409
    assert acc.json()["error"]["code"] == "OFFER_EXPIRED"


@pytest.mark.asyncio
async def test_double_assignment_prevented_and_capacity_enforced(
    client: AsyncClient, db_session: AsyncSession
) -> None:
    actors = (
        await client.post(
            "/api/eval/actors",
            json={
                "riders": 2,
                "restaurants": 1,
                "customers": 1,
                "near": {"lat": 25.5941, "lng": 85.1376},
                "rider_capacity": 1,
            },
        )
    ).json()
    rest = actors["restaurants"][0]
    cust = actors["customers"][0]
    rider1, rider2 = actors["riders"][0], actors["riders"][1]

    r_detail = (await client.get(f"/api/restaurants/{rest['id']}")).json()
    menu_item_id = r_detail["menu_items"][0]["id"]

    order = (
        await client.post(
            "/api/orders",
            headers={"Authorization": f"Bearer {cust['token']}", "Idempotency-Key": f"d-{uuid.uuid4().hex}"},
            json={
                "restaurant_id": rest["id"],
                "items": [{"menu_item_id": menu_item_id, "quantity": 1}],
                "delivery_address": "Drop Lane",
                "delivery_lat": 25.60,
                "delivery_lng": 85.14,
            },
        )
    ).json()

    order_row = (await db_session.execute(select(Order).where(Order.id == uuid.UUID(order["id"])))).scalar_one()
    order_row.payment_status = PaymentStatus.SUCCEEDED
    order_row.status = OrderStatus.READY
    order_row.ready_at = utc_now()

    r1 = (await db_session.execute(select(Rider).where(Rider.id == uuid.UUID(rider1["id"])))).scalar_one()
    r2 = (await db_session.execute(select(Rider).where(Rider.id == uuid.UUID(rider2["id"])))).scalar_one()
    r1.reserved_capacity_count = 1
    r2.reserved_capacity_count = 1

    off1 = RiderOffer(
        order_id=order_row.id,
        rider_id=r1.id,
        attempt_number=1,
        distance_km=0.4,
        estimated_pickup_minutes=2,
        payout_estimate=Decimal("40.00"),
        status=OfferStatus.PENDING,
        expires_at=utc_now() + timedelta(seconds=30),
    )
    off2 = RiderOffer(
        order_id=order_row.id,
        rider_id=r2.id,
        attempt_number=2,
        distance_km=0.7,
        estimated_pickup_minutes=3,
        payout_estimate=Decimal("40.00"),
        status=OfferStatus.PENDING,
        expires_at=utc_now() + timedelta(seconds=30),
    )
    db_session.add_all([off1, off2])
    await db_session.commit()

    # Rider 1 accepts successfully
    res1 = await client.post(
        f"/api/riders/{rider1['id']}/offers/{off1.id}/accept",
        headers={"Authorization": f"Bearer {rider1['token']}"},
    )
    assert res1.status_code == 200, res1.text

    # Rider 2 tries to accept the same order -> MUST be rejected with HTTP 409
    res2 = await client.post(
        f"/api/riders/{rider2['id']}/offers/{off2.id}/accept",
        headers={"Authorization": f"Bearer {rider2['token']}"},
    )
    assert res2.status_code == 409

    # Verify Rider 1 is at full capacity (1/1)
    r1_refreshed = (await db_session.execute(select(Rider).where(Rider.id == r1.id))).scalar_one()
    assert r1_refreshed.active_orders_count == 1
    assert r1_refreshed.is_available is False


@pytest.mark.asyncio
async def test_eval_actors_counts_and_ai_isolation(client: AsyncClient) -> None:
    actors = (
        await client.post(
            "/api/eval/actors",
            json={
                "riders": 3,
                "restaurants": 2,
                "customers": 2,
                "near": {"lat": 25.5941, "lng": 85.1376},
                "rider_capacity": 2,
            },
        )
    ).json()
    assert len(actors["riders"]) == 3
    assert len(actors["restaurants"]) == 2
    assert len(actors["customers"]) == 2

    cust1, cust2 = actors["customers"][0], actors["customers"][1]
    rest = actors["restaurants"][0]
    menu_item_id = (await client.get(f"/api/restaurants/{rest['id']}")).json()["menu_items"][0]["id"]

    order1 = (
        await client.post(
            "/api/orders",
            headers={"Authorization": f"Bearer {cust1['token']}", "Idempotency-Key": f"ai-{uuid.uuid4().hex}"},
            json={
                "restaurant_id": rest["id"],
                "items": [{"menu_item_id": menu_item_id, "quantity": 1}],
                "delivery_address": "Private St",
                "delivery_lat": 25.60,
                "delivery_lng": 85.14,
            },
        )
    ).json()

    # Customer 2 asks AI about Customer 1's order -> MUST NOT leak details!
    ai_resp = await client.post(
        "/api/support/ask",
        headers={"Authorization": f"Bearer {cust2['token']}"},
        json={"message": "Where is this order?", "order_id": order1["id"]},
    )
    assert ai_resp.status_code == 200
    body = ai_resp.json()
    assert "could not access" in body["answer"].lower() or "permission" in body["answer"].lower()
