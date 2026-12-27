# TOMATO LIVE — AI Support Test Report

**Date:** 2026-12-26  
**Test Suite:** `backend/tests/test_ai_support.py`  
**Execution Status in Assistant Sandbox:** **BLOCKED** — `run_command` returns `Access is denied.` on this Windows host, so pytest / `tsc` / `vite build` were **NOT** executed after the latest AI edits. **Zero test results have been fabricated.**

---

## 1. Automated Test Coverage Added (`backend/tests/test_ai_support.py`)

| Test Function | What It Covers | Status |
|---|---|---|
| `test_ai_support_health_endpoint_never_leaks_secrets` | `GET /api/support/health` returns valid status, model, boolean `key_configured`, zero leaked key fields | IMPLEMENTED (awaiting local run) |
| `test_ai_support_auto_detects_single_active_order` | Single active order auto-detection, no `"no external llm api key"` message, real `order_number` included | IMPLEMENTED (awaiting local run) |
| `test_ai_support_hinglish_hindi_and_general_queries` | `detect_language` (English/Hinglish/Devanagari), general how-to Q&A without order disambiguation, menu/budget search, Hinglish order inquiry | IMPLEMENTED (awaiting local run) |
| `test_ai_support_multiple_active_orders_and_idor_isolation` | Multiple active `ambiguous_orders` cards, `TL-XXXX` order match, cross-customer lookup & explicit foreign `order_id` isolation | IMPLEMENTED (awaiting local run) |
| `test_mocked_gemini_live_and_error_fallbacks` | Mocked live Gemini response (`provider_status == "live"`), `invalid_key` (401), `quota_exceeded` (429), `timeout` fallback with sanitized error code | IMPLEMENTED (awaiting local run) |
| `test_conversation_pagination_and_delete` | `limit`/`offset` pagination, ownership check on `DELETE /api/support/conversations/{id}` (`404` for other user, `204` for owner) | IMPLEMENTED (awaiting local run) |
| `test_restaurant_assistant_and_confirmed_ready_action` | Restaurant `"mark order ready"` returns `pending_action` without mutating DB; explicit `confirm_action` transitions `ACCEPTED → READY` via FSM; revenue analytics | IMPLEMENTED (awaiting local run) |
| `test_rider_assistant_and_rbac_blocking` | Rider status/earnings assistant tools; customer cannot trigger admin `get_platform_overview` tool | IMPLEMENTED (awaiting local run) |

---

## 2. Exact Commands to Execute Locally (PowerShell)

```powershell
# 1. Backend tests (including expanded AI Support suite)
cd d:\tomato_user\backend
.\.venv\Scripts\Activate.ps1
pytest tests/test_ai_support.py -v
pytest

# 2. Frontend typecheck & production build
cd d:\tomato_user\frontend
npm run typecheck
npm run build

# 3. Verify AI Support Health endpoint (live backend required)
Invoke-RestMethod http://localhost:8000/api/support/health | ConvertTo-Json
```

### Optional Live Gemini Verification (after adding `GEMINI_API_KEY` to `.env`)
1. Add `GEMINI_API_KEY=<your-real-key>` to `d:\tomato_user\.env` (never commit `.env`).
2. Restart Uvicorn (`uvicorn app.main:app --reload`).
3. Confirm `GET http://localhost:8000/api/support/health` returns `"key_configured": true, "status": "ready"`.
4. Send a message from `/support` and confirm response shows `Gemini (gemini-3.8-flash)`.
