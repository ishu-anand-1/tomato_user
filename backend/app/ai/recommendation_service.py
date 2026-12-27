from __future__ import annotations

import asyncio
import json
import logging
import uuid
from typing import Any

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.ai.food_intent import (
    FoodIntent,
    merge_food_preferences,
    parse_food_intent,
)
from app.ai.food_search import SearchResultBundle, hybrid_search_menu_items
from app.core.config import settings
from app.models.entities import MenuItem, Restaurant, SupportConversation, User
from app.schemas.support import CartActionPayload, FoodIntentOut, RecommendedDishCard

logger = logging.getLogger(__name__)

_RECO_SYSTEM_PROMPT = """You are TOMATO LIVE's warm, smart food buddy (English / Hindi / Hinglish).
Given the customer's craving and ONLY real, verified PostgreSQL menu items, write a concise, natural, appetizing recommendation.

STRICT RULES:
1. Recommend ONLY dishes from the provided verified_items JSON. NEVER invent any dish name, restaurant name, price, discount, rating, or delivery time.
2. Explain briefly WHY the top picks match the customer's craving (flavor, texture, spice, budget).
3. If `used_alternatives` is true, mention honestly that no exact match was available and these are the closest available alternatives.
4. If `missing_location` is true, briefly remind the customer to set their default delivery address in Profile to verify nearby restaurants.
5. Match the customer's language warmly:
   - Hinglish -> natural friendly Hinglish (e.g. "Arey bhai! ...").
   - Hindi -> clear Hindi/Hinglish.
   - English -> friendly, crisp English.
6. End with a brief helpful prompt (e.g. ask if they want to add one to cart or filter by budget/spice).
7. Keep response under 130 words; use **bold** only for dish names and prices."""


async def _synthesize_with_gemini(
    *,
    user_message: str,
    intent: FoodIntent,
    bundle: SearchResultBundle,
    language: str,
) -> str | None:
    if settings.effective_ai_provider != "gemini" or not (settings.GEMINI_API_KEY or "").strip():
        return None
    try:
        from google import genai
        from google.genai import types

        client = genai.Client(api_key=settings.GEMINI_API_KEY)
        compact_items = [
            {
                "index": i + 1,
                "name": it["name"],
                "restaurant_name": it["restaurant_name"],
                "price": f"₹{it['price']}",
                "veg": it["is_veg"],
                "open": it["restaurant_open"],
                "rating": it["restaurant_rating"],
                "distance_km": it["distance_km"],
                "tags": it["tags"],
                "match_reason": it["match_reason"],
                "is_alternative": it["is_alternative"],
            }
            for i, it in enumerate(bundle.items[:6])
        ]
        payload = {
            "customer_message": user_message,
            "language": language,
            "understood_craving": intent.to_out_dict(),
            "used_alternatives": bundle.used_alternatives,
            "missing_location": bundle.missing_location,
            "budget_note": bundle.budget_note,
            "verified_items": compact_items,
        }
        config = types.GenerateContentConfig(
            system_instruction=_RECO_SYSTEM_PROMPT,
            max_output_tokens=320,
        )
        response = await asyncio.wait_for(
            client.aio.models.generate_content(
                model=settings.GEMINI_MODEL,
                contents=json.dumps(payload, ensure_ascii=False),
                config=config,
            ),
            timeout=min(settings.AI_REQUEST_TIMEOUT, 20),
        )
        txt = (response.text or "").strip()
        return txt if txt else None
    except Exception as exc:
        logger.warning("Gemini recommendation writer fallback triggered (%s)", type(exc).__name__)
        return None


def _build_local_recommendation_text(
    intent: FoodIntent,
    bundle: SearchResultBundle,
    language: str,
) -> str:
    hinglish = language in {"hinglish", "hi"}
    craving_bits: list[str] = []
    if intent.flavor_preferences:
        craving_bits.append("/".join(intent.flavor_preferences[:2]))
    if intent.texture_preferences:
        craving_bits.append("/".join(intent.texture_preferences[:2]))
    if intent.spice_level == "mild":
        craving_bits.append("mild")
    elif intent.spice_level == "spicy":
        craving_bits.append("spicy")
    if intent.main_ingredient:
        craving_bits.append(intent.main_ingredient)
    elif intent.food_category:
        craving_bits.append(intent.food_category)
    craving_label = " ".join(craving_bits) or ("kuch tasty" if hinglish else "something delicious")

    if not bundle.items:
        msg = (
            f"Abhi menu mein **{craving_label}** se match karta koi available item nahi mila."
            if hinglish
            else f"I couldn't find any currently available dishes matching **{craving_label}**."
        )
        if bundle.budget_note:
            msg += f" {bundle.budget_note}"
        if bundle.missing_location:
            msg += (
                " Apna delivery address **Profile** mein set karein taaki nearby restaurants verify ho sakein."
                if hinglish
                else " Please set your delivery address in **Profile** so I can check nearby restaurants."
            )
        return msg

    lines: list[str] = []
    if bundle.used_alternatives:
        lines.append(
            f"Exact **{craving_label}** abhi available nahi hai, par mere paas ye closest available options hain:"
            if hinglish
            else f"No exact **{craving_label}** dish is open right now, so here are the closest available options:"
        )
    else:
        budget_txt = f" under **₹{int(intent.budget_max)}**" if intent.budget_max is not None else ""
        lines.append(
            f"Arey bhai! **{craving_label}**{budget_txt} ke liye ye best available options mile hain:"
            if hinglish
            else f"Great craving! Here are the best available **{craving_label}** picks{budget_txt}:"
        )

    for idx, it in enumerate(bundle.items[:5], start=1):
        reason = it["match_reason"]
        dist = f" • {it['distance_km']} km" if it.get("distance_km") is not None else ""
        lines.append(
            f"{idx}. **{it['name']}** — **₹{it['price']}** at *{it['restaurant_name']}*{dist}"
            + (f" ({reason})" if reason else "")
        )

    top = bundle.items[0]
    if hinglish:
        lines.append(f"\nMeri top pick **{top['name']}** hai (*{top['restaurant_name']}*). Kisi ko cart mein add karna ho to bolo *\"first wala add kar do\"* ya card par **Add to Cart** tap karo!")
    else:
        lines.append(f"\nMy top pick is **{top['name']}** from *{top['restaurant_name']}*. Say *\"add the first one to my cart\"* or tap **Add to Cart** on any card below.")

    if bundle.budget_note:
        lines.append(f"*{bundle.budget_note}*")
    if bundle.missing_location:
        lines.append(
            "*Note: Nearby distance filter ke liye Profile mein apna delivery address save karein.*"
            if hinglish
            else "*Note: Save your delivery address in Profile to filter strictly by delivery area.*"
        )
    if intent.needs_clarification and intent.clarification_question:
        lines.append(f"\n{intent.clarification_question}")
    return "\n".join(lines)


async def _revalidate_live_item(db: AsyncSession, menu_item_id: str) -> tuple[MenuItem | None, Restaurant | None]:
    try:
        mid = uuid.UUID(str(menu_item_id))
    except ValueError:
        return None, None
    row = (
        await db.execute(
            select(MenuItem, Restaurant)
            .join(Restaurant, MenuItem.restaurant_id == Restaurant.id)
            .where(MenuItem.id == mid)
        )
    ).first()
    if not row:
        return None, None
    return row[0], row[1]


def _make_card_from_models(item: MenuItem, rest: Restaurant, reason: str = "Selected from your recommendations") -> RecommendedDishCard:
    return RecommendedDishCard(
        menu_item_id=item.id,
        name=item.name,
        description=item.description,
        price=str(item.price),
        image_url=item.image_url or rest.image_url,
        is_veg=item.is_veg,
        is_available=item.is_available,
        prep_minutes=item.prep_minutes,
        restaurant_id=rest.id,
        restaurant_name=rest.name,
        restaurant_open=rest.is_open,
        restaurant_rating=str(rest.rating),
        delivery_fee=str(rest.delivery_fee),
        tags=["Veg" if item.is_veg else "Non-Veg"],
        match_reason=reason,
        is_alternative=False,
    )


async def handle_customer_food_flow(
    db: AsyncSession,
    *,
    user: User,
    conversation: SupportConversation,
    message: str,
    language: str,
) -> dict[str, Any] | None:
    """
    Returns a response payload dict when the message is a food craving / filter / select / add-to-cart flow.
    Returns None when the message belongs to normal Order Support / general app help.
    """
    prev_memory: dict[str, Any] = dict(conversation.context_metadata or {})
    parsed, used_gemini_intent = await parse_food_intent(
        message, language=language, prev_memory=prev_memory
    )

    if parsed.intent in {"order_support", "general_help"}:
        return None

    hinglish = parsed.language in {"hinglish", "hi"}
    trace: list[dict[str, Any]] = [
        {"tool": "food_intent_parser", "arguments": {"query": message}, "result": parsed.to_out_dict()}
    ]

    # --- A. Select a previously recommended dish ("first wala dikhao") ---
    if parsed.intent == "select_recommendation":
        last_recos = prev_memory.get("last_recommendations") or []
        idx = parsed.selected_index or 1
        if not last_recos or idx < 1 or idx > len(last_recos):
            return {
                "answer": (
                    "Abhi koi previous recommendation list nahi mili. Batao aaj kya khane ka man hai?"
                    if hinglish
                    else "I don't have a recent recommendation list to pick from yet. Tell me what you're craving!"
                ),
                "context_mode": "food_recommendation",
                "parsed_intent": FoodIntentOut(**parsed.to_out_dict()),
                "recommendations": [],
                "cart_action": None,
                "provider": "Gemini" if used_gemini_intent else "Smart Food Assistant",
                "provider_status": "live" if used_gemini_intent else "fallback",
                "trace": trace,
            }
        chosen = last_recos[idx - 1]
        item, rest = await _revalidate_live_item(db, chosen["menu_item_id"])
        if not item or not rest:
            return {
                "answer": "That item is no longer available in our menu.",
                "context_mode": "food_recommendation",
                "parsed_intent": FoodIntentOut(**parsed.to_out_dict()),
                "recommendations": [],
                "cart_action": None,
                "provider": "Smart Food Assistant",
                "provider_status": "fallback",
                "trace": trace,
            }
        card = _make_card_from_models(item, rest, f"Option #{idx} from your previous picks")
        avail_txt = "Available now" if (item.is_available and rest.is_open) else ("Restaurant currently closed" if not rest.is_open else "Currently sold out")
        return {
            "answer": (
                f"Ye raha option #{idx}: **{item.name}** (**₹{item.price}**) from *{rest.name}* — {avail_txt}."
                + (f"\n{item.description}" if item.description else "")
                + ("\nCart mein add karna ho to bolo *\"isko cart mein add kar do\"* ya **Add to Cart** click karo!" if hinglish else "\nTap **Add to Cart** below or say *\"add it to my cart\"*.")
            ),
            "context_mode": "food_recommendation",
            "parsed_intent": FoodIntentOut(**parsed.to_out_dict()),
            "recommendations": [card],
            "cart_action": None,
            "provider": "Smart Food Assistant",
            "provider_status": "fallback",
            "trace": trace,
        }

    # --- B. Add to Cart ("isko cart mein add kar do" / "Add Butter Chicken to my cart") ---
    if parsed.intent == "add_to_cart":
        last_recos = prev_memory.get("last_recommendations") or []
        target_item: MenuItem | None = None
        target_rest: Restaurant | None = None
        disambiguation_cards: list[RecommendedDishCard] = []

        if parsed.selected_dish_name:
            # Real PostgreSQL lookup by dish name
            search_intent = FoodIntent(
                intent="food_recommendation",
                selected_dish_name=parsed.selected_dish_name,
                language=parsed.language,
                raw_query=parsed.selected_dish_name,
            )
            bundle = await hybrid_search_menu_items(db, intent=search_intent, user=user, limit=5)
            trace.append({"tool": "hybrid_menu_search", "arguments": {"dish": parsed.selected_dish_name}, "result": {"count": len(bundle.items)}})
            exact = [c for c in bundle.items if parsed.selected_dish_name.lower() in c["name"].lower() and not c["is_alternative"]]
            if len(exact) > 1:
                disambiguation_cards = [RecommendedDishCard(**c) for c in exact[:4]]
                return {
                    "answer": (
                        f"Mujhe **{parsed.selected_dish_name}** kai restaurants mein mila hai. Kaun sa add karu?"
                        if hinglish
                        else f"I found **{parsed.selected_dish_name}** at multiple restaurants. Please tap **Add to Cart** on the one you want:"
                    ),
                    "context_mode": "food_recommendation",
                    "parsed_intent": FoodIntentOut(**parsed.to_out_dict()),
                    "recommendations": disambiguation_cards,
                    "cart_action": None,
                    "provider": "Smart Food Assistant",
                    "provider_status": "fallback",
                    "trace": trace,
                }
            if exact:
                target_item, target_rest = await _revalidate_live_item(db, exact[0]["menu_item_id"])
            elif bundle.items:
                target_item, target_rest = await _revalidate_live_item(db, bundle.items[0]["menu_item_id"])
        elif parsed.selected_index and last_recos and 1 <= parsed.selected_index <= len(last_recos):
            target_item, target_rest = await _revalidate_live_item(db, last_recos[parsed.selected_index - 1]["menu_item_id"])
        elif last_recos:
            target_item, target_rest = await _revalidate_live_item(db, last_recos[0]["menu_item_id"])

        if not target_item or not target_rest:
            return {
                "answer": (
                    "Kaun sa dish add karna hai? Pehle search ya recommendation se dish choose karein."
                    if hinglish
                    else "Which dish would you like me to add? Please mention the dish name or pick from recommendations first."
                ),
                "context_mode": "food_recommendation",
                "parsed_intent": FoodIntentOut(**parsed.to_out_dict()),
                "recommendations": [],
                "cart_action": None,
                "provider": "Smart Food Assistant",
                "provider_status": "fallback",
                "trace": trace,
            }

        if not target_item.is_available or not target_rest.is_approved or not target_rest.is_open:
            reason = "sold out" if not target_item.is_available else "from a currently closed restaurant"
            return {
                "answer": f"Sorry, **{target_item.name}** from *{target_rest.name}* is currently {reason} and cannot be added to your cart right now.",
                "context_mode": "food_recommendation",
                "parsed_intent": FoodIntentOut(**parsed.to_out_dict()),
                "recommendations": [],
                "cart_action": None,
                "provider": "Smart Food Assistant",
                "provider_status": "fallback",
                "trace": trace,
            }

        card = _make_card_from_models(target_item, target_rest, "Verified available & added to cart")
        cart_payload = CartActionPayload(
            menu_item_id=target_item.id,
            restaurant_id=target_rest.id,
            restaurant_name=target_rest.name,
            delivery_fee=float(target_rest.delivery_fee),
            quantity=parsed.quantity,
            requires_confirmation=False,
            item=card,
        )
        return {
            "answer": (
                f"Done! **{parsed.quantity}× {target_item.name}** (**₹{target_item.price}**) from *{target_rest.name}* ko aapke **Cart** mein add kar diya hai!"
                if hinglish
                else f"Added **{parsed.quantity}× {target_item.name}** (**₹{target_item.price}**) from *{target_rest.name}* to your **Cart**!"
            ),
            "context_mode": "food_recommendation",
            "parsed_intent": FoodIntentOut(**parsed.to_out_dict()),
            "recommendations": [card],
            "cart_action": cart_payload,
            "provider": "Smart Food Assistant",
            "provider_status": "fallback",
            "trace": trace,
        }

    # --- C. Food Craving / Follow-Up Filter / Nearby Search ---
    merged_intent = merge_food_preferences(prev_memory.get("food_preferences"), parsed)
    bundle = await hybrid_search_menu_items(db, intent=merged_intent, user=user, limit=6)
    trace.append(
        {
            "tool": "hybrid_menu_search",
            "arguments": merged_intent.to_out_dict(),
            "result": {
                "total_matches": bundle.total_matches,
                "used_alternatives": bundle.used_alternatives,
                "location_used": bundle.location_used,
            },
        }
    )

    # Save conversation memory for follow-ups ("under 250", "thoda spicy bhi", "first wala", "cart mein add")
    conversation.context_metadata = {
        **prev_memory,
        "food_preferences": merged_intent.to_out_dict(),
        "last_recommendations": [
            {
                "index": i + 1,
                "menu_item_id": it["menu_item_id"],
                "name": it["name"],
                "restaurant_id": it["restaurant_id"],
                "restaurant_name": it["restaurant_name"],
                "price": it["price"],
            }
            for i, it in enumerate(bundle.items[:6])
        ],
    }

    gemini_text = await _synthesize_with_gemini(
        user_message=message,
        intent=merged_intent,
        bundle=bundle,
        language=merged_intent.language,
    )
    if gemini_text:
        answer = gemini_text
        provider = f"Gemini ({settings.GEMINI_MODEL})"
        provider_status = "live"
    else:
        answer = _build_local_recommendation_text(merged_intent, bundle, merged_intent.language)
        provider = "Smart Food Assistant"
        provider_status = "fallback"

    return {
        "answer": answer,
        "context_mode": "food_recommendation",
        "parsed_intent": FoodIntentOut(**merged_intent.to_out_dict()),
        "recommendations": [RecommendedDishCard(**it) for it in bundle.items],
        "cart_action": None,
        "provider": provider,
        "provider_status": provider_status,
        "trace": trace,
    }
