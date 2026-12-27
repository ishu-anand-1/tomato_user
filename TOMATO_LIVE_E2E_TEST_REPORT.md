# TOMATO LIVE — E2E & Automated Test Report

**Date:** 2026-12-27  
**Important:** `run_command` returns `Access is denied.` in this assistant sandbox. **No test results after the latest transformation edits have been executed or fabricated.**

---

## 1. Latest Executed Baseline (User PowerShell Output — 2026-12-27 08:55 IST)
- `alembic upgrade head` (`0002 → 0003`): **PASSED**
- `npm run typecheck`: **0 errors**
- `npm run build`: **PASSED in 16.49s** *(prior to warm-theme redesign edits)*
- `pytest`: **28 / 33 PASSED, 5 FAILED** *(all 5 causes patched afterwards, plus `BUG-01` & `BUG-03` patched in this phase!)*

---

## 2. Required Verification Commands to Execute Locally (PowerShell)

```powershell
# 1. Backend tests (expect 33 / 33 PASSED including new 100m geofence assertion)
cd d:\tomato_user\backend
.\.venv\Scripts\Activate.ps1
pytest -v

# 2. Frontend typecheck & production build (expect 0 errors)
cd d:\tomato_user\frontend
npm run typecheck
npm run build

# 3. 100-rider / 300-order / 2-minute evaluation benchmark (live backend + Redis required)
cd d:\tomato_user
python simulator/run_simulation.py --profile eval_300 --base-url http://localhost:8000
```

---

## 3. Manual Browser E2E Checklist (All 4 Roles)
1. Customer Login → Search dish → Add to Cart → Checkout → Demo UPI Payment → Track Live (`/ws/orders/{id}/track?ticket=...`).
2. Restaurant Portal → Receives paid order live via WS push → Accepts → Marks `READY` → Sees assigned rider name/vehicle!
3. Rider Portal → Online toggle → Accepts 30s offer (or direct claim) → Confirms Pickup → Demo bike drives inside `100m` → Confirms Delivery (backend geofence verified!).
4. Customer → Sees `DELIVERED` → Submits Review → Tests AI Food Buddy (`bhai mujhe chicken khane ka man hea thora buttry type` → `under 250` → `first wala dikhao` → `isko cart mein add kar do`).
5. Admin Portal → Verifies live KPIs, dispatch/outbox/Celery counts, Audit Logs, and `AI Copilot`.

**Status of Playwright browser E2E:** **NOT IMPLEMENTED** in repo yet (recommended follow-up once local verification passes).
