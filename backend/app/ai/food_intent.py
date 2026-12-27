from __future__ import annotations

import asyncio
import json
import logging
import re
from typing import Any, Literal

from pydantic import BaseModel, Field, field_validator

from app.core.config import settings

logger = logging.getLogger(__name__)

IntentType = Literal[
    "food_recommendation",
    "follow_up_filter",
    "select_recommendation",
    "add_to_cart",
    "nearby_food",
    "order_support",
    "general_help",
]


class FoodIntent(BaseModel):
    """Strictly validated structured interpretation of a customer's food/support message."""

    intent: IntentType = "order_support"
    food_category: str | None = None
    main_ingredient: str | None = None
    cuisine: str | None = None
    flavor_preferences: list[str] = Field(default_factory=list)
    texture_preferences: list[str] = Field(default_factory=list)
    cooking_style: str | None = None
    spice_level: Literal["mild", "medium", "spicy", "unspecified"] = "unspecified"
    dietary_preference: Literal["vegetarian", "non_vegetarian", "any"] = "any"
    budget_max: float | None = Field(default=None, ge=0, le=100000)
    meal_type: str | None = None
    excluded_ingredients: list[str] = Field(default_factory=list)
    location_requested: bool = False
    selected_index: int | None = Field(default=None, ge=1, le=20)
    selected_dish_name: str | None = None
    quantity: int = Field(default=1, ge=1, le=20)
    language: str = "en"
    needs_clarification: bool = False
    clarification_question: str | None = None
    raw_query: str = ""

    @field_validator("flavor_preferences", "texture_preferences", "excluded_ingredients", mode="before")
    @classmethod
    def _clean_str_list(cls, v: Any) -> list[str]:
        if not v:
            return []
        if isinstance(v, str):
            return [x.strip().lower() for x in v.split(",") if x.strip()]
        if isinstance(v, list):
            return [str(x).strip().lower() for x in v if str(x).strip()][:8]
        return []

    @field_validator("spice_level", mode="before")
    @classmethod
    def _clean_spice(cls, v: Any) -> str:
        s = str(v or "unspecified").strip().lower()
        return s if s in {"mild", "medium", "spicy", "unspecified"} else "unspecified"

    @field_validator("dietary_preference", mode="before")
    @classmethod
    def _clean_diet(cls, v: Any) -> str:
        s = str(v or "any").strip().lower()
        if s in {"veg", "vegetarian"}:
            return "vegetarian"
        if s in {"non_veg", "non-veg", "non_vegetarian", "non vegetarian"}:
            return "non_vegetarian"
        return "any"

    @field_validator("food_category", "main_ingredient", "cuisine", "cooking_style", "meal_type", mode="before")
    @classmethod
    def _clean_opt_str(cls, v: Any) -> str | None:
        if v is None:
            return None
        s = str(v).strip().lower()
        if s in {"", "none", "null", "unspecified", "any", "n/a"}:
            return None
        return s[:64]

    def to_out_dict(self) -> dict[str, Any]:
        return {
            "intent": self.intent,
            "food_category": self.food_category,
            "main_ingredient": self.main_ingredient,
            "cuisine": self.cuisine,
            "flavor_preferences": self.flavor_preferences,
            "texture_preferences": self.texture_preferences,
            "cooking_style": self.cooking_style,
            "spice_level": None if self.spice_level == "unspecified" else self.spice_level,
            "dietary_preference": None if self.dietary_preference == "any" else self.dietary_preference,
            "budget_max": self.budget_max,
            "meal_type": self.meal_type,
            "excluded_ingredients": self.excluded_ingredients,
            "language": self.language,
            "needs_clarification": self.needs_clarification,
        }


# ==============================================================================
# Spelling Normalization & Local Hinglish/English Craving Parser
# ==============================================================================

_TYPO_MAP: dict[str, str] = {
    "buttry": "buttery",
    "butry": "buttery",
    "buter": "butter",
    "buttr": "butter",
    "makhni": "makhani",
    "makhni": "makhani",
    "chiken": "chicken",
    "chickn": "chicken",
    "chkn": "chicken",
    "spcy": "spicy",
    "spisy": "spicy",
    "mirchi": "spicy",
    "tikha": "spicy",
    "teekha": "spicy",
    "cremy": "creamy",
    "creammy": "creamy",
    "malayi": "malai",
    "crspy": "crispy",
    "crispi": "crispy",
    "crunchi": "crispy",
    "krunchy": "crispy",
    "chezy": "cheesy",
    "cheesy": "cheesy",
    "chese": "cheese",
    "chiz": "cheese",
    "chizi": "cheesy",
    "piza": "pizza",
    "pizaa": "pizza",
    "brgr": "burger",
    "biryni": "biryani",
    "briyani": "biryani",
    "psta": "pasta",
    "paner": "paneer",
    "panir": "paneer",
    "lolipop": "lollipop",
    "lolypop": "lollipop",
    "momoz": "momos",
    "halka": "light",
    "hlka": "light",
    "saada": "light",
    "sada": "light",
    "bina": "without",
    "kam": "mild",
    "acha": "good",
    "accha": "good",
    "badiya": "good",
    "badhiya": "good",
    "gravi": "gravy",
    "tndori": "tandoori",
    "masla": "masala",
    "vegiterian": "vegetarian",
    "vegitarian": "vegetarian",
    "shakahari": "vegetarian",
}

_INGREDIENT_KEYWORDS = {
    "chicken": "chicken",
    "murgh": "chicken",
    "murg": "chicken",
    "paneer": "paneer",
    "mutton": "mutton",
    "lamb": "mutton",
    "fish": "fish",
    "prawn": "prawn",
    "egg": "egg",
    "anda": "egg",
    "mushroom": "mushroom",
    "dal": "dal",
    "rajma": "rajma",
    "chole": "chole",
    "chana": "chole",
    "aloo": "aloo",
    "potato": "aloo",
}

_CATEGORY_KEYWORDS = {
    "pizza": "pizza",
    "burger": "burger",
    "pasta": "pasta",
    "alfredo": "pasta",
    "noodles": "noodles",
    "chowmein": "noodles",
    "hakka": "noodles",
    "biryani": "biryani",
    "pulao": "rice",
    "fried rice": "rice",
    "rice": "rice",
    "momos": "momos",
    "momo": "momos",
    "sandwich": "sandwich",
    "wrap": "roll",
    "roll": "roll",
    "kathi": "roll",
    "shawarma": "roll",
    "fries": "fries",
    "wings": "starter",
    "lollipop": "starter",
    "tikka": "starter",
    "kebab": "starter",
    "kabab": "starter",
    "starter": "starter",
    "starters": "starter",
    "appetizer": "starter",
    "soup": "soup",
    "salad": "salad",
    "dosa": "south indian",
    "idli": "south indian",
    "dessert": "dessert",
    "cake": "dessert",
    "brownie": "dessert",
    "ice cream": "dessert",
    "sweet": "dessert",
    "shake": "beverage",
    "coffee": "beverage",
    "brew": "beverage",
    "drink": "beverage",
    "curry": "curry",
    "gravy": "curry",
    "thali": "thali",
}

_FLAVOR_KEYWORDS = {
    "buttery": ["buttery", "rich", "creamy"],
    "butter": ["buttery", "rich", "creamy"],
    "makhani": ["buttery", "creamy", "rich"],
    "creamy": ["creamy", "rich"],
    "cream": ["creamy", "rich"],
    "malai": ["creamy", "rich", "mild"],
    "cheesy": ["cheesy", "rich"],
    "cheese": ["cheesy", "rich"],
    "rich": ["rich", "creamy"],
    "tangy": ["tangy"],
    "chatpata": ["tangy", "spicy"],
    "sweet": ["sweet"],
    "meetha": ["sweet"],
    "smoky": ["smoky", "tandoori"],
    "garlic": ["garlicky"],
    "pepper": ["peppery"],
    "light": ["light"],
    "healthy": ["light", "healthy"],
    "heavy": ["rich"],
}

_TEXTURE_KEYWORDS = {
    "crispy": "crispy",
    "crunchy": "crispy",
    "fried": "crispy",
    "soft": "soft",
    "juicy": "juicy",
    "melt": "gooey",
    "crunch": "crispy",
}

_COOKING_KEYWORDS = {
    "gravy": "gravy",
    "curry": "gravy",
    "masala": "gravy",
    "dry": "dry",
    "sukha": "dry",
    "grilled": "grilled",
    "tandoori": "tandoori",
    "roasted": "roasted",
    "steamed": "steamed",
    "baked": "baked",
    "fried": "fried",
    "tadka": "tadka",
    "smash": "seared",
}

_CUISINE_KEYWORDS = {
    "indian": "north indian",
    "north indian": "north indian",
    "mughlai": "mughlai",
    "punjabi": "north indian",
    "south indian": "south indian",
    "chinese": "chinese",
    "indo chinese": "chinese",
    "italian": "italian",
    "mexican": "mexican",
    "continental": "continental",
    "american": "american",
    "cafe": "cafe",
    "japanese": "japanese",
    "korean": "korean",
}

_MEAL_KEYWORDS = {
    "breakfast": "breakfast",
    "nashta": "breakfast",
    "lunch": "lunch",
    "dinner": "dinner",
    "raat ka khana": "dinner",
    "snack": "snack",
    "snacks": "snack",
    "evening": "snack",
}

_ORDINAL_MAP = {
    "first": 1, "1st": 1, "pehla": 1, "pehli": 1, "ek": 1, "one": 1, "top": 1,
    "second": 2, "2nd": 2, "dusra": 2, "doosra": 2, "dusri": 2, "two": 2,
    "third": 3, "3rd": 3, "teesra": 3, "tisra": 3, "three": 3,
    "fourth": 4, "4th": 4, "chautha": 4,
    "fifth": 5, "5th": 5, "panchwa": 5,
}


def normalize_food_text(text: str) -> str:
    tokens = re.split(r"(\W+)", text.lower())
    return "".join(_TYPO_MAP.get(t, t) for t in tokens)


def _extract_budget(text: str) -> float | None:
    low = text.lower()
    patterns = [
        r"(?:under|below|less than|upto|up to|max|within|budget|ke andar|se kam|ke neeche)\s*(?:rs\.?|inr|₹)?\s*(\d{2,5})",
        r"(?:rs\.?|inr|₹)\s*(\d{2,5})\s*(?:ke andar|tak|max|below|under|mein|me)?",
        r"(\d{2,5})\s*(?:rupees|rs|inr|₹)?\s*(?:ke andar|tak|mein|me|budget)",
    ]
    for pat in patterns:
        m = re.search(pat, low)
        if m:
            val = float(m.group(1))
            if 10 <= val <= 50000:
                return val
    return None


def _extract_excluded(norm: str) -> list[str]:
    excluded: list[str] = []
    for m in re.finditer(r"(?:without|no|exclude|avoid)\s+([a-z]+)", norm):
        word = m.group(1)
        if word not in {"spicy", "spice", "too", "very", "more", "extra", "active", "order"}:
            excluded.append(word)
    for m in re.finditer(r"([a-z]+)\s+nahi(?:\s+chahiye|\s+chahie)?", norm):
        word = m.group(1)
        if word in _INGREDIENT_KEYWORDS or word in {"onion", "garlic", "mushroom", "cheese", "butter", "cream"}:
            excluded.append(word)
    return list(dict.fromkeys(excluded))[:5]


def _has_previous_food_context(prev_memory: dict[str, Any] | None) -> bool:
    if not prev_memory:
        return False
    return bool(prev_memory.get("last_recommendations") or prev_memory.get("food_preferences"))


def parse_food_intent_local(
    raw_message: str,
    *,
    language: str = "en",
    prev_memory: dict[str, Any] | None = None,
) -> FoodIntent:
    """Fast, reliable deterministic Hinglish/English/typo-tolerant food intent parser."""
    norm = normalize_food_text(raw_message)
    words = set(re.findall(r"[a-z0-9]+", norm))
    has_food_ctx = _has_previous_food_context(prev_memory)
    has_order_num = bool(re.search(r"\bTL-[A-Z0-9]{4,16}\b", raw_message, re.IGNORECASE))

    # 1. Explicit Order-Support checks always win over food recommendations (word-bounded to avoid matching 'eta' in 'vegetarian'!)
    order_support_patterns = (
        r"\bwhere\s+is\s+my\s+order\b",
        r"\bwhere's\s+my\s+order\b",
        r"\bmera\s+order\s+kaha\b",
        r"\bmera\s+order\s+kahan\b",
        r"\border\s+status\b",
        r"\btrack\s+(?:my\s+)?order\b",
        r"\bpicked\s+up\b",
        r"\bwho\s+is\s+delivering\b",
        r"\brider\s+location\b",
        r"\beta\b",
        r"\bwhy\s+is\s+my\s+order\s+late\b",
        r"\border\s+late\b",
        r"\border\s+delay\b",
        r"\babhi\s+tak\s+order\s+n(?:a)?hi\s+mila\b",
        r"\bnot\s+arrived\b",
        r"\bcancel\s+(?:my\s+)?order\b",
        r"\bwant\s+to\s+cancel\b",
        r"\brefund\b",
        r"\bpayment\s+failed\b",
        r"\bpayment\s+status\b",
        r"\bwas\s+charged\b",
        r"\bpaise\s+kat\b",
        r"\brestaurant\s+preparing\b",
        r"\bmy\s+payment\b",
    )
    if has_order_num or any(re.search(pat, norm) for pat in order_support_patterns):
        return FoodIntent(intent="order_support", language=language, raw_query=raw_message)

    # 2. General how-to help
    howto_phrases = (
        "how do i place", "how to order", "place an order", "order kaise", "kaise karu",
        "coupon", "promo", "accepted mean", "accepted ka matlab", "change address",
        "change my address", "payment method", "cash on delivery", "contact support",
    )
    if any(p in norm for p in howto_phrases):
        return FoodIntent(intent="general_help", language=language, raw_query=raw_message)

    # 3. Extract ordinal selection ("first wala dikhao", "2nd option", "isko")
    selected_idx: int | None = None
    for tok in re.findall(r"[a-z0-9]+", norm):
        if tok in _ORDINAL_MAP:
            if any(w in norm for w in ("wala", "wali", "option", "dikhao", "show", "details", "add", "cart", "select", "item", "dish", "ye", "yeh")):
                selected_idx = _ORDINAL_MAP[tok]
                break

    # 4. Add to Cart intent ("add butter chicken to my cart", "isko cart mein add kar do")
    is_add_to_cart = any(
        p in norm for p in ("add to cart", "cart mein add", "cart me add", "cart mein dal", "cart me dal", "in my cart", "to my cart", "order this", "add this", "isko add", "ye add")
    )
    if is_add_to_cart:
        dish_name: str | None = None
        m_add = re.search(r"add\s+(.+?)\s+(?:to|in)\s+(?:my\s+)?cart", norm)
        if m_add:
            cand = m_add.group(1).strip()
            if cand not in {"it", "this", "that", "one", "first", "second", "third", "isko", "ye"}:
                dish_name = cand
        if selected_idx is None and dish_name is None and any(w in words for w in ("isko", "it", "this", "that", "ye", "yeh")):
            selected_idx = 1 if has_food_ctx else None
        qty_m = re.search(r"\b(\d{1,2})\s*(?:x|plates?|qty|quantity|pieces?|pcs)\b", norm)
        qty = int(qty_m.group(1)) if qty_m else 1
        return FoodIntent(
            intent="add_to_cart",
            selected_index=selected_idx,
            selected_dish_name=dish_name,
            quantity=min(max(qty, 1), 20),
            language=language,
            raw_query=raw_message,
        )

    # 5. Selecting a previously recommended dish ("first wala dikhao", "show me the 2nd one")
    if selected_idx is not None and has_food_ctx and not any(w in norm for w in ("under ", "below ", "spicy", "creamy", "buttery", "crispy")):
        return FoodIntent(
            intent="select_recommendation",
            selected_index=selected_idx,
            language=language,
            raw_query=raw_message,
        )

    # 6. Extract structured food attributes
    main_ingredient = None
    for kw, canonical in _INGREDIENT_KEYWORDS.items():
        if re.search(rf"\b{re.escape(kw)}\b", norm):
            main_ingredient = canonical
            break

    food_category = None
    for kw, canonical in _CATEGORY_KEYWORDS.items():
        if kw in norm:
            food_category = canonical
            break

    cuisine = None
    for kw, canonical in _CUISINE_KEYWORDS.items():
        if kw in norm:
            cuisine = canonical
            break

    flavors: list[str] = []
    for kw, mapped in _FLAVOR_KEYWORDS.items():
        if re.search(rf"\b{re.escape(kw)}\b", norm):
            for fl in mapped:
                if fl not in flavors:
                    flavors.append(fl)

    textures: list[str] = []
    for kw, mapped in _TEXTURE_KEYWORDS.items():
        if re.search(rf"\b{re.escape(kw)}\b", norm):
            if mapped not in textures:
                textures.append(mapped)

    cooking_style = None
    for kw, mapped in _COOKING_KEYWORDS.items():
        if re.search(rf"\b{re.escape(kw)}\b", norm):
            cooking_style = mapped
            break

    # Spice level (handle negation like "jyada spicy nahi", "not too spicy", "kam spicy")
    spice_level: Literal["mild", "medium", "spicy", "unspecified"] = "unspecified"
    mild_phrases = (
        "not too spicy", "not very spicy", "not spicy", "less spicy", "mild",
        "jyada spicy nahi", "zyada spicy nahi", "spicy nahi", "kam spicy",
        "thoda mild", "non spicy", "no spice", "low spice", "halka spicy", "light",
    )
    if any(p in norm for p in mild_phrases):
        spice_level = "mild"
    elif any(w in words for w in ("medium", "balanced")):
        spice_level = "medium"
    elif any(w in words for w in ("spicy", "hot", "fiery", "schezwan", "angara", "chatpata")):
        spice_level = "spicy"

    # Dietary preference
    diet: Literal["vegetarian", "non_vegetarian", "any"] = "any"
    if re.search(r"\bnon[\s-]?veg\b", norm) or main_ingredient in {"chicken", "mutton", "fish", "prawn", "egg"}:
        diet = "non_vegetarian"
    elif re.search(r"\b(veg|vegetarian|pure veg|veg food|veg option|veg options)\b", norm):
        diet = "vegetarian"

    budget = _extract_budget(raw_message)
    excluded = _extract_excluded(norm)

    meal_type = None
    for kw, mapped in _MEAL_KEYWORDS.items():
        if kw in norm:
            meal_type = mapped
            break

    location_req = any(
        p in norm for p in ("mere paas", "near me", "nearby", "closest", "aaspas", "aas paas", "around me", "paas mein", "paas me")
    )

    # Check if this is a food craving/recommendation request or follow-up filter
    generic_food_triggers = (
        "khana", "khane", "bhook", "bhukh", "hungry", "eat", "craving", "recommend",
        "suggest", "dish", "dishes", "food", "menu", "man hai", "man hea", "mann hai",
        "chahiye", "chahie", "batao", "dikhao", "kuch accha", "kuch acha", "something",
        "what should i eat", "today's dinner", "kuch good",
    )
    has_any_attr = any([
        main_ingredient, food_category, cuisine, flavors, textures, cooking_style,
        spice_level != "unspecified", diet != "any", budget is not None, meal_type,
    ])
    is_follow_up = has_food_ctx and (
        budget is not None or spice_level != "unspecified" or bool(flavors) or bool(textures) or bool(cooking_style) or diet != "any"
    ) and not main_ingredient and not food_category and len(words) <= 6

    if is_follow_up:
        return FoodIntent(
            intent="follow_up_filter",
            food_category=food_category,
            main_ingredient=main_ingredient,
            cuisine=cuisine,
            flavor_preferences=flavors,
            texture_preferences=textures,
            cooking_style=cooking_style,
            spice_level=spice_level,
            dietary_preference=diet,
            budget_max=budget,
            meal_type=meal_type,
            excluded_ingredients=excluded,
            location_requested=location_req,
            language=language,
            raw_query=raw_message,
        )

    if location_req and (has_any_attr or any(t in norm for t in generic_food_triggers)):
        return FoodIntent(
            intent="nearby_food",
            food_category=food_category or main_ingredient,
            main_ingredient=main_ingredient,
            cuisine=cuisine,
            flavor_preferences=flavors,
            texture_preferences=textures,
            cooking_style=cooking_style,
            spice_level=spice_level,
            dietary_preference=diet,
            budget_max=budget,
            meal_type=meal_type,
            excluded_ingredients=excluded,
            location_requested=True,
            language=language,
            raw_query=raw_message,
        )

    if has_any_attr or any(t in norm for t in generic_food_triggers):
        # Only ask clarification if the user gave a VERY broad single-ingredient request with zero flavor/style/budget hints
        needs_clarify = False
        clarify_q = None
        if (
            main_ingredient in {"chicken", "paneer", "mutton"}
            and not flavors
            and not textures
            and not cooking_style
            and not food_category
            and spice_level == "unspecified"
            and budget is None
            and len(words) <= 5
        ):
            needs_clarify = True
            clarify_q = (
                f"Gravy wala {main_ingredient} pasand hai ya crispy/tandoori starter?"
                if language in {"hinglish", "hi"}
                else f"Would you prefer a rich {main_ingredient} gravy or a crispy/tandoori starter?"
            )
        return FoodIntent(
            intent="food_recommendation",
            food_category=food_category or main_ingredient,
            main_ingredient=main_ingredient,
            cuisine=cuisine,
            flavor_preferences=flavors,
            texture_preferences=textures,
            cooking_style=cooking_style,
            spice_level=spice_level,
            dietary_preference=diet,
            budget_max=budget,
            meal_type=meal_type,
            excluded_ingredients=excluded,
            location_requested=location_req,
            language=language,
            needs_clarification=needs_clarify,
            clarification_question=clarify_q,
            raw_query=raw_message,
        )

    return FoodIntent(intent="general_help", language=language, raw_query=raw_message)


# ==============================================================================
# Gemini Structured Intent Parser (with strict Pydantic validation + fallback)
# ==============================================================================

_INTENT_EXTRACTION_PROMPT = """You are a strict food-delivery intent parser for TOMATO LIVE (Indian + global food, English/Hindi/Hinglish/typos).
Analyze the latest customer message (plus any previous conversation food preferences) and return ONLY valid JSON matching the schema.

Rules:
- Understand cravings, Hinglish, Hindi, misspellings ("buttry" -> "buttery", "halka" -> "light", "jyada spicy nahi" -> spice_level="mild", "khane ka man" -> food_recommendation).
- Never invent menu items or restaurants.
- If user says "under 250" or "thoda spicy bhi" after prior food recommendations, set intent="follow_up_filter".
- If user says "first wala dikhao" / "2nd option", set intent="select_recommendation" and selected_index=1 (or 2).
- If user says "isko cart mein add kar do" / "add butter chicken to my cart", set intent="add_to_cart".
- If user asks about their placed order status/ETA/rider/payment/cancel/delay, set intent="order_support".
- If user asks "mere paas ..." or "near me", set intent="nearby_food" and location_requested=true.
- If user says "bhai mujhe chicken khane ka man hea thora buttry type":
  intent="food_recommendation", food_category="chicken", main_ingredient="chicken", flavor_preferences=["buttery","creamy","rich"], dietary_preference="non_vegetarian", language="hinglish", needs_clarification=false.

Return JSON with keys:
intent, food_category, main_ingredient, cuisine, flavor_preferences (array), texture_preferences (array),
cooking_style, spice_level ("mild"|"medium"|"spicy"|"unspecified"),
dietary_preference ("vegetarian"|"non_vegetarian"|"any"),
budget_max (number or null), meal_type, excluded_ingredients (array),
location_requested (boolean), selected_index (integer or null), selected_dish_name (string or null),
quantity (integer), language ("en"|"hinglish"|"hi"), needs_clarification (boolean), clarification_question (string or null)."""


async def parse_food_intent(
    raw_message: str,
    *,
    language: str = "en",
    prev_memory: dict[str, Any] | None = None,
) -> tuple[FoodIntent, bool]:
    """
    Returns (validated_intent, parsed_by_gemini).
    Fast-paths explicit order-support queries to avoid unnecessary latency.
    Falls back cleanly to local Hinglish/typo parser whenever Gemini is unavailable or returns invalid JSON.
    """
    local_quick = parse_food_intent_local(raw_message, language=language, prev_memory=prev_memory)
    if local_quick.intent == "order_support":
        return local_quick, False

    if settings.effective_ai_provider != "gemini" or not (settings.GEMINI_API_KEY or "").strip():
        return local_quick, False

    try:
        from google import genai
        from google.genai import types

        client = genai.Client(api_key=settings.GEMINI_API_KEY)
        context_snip = ""
        if prev_memory:
            compact_mem = {
                "previous_preferences": prev_memory.get("food_preferences") or {},
                "last_recommended_dishes": [
                    {"index": r.get("index"), "name": r.get("name"), "restaurant": r.get("restaurant_name"), "price": r.get("price")}
                    for r in (prev_memory.get("last_recommendations") or [])[:5]
                ],
            }
            context_snip = f"\nConversation memory:\n{json.dumps(compact_mem, default=str)}\n"

        prompt = f"{context_snip}Customer message: {raw_message}"
        config = types.GenerateContentConfig(
            system_instruction=_INTENT_EXTRACTION_PROMPT,
            response_mime_type="application/json",
            max_output_tokens=350,
        )
        response = await asyncio.wait_for(
            client.aio.models.generate_content(
                model=settings.GEMINI_MODEL,
                contents=prompt,
                config=config,
            ),
            timeout=min(settings.AI_REQUEST_TIMEOUT, 15),
        )
        raw_text = (response.text or "").strip()
        if raw_text.startswith("```"):
            raw_text = re.sub(r"^```(?:json)?\s*|\s*```$", "", raw_text, flags=re.IGNORECASE | re.DOTALL).strip()
        parsed_dict = json.loads(raw_text)
        parsed_dict["raw_query"] = raw_message
        if not parsed_dict.get("language"):
            parsed_dict["language"] = language
        return FoodIntent.model_validate(parsed_dict), True
    except Exception as exc:
        logger.warning("Gemini intent parser fallback triggered (%s)", type(exc).__name__)
        return parse_food_intent_local(raw_message, language=language, prev_memory=prev_memory), False


def merge_food_preferences(prev_prefs: dict[str, Any] | None, new_intent: FoodIntent) -> FoodIntent:
    """Preserve earlier craving preferences during follow-ups like 'under 250' or 'thoda spicy bhi'."""
    if new_intent.intent != "follow_up_filter" or not prev_prefs:
        return new_intent

    merged_flavors = list(dict.fromkeys([*(prev_prefs.get("flavor_preferences") or []), *new_intent.flavor_preferences]))
    merged_textures = list(dict.fromkeys([*(prev_prefs.get("texture_preferences") or []), *new_intent.texture_preferences]))
    merged_excl = list(dict.fromkeys([*(prev_prefs.get("excluded_ingredients") or []), *new_intent.excluded_ingredients]))

    return FoodIntent(
        intent="food_recommendation",
        food_category=new_intent.food_category or prev_prefs.get("food_category"),
        main_ingredient=new_intent.main_ingredient or prev_prefs.get("main_ingredient"),
        cuisine=new_intent.cuisine or prev_prefs.get("cuisine"),
        flavor_preferences=merged_flavors,
        texture_preferences=merged_textures,
        cooking_style=new_intent.cooking_style or prev_prefs.get("cooking_style"),
        spice_level=(
            new_intent.spice_level
            if new_intent.spice_level != "unspecified"
            else (prev_prefs.get("spice_level") or "unspecified")
        ),
        dietary_preference=(
            new_intent.dietary_preference
            if new_intent.dietary_preference != "any"
            else (prev_prefs.get("dietary_preference") or "any")
        ),
        budget_max=new_intent.budget_max if new_intent.budget_max is not None else prev_prefs.get("budget_max"),
        meal_type=new_intent.meal_type or prev_prefs.get("meal_type"),
        excluded_ingredients=merged_excl,
        location_requested=new_intent.location_requested or bool(prev_prefs.get("location_requested")),
        language=new_intent.language,
        raw_query=new_intent.raw_query,
    )
