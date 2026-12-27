# TOMATO LIVE — Hybrid Semantic Menu Search Implementation

**Date:** 2026-12-27  
**Module:** `backend/app/ai/food_search.py`  
**Endpoint:** `POST /api/support/recommendations/search`

---

## 1. PostgreSQL Fields Used

### Existing Fields (Always Populated)
- `menu_items`: `id`, `name`, `description`, `price`, `image_url`, `is_veg`, `is_available`, `prep_minutes`, `category_id`, `restaurant_id`
- `menu_categories`: `name`
- `restaurants`: `id`, `name`, `cuisine_type`, `image_url`, `rating`, `delivery_fee`, `is_approved`, `is_open`, `lat`, `lng`
- `customers`: `default_lat`, `default_lng` (for optional nearby radius check `<= 15 km`)

### New Optional Semantic Fields (`0003_food_recommendation_fields.py`)
All nullable so existing menu records work immediately without migration backfills:
- `ingredients` (`Text`)
- `flavor_tags` (`JSONB`, e.g. `["buttery", "creamy", "rich"]`)
- `cuisine_tag` (`String(80)`)
- `food_category` (`String(80)`, indexed)
- `preparation_style` (`String(80)`)
- `spice_level` (`String(32)`, indexed — `mild` | `medium` | `spicy`)
- `dietary_tags` (`JSONB`)

---

## 2. Hybrid Search Pipeline

1. **SQL Hard Filters:** `Restaurant.is_approved = True`, `MenuItem.is_available = True`, optional `is_veg = True` for vegetarian requests, hides synthetic `Eval Kitchen%` rows by default (falls back automatically if no non-eval kitchens exist in a fresh test DB).
2. **Excluded Ingredient Filter:** removes items mentioning user-excluded ingredients (e.g., `"bina onion"`, `"no mushroom"`).
3. **Location Filter (when requested):** uses Haversine distance against customer's `default_lat`/`default_lng` (`MAX_DELIVERY_RADIUS_KM = 15.0`); transparently sets `missing_location = True` if address is not saved.
4. **Concept & Synonym Expansion:** maps craving words across Indian/global culinary families (`buttery` ↔ `butter`, `makhani`, `malai`, `creamy`, `mughlai`, `shahi`, `korma`, `cashew`, `ghee`, `alfredo`, etc.).
5. **Typo Fuzzy Matching:** `difflib.SequenceMatcher` (threshold `>= 0.78`) catches Hinglish/spelling errors (`buttry`, `spcy`, `chiken`, `paner`, `crspy`, `piza`, `biryni`).
6. **Transparent Ranking Weights:**
   - Exact dish name match: `+40.0`
   - Main ingredient match: `+30.0`
   - Category match: `+22.0`
   - Flavor preference match: `+18.0` each
   - Texture match: `+16.0` each
   - Cooking style match: `+14.0`
   - Cuisine match: `+12.0`
   - Spice compatibility: `+12.0` (`-10.0` penalty when user requested mild and item is spicy)
   - Fuzzy match bonus: up to `+14.0`
   - Open restaurant bonus: `+10.0`
   - Within-budget bonus: `+6.0`
   - Actual DB rating bonus: `rating * 2.5`
   - Proximity bonus: up to `+5.0`
7. **Honest Alternatives:** if no open in-budget exact match exists, surfaces closest available alternatives flagged `is_alternative: true` with an explicit explanation and `budget_note` when higher-priced matches exist.

---

## 3. Why No Separate Vector Database?
For the current city-scale menu catalog, the combination of Gemini structured intent extraction + PostgreSQL SQL filtering + culinary concept graph + fuzzy matching delivers fast, explainable, zero-hallucination recommendations without adding vector DB operational overhead. pgvector can be added later if catalog size grows into hundreds of thousands of SKUs.
