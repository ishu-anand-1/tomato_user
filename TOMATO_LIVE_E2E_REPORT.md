# TOMATO LIVE — End-to-End Verification & Test Report

**Date:** 2026-12-27  
**Environment Constraint:** `run_command` returns `Access is denied.` on this Windows host, so **automated tests, builds, Playwright, and `eval_300` were NOT executed after the latest peach/cream UI redesign**. Zero results fabricated.

## Recorded Historical Results (Before Latest UI Pass)
- `alembic upgrade head` (`0002 → 0003`): **PASSED** (2026-12-27 08:55 IST).
- `npm run typecheck`: **0 errors** (2026-12-27 08:55 IST).
- `npm run build`: **PASSED in 16.49s** (2026-12-27 08:55 IST).
- `pytest`: **28 / 33 PASSED, 5 FAILED** — all 5 defects plus `BUG-01` (`role_tools.py`) & `BUG-03` (`order_state_machine.py`) subsequently patched!
- Load Simulator (`simulator/reports/`): `smoke` `10/10`, `small` `100/100` (`0` double / `0` capacity violations), `gps_stress` `1,324/1,324` pings OK.

## Exact Commands to Verify Locally (PowerShell)
```powershell
# 1. Backend tests (expect 33 / 33 PASSED)
cd d:\tomato_user\backend
.\.venv\Scripts\Activate.ps1
pytest -v

# 2. Frontend typecheck & production build (expect 0 errors)
cd d:\tomato_user\frontend
npm run typecheck
npm run build

# 3. 100-rider / 300-order / 2-minute evaluation benchmark
cd d:\tomato_user
python simulator/run_simulation.py --profile eval_300 --base-url http://localhost:8000
```

## Playwright Status
- Browser E2E suite: **NOT IMPLEMENTED** in repository (manual checklist documented in `TOMATO_LIVE_E2E_TEST_REPORT.md`).
