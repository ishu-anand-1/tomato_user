# TOMATO LIVE — Gemini Intent & Food Recommendation Test Report

**Date:** 2026-12-27  
**Suite:** `backend/tests/test_food_recommendations.py`  
**Execution Status in Assistant Sandbox:** **BLOCKED** — `run_command` returns `Access is denied.` on this Windows machine, so `pytest`, `alembic upgrade head`, `npm run typecheck`, `npm run build`, and live Gemini API requests were **NOT** executed here. **Zero test results have been fabricated.**

---

## 1. Covered Test Matrix (`backend/tests/test_food_recommendations.py`)

| # | Test / Case | Expected Interpretation / Outcome | Status |
|---|---|---|---|
| 1 | `"bhai mujhe chicken khane ka man hea thora buttry type"` | `food_recommendation`, `chicken`, `["buttery","creamy","rich"]`, `non_vegetarian`, matches Butter Chicken / Malai Tikka | IMPLEMENTED (awaiting local run) |
| 2 | `"mujhe butter chicken chahiye"` | `food_recommendation`, `chicken`, `buttery` | IMPLEMENTED (awaiting local run) |
| 3 | `"something creamy and spicy"` | `food_recommendation`, `creamy`, `spice_level="spicy"` | IMPLEMENTED (awaiting local run) |
| 4 | `"crispy chicken suggest karo"` | `food_recommendation`, `chicken`, `crispy` | IMPLEMENTED (awaiting local run) |
| 5 | `"aaj kuch halka khana hai"` | `food_recommendation`, `light` | IMPLEMENTED (awaiting local run) |
| 6 | `"cheesy pasta under 200"` | `food_recommendation`, `pasta`, `cheesy`, `budget_max=200` | IMPLEMENTED (awaiting local run) |
| 7 | `"chicken but not too spicy"` | `food_recommendation`, `chicken`, `spice_level="mild"` | IMPLEMENTED (awaiting local run) |
| 8 | `"kuch accha recommend karo"` | `food_recommendation` (broad ranked available dishes) | IMPLEMENTED (awaiting local run) |
| 9 | `"first wala dikhao"` | `select_recommendation`, `selected_index=1`, returns live DB card | IMPLEMENTED (awaiting local run) |
| 10 | `"isko cart mein add kar do"` | `add_to_cart`, validates `is_available`, returns `cart_action` | IMPLEMENTED (awaiting local run) |
| 11 | `"under 250"` | `follow_up_filter`, preserves `chicken + buttery`, caps price `<= 250` | IMPLEMENTED (awaiting local run) |
| 12 | `"show me vegetarian food"` | `food_recommendation`, `dietary_preference="vegetarian"` | IMPLEMENTED (awaiting local run) |
| 13 | Cross-user conversation hijacking | Customer 2 accessing Customer 1 `conversation_id` → `404` | IMPLEMENTED (awaiting local run) |
| 14 | Sold-out item exclusion | `Sold Out Chicken Biryani` never appears in recommendations | IMPLEMENTED (awaiting local run) |
| 15 | Mocked Gemini JSON intent + recommendation writer | `provider_status="live"`, zero secret leak | IMPLEMENTED (awaiting local run) |

---

## 2. Exact Commands to Execute Locally (PowerShell)

```powershell
# 1. Apply additive migration 0003 on PostgreSQL 18.3
cd d:\tomato_user\backend
.\.venv\Scripts\Activate.ps1
alembic upgrade head

# 2. Run food recommendation & AI support test suites
pytest tests/test_food_recommendations.py tests/test_ai_support.py -v
pytest

# 3. Frontend typecheck & production build
cd d:\tomato_user\frontend
npm run typecheck
npm run build
```

### Live Gemini Request Check (after setting `GEMINI_API_KEY` in `d:\tomato_user\.env`)
1. Confirm `GET http://localhost:8000/api/support/health` returns `"status": "ready"`.
2. Open `/support` as a Customer and send: `bhai mujhe chicken khane ka man hea thora buttry type`.
3. Follow up with `under 250`, then `first wala dikhao`, then `isko cart mein add kar do`.
4. Confirm cards display real DB dishes/prices and Add-to-Cart updates your cart badge.

---

## 3. Known Limitations / Remaining Items
- Existing restaurants may need open/approved status and descriptive menu items (or optional `flavor_tags` / `spice_level` / `ingredients` filled in) for richest ranking.
- Vector/pgvector embeddings are intentionally omitted at current scale in favor of PostgreSQL + culinary concept/synonym graph + `SequenceMatcher` fuzzy matching (zero extra infrastructure required).
- Cart state lives in frontend Zustand store (server re-validates prices and availability at checkout on `POST /api/orders`).
