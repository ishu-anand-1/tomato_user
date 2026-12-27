from __future__ import annotations

import re
from dataclasses import dataclass
from difflib import SequenceMatcher
from typing import Any

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.ai.food_intent import FoodIntent, normalize_food_text
from app.models.entities import Customer, MenuItem, Restaurant, User
from app.services.eta_service import haversine_km

# ==============================================================================
# Culinary Concept / Synonym Knowledge Graph (Zero external vector DB needed)
# ==============================================================================

CONCEPT_SYNONYMS: dict[str, set[str]] = {
    "buttery": {
        "butter", "buttery", "makhani", "makhan", "cream", "creamy", "malai",
        "rich", "mughlai", "shahi", "korma", "cashew", "kaju", "ghee", "alfredo",
        "lababdar", "butter chicken", "paneer butter",
    },
    "creamy": {
        "cream", "creamy", "malai", "butter", "makhani", "alfredo", "white sauce",
        "korma", "mughlai", "shahi", "cheese", "cheesy", "rich", "lababdar", "reshmi",
        "afghani", "mac", "carbonara", "smooth",
    },
    "rich": {
        "rich", "butter", "makhani", "mughlai", "shahi", "korma", "cream", "creamy",
        "malai", "ghee", "cashew", "kaju", "cheese", "cheesy", "loaded", "double", "lababdar",
    },
    "cheesy": {
        "cheese", "cheesy", "mozzarella", "cheddar", "parmesan", "margherita", "alfredo",
        "mac", "loaded", "melt", "fondue", "burst", "pizza", "quesadilla", "nachos", "gratin",
    },
    "spicy": {
        "spicy", "masala", "chilli", "chili", "mirch", "schezwan", "peri", "peri-peri",
        "tandoori", "tikka", "kadhai", "karahi", "kolhapuri", "vindaloo", "angara",
        "fiery", "hot", "pepper", "65", "dragon", "arrabiata", "zesty", "lollipop", "lolipop",
    },
    "mild": {
        "mild", "malai", "butter", "makhani", "cream", "creamy", "sweet", "light",
        "korma", "afghani", "reshmi", "alfredo", "plain", "classic", "cheese", "subtle",
        "dal", "khichdi", "idli", "soup",
    },
    "crispy": {
        "crispy", "crunchy", "crunch", "fried", "wings", "strips", "nuggets", "fries",
        "lollipop", "lolipop", "pakora", "tempura", "popcorn", "smash", "65",
        "manchurian", "spring roll", "samosa", "puff", "crust", "golden", "roast",
    },
    "soft": {"soft", "malai", "reshmi", "paneer", "idli", "momo", "momos", "naan", "kulcha", "steamed", "melt"},
    "juicy": {"juicy", "tikka", "kebab", "kabab", "smash", "seared", "burger", "wings", "lollipop", "tandoori"},
    "light": {
        "light", "salad", "soup", "roll", "wrap", "sandwich", "idli", "dosa", "poha",
        "upma", "grilled", "steamed", "healthy", "bowl", "clear", "plain", "khichdi",
        "raita", "dal", "brew", "coffee", "tea", "juice", "fresh", "veggie",
    },
    "healthy": {"healthy", "salad", "grilled", "steamed", "soup", "bowl", "oat", "protein", "fresh", "light"},
    "tangy": {"tangy", "chaat", "chatpata", "chilli", "manchurian", "lemon", "tamarind", "tomato", "arrabiata", "peri"},
    "smoky": {"smoky", "tandoori", "tikka", "char", "charred", "grilled", "kebab", "kabab", "bbq", "barbecue", "angara"},
    "sweet": {"sweet", "dessert", "cake", "brownie", "shake", "chocolate", "ice cream", "gulab", "jamun", "halwa", "kheer", "honey", "caramel"},
    "garlicky": {"garlic", "garlicky", "butter garlic", "naan", "bread"},
    "gravy": {"gravy", "curry", "masala", "makhani", "korma", "kadhai", "karahi", "handi", "lababdar", "butter", "dal", "sambar", "sauce", "palak", "shahi", "mughlai"},
    "dry": {"dry", "tikka", "kebab", "kabab", "tandoori", "wings", "lollipop", "lolipop", "fries", "burger", "pizza", "sandwich", "wrap", "roll", "crispy", "fried", "65", "starter"},
    "chicken": {"chicken", "murgh", "murg", "wings", "lollipop", "lolipop", "tikka", "tandoori", "butter chicken", "makhani", "malai", "keema", "biryani"},
    "paneer": {"paneer", "cottage cheese", "palak paneer", "kadhai paneer", "shahi paneer", "makhani"},
    "pasta": {"pasta", "alfredo", "arrabiata", "penne", "spaghetti", "mac", "fettuccine", "white sauce", "red sauce"},
    "pizza": {"pizza", "margherita", "pepperoni", "farmhouse", "thin crust", "cheese burst", "slice"},
    "burger": {"burger", "smash", "patty", "slider", "buns", "cheeseburger"},
    "starter": {"starter", "wings", "lollipop", "lolipop", "tikka", "kebab", "kabab", "fries", "65", "manchurian", "nuggets", "strips", "momos", "spring roll", "crispy"},
    "curry": {"curry", "gravy", "masala", "makhani", "korma", "kadhai", "handi", "lababdar", "dal", "palak"},
    "dinner": {"biryani", "curry", "gravy", "makhani", "masala", "pasta", "pizza", "burger", "thali", "tikka", "rice", "noodles"},
    "lunch": {"biryani", "thali", "curry", "rice", "bowl", "pasta", "wrap", "roll", "sandwich", "burger"},
    "snack": {"fries", "wings", "lollipop", "lolipop", "momos", "burger", "sandwich", "roll", "wrap", "pizza", "crispy", "samosa", "coffee", "shake"},
    "breakfast": {"idli", "dosa", "poha", "upma", "sandwich", "coffee", "brew", "egg", "paratha", "toast"},
    "dessert": {"cake", "brownie", "ice cream", "gulab jamun", "halwa", "kheer", "dessert", "waffle", "pastry", "sweet"},
}

# Configurable ranking weights (transparent, deterministic — never arbitrary AI scores)
WEIGHT_EXACT_NAME = 40.0
WEIGHT_MAIN_INGREDIENT = 30.0
WEIGHT_CATEGORY = 22.0
WEIGHT_FLAVOR = 18.0
WEIGHT_TEXTURE = 16.0
WEIGHT_COOKING_STYLE = 14.0
WEIGHT_CUISINE = 12.0
WEIGHT_SPICE_MATCH = 12.0
WEIGHT_MEAL_TYPE = 8.0
WEIGHT_FUZZY_MAX = 14.0
WEIGHT_OPEN_BONUS = 10.0
WEIGHT_BUDGET_OK = 6.0
WEIGHT_RATING_FACTOR = 2.5
MAX_DELIVERY_RADIUS_KM = 15.0


@dataclass
class SearchResultBundle:
    items: list[dict[str, Any]]
    total_matches: int
    used_alternatives: bool
    location_used: bool
    missing_location: bool
    budget_note: str | None = None


def _expand_concepts(term: str | None) -> set[str]:
    if not term:
        return set()
    low = term.strip().lower()
    expanded = {low}
    if low in CONCEPT_SYNONYMS:
        expanded |= CONCEPT_SYNONYMS[low]
    for key, syns in CONCEPT_SYNONYMS.items():
        if low in syns:
            expanded.add(key)
    return expanded


def _derive_item_tags(item: MenuItem, rest: Restaurant, cat_name: str) -> tuple[str, list[str], str]:
    """
    Build rich searchable text, clean human-readable tags, and inferred spice level
    using optional DB semantic columns when present + name/description/category/cuisine fallback.
    """
    parts = [
        item.name or "",
        item.description or "",
        cat_name or "",
        rest.cuisine_type or "",
        item.ingredients or "",
        item.cuisine_tag or "",
        item.food_category or "",
        item.preparation_style or "",
        " ".join(item.flavor_tags or []),
        " ".join(item.dietary_tags or []),
    ]
    blob = normalize_food_text(" ".join(parts))

    tags: list[str] = []
    if item.flavor_tags:
        tags.extend(str(t) for t in item.flavor_tags[:4])
    if item.preparation_style:
        tags.append(item.preparation_style)

    for concept in ("buttery", "creamy", "cheesy", "spicy", "crispy", "mild", "light", "smoky", "tangy", "gravy", "sweet"):
        syns = CONCEPT_SYNONYMS.get(concept, set())
        if any(re.search(rf"\b{re.escape(s)}\b", blob) for s in syns):
            if concept not in tags and len(tags) < 5:
                tags.append(concept)

    # Infer spice level if DB column is null
    inferred_spice = (item.spice_level or "").lower().strip()
    if not inferred_spice:
        spicy_hits = sum(1 for s in ("spicy", "chilli", "chili", "mirch", "schezwan", "peri", "angara", "kolhapuri", "fiery", "hot") if s in blob)
        mild_hits = sum(1 for s in ("butter", "makhani", "malai", "cream", "sweet", "mild", "alfredo", "cheese", "korma", "plain") if s in blob)
        if spicy_hits > 0 and mild_hits == 0:
            inferred_spice = "spicy"
        elif mild_hits > 0 and spicy_hits == 0:
            inferred_spice = "mild"
        elif spicy_hits > 0 and mild_hits > 0:
            inferred_spice = "medium"
        else:
            inferred_spice = "unspecified"

    if inferred_spice in {"mild", "spicy"} and inferred_spice not in tags:
        tags.append(inferred_spice)
    if "veg" not in tags and "non-veg" not in tags:
        tags.insert(0, "Veg" if item.is_veg else "Non-Veg")

    return blob, list(dict.fromkeys(tags))[:5], inferred_spice


def _fuzzy_score(tokens_a: set[str], tokens_b: set[str]) -> float:
    best = 0.0
    for a in tokens_a:
        if len(a) < 4:
            continue
        for b in tokens_b:
            if len(b) < 4:
                continue
            r = SequenceMatcher(None, a, b).ratio()
            if r >= 0.78 and r > best:
                best = r
    return best


def _score_candidate(
    item: MenuItem,
    rest: Restaurant,
    cat_name: str,
    intent: FoodIntent,
    distance_km: float | None,
) -> tuple[float, list[str], list[str]]:
    blob, tags, inferred_spice = _derive_item_tags(item, rest, cat_name)
    name_norm = normalize_food_text(item.name)
    item_tokens = set(re.findall(r"[a-z0-9]+", name_norm + " " + blob))

    score = 0.0
    reasons: list[str] = []

    # 1. Exact dish / phrase match
    if intent.selected_dish_name:
        dn = normalize_food_text(intent.selected_dish_name)
        if dn in name_norm:
            score += WEIGHT_EXACT_NAME
            reasons.append("Exact dish match")

    # 2. Main ingredient match (strict boost!)
    if intent.main_ingredient:
        ing_syns = _expand_concepts(intent.main_ingredient)
        if any(re.search(rf"\b{re.escape(s)}\b", blob) for s in ing_syns):
            score += WEIGHT_MAIN_INGREDIENT
            reasons.append(f"Contains {intent.main_ingredient}")
        elif intent.main_ingredient == "chicken" and not item.is_veg:
            # Soft partial check for meat alternatives ONLY later if zero chicken matches
            pass

    # 3. Food category match
    if intent.food_category and intent.food_category != intent.main_ingredient:
        cat_syns = _expand_concepts(intent.food_category)
        if any(re.search(rf"\b{re.escape(s)}\b", blob) for s in cat_syns):
            score += WEIGHT_CATEGORY
            reasons.append(f"Matches {intent.food_category}")

    # 4. Flavor preferences (buttery, creamy, cheesy, light, rich, etc.)
    matched_flavors: list[str] = []
    for fl in intent.flavor_preferences:
        fl_syns = _expand_concepts(fl)
        if any(re.search(rf"\b{re.escape(s)}\b", blob) for s in fl_syns):
            score += WEIGHT_FLAVOR
            matched_flavors.append(fl)
    if matched_flavors:
        reasons.append(f"{'/'.join(matched_flavors[:2])} profile")

    # 5. Texture preferences (crispy, crunchy, soft, etc.)
    matched_tex: list[str] = []
    for tx in intent.texture_preferences:
        tx_syns = _expand_concepts(tx)
        if any(re.search(rf"\b{re.escape(s)}\b", blob) for s in tx_syns):
            score += WEIGHT_TEXTURE
            matched_tex.append(tx)
    if matched_tex:
        reasons.append(f"{'/'.join(matched_tex[:2])} texture")

    # 6. Cooking style (gravy, dry, grilled, tandoori, etc.)
    if intent.cooking_style:
        st_syns = _expand_concepts(intent.cooking_style)
        if any(re.search(rf"\b{re.escape(s)}\b", blob) for s in st_syns):
            score += WEIGHT_COOKING_STYLE
            reasons.append(f"{intent.cooking_style} style")

    # 7. Cuisine match
    if intent.cuisine:
        c_low = intent.cuisine.lower()
        if c_low in (rest.cuisine_type or "").lower() or c_low in blob:
            score += WEIGHT_CUISINE
            reasons.append(f"{rest.cuisine_type} cuisine")

    # 8. Spice compatibility
    if intent.spice_level == "mild":
        if inferred_spice == "mild":
            score += WEIGHT_SPICE_MATCH
            reasons.append("Mild spice")
        elif inferred_spice == "spicy":
            score -= 10.0
    elif intent.spice_level == "spicy":
        if inferred_spice == "spicy":
            score += WEIGHT_SPICE_MATCH
            reasons.append("Spicy kick")
        elif inferred_spice == "medium":
            score += 5.0
    elif intent.spice_level == "medium" and inferred_spice in {"medium", "mild"}:
        score += 6.0

    # 9. Meal type soft boost
    if intent.meal_type:
        m_syns = _expand_concepts(intent.meal_type)
        if any(s in blob for s in m_syns):
            score += WEIGHT_MEAL_TYPE

    # 10. Fuzzy spelling similarity on meaningful query words
    stop = {"bhai", "yaar", "mujhe", "humko", "khana", "khane", "man", "hea", "hai", "thora", "thoda", "type", "kuch", "accha", "acha", "batao", "dikhao", "chahiye", "under", "below", "find", "show", "me", "recommend", "suggest", "food", "dish", "something", "with", "not", "too", "aaj", "mein", "for", "the", "and"}
    q_tokens = {t for t in re.findall(r"[a-z]+", normalize_food_text(intent.raw_query)) if len(t) >= 4 and t not in stop}
    if q_tokens:
        fuzz = _fuzzy_score(q_tokens, item_tokens)
        if fuzz > 0:
            score += fuzz * WEIGHT_FUZZY_MAX

    # Only add quality/open/rating bonuses when there is already a real semantic signal OR user asked a broad "suggest something good" query
    is_broad_request = not any([
        intent.main_ingredient, intent.food_category, intent.cuisine,
        intent.flavor_preferences, intent.texture_preferences,
        intent.cooking_style, intent.spice_level != "unspecified",
        intent.selected_dish_name,
    ])
    if score > 0 or is_broad_request:
        if rest.is_open:
            score += WEIGHT_OPEN_BONUS
        if intent.budget_max is not None and float(item.price) <= intent.budget_max:
            score += WEIGHT_BUDGET_OK
        try:
            score += float(rest.rating) * WEIGHT_RATING_FACTOR
        except Exception:
            pass
        if distance_km is not None:
            score += max(0.0, 5.0 - distance_km * 0.4)

    return score, tags, reasons


def _to_card_dict(
    item: MenuItem,
    rest: Restaurant,
    tags: list[str],
    reasons: list[str],
    score: float,
    distance_km: float | None,
    is_alternative: bool,
) -> dict[str, Any]:
    return {
        "menu_item_id": str(item.id),
        "name": item.name,
        "description": item.description,
        "price": str(item.price),
        "image_url": item.image_url or rest.image_url,
        "is_veg": item.is_veg,
        "is_available": item.is_available,
        "prep_minutes": item.prep_minutes,
        "restaurant_id": str(rest.id),
        "restaurant_name": rest.name,
        "restaurant_open": rest.is_open,
        "restaurant_rating": str(rest.rating),
        "delivery_fee": str(rest.delivery_fee),
        "distance_km": round(distance_km, 2) if distance_km is not None else None,
        "tags": tags,
        "match_reason": " • ".join(reasons) if reasons else ("Available nearby pick" if not is_alternative else "Closest available alternative"),
        "relevance_score": round(score, 1),
        "is_alternative": is_alternative,
    }


async def hybrid_search_menu_items(
    db: AsyncSession,
    *,
    intent: FoodIntent,
    user: User | None = None,
    limit: int = 8,
    include_closed: bool = False,
    hide_eval_kitchens: bool = True,
) -> SearchResultBundle:
    """
    Hybrid PostgreSQL semantic menu search & ranking engine.
    ALWAYS returns ONLY real database MenuItem + Restaurant records.
    """
    # Optional authorized customer location for delivery-area filtering
    cust_lat: float | None = None
    cust_lng: float | None = None
    location_used = False
    missing_location = False

    if user and user.customer_profile:
        cust = (
            await db.execute(select(Customer).where(Customer.id == user.customer_profile.id))
        ).scalar_one_or_none()
        if cust and cust.default_lat is not None and cust.default_lng is not None:
            cust_lat, cust_lng = cust.default_lat, cust.default_lng
            location_used = intent.location_requested
        elif intent.location_requested:
            missing_location = True
    elif intent.location_requested:
        missing_location = True

    stmt = (
        select(MenuItem, Restaurant)
        .join(Restaurant, MenuItem.restaurant_id == Restaurant.id)
        .options(selectinload(MenuItem.category))
        .where(Restaurant.is_approved.is_(True), MenuItem.is_available.is_(True))
    )
    if hide_eval_kitchens:
        stmt = stmt.where(~Restaurant.name.ilike("Eval Kitchen%"))
    if intent.dietary_preference == "vegetarian":
        stmt = stmt.where(MenuItem.is_veg.is_(True))

    rows = (await db.execute(stmt)).all()

    # Fallback: if hiding eval kitchens left zero rows (e.g., fresh automated test DB), include approved test kitchens honestly
    if not rows and hide_eval_kitchens:
        stmt_all = (
            select(MenuItem, Restaurant)
            .join(Restaurant, MenuItem.restaurant_id == Restaurant.id)
            .options(selectinload(MenuItem.category))
            .where(Restaurant.is_approved.is_(True), MenuItem.is_available.is_(True))
        )
        if intent.dietary_preference == "vegetarian":
            stmt_all = stmt_all.where(MenuItem.is_veg.is_(True))
        rows = (await db.execute(stmt_all)).all()

    scored_open_in_budget: list[tuple[float, dict[str, Any]]] = []
    scored_closed_or_fallback: list[tuple[float, dict[str, Any]]] = []
    over_budget_matches: list[dict[str, Any]] = []

    for item, rest in rows:
        cat_name = item.category.name if item.category else ""
        # Excluded ingredient check
        item_blob_low = f"{item.name} {item.description or ''} {item.ingredients or ''}".lower()
        if any(ex in item_blob_low for ex in intent.excluded_ingredients):
            continue

        dist_km: float | None = None
        if cust_lat is not None and cust_lng is not None:
            dist_km = haversine_km(cust_lat, cust_lng, rest.lat, rest.lng)
            if intent.location_requested and dist_km > MAX_DELIVERY_RADIUS_KM:
                continue

        sc, tags, reasons = _score_candidate(item, rest, cat_name, intent, dist_km)
        has_semantic_hit = len(reasons) > 0 or sc >= WEIGHT_OPEN_BONUS + 1.0

        within_budget = intent.budget_max is None or float(item.price) <= intent.budget_max

        if not within_budget:
            if has_semantic_hit:
                over_budget_matches.append(_to_card_dict(item, rest, tags, reasons, sc, dist_km, is_alternative=True))
            continue

        card = _to_card_dict(item, rest, tags, reasons, sc, dist_km, is_alternative=False)
        if (rest.is_open or include_closed) and has_semantic_hit:
            scored_open_in_budget.append((sc, card))
        elif rest.is_open and within_budget:
            # Keep open in-budget candidates ready as closest alternatives
            alt_card = {**card, "is_alternative": True}
            scored_closed_or_fallback.append((sc, alt_card))
        elif not rest.is_open and has_semantic_hit:
            closed_card = {**card, "is_alternative": True, "match_reason": f"Currently closed • {card['match_reason']}"}
            scored_closed_or_fallback.append((sc - 15.0, closed_card))

    scored_open_in_budget.sort(key=lambda pair: (-pair[0], float(pair[1]["price"])))
    scored_closed_or_fallback.sort(key=lambda pair: (-pair[0], float(pair[1]["price"])))

    budget_note: str | None = None
    used_alternatives = False

    if scored_open_in_budget:
        # Filter to strongly relevant items when ingredient match exists
        top_score = scored_open_in_budget[0][0]
        results = [c for s, c in scored_open_in_budget if s >= max(1.0, top_score * 0.30)][:limit]
        total = len(scored_open_in_budget)
    elif scored_closed_or_fallback:
        used_alternatives = True
        results = [c for _s, c in scored_closed_or_fallback[:limit]]
        total = len(results)
        if intent.budget_max is not None and over_budget_matches:
            budget_note = f"No exact match found under ₹{int(intent.budget_max)}, showing closest available options instead."
    else:
        results = []
        total = 0
        if intent.budget_max is not None and over_budget_matches:
            budget_note = f"Matching dishes exist above ₹{int(intent.budget_max)} (starting at ₹{min(float(x['price']) for x in over_budget_matches):.0f})."

    return SearchResultBundle(
        items=results,
        total_matches=total,
        used_alternatives=used_alternatives,
        location_used=location_used,
        missing_location=missing_location,
        budget_note=budget_note,
    )
