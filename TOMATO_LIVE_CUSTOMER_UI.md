# TOMATO LIVE — Customer UI Redesign

> **Status:** `IMPLEMENTED BUT NOT VERIFIED` (Typecheck, build & live browser screenshots pending local execution)

| Page / Feature | Route | Backend API | Status |
|---|---|---|---|
| Public Landing Page | `/` | `GET /api/restaurants`, `GET /api/restaurants/{id}` | IMPLEMENTED BUT NOT VERIFIED |
| Customer Home | `/customer/dashboard` | `GET /api/restaurants`, `GET /api/orders` | IMPLEMENTED BUT NOT VERIFIED |
| Search & Discovery | `/customer/restaurants` | `GET /api/restaurants?search&open_only&veg_only&max_price&sort` | IMPLEMENTED BUT NOT VERIFIED |
| Restaurant Detail & Food Modal | `/customer/restaurants/:id` | `GET /api/restaurants/{id}` | IMPLEMENTED BUT NOT VERIFIED |
| Cart | `/customer/cart` | Zustand persisted cart + server-side checkout calc | IMPLEMENTED BUT NOT VERIFIED |
| Checkout & Demo Payment | `/customer/checkout` | `POST /api/orders` (`Idempotency-Key`), `POST /api/demo/payments/*` | IMPLEMENTED BUT NOT VERIFIED |
| Orders & Order Detail | `/customer/orders`, `/customer/orders/:id` | `GET /api/orders`, `POST /api/orders/{id}/status`, `/review` | IMPLEMENTED BUT NOT VERIFIED |
| Live Tracking Map | `/customer/orders/:id/track` | WS `/ws/orders/{id}/track`, SSE `/api/orders/{id}/track`, `GET /api/orders/{id}/route` | IMPLEMENTED BUT NOT VERIFIED |
| AI Support & Food Buddy | `/support` | `POST /api/support/ask`, `GET /api/support/health`, `/conversations` | IMPLEMENTED BUT NOT VERIFIED |
| Profile | `/customer/profile` | `PATCH /api/auth/me` | IMPLEMENTED BUT NOT VERIFIED |

## Highlights
- Sticky white navbar on Landing Page with full-width Forest Green hero, sunshine yellow typography accent, inline search, and 5-photo real food collage (Biryani, Burger, Fried Chicken, Butter Chicken, Pizza).
- No invented discounts or unverified performance claims on promotional banners.
- Real database Popular Dishes and Featured Restaurants with `<FoodImage />` fallbacks.
- Mobile-first bottom navigation bar (`lg:hidden`) inside `DashboardLayout.tsx`.
- Forest Green route polyline, Forest Green restaurant pin, Sunshine Yellow drop pin, and Tomato Orange animated live bike marker in `LiveTrackingMap.tsx`.
- Fixed dark-mode text contrast leftovers in `SupportPage.tsx` and `RestaurantDetailPage.tsx`.
