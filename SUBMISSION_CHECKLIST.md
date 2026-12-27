# TOMATO LIVE — Final Submission Checklist & Live Demo Guide

**Submission Date:** 2026-12-27  
**Status:** Ready for final local verification (`pytest` + `npm run build` + live demo run)

---

## 1. Final Pre-Submit Verification Commands (Run in PowerShell)

```powershell
# A. Backend migrations (0001 -> 0003) & full test suite (expect 33 / 33 PASSED)
cd d:\tomato_user\backend
.\.venv\Scripts\Activate.ps1
alembic upgrade head
pytest -v

# B. Frontend typecheck & production build (expect 0 errors)
cd d:\tomato_user\frontend
npm run typecheck
npm run build

# C. Quick health probes (while Uvicorn is running on :8000)
Invoke-RestMethod http://localhost:8000/health | ConvertTo-Json
Invoke-RestMethod http://localhost:8000/ready | ConvertTo-Json
Invoke-RestMethod http://localhost:8000/api/support/health | ConvertTo-Json
```

---

## 2. Security Check Before Submitting / Pushing to Git

- [ ] Confirm `.env` is **NOT** committed (`git status` should never list `.env`).
- [ ] Confirm no `VITE_GEMINI_API_KEY` or real `GEMINI_API_KEY` / `PAYMENT_WEBHOOK_SECRET` exists in `frontend/` or tracked source files.
- [ ] Confirm `EVAL_MODE=false` and `DEMO_MODE=false` if deploying publicly (development uses `.env` flags; production startup validator fails closed on unsafe defaults).
- [ ] Confirm `API Docs` link is hidden from all 4 dashboards (backend `/docs` stays available at `http://localhost:8000/docs`).

---

## 3. Clean 3-Minute End-to-End Evaluator Demo Flow

1. **Landing Page (`/`):** Floating glass navbar, animated GPU-safe hero scene, platform architecture, live PostgreSQL restaurant directory, **Gemini Food Buddy** highlight.
2. **Smart AI Food Buddy (`/support` as Customer):**
   - Type: `bhai mujhe chicken khane ka man hea thora buttry type` → real DB recommendation cards with photos, tags, prices, and Add-to-Cart.
   - Follow up: `under 250` → preserves chicken + buttery preferences and filters budget.
   - Follow up: `first wala dikhao` → pulls exact DB dish card with live availability.
   - Follow up: `isko cart mein add kar do` → adds verified available item to Zustand cart!
3. **Complete Order → Demo Payment → Live Tracking:**
   - Browse `/customer/restaurants`, filter by dish (`chicken`), budget, Veg only, and sort (`Low → High`).
   - Open a restaurant menu with **Category tabs**, **Veg toggle**, and **dish thumbnails**.
   - Checkout (`/customer/checkout`) → Demo UPI/Card payment → green animated success screen → `/customer/orders/:id/track`.
4. **Restaurant Portal (`/restaurant/dashboard`):**
   - Accept paid order, mark `READY` (enqueues dispatch), view **SQL Analytics**, and try **`AI Kitchen`** tab (`mark order ready` → safe confirm button!).
5. **Rider Portal (`/rider/dashboard`):**
   - Go Online, view incoming 30s offers & direct-claim ready orders, confirm pickup (smooth 3s demo drive stops inside `100m` radius and unlocks delivery button!), check delivery history & **`AI Rider Assistant`**.
6. **Admin Operations Center (`/admin/dashboard`):**
   - Live fleet map, outbox/Celery queue depth, surge multiplier, Users/Restaurants approval toggles, Audit Logs, and **`AI Copilot`** tab.

---

## 4. Known Test Evidence Summary
- **Migrations:** `0001_initial_schema`, `0002_enterprise_upgrades`, `0003_food_recommendation_fields` applied on PostgreSQL 18.3.
- **Load Simulator (previously verified runs in `simulator/reports/`):**
  - `smoke` (10/10/10): `10/10` orders, `0` failed, `0` double / `0` capacity violations.
  - `small` (100/100/100): `100/100` orders (`700/700` requests OK), `30.16 req/s`, `0` double / `0` capacity violations.
  - `gps_stress` (1,000 riders, 15s): `1,324/1,324` pings OK (`0` failed).
- **Latest Fixes Ready for Re-Run:**
  - Fixed P1 `NameError: other_pending_offers` in `dispatch_service.py:accept_rider_offer()`.
  - Fixed word-boundary matching (`veg[eta]rian`) in `food_intent.py`.
  - Restored exact uppercase status tokens in `providers.py`.
  - Added `ErrorBoundary`, `NotFoundPage`, menu category tabs/dish search/thumbnails, notification click-outside close, and landing page polish.
