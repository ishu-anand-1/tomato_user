# TOMATO LIVE — End-to-End Platform Transformation Implementation Plan

**Date:** 2026-12-27  
**Scope:** Complete warm commercial UI/UX redesign (`#FAF8F4` cream canvas, `#FFFFFF` cards, `#F4513B` tomato coral primary, `#20232B` deep charcoal text) + critical backend bug fixes + real-time WebSocket upgrades + reusable design system components across Customer, Restaurant, Rider, and Admin portals.

---

## 1. Current Architecture (Verified)
- **Frontend:** React 18, TypeScript, Vite 6.4.6, Tailwind CSS, Framer Motion, GSAP, TanStack Query, Zustand (`useAuthStore`, `useCartStore`), React Router, Recharts, Leaflet/OSM, Lucide React.
- **Backend:** FastAPI, SQLAlchemy 2.0 async, PostgreSQL 18.3 (23 tables, Alembic `0001–0003`), Redis 7, Celery + Beat, Argon2id + JWT rotation, HMAC-SHA256 payment webhooks, Gemini 3.8 Flash default AI provider with hybrid semantic menu search.
- **Preserved Contracts:** `POST /api/orders`, `POST /api/orders/{id}/status`, `POST /api/riders/{id}/location`, `GET /api/riders/{id}/offers`, `POST /api/riders/{id}/offers/{offerId}/accept`, `GET /api/orders/{id}`, `GET /api/orders/{id}/track`, `WS /ws/orders/{id}/track`, `POST /api/payments/webhook`, `POST /api/support/ask`, `POST /api/eval/actors`.

---

## 2. Database Table Reconciliation (22 vs 23)
The previous summary cited 22 tables; `TOMATO_LIVE_API_DATABASE_INVENTORY.md` confirmed **23 SQLAlchemy tables** in `backend/app/models/entities.py` (`users`, `customers`, `restaurants`, `riders`, `menu_categories`, `menu_items`, `orders`, `order_items`, `payments`, `rider_locations`, `rider_offers`, `dispatch_assignments`, `delivery_events`, `notifications`, `refresh_tokens`, `password_reset_tokens`, `idempotency_keys`, `webhook_events`, `support_conversations`, `support_messages`, `audit_logs`, `outbox_events`, `order_reviews`).

---

## 3. Defects Fixed in This Transformation
1. **`BUG-01` (P0):** `backend/app/ai/role_tools.py:tool_get_navigation_details` called `estimate_travel_minutes(dist_km)` instead of `(lat1, lng1, lat2, lng2)` returning `(road_km, eta_min)`.
2. **`BUG-03` (P1):** Server-side `100m` delivery geofence check in `backend/app/services/order_state_machine.py` for `UserRole.RIDER` (with `ADMIN` override).
3. **`BUG-04` & `BUG-05` (P2):** Single-use `?ticket=` support on `/ws/notifications` and `/ws/admin/live`, exponential backoff with jitter in `useOrderWebSocket.ts`, plus live `useNotificationsWebSocket.ts` hook for Restaurant, Rider, and Admin real-time updates (keeping polling strictly as slow fallback).
4. **Menu Semantic Fields UI:** Optional `ingredients`, `flavor_tags`, `spice_level`, `preparation_style` inputs in `RestaurantDashboardPage.tsx`.
5. **Restaurant Rider-Assignment Visibility:** Show assigned rider name, vehicle type/number directly on kitchen order cards!

---

## 4. Warm Commercial Design System Tokens
- Background: `#FAF8F4` (`bg-midnight` mapped cleanly + `bg-canvas` alias)
- Surface (cards): `#FFFFFF` (`bg-card`)
- Secondary surface: `#F2F0EB` (`bg-surface`)
- Elevated subtle surface: `#F6F4EF` (`bg-elevated`)
- Border: `#E9E6E0` (`border-line`)
- Primary text: `#20232B` (`text-ink`)
- Secondary text: `#666A73` (`text-ink-muted`)
- Brand primary: `#F4513B` (`bg-tomato`, hover `#E84330`)
- Accent: `#FF8B52` (`text-tomato-orange`)
- Success: `#21966B` (`mint`), Warning: `#E6A23C` (`amberwarn`), Error: `#D94343` (`crimson`)

---

## 5. Implementation Phases
1. Backend bug fixes (`role_tools.py`, `order_state_machine.py`, `ws.py`, `entities` docs)
2. Design system tokens (`tailwind.config.js`, `index.html`, `styles/index.css`)
3. Reusable UI primitives (`components/ui/Primitives.tsx`, `components/ui/DesignSystem.tsx`, `layouts/DashboardLayout.tsx`)
4. Public Landing + Auth pages (`LandingPage.tsx`, `LoginPage.tsx`, `RegisterPage.tsx`, `PasswordResetPages.tsx`)
5. Customer portal (`CustomerDashboardPage.tsx`, `RestaurantsPage.tsx`, `RestaurantDetailPage.tsx`, `CartCheckoutPages.tsx`, `CustomerOrdersPages.tsx`, `SupportPage.tsx`)
6. Operational portals (`RestaurantDashboardPage.tsx`, `RiderDashboardPage.tsx`, `AdminDashboardPage.tsx`, `RoleAssistantPanel.tsx`, `LiveTrackingMap.tsx`, `DemoPaymentModal.tsx`)
7. Documentation reports (6 required reports) + PowerShell verification commands.
