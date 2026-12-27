# TOMATO LIVE — AI Support & Gemini Integration Gap Analysis

**Generated:** 2026-12-26  
**Scope:** End-to-end audit of AI Support (`/api/support/*`), Gemini/Groq provider configuration, role-specific assistants across Customer, Restaurant, Rider, and Admin dashboards, conversation history APIs, and user-facing `API Docs` navigation links.

---

## 1. Executive Summary

The repository already contains a strong **Customer-focused grounded AI Support v2** baseline (`backend/app/ai/tools.py`, `providers.py`, `support_service.py`, `frontend/src/pages/support/SupportPage.tsx`, and `backend/tests/test_ai_support.py`) backed by PostgreSQL (`support_conversations` and `support_messages` tables).  
However, **major gaps remain** before the platform meets the full multi-role Gemini AI Support specification:

1. **Gemini is NOT the default provider** and uses deprecated/older config (`LLM_PROVIDER="groq"`, `GEMINI_MODEL="gemini-2.0-flash"`). Missing standardized `AI_PROVIDER=gemini`, `AI_ENABLED`, `AI_FALLBACK_ENABLED`, `AI_REQUEST_TIMEOUT`, `AI_MAX_RETRIES`, startup validation, bounded retries, error classification, and a `/api/support/health` endpoint.
2. **Restaurant, Rider, and Admin AI assistants are missing** — there are no role-specific tool registries, no role-specific tool execution RBAC guards, no safe confirmation-gated actions (`mark order READY`, `confirm pickup`), and no embedded AI assistant panels on the Restaurant, Rider, or Admin dashboards.
3. **Customer tools lack discovery/menu/restaurant search tools** (`search_restaurants`, `get_restaurant_menu`, `search_menu_items`, `get_available_restaurants`, `get_restaurant_details`, `get_delivery_address`, `get_support_history`).
4. **Deterministic fallback lacks Hindi/Hinglish detection, misspelling tolerance, follow-up pronoun context, and general app Q&A** (e.g., "How do I place an order?", "Bhai order kaise karu?", "Find pizza under ₹300").
5. **Internal tool names are rendered directly inside customer chat bubbles** in `SupportPage.tsx` (`<Cpu /> {tc.tool}`).
6. **Conversation History API lacks pagination and deletion** (`DELETE /api/support/conversations/{id}` with ownership check is missing).
7. **`API Docs` navigation link is still shown in all 4 role dashboards** (`DashboardLayout.tsx:77`) and on `LandingPage.tsx` (footer + CTA button).

---

## 2. Detailed Gap Matrix

| Area | Existing Implementation | Status | Gap / Action Required |
|---|---|---|---|
| **AI Config & Env Vars** | `backend/app/core/config.py` defines `LLM_PROVIDER="groq"`, `GROQ_API_KEY`, `GROQ_MODEL`, `GEMINI_API_KEY`, `GEMINI_MODEL="gemini-2.0-flash"` | PARTIAL | Add `AI_PROVIDER="gemini"`, `AI_ENABLED=true`, `AI_FALLBACK_ENABLED=true`, `AI_REQUEST_TIMEOUT=30`, `AI_MAX_RETRIES=2`, update default `GEMINI_MODEL="gemini-3.8-flash"` (current stable Google Flash model per `ai.google.dev/gemini-api/docs/models`, replacing deprecated `gemini-2.0-flash`/`2.5-flash`), keep backward-compatible `LLM_PROVIDER` fallback, validate safely at startup without logging secrets. |
| **Gemini SDK Integration** | `google-genai>=0.3.0,<2.0.0` in `backend/requirements.txt`; basic `run_gemini_with_tools` in `providers.py` | PARTIAL | Add `asyncio.wait_for` timeout, bounded retry loop (`AI_MAX_RETRIES`) for transient errors, explicit error classification (`missing_key`, `invalid_key`, `quota_exceeded`, `timeout`, `invalid_model`, `unavailable`), preserve model response parts (Gemini 3 thought-signature/tool-call compatibility), strict `FunctionResponse` matching. |
| **Provider Health Endpoint** | `GET /health` only checks `bool(key)` for `LLM_PROVIDER` | PARTIAL | Add `GET /api/support/health` returning `{ai_enabled, provider, model, key_configured, status, fallback_enabled, last_error_code}` without ever exposing API keys or raw credentials. Update `GET /health` and `GET /api/admin/metrics` to report effective `AI_PROVIDER`. |
| **Auto Order Context Resolution** | `_resolve_order_context` in `support_service.py` checks explicit `order_id` → `TL-XXXX` regex → conversation order → single active order → `multiple_active` cards → latest order | IMPLEMENTED (needs verification) | Keep working logic; ensure `explicit_order_id` is verified for ownership before calling LLM so foreign IDs cannot leak `order_number`. Handle general non-order questions (e.g., "how to place an order", "pizza under 300") without forcing order disambiguation! |
| **Hindi / Hinglish / Misspellings / General Q&A** | `run_grounded_fallback` handles English order intents only | PARTIAL | Add auto language detection (English / Hinglish / Devanagari Hindi), misspelling normalization (`ordr`, `rider`, `cancle`, `paymnt`, `delivry`, `khana`), general app help Q&A, restaurant/dish budget search routing in fallback, and friendly Hindi/Hinglish replies with zero raw API-key errors. |
| **Customer Tools** | 11 read-only order/delay/ETA/rider tools in `tools.py` | PARTIAL | Add `search_restaurants`, `get_available_restaurants`, `get_restaurant_details`, `get_restaurant_menu`, `search_menu_items`, `get_delivery_address`, `get_support_history` (plus aliases matching spec). |
| **Restaurant Tools & Safe Action** | None | MISSING | Add `get_restaurant_orders`, `get_restaurant_order_details`, `get_pending_orders`, `get_preparing_orders`, `get_ready_orders`, `get_order_items`, `get_order_customer_details`, `get_restaurant_analytics`, `get_restaurant_revenue`, `get_preparation_delays`, `get_assigned_rider`, `get_restaurant_menu`, plus confirmation-gated `mark_order_ready` via existing `transition_order_status`. |
| **Rider Tools & Safe Action** | None | MISSING | Add `get_my_active_deliveries`, `get_delivery_details`, `get_customer_delivery_address`, `get_restaurant_pickup_location`, `get_my_current_location`, `get_my_availability`, `get_my_capacity`, `get_my_earnings`, `get_my_delivery_history`, `get_navigation_details`, `get_delivery_issues`, plus confirmation-gated `confirm_order_pickup` via existing `transition_order_status`. |
| **Admin Tools** | None | MISSING | Add SQL-aggregated `get_platform_overview`, `get_all_orders`, `get_active_riders`, `get_restaurant_performance`, `get_platform_revenue`, `get_dispatch_metrics`, `get_delayed_orders`, `get_unassigned_orders`, `get_payment_failures`, `get_support_issues`, `get_system_health`. |
| **RBAC Tool Enforcement** | Only order ownership checked via `check_order_access` | PARTIAL | Explicitly bind each tool to its allowed `UserRole` set in the tool dispatcher; reject cross-role calls (`FORBIDDEN_TOOL`). Never permit arbitrary SQL, shell, or Python execution. |
| **Conversation History API** | `GET /api/support/conversations` (limit 30, no offset) & `GET /conversations/{id}/messages`; no DELETE | PARTIAL | Add `limit` & `offset` pagination on listing and `DELETE /api/support/conversations/{id}` with ownership verification. |
| **Customer UI (`SupportPage.tsx`)** | Clean chat UI with order selector, history sidebar, metadata strip | PARTIAL | Hide raw internal tool names from non-admin users, add **status-aware dynamic suggestion chips**, conversation delete button, live AI provider health badge (no raw `"no external LLM API key"` phrasing), mobile history drawer, and confirmation card UI for safe actions. |
| **Role-Specific Dashboard AI UIs** | Not embedded in Restaurant, Rider, or Admin dashboards | MISSING | Create distinct `RoleAssistantPanel.tsx` tailored per role (`AI Kitchen Assistant`, `AI Rider Assistant`, `AI Ops Copilot`) and embed into `RestaurantDashboardPage.tsx`, `RiderDashboardPage.tsx`, and `AdminDashboardPage.tsx` with role-specific quick actions, themes, metrics chips, and safe action confirmation buttons. |
| **`API Docs` Navigation Links** | `DashboardLayout.tsx:77` shows `API Docs` for all 4 roles; `LandingPage.tsx:594,613` links to `/developer/docs` | NEEDS REMOVAL | Remove `API Docs` link from `DashboardLayout.tsx` (all 4 role sidebars/mobile drawer) and remove user-facing `/developer/docs` links from `LandingPage.tsx`. Keep backend FastAPI `/docs`, `/redoc`, `/openapi.json` completely intact. |
| **Automated Tests** | `backend/tests/test_ai_support.py` has 2 customer fallback tests | PARTIAL | Expand with mocked Gemini tests (valid tool call, missing key, invalid key, quota exceeded, timeout, fallback, health endpoint), Customer English/Hindi/Hinglish/general/search/follow-up/IDOR, Restaurant tools + RBAC + safe `READY` confirmation, Rider tools + RBAC + safe `PICKED_UP` confirmation, Admin tools + non-admin denial, conversation pagination & delete. |

---

## 3. Database Changes Required

**No destructive schema changes required.** Existing tables already cover AI persistence:
- `support_conversations` (`id`, `user_id`, `order_id`, `title`, `created_at`, `updated_at`)
- `support_messages` (`id`, `conversation_id`, `role`, `content`, `tool_calls`, `provider`, `delay_classification`, `created_at`)

All new tools query existing normalized tables (`orders`, `order_items`, `restaurants`, `menu_items`, `riders`, `rider_offers`, `payments`, `delivery_events`, `outbox_events`, `support_conversations`) using parameterized SQLAlchemy queries and SQL aggregations.

---

## 4. Security & Privacy Review

1. **API Key Isolation:** `GEMINI_API_KEY` and `GROQ_API_KEY` live exclusively in backend environment config. Zero `VITE_GEMINI_API_KEY` references in `frontend/`. Health endpoints return boolean `key_configured` only.
2. **Error Sanitization:** Provider exceptions are classified into safe internal error codes (`invalid_key`, `quota_exceeded`, `timeout`, `invalid_model`, `unavailable`) without echoing API keys or raw authorization headers into logs or responses.
3. **RBAC + Ownership:** Every tool verifies `user.role` and resource ownership (`customer_id`, `restaurant_id`, `assigned_rider_id`). Foreign `order_id` lookups return `403/404` and never leak `order_number` in `_resolve_order_context`.
4. **Prompt-Injection Defense:** User input is treated as untrusted; system prompts explicitly forbid inventing status, claiming SQL execution, or revealing secrets. Tool dispatch enforces server-side RBAC regardless of LLM output.
5. **Safe Action Confirmation:** State-changing requests (`mark order READY`, `confirm pickup`) never execute silently from ambiguous text; the assistant returns a structured `pending_action` requiring explicit user confirmation (`confirm_action`) routed through the existing `transition_order_status()` FSM.

---

## 5. Verification Plan

1. Verify `py_compile`/syntax and static imports where possible.
2. Write comprehensive mocked `pytest` suite in `backend/tests/test_ai_support.py`.
3. Provide exact PowerShell commands for local verification (`pytest`, `npm run typecheck`, `npm run build`, live `/api/support/health` and `/api/support/ask` checks) — clearly documenting any command execution restrictions in the assistant sandbox.
