# TOMATO LIVE — API Integration & Contract Preservation

## Preserved Mandatory Backend Contracts
Zero backend API paths, request schemas, or response shapes were broken during the frontend redesign:
- `POST /api/orders` (`Idempotency-Key` header, returns `id`, `status`, `total`)
- `POST /api/orders/{id}/status` (strict FSM + 409 on illegal transitions + server-side 100m delivery geofence)
- `POST /api/riders/{id}/location` (JWT + ownership + stale ping & jump guard + Redis GEO)
- `GET /api/riders/{id}/offers` & `POST /api/riders/{id}/offers/{offerId}/accept` (row-lock + capacity check)
- `POST /api/payments/webhook` (HMAC-SHA256 raw-body verification)
- `POST /api/demo/payments/*` (strictly guarded by `DEMO_MODE`)
- `GET /api/orders/{id}/route` & `/track` (SSE) & WS `/ws/orders/{id}/track` (`?ticket=` single-use auth)
- `POST /api/support/ask` & `GET /api/support/health` & `/conversations`
- `POST /api/eval/actors` (strictly guarded by `EVAL_MODE`)
- `GET /api/admin/metrics`, `/dispatch-overview`, `/riders`, `/restaurants`, `/users`, `/payments`, `/audit-logs`

## Frontend Integration Notes
- Centralized Axios client in `frontend/src/services/api.ts` handles JWT auth, refresh rotation, and error envelopes.
- Landing Page fetches real kitchens via `GET /api/restaurants?include_eval=false` and top dishes via `GET /api/restaurants/{id}`.
- `eval_300` simulator (`simulator/run_simulation.py`) updated in the previous step to walk riders into the 100m geofence in `<= 1.2 km` GPS hops after `PICKED_UP`.
