# TOMATO LIVE — Smart Food Recommendation Implementation

**Date:** 2026-12-27  
**Core Principle:** *Gemini understands the customer. PostgreSQL provides the truth. Backend services perform the actions.*

---

## 1. What Was Broken Before

When a customer typed:
> `"bhai mujhe chicken khane ka man hea thora buttry type"`

The previous fallback stripped only a few English stopwords and ran `ILIKE '%mujhe chicken khane ka man hea thora buttry type%'` against `menu_items.name`/`description`, returning:
> `"No available menu items matched your search. Try searching a different dish or clearing your budget filter."`

There was no structured craving parser, no culinary synonym/concept search, no fuzzy typo tolerance, no conversation memory across turns, no recommendation cards, and no validated Add-to-Cart integration.

---

## 2. New End-to-End Architecture

```text
Customer Message (English / Hindi / Hinglish / Typos)
      │
      ▼
Food Intent Parser (`backend/app/ai/food_intent.py`)
  • Gemini structured JSON output (when GEMINI_API_KEY configured)
  • Strict Pydantic v2 validation (`FoodIntent`)
  • Deterministic Hinglish/typo local fallback (`parse_food_intent_local`)
      │
      ▼
Conversation Memory Merger (`support_conversations.context_metadata`)
  • Preserves preferences across follow-ups ("under 250", "thoda spicy bhi")
  • Tracks `last_recommendations` ("first wala dikhao", "isko cart mein add kar do")
      │
      ▼
Hybrid Semantic Menu Search (`backend/app/ai/food_search.py`)
  • Queries ONLY real PostgreSQL `MenuItem` + `Restaurant` records
  • Culinary synonym graph + fuzzy typo matching + dietary/budget/location filters
  • Transparent configurable ranking weights (never AI-invented scores)
      │
      ▼
Gemini Natural-Language Recommendation Writer (`recommendation_service.py`)
  • Receives ONLY verified PostgreSQL menu items JSON
  • Warm Hinglish/Hindi/English explanation + honest alternative disclosures
      │
      ▼
Frontend Smart Recommendation Cards (`SupportPage.tsx`)
  • Real image URLs, Veg/Non-Veg badge, actual price, restaurant name, rating,
    distance, tags, match reason, Add to Cart (Zustand store), View Restaurant link
```

---

## 3. Files Added & Modified

| File | Purpose |
|---|---|
| `backend/app/models/entities.py` | Optional semantic columns on `menu_items` (`ingredients`, `flavor_tags`, `cuisine_tag`, `food_category`, `preparation_style`, `spice_level`, `dietary_tags`) + `context_metadata` JSON on `support_conversations`. |
| `backend/migrations/versions/0003_food_recommendation_fields.py` | Additive, non-destructive Alembic migration preserving all existing data. |
| `backend/app/schemas/restaurant.py` | Exposes optional semantic fields on menu create/update/response schemas. |
| `backend/app/schemas/support.py` | Adds `RecommendedDishCard`, `CartActionPayload`, `FoodIntentOut`, `FoodRecommendationSearchRequest/Response`. |
| `backend/app/ai/food_intent.py` | Structured Pydantic intent schema + Gemini JSON parser + Hinglish/typo deterministic parser + preference memory merger. |
| `backend/app/ai/food_search.py` | Culinary concept graph, fuzzy matcher, spice/veg/budget/exclusion/location filtering, transparent ranking, and closest-alternative fallback. |
| `backend/app/ai/recommendation_service.py` | Full orchestrator covering cravings, follow-up filters, ordinal selection, multi-restaurant disambiguation, verified Add-to-Cart payload, and Gemini synthesis. |
| `backend/app/ai/support_service.py` | Wires customer food flow cleanly ahead of order-support path (order questions always pass straight through). |
| `backend/app/api/support.py` | Adds `POST /api/support/recommendations/search`. |
| `frontend/src/types/index.ts` | Adds TS types for recommendation cards, cart actions, and parsed intent. |
| `frontend/src/pages/support/SupportPage.tsx` | Renders responsive smart recommendation cards, Add-to-Cart notice bar, View Restaurant links, and contextual craving chips. |
| `backend/tests/test_food_recommendations.py` | Tests all 12 spec messages, memory follow-ups, cart action, veg/budget endpoint, IDOR isolation, and mocked Gemini intent/writer calls. |

---

## 4. Security & Anti-Hallucination Guarantees

- Gemini key remains strictly backend-only (`GEMINI_API_KEY`).
- Zero arbitrary SQL executed by Gemini.
- Every dish name, price, rating, distance, image URL, and availability status comes directly from PostgreSQL.
- `cart_action` is re-validated against PostgreSQL (`is_available`, `is_approved`, `is_open`) before returning; final checkout pricing is always recalculated server-side on `POST /api/orders`.
- Conversation memory (`context_metadata`) is strictly scoped to `user_id` + `conversation_id` (`404` on cross-user access).
