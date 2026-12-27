# TOMATO LIVE — Security & Compliance Architecture (`SECURITY.md`)

## Authentication & Sessions
- **Password Hashing:** Argon2id (`time_cost=2, memory_cost=65536, parallelism=2`).
- **Access Tokens:** Short-lived HS256 JWT (15 min) stored strictly in browser memory (never `localStorage`).
- **Refresh Tokens:** 7-day HttpOnly cookie (`path=/api/auth`), SHA-256 hashed server-side, rotated on every refresh with **reuse detection** (revoking all active sessions on replay).
- **Public Registration:** Strictly blocks `ADMIN` role creation (`403`).

## Production Fail-Closed Startup Validation
In `backend/app/core/config.py` (`validate_production_safety`), setting `APP_ENV=production` refuses startup if any of the following hold:
- Default or `< 32`-char `JWT_SECRET_KEY` / `JWT_REFRESH_SECRET_KEY`, or identical secrets.
- Missing or short `PAYMENT_WEBHOOK_SECRET`.
- `DEBUG=true`, `EVAL_MODE=true`, or any `DEMO_*` flag enabled.
- `COOKIE_SECURE=false`.
- Wildcard `*` or empty `CORS_ORIGINS`.

## Payment & Webhook Security
- Raw-body `HMAC-SHA256(PAYMENT_WEBHOOK_SECRET, "<t>.<raw_body>")` verified with constant-time compare and 300s timestamp tolerance.
- Exact `Decimal` match against DB `order.total`.
- Replay protection via unique `webhook_events.event_id`.
- Cancelled orders cannot initiate or settle demo payments (`409 ORDER_CANCELLED`).

## Authorization & Data Isolation
- Every REST endpoint, WebSocket channel, and AI support tool enforces role + resource ownership checks to prevent IDOR.
- AI assistant has zero SQL access; executes strictly allowlisted read-only tools.

## GPS Validation
- PostgreSQL monotonic timestamp guard rejects stale out-of-order pings without overwriting newer coordinates.
- Impossible movement jump check rejects spikes exceeding `MAX_RIDER_JUMP_SPEED_KMH` (`422`).
