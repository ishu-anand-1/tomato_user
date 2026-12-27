from __future__ import annotations

import uuid
from unittest.mock import AsyncMock, MagicMock, patch

import pytest
from httpx import AsyncClient

from app.ai.food_intent import parse_food_intent_local
from app.core.config import settings


async def _seed_rich_restaurant(client: AsyncClient) -> tuple[dict, dict, list[dict]]:
    """Register a realistic restaurant with buttery, crispy, spicy, cheesy, light, and veg dishes."""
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
    menu_items = [
        {"name": "Butter Chicken", "description": "Rich creamy butter tomato makhani gravy with tender chicken", "price": 240, "is_veg": False, "prep_minutes": 18, "spice_level": "mild", "flavor_tags": ["buttery", "creamy", "rich"], "preparation_style": "gravy"},
        {"name": "Chicken Malai Tikka", "description": "Soft creamy cashew malai grilled chicken starter", "price": 220, "is_veg": False, "prep_minutes": 15, "spice_level": "mild", "flavor_tags": ["creamy", "mild"], "preparation_style": "tandoori"},
        {"name": "Crispy Chicken Wings", "description": "Golden crunchy fried chicken wings with spicy glaze", "price": 190, "is_veg": False, "prep_minutes": 12, "spice_level": "spicy", "flavor_tags": ["spicy"], "preparation_style": "crispy"},
        {"name": "Cheesy Alfredo Pasta", "description": "Creamy mozzarella parmesan white sauce pasta", "price": 180, "is_veg": True, "prep_minutes": 14, "spice_level": "mild", "flavor_tags": ["cheesy", "creamy"], "preparation_style": "gravy"},
        {"name": "Fresh Garden Soup", "description": "Warm light healthy clear vegetable soup", "price": 120, "is_veg": True, "prep_minutes": 10, "spice_level": "mild", "flavor_tags": ["light", "healthy"], "preparation_style": "soup"},
        {"name": "Sold Out Chicken Biryani", "description": "Unavailable item", "price": 210, "is_veg": False, "is_available": False, "prep_minutes": 20},
    ]
    created: list[dict] = []
    for item in menu_items:
        res = await client.post(
            "/api/restaurants/mine/menu",
            headers={"Authorization": f"Bearer {rest['token']}"},
            json=item,
        )
        assert res.status_code == 201, res.text
        created.append(res.json())
    return actors, rest, created


def test_all_12_customer_food_intents_local_parser() -> None:
    # 1. Exact reported failing message!
    i1 = parse_food_intent_local("bhai mujhe chicken khane ka man hea thora buttry type", language="hinglish")
    assert i1.intent == "food_recommendation"
    assert i1.main_ingredient == "chicken"
    assert "buttery" in i1.flavor_preferences
    assert "creamy" in i1.flavor_preferences
    assert i1.dietary_preference == "non_vegetarian"
    assert i1.needs_clarification is False

    # 2. Butter chicken direct craving
    i2 = parse_food_intent_local("mujhe butter chicken chahiye", language="hinglish")
    assert i2.intent == "food_recommendation"
    assert i2.main_ingredient == "chicken"
    assert "buttery" in i2.flavor_preferences

    # 3. Creamy and spicy
    i3 = parse_food_intent_local("something creamy and spicy", language="en")
    assert i3.intent == "food_recommendation"
    assert "creamy" in i3.flavor_preferences
    assert i3.spice_level == "spicy"

    # 4. Crispy chicken
    i4 = parse_food_intent_local("crispy chicken suggest karo", language="hinglish")
    assert i4.intent == "food_recommendation"
    assert i4.main_ingredient == "chicken"
    assert "crispy" in i4.texture_preferences

    # 5. Light meal
    i5 = parse_food_intent_local("aaj kuch halka khana hai", language="hinglish")
    assert i5.intent == "food_recommendation"
    assert "light" in i5.flavor_preferences

    # 6. Cheesy pasta under 200
    i6 = parse_food_intent_local("cheesy pasta under 200", language="en")
    assert i6.intent == "food_recommendation"
    assert i6.food_category == "pasta"
    assert "cheesy" in i6.flavor_preferences
    assert i6.budget_max == 200.0

    # 7. Chicken not too spicy -> mild!
    i7 = parse_food_intent_local("chicken but not too spicy", language="en")
    assert i7.intent == "food_recommendation"
    assert i7.main_ingredient == "chicken"
    assert i7.spice_level == "mild"

    # 8. Open-ended craving
    i8 = parse_food_intent_local("kuch accha recommend karo", language="hinglish")
    assert i8.intent == "food_recommendation"

    # 9-11. Conversation-memory dependent intents
    mem = {
        "food_preferences": {"main_ingredient": "chicken", "flavor_preferences": ["buttery", "creamy"]},
        "last_recommendations": [{"index": 1, "menu_item_id": str(uuid.uuid4()), "name": "Butter Chicken"}],
    }
    i9 = parse_food_intent_local("first wala dikhao", language="hinglish", prev_memory=mem)
    assert i9.intent == "select_recommendation"
    assert i9.selected_index == 1

    i10 = parse_food_intent_local("isko cart mein add kar do", language="hinglish", prev_memory=mem)
    assert i10.intent == "add_to_cart"
    assert i10.selected_index == 1

    i11 = parse_food_intent_local("under 250", language="en", prev_memory=mem)
    assert i11.intent == "follow_up_filter"
    assert i11.budget_max == 250.0

    # 12. Vegetarian filter
    i12 = parse_food_intent_local("show me vegetarian food", language="en")
    assert i12.intent == "food_recommendation"
    assert i12.dietary_preference == "vegetarian"


@pytest.mark.asyncio
async def test_semantic_recommendation_conversation_memory_and_cart_flow(client: AsyncClient) -> None:
    actors, _rest, _items = await _seed_rich_restaurant(client)
    cust1, cust2 = actors["customers"][0], actors["customers"][1]

    # Turn 1: Exact reported Hinglish craving
    t1 = await client.post(
        "/api/support/ask",
        headers={"Authorization": f"Bearer {cust1['token']}"},
        json={"message": "bhai mujhe chicken khane ka man hea thora buttry type"},
    )
    assert t1.status_code == 200, t1.text
    d1 = t1.json()
    assert d1["order_context_mode"] == "food_recommendation"
    assert len(d1["recommendations"]) >= 1
    names1 = [r["name"] for r in d1["recommendations"]]
    assert "Butter Chicken" in names1
    assert "Sold Out Chicken Biryani" not in names1
    assert "no available menu items matched" not in d1["answer"].lower()
    conv_id = d1["conversation_id"]

    # Turn 2: Follow-up budget filter preserves chicken + buttery context
    t2 = await client.post(
        "/api/support/ask",
        headers={"Authorization": f"Bearer {cust1['token']}"},
        json={"message": "under 250", "conversation_id": conv_id},
    )
    assert t2.status_code == 200, t2.text
    assert t2.json()["parsed_intent"]["main_ingredient"] == "chicken"
    assert t2.json()["parsed_intent"]["budget_max"] == 250.0
    assert all(float(r["price"]) <= 250.0 for r in t2.json()["recommendations"])

    # Turn 3: Select first recommended dish
    t3 = await client.post(
        "/api/support/ask",
        headers={"Authorization": f"Bearer {cust1['token']}"},
        json={"message": "first wala dikhao", "conversation_id": conv_id},
    )
    assert t3.status_code == 200, t3.text
    assert len(t3.json()["recommendations"]) == 1

    # Turn 4: Add selected dish to cart (backend verifies real DB item & availability)
    t4 = await client.post(
        "/api/support/ask",
        headers={"Authorization": f"Bearer {cust1['token']}"},
        json={"message": "isko cart mein add kar do", "conversation_id": conv_id},
    )
    assert t4.status_code == 200, t4.text
    assert t4.json()["cart_action"] is not None
    assert t4.json()["cart_action"]["item"]["is_available"] is True

    # Customer 2 cannot hijack Customer 1's conversation memory
    hijack = await client.post(
        "/api/support/ask",
        headers={"Authorization": f"Bearer {cust2['token']}"},
        json={"message": "first wala dikhao", "conversation_id": conv_id},
    )
    assert hijack.status_code == 404


@pytest.mark.asyncio
async def test_food_recommendation_search_endpoint_veg_and_budget(client: AsyncClient) -> None:
    actors, _rest, _items = await _seed_rich_restaurant(client)
    cust = actors["customers"][0]

    res = await client.post(
        "/api/support/recommendations/search",
        headers={"Authorization": f"Bearer {cust['token']}"},
        json={"query": "cheesy pasta under 200", "veg_only": True},
    )
    assert res.status_code == 200, res.text
    data = res.json()
    assert data["total_matches"] >= 1
    assert any(it["name"] == "Cheesy Alfredo Pasta" for it in data["items"])
    assert all(it["is_veg"] is True for it in data["items"])
    assert all(float(it["price"]) <= 200.0 for it in data["items"])


@pytest.mark.asyncio
async def test_mocked_gemini_intent_and_recommendation_synthesis(client: AsyncClient, monkeypatch) -> None:
    actors, _rest, _items = await _seed_rich_restaurant(client)
    cust = actors["customers"][0]

    monkeypatch.setattr(settings, "AI_PROVIDER", "gemini")
    monkeypatch.setattr(settings, "LLM_PROVIDER", None)
    monkeypatch.setattr(settings, "GEMINI_API_KEY", "fake-test-key-never-real")

    mock_intent_json = (
        '{"intent":"food_recommendation","food_category":"chicken","main_ingredient":"chicken",'
        '"flavor_preferences":["buttery","creamy","rich"],"texture_preferences":[],'
        '"spice_level":"mild","dietary_preference":"non_vegetarian","budget_max":null,'
        '"language":"hinglish","needs_clarification":false}'
    )
    with patch(
        "app.ai.recommendation_service._synthesize_with_gemini",
        new=AsyncMock(return_value="Arey bhai! **Butter Chicken** best creamy option hai!"),
    ):
        mock_resp = MagicMock()
        mock_resp.text = mock_intent_json
        mock_client = MagicMock()
        mock_client.aio.models.generate_content = AsyncMock(return_value=mock_resp)
        with patch("google.genai.Client", return_value=mock_client):
            res = await client.post(
                "/api/support/ask",
                headers={"Authorization": f"Bearer {cust['token']}"},
                json={"message": "bhai mujhe chicken khane ka man hea thora buttry type"},
            )
    assert res.status_code == 200, res.text
    data = res.json()
    assert data["provider_status"] == "live"
    assert "Butter Chicken" in [r["name"] for r in data["recommendations"]]
    assert "fake-test-key-never-real" not in data["answer"]
