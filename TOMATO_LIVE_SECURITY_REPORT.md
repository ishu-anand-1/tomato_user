# TOMATO LIVE — Security Report

**Date:** 2026-12-27

## Controls Verified in Source
- **Auth:** Argon2id password hashing, short-lived in-memory JWT access token, rotating HttpOnly refresh cookie hashed in `refresh_tokens`, public registration blocks `ADMIN`.
- **WebSockets:** Single-use `?ticket=` supported across all 3 WS endpoints (`/ws/orders/{id}/track`, `/ws/notifications`, `/ws/admin/live`); frontend uses `fetchWsTicket()`.
- **Payments:** Constant-time HMAC-SHA256 verification over `t.<raw_body>`, `300s` replay window, exact `Decimal` order total check, `webhook_events` dedup. Demo payments strictly gated by `DEMO_MODE=true`.
- **RBAC & Geofence:** Every order, rider, restaurant, admin, and AI tool checks server-side role & ownership. `100m` delivery geofence enforced server-side in `order_state_machine.py`.
- **AI Safety:** `GEMINI_API_KEY` backend-only (zero `VITE_GEMINI_API_KEY`), zero SQL/shell/Python tools, sanitized error codes, non-admin UI hides internal tool names.
- **Production Guards:** `validate_production_safety()` fails closed on default secrets, `DEBUG`, `EVAL_MODE`, `DEMO_MODE`, wildcard CORS, or `COOKIE_SECURE=false`.
- **Rate Limits:** Redis-backed per-rider (GPS) and per-user (orders, AI) rate limiting.
- **Secrets Redaction:** No credentials, passwords, or API keys appear in reports or frontend bundles.
