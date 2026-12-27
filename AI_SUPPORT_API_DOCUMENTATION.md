# TOMATO LIVE — AI Support API Documentation

**Base URL:** `http://localhost:8000`  
**Authentication:** Bearer JWT required on all endpoints except `GET /api/support/health`.  
**Rate Limiting:** Per-user (`RATE_LIMIT_AI_PER_MIN`, default `20/min`) on `POST /api/support/ask`.

---

## 1. Endpoints

### `GET /api/support/health`
Public readiness probe reporting AI provider status without exposing credentials.

**Response `200 OK`:**
```json
{
  "ai_enabled": true,
  "provider": "gemini",
  "model": "gemini-3.8-flash",
  "key_configured": false,
  "fallback_enabled": true,
  "timeout_seconds": 30,
  "max_retries": 2,
  "status": "fallback_mode",
  "status_label": "Smart Local Assistant (Live DB)",
  "last_error_code": null
}
```

---

### `POST /api/support/ask`
Sends a natural-language message (English, Hindi, or Hinglish) to the role-aware AI assistant. Automatically resolves authorized order context or answers general discovery/how-to questions.

**Request Body:**
```json
{
  "message": "humko abhi tak order nhi mila",
  "order_id": null,
  "conversation_id": null,
  "language": "auto",
  "confirm_action": null
}
```

To confirm a pending safe action proposed by the assistant (`mark_order_ready` for Restaurant or `confirm_order_pickup` for Rider):
```json
{
  "message": "Confirm READY for TL-ABCD1234",
  "order_id": "00000000-0000-0000-0000-000000000000",
  "confirm_action": {
    "action": "mark_order_ready",
    "order_id": "00000000-0000-0000-0000-000000000000"
  }
}
```

**Response `200 OK`:**
```json
{
  "conversation_id": "uuid",
  "answer": "Aapka order **TL-ABCD1234** abhi **Spice Hub** mein prepare ho raha hai.",
  "order_id": "uuid",
  "order_number": "TL-ABCD1234",
  "order_context_mode": "auto_detected",
  "data_source": "PostgreSQL / Redis",
  "ambiguous_orders": [],
  "pending_action": null,
  "delay_classification": null,
  "language_detected": "hinglish",
  "provider": "Smart Grounded Assistant",
  "provider_status": "fallback",
  "assistant_role": "CUSTOMER",
  "grounded": true,
  "tool_calls": [],
  "created_at": "2026-12-26T18:20:00Z"
}
```

`order_context_mode` values: `auto_detected` | `user_selected` | `matched_order_number` | `multiple_active` | `general` | `none`.  
`provider_status` values: `live` | `fallback` | `disabled` | `error`.

---

### `GET /api/support/conversations?limit=30&offset=0`
Returns paginated conversations belonging to the authenticated user.

### `GET /api/support/conversations/{conversation_id}/messages`
Returns chronological messages for an owned conversation (`404` if missing or owned by another user).

### `DELETE /api/support/conversations/{conversation_id}`
Deletes an owned conversation and cascades its messages (`204 No Content`, or `404` if not owned).

---

## 2. Role-Scoped Tool Summary (Strict Server-Side RBAC)

- **Customer:** `get_customer_orders`, `get_order_details`, `get_order_status`, `get_restaurant_status`, `get_rider_assignment`, `get_rider_location`, `get_order_eta`, `get_payment_status`, `check_cancellation_eligibility`, `get_delivery_timeline`, `classify_delivery_delay`, `get_available_restaurants`, `search_restaurants`, `get_restaurant_details`, `get_restaurant_menu`, `search_menu_items`, `get_delivery_address`, `get_support_history`.
- **Restaurant:** `get_restaurant_orders`, `get_pending_orders`, `get_preparing_orders`, `get_ready_orders`, `get_order_details`, `get_order_items`, `get_order_customer_details`, `get_restaurant_analytics`, `get_preparation_delays`, `get_rider_assignment`, `get_restaurant_menu`, `get_restaurant_details` + confirmed `mark_order_ready`.
- **Rider:** `get_my_active_deliveries`, `get_order_details`, `get_order_customer_details`, `get_navigation_details`, `get_my_availability`, `get_my_delivery_history`, `get_delivery_issues` + confirmed `confirm_order_pickup`.
- **Admin:** `get_platform_overview`, `get_all_orders`, `get_order_details`, `get_active_riders`, `get_restaurant_performance`, `get_dispatch_metrics`, `get_delayed_orders`, `get_unassigned_orders`, `get_payment_failures`, `get_support_issues`, `get_system_health`.

---

## 3. Navigation Policy Change
- User-facing **`API Docs`** links have been removed from all 4 role dashboards (`DashboardLayout.tsx`) and `LandingPage.tsx`.
- Backend FastAPI documentation routes (`/docs`, `/redoc`, `/openapi.json`) remain **intact and unchanged** for developers and evaluators.
