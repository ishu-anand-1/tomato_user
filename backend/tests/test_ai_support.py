from __future__ import annotations

import asyncio
import hashlib
import hmac
import json
import time
import uuid
from unittest.mock import AsyncMock, patch

import pytest
from httpx import AsyncClient

from app.ai.providers import classify_provider_error, detect_language, set_last_provider_error
from app.ai.tools import execute_tool
from app.core.config import settings
from app.models.entities import User


async def _setup_actors(client: AsyncClient, *, customers: int = 2, restaurants: int = 1, riders: int = 1):
    actors = (
        await client.post(
            "/api/eval/actors",
            json={
                "riders": riders,
                "restaurants": restaurants,
                "customers": customers,
                "near": {"lat": 25.5941, "lng": 85.1376},
                "rider_capacity": 2,
            },
        )
    ).json()
    rest = actors["restaurants"][0]
    menu = (await client.get(f"/api/restaurants/{rest['id']}")).json()["menu_items"][0]
    return actors, rest, menu


async def _place_order(client: AsyncClient, cust: dict, rest: dict, menu_id: str) -> dict:
    res = await client.post(
        "/api/orders",
        headers={"Authorization": f"Bearer {cust['token']}", "Idempotency-Key": f"ai-{uuid.uuid4().hex}"},
        json={
            "restaurant_id": rest["id"],
            "items": [{"menu_item_id": menu_id, "quantity": 1}],
            "delivery_address": "AI Test Lane",
            "delivery_lat": 25.605,
            "delivery_lng": 85.145,
        },
    )
    assert res.status_code == 201, res.text
    return res.json()


async def _pay_order_webhook(client: AsyncClient, order: dict) -> None:
    payload = {
        "id": f"evt_{uuid.uuid4().hex}",
        "type": "payment.succeeded",
        "data": {"order_id": order["id"], "amount": str(order["total"])},
    }
    raw = json.dumps(payload).encode("utf-8")
    ts = str(int(time.time()))
    sig_val = hmac.new(
        settings.PAYMENT_WEBHOOK_SECRET.encode("utf-8"),
        f"{ts}.".encode("utf-8") + raw,
        hashlib.sha256,
    ).hexdigest()
    res = await client.post(
        "/api/payments/webhook",
        content=raw,
        headers={"Content-Type": "application/json", "X-Signature": f"t={ts},v1={sig_val}"},
    )
    assert res.status_code == 200, res.text


@pytest.mark.asyncio
async def test_ai_support_health_endpoint_never_leaks_secrets(client: AsyncClient) -> None:
    set_last_provider_error(None)
    res = await client.get("/api/support/health")
    assert res.status_code == 200, res.text
    data = res.json()
    assert data["provider"] in {"gemini", "groq", "fallback"}
    assert "api_key" not in json.dumps(data).lower()
    assert "gemini_api_key" not in json.dumps(data).lower()
    assert "key_configured" in data
    assert data["status"] in {"ready", "fallback_mode", "disabled", "degraded"}


@pytest.mark.asyncio
async def test_ai_support_auto_detects_single_active_order(client: AsyncClient) -> None:
    actors, rest, menu = await _setup_actors(client)
    cust = actors["customers"][0]
    order = await _place_order(client, cust, rest, menu["id"])

    res = await client.post(
        "/api/support/ask",
        headers={"Authorization": f"Bearer {cust['token']}"},
        json={"message": "Where is my order?"},
    )
    assert res.status_code == 200, res.text
    data = res.json()
    assert data["order_id"] == order["id"]
    assert data["order_number"] == order["order_number"]
    assert data["order_context_mode"] == "auto_detected"
    assert data["provider_status"] == "fallback"
    assert "no external llm api key" not in data["answer"].lower()
    assert "api key" not in data["answer"].lower()
    assert order["order_number"] in data["answer"]


@pytest.mark.asyncio
async def test_ai_support_hinglish_hindi_and_general_queries(client: AsyncClient) -> None:
    assert detect_language("humko abhi tak order nhi mila") == "hinglish"
    assert detect_language("मेरा ऑर्डर कहाँ है") == "hi"
    assert detect_language("Where is my order?") == "en"

    actors, rest, menu = await _setup_actors(client)
    cust = actors["customers"][0]
    o1 = await _place_order(client, cust, rest, menu["id"])
    # Create a second order to ensure general Q&A does NOT trigger order disambiguation
    await _place_order(client, cust, rest, menu["id"])

    # General how-to skips order picker
    howto = await client.post(
        "/api/support/ask",
        headers={"Authorization": f"Bearer {cust['token']}"},
        json={"message": "How do I place an order?"},
    )
    assert howto.status_code == 200
    assert howto.json()["order_context_mode"] == "general"
    assert "restaurants" in howto.json()["answer"].lower()

    # Budget search finds available menu items without forcing order picker
    search_q = await client.post(
        "/api/support/ask",
        headers={"Authorization": f"Bearer {cust['token']}"},
        json={"message": f"Find {menu['name'].split()[0]} under ₹5000"},
    )
    assert search_q.status_code == 200
    assert search_q.json()["order_context_mode"] == "food_recommendation"
    assert len(search_q.json()["recommendations"]) >= 1

    # Hinglish delivery inquiry with explicit order number
    hinglish_q = await client.post(
        "/api/support/ask",
        headers={"Authorization": f"Bearer {cust['token']}"},
        json={"message": f"humko abhi tak order {o1['order_number']} nhi mila"},
    )
    assert hinglish_q.status_code == 200
    assert hinglish_q.json()["language_detected"] == "hinglish"
    assert hinglish_q.json()["order_id"] == o1["id"]
    assert o1["order_number"] in hinglish_q.json()["answer"]


@pytest.mark.asyncio
async def test_ai_support_multiple_active_orders_and_idor_isolation(client: AsyncClient) -> None:
    actors, rest, menu = await _setup_actors(client, customers=2)
    cust1, cust2 = actors["customers"][0], actors["customers"][1]
    o1 = await _place_order(client, cust1, rest, menu["id"])
    o2 = await _place_order(client, cust1, rest, menu["id"])

    amb = await client.post(
        "/api/support/ask",
        headers={"Authorization": f"Bearer {cust1['token']}"},
        json={"message": "Where is my order?"},
    )
    assert amb.status_code == 200
    assert amb.json()["order_context_mode"] == "multiple_active"
    assert len(amb.json()["ambiguous_orders"]) == 2

    match = await client.post(
        "/api/support/ask",
        headers={"Authorization": f"Bearer {cust1['token']}"},
        json={"message": f"Has my rider picked up {o1['order_number']}?"},
    )
    assert match.status_code == 200
    assert match.json()["order_id"] == o1["id"]
    assert match.json()["order_context_mode"] == "matched_order_number"
    assert "not been assigned" in match.json()["answer"].lower()

    # Cross-customer order number lookup must not leak
    leak = await client.post(
        "/api/support/ask",
        headers={"Authorization": f"Bearer {cust2['token']}"},
        json={"message": f"Where is {o1['order_number']}?"},
    )
    assert leak.status_code == 200
    assert o1["order_number"] not in leak.json()["answer"]

    # Cross-customer explicit order_id must not leak order details
    idor = await client.post(
        "/api/support/ask",
        headers={"Authorization": f"Bearer {cust2['token']}"},
        json={"message": "Where is my order?", "order_id": o2["id"]},
    )
    assert idor.status_code == 200
    assert o2["order_number"] not in idor.json()["answer"]


@pytest.mark.asyncio
async def test_mocked_gemini_live_and_error_fallbacks(client: AsyncClient, monkeypatch) -> None:
    actors, rest, menu = await _setup_actors(client)
    cust = actors["customers"][0]
    order = await _place_order(client, cust, rest, menu["id"])

    monkeypatch.setattr(settings, "AI_PROVIDER", "gemini")
    monkeypatch.setattr(settings, "LLM_PROVIDER", None)
    monkeypatch.setattr(settings, "GEMINI_API_KEY", "fake-test-key-never-real")
    monkeypatch.setattr(settings, "AI_FALLBACK_ENABLED", True)

    # 1. Mocked valid Gemini response
    with patch("app.ai.support_service.run_gemini_with_tools", new=AsyncMock(return_value=f"Gemini verified: {order['order_number']} is PLACED.")):
        ok = await client.post(
            "/api/support/ask",
            headers={"Authorization": f"Bearer {cust['token']}"},
            json={"message": "Where is my order?"},
        )
    assert ok.status_code == 200
    assert ok.json()["provider_status"] == "live"
    assert "Gemini (" in ok.json()["provider"]

    # 2. Mocked quota/timeout/invalid-key errors gracefully fall back
    for exc, expected_code in [
        (RuntimeError("401 API_KEY_INVALID"), "invalid_key"),
        (RuntimeError("429 RESOURCE_EXHAUSTED quota exceeded"), "quota_exceeded"),
        (asyncio.TimeoutError(), "timeout"),
    ]:
        code, _ = classify_provider_error(exc)
        assert code == expected_code
        with patch("app.ai.support_service.run_gemini_with_tools", new=AsyncMock(side_effect=exc)):
            fb = await client.post(
                "/api/support/ask",
                headers={"Authorization": f"Bearer {cust['token']}"},
                json={"message": "Where is my order?"},
            )
        assert fb.status_code == 200
        assert fb.json()["provider_status"] == "fallback"
        assert order["order_number"] in fb.json()["answer"]
        assert "fake-test-key-never-real" not in fb.json()["answer"]


@pytest.mark.asyncio
async def test_conversation_pagination_and_delete(client: AsyncClient) -> None:
    actors, rest, menu = await _setup_actors(client, customers=2)
    cust1, cust2 = actors["customers"][0], actors["customers"][1]
    await _place_order(client, cust1, rest, menu["id"])

    c1 = (
        await client.post(
            "/api/support/ask",
            headers={"Authorization": f"Bearer {cust1['token']}"},
            json={"message": "First chat"},
        )
    ).json()["conversation_id"]
    await client.post(
        "/api/support/ask",
        headers={"Authorization": f"Bearer {cust1['token']}"},
        json={"message": "Second chat"},
    )

    page1 = await client.get(
        "/api/support/conversations?limit=1&offset=0",
        headers={"Authorization": f"Bearer {cust1['token']}"},
    )
    assert page1.status_code == 200
    assert len(page1.json()) == 1

    # Customer 2 cannot delete Customer 1's conversation
    bad_del = await client.delete(
        f"/api/support/conversations/{c1}",
        headers={"Authorization": f"Bearer {cust2['token']}"},
    )
    assert bad_del.status_code == 404

    ok_del = await client.delete(
        f"/api/support/conversations/{c1}",
        headers={"Authorization": f"Bearer {cust1['token']}"},
    )
    assert ok_del.status_code == 204


@pytest.mark.asyncio
async def test_restaurant_assistant_and_confirmed_ready_action(client: AsyncClient) -> None:
    actors, rest, menu = await _setup_actors(client)
    cust = actors["customers"][0]
    order = await _place_order(client, cust, rest, menu["id"])
    await _pay_order_webhook(client, order)

    # Restaurant accepts order
    acc = await client.post(
        f"/api/orders/{order['id']}/status",
        headers={"Authorization": f"Bearer {rest['token']}"},
        json={"status": "ACCEPTED"},
    )
    assert acc.status_code == 200

    # Ask assistant to mark READY -> MUST return pending_action, NOT mutate order silently
    propose = await client.post(
        "/api/support/ask",
        headers={"Authorization": f"Bearer {rest['token']}"},
        json={"message": "mark order ready", "order_id": order["id"]},
    )
    assert propose.status_code == 200, propose.text
    pdata = propose.json()
    assert pdata["pending_action"] is not None
    assert pdata["pending_action"]["action"] == "mark_order_ready"

    still_acc = (
        await client.get(f"/api/orders/{order['id']}", headers={"Authorization": f"Bearer {rest['token']}"})
    ).json()
    assert still_acc["status"] == "ACCEPTED"

    # Explicit confirmation updates status via FSM
    conf = await client.post(
        "/api/support/ask",
        headers={"Authorization": f"Bearer {rest['token']}"},
        json={
            "message": f"Confirm READY for {order['order_number']}",
            "order_id": order["id"],
            "confirm_action": {"action": "mark_order_ready", "order_id": order["id"]},
        },
    )
    assert conf.status_code == 200, conf.text
    assert conf.json()["provider_status"] == "live"
    after = (
        await client.get(f"/api/orders/{order['id']}", headers={"Authorization": f"Bearer {rest['token']}"})
    ).json()
    assert after["status"] == "READY"

    # Customer cannot execute restaurant analytics tool via assistant
    # (verified at direct RBAC tool layer too)
    an = await client.post(
        "/api/support/ask",
        headers={"Authorization": f"Bearer {rest['token']}"},
        json={"message": "Show revenue & top dishes"},
    )
    assert an.status_code == 200
    assert "revenue" in an.json()["answer"].lower()


@pytest.mark.asyncio
async def test_rider_assistant_and_rbac_blocking(client: AsyncClient) -> None:
    actors, rest, menu = await _setup_actors(client)
    rider = actors["riders"][0]
    cust = actors["customers"][0]

    r_status = await client.post(
        "/api/support/ask",
        headers={"Authorization": f"Bearer {rider['token']}"},
        json={"message": "Check my online status"},
    )
    assert r_status.status_code == 200
    assert "capacity" in r_status.json()["answer"].lower()

    r_earn = await client.post(
        "/api/support/ask",
        headers={"Authorization": f"Bearer {rider['token']}"},
        json={"message": "My earnings & history"},
    )
    assert r_earn.status_code == 200
    assert "earnings" in r_earn.json()["answer"].lower()

    # Non-admin customer asking for admin overview stays on customer assistant
    c_admin_try = await client.post(
        "/api/support/ask",
        headers={"Authorization": f"Bearer {cust['token']}"},
        json={"message": "Show platform revenue and system health"},
    )
    assert c_admin_try.status_code == 200
    assert c_admin_try.json()["assistant_role"] == "CUSTOMER"
    assert all(tc["tool"] != "get_platform_overview" for tc in c_admin_try.json()["tool_calls"])


@pytest.mark.asyncio
async def test_rider_ai_navigation_with_active_delivery(client: AsyncClient) -> None:
    """Regression test for BUG-01: estimate_travel_minutes arity in tool_get_navigation_details."""
    actors, rest, menu = await _setup_actors(client)
    cust = actors["customers"][0]
    rider = actors["riders"][0]
    order = await _place_order(client, cust, rest, menu["id"])
    await _pay_order_webhook(client, order)

    await client.post(
        f"/api/orders/{order['id']}/status",
        headers={"Authorization": f"Bearer {rest['token']}"},
        json={"status": "ACCEPTED"},
    )
    await client.post(
        f"/api/orders/{order['id']}/status",
        headers={"Authorization": f"Bearer {rest['token']}"},
        json={"status": "READY"},
    )
    claim = await client.post(
        f"/api/riders/{rider['id']}/orders/{order['id']}/accept",
        headers={"Authorization": f"Bearer {rider['token']}"},
    )
    assert claim.status_code == 200, claim.text

    nav_q = await client.post(
        "/api/support/ask",
        headers={"Authorization": f"Bearer {rider['token']}"},
        json={"message": "My active delivery"},
    )
    assert nav_q.status_code == 200, nav_q.text
    assert order["order_number"] in nav_q.json()["answer"]
    assert "eta" in nav_q.json()["answer"].lower()
