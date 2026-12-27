# TOMATO LIVE — Google Gemini AI Integration Report

**Date:** 2026-12-26  
**Provider Architecture:** Backend-only multi-provider abstraction (`Gemini` default → optional `Groq` → `Smart Grounded Assistant` local fallback)

---

## 1. Architecture Overview

```text
Frontend (React + Vite)
   │  JWT Auth — ZERO API keys in frontend bundle
   ▼
FastAPI Backend (/api/support/ask, /api/support/health)
   │
   ├─ Role-Scoped RBAC Tool Layer (app/ai/tools.py + role_tools.py)
   │     ├─ Customer Tools (18 tools: orders, ETA, GPS, menu/budget search, cancel, history)
   │     ├─ Restaurant Tools (12 tools: queues, delays, SQL analytics, rider, menu)
   │     ├─ Rider Tools (7 tools: deliveries, navigation, 100m geofence, earnings, issues)
   │     └─ Admin Tools (11 tools: SQL-aggregated KPIs, dispatch/outbox, failures, health)
   │
   ├─ AI Provider Layer (app/ai/providers.py)
   │     ├─ 1. Google Gemini (`google-genai` SDK, default `gemini-3.8-flash`)
   │     ├─ 2. Groq (`AsyncGroq`, optional legacy fallback)
   │     └─ 3. Smart Grounded Assistant (English / Hinglish / Hindi + general Q&A)
   │
   └─ Safe Action Confirmation Gate (`transition_order_status` FSM)
         ├─ Restaurant: `mark_order_ready` (requires explicit confirm click)
         └─ Rider: `confirm_order_pickup` (requires explicit confirm click)
```

---

## 2. Environment Configuration

Added to `backend/app/core/config.py` and `.env.example`:

| Variable | Default | Purpose |
|---|---|---|
| `AI_PROVIDER` | `gemini` | Active LLM provider (`gemini`, `groq`, `fallback`). Honors legacy `LLM_PROVIDER` if explicitly set to `groq`/`fallback`. |
| `AI_ENABLED` | `true` | Master kill-switch for `/api/support/ask` (`503` if `false`). |
| `AI_FALLBACK_ENABLED` | `true` | Enables seamless grounded DB fallback when keys are absent or providers fail. |
| `AI_REQUEST_TIMEOUT` | `30` | Per-request timeout in seconds (`3–120`). |
| `AI_MAX_RETRIES` | `2` | Bounded retry attempts (`0–5`) on transient timeout/429/5xx errors. |
| `GEMINI_API_KEY` | `""` | Backend-only Google Gemini API key (never prefixed `VITE_`). |
| `GEMINI_MODEL` | `gemini-3.8-flash` | Current stable Flash model verified against `ai.google.dev/gemini-api/docs/models` (replacing deprecated `gemini-2.0-flash` / `gemini-2.5-flash`). |

---

## 3. Gemini 3.x SDK Compatibility & Resilience

- Uses official **`google-genai`** async client (`client.aio.models.generate_content`).
- Converts role-scoped tool definitions into `types.FunctionDeclaration` objects.
- Preserves complete model candidate `content.parts` across function-calling turns (important for Gemini 3 tool/thought signatures).
- Matches `types.Part.from_function_response(name=..., response=...)` strictly back to each function call.
- Wraps every API call in `asyncio.wait_for(..., timeout=settings.AI_REQUEST_TIMEOUT)` with bounded linear backoff retries on retryable codes (`timeout`, `quota_exceeded`, `unavailable`).
- Classifies failures into sanitized error codes (`invalid_key`, `quota_exceeded`, `timeout`, `invalid_model`, `unavailable`, `provider_error`) without ever echoing API keys or raw credentials in logs or JSON responses.

---

## 4. Security Verification

- No `VITE_GEMINI_API_KEY` or provider credentials exist anywhere in `frontend/`.
- `GET /api/support/health` exposes boolean `key_configured` and sanitized `last_error_code` only.
- Prompt-injection resistance: system prompts forbid revealing secrets/SQL/tool names and enforce server-side RBAC inside `execute_tool()` regardless of model output.
- Customers never see raw internal tool badge names in `SupportPage.tsx` (restricted to `ADMIN` role only).

---

## 5. Current Verification Status

| Item | Status |
|---|---|
| `config.py` / `.env.example` Gemini defaults | **IMPLEMENTED** |
| `providers.py` Gemini SDK + retry + timeout + fallback | **IMPLEMENTED** |
| `GET /api/support/health` endpoint | **IMPLEMENTED** |
| Live Gemini API round-trip with real key | **NOT VERIFIED** — requires user-supplied `GEMINI_API_KEY` in local `.env` and running outside sandbox (`run_command` returns `Access is denied.` here). |
| Mocked Gemini unit tests (`test_ai_support.py`) | **IMPLEMENTED BUT NOT EXECUTED** in this environment. |
