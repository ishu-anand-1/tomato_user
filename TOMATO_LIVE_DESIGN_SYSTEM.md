# TOMATO LIVE — Forest Green Food-Commerce Design System

> **Brand:** TOMATO LIVE  
> **Tagline:** Fresh Food. Fast Delivery. Live Tracking.  
> **Status:** `IMPLEMENTED BUT NOT VERIFIED` (UI tokens & components written; local `tsc`/`vite build` and browser screenshots pending user execution because `run_command` is blocked on this host)

## 1. Colour Palette

| Token | Hex | Usage |
|---|---|---|
| Forest Green (`forest`) | `#075B43` | Hero bands, active filters, pickup markers, primary badges |
| Deep Green (`forest-deep`) | `#064332` | Gradient depth inside Forest Green surfaces |
| Dark Green (`forest-dark`) | `#032F26` | Headings, sidebar shell, footer, dark high-contrast text |
| Tomato Orange (`tomato`) | `#F4512A` | Primary conversion CTAs (`Order Now`, `Get Started`, `Add`) |
| Coral (`tomato-coral`) | `#FF7655` | CTA gradient end |
| Sunshine Yellow (`sunshine`) | `#FFD84D` | Hero highlights, promotional banners, active sidebar pill |
| Warm Ivory (`ivory` / `canvas`) | `#FFFDF8` | Main page background |
| Soft Cream (`cream` / `surface`) | `#F7F5EE` | Alternating section bands, muted pills, secondary surfaces |
| Pure White (`white` / `card`) | `#FFFFFF` | Cards, sticky top navbar, forms, modals |
| Main Text (`ink`) | `#19231F` | Primary body copy |
| Secondary Text (`ink-muted`) | `#66706A` | Supporting captions and metadata |
| Border (`line`) | `#EAECE6` | Subtle card & divider borders |

## 2. Typography

- **Display / Headings:** `Plus Jakarta Sans`, `Manrope`, `Inter`
- **Body / Controls:** `Inter`, `Manrope`, system-ui
- **Radii:** `16px` (`rounded-2xl`), `22px` (`rounded-3xl`), `28px` (`rounded-4xl` / `rounded-[28px]`), pill CTAs (`rounded-full`)

## 3. Food Photography System

- Centralized in `frontend/src/components/common/FoodMedia.tsx`.
- **Database-first rule:** PostgreSQL `image_url` is always rendered first whenever present.
- **Dish-accurate fallbacks:** 13 verified high-resolution Unsplash food photos mapped by dish/cuisine keywords (`butter chicken`, `biryani`, `fried chicken`, `chicken curry`, `burger`, `pizza`, `sandwich`, `roll`, `chinese`, `salad`, `dessert`, `beverage`).
- **Zero broken images:** `onError` gracefully renders a styled Forest Green placeholder card with dish title.
- **Performance:** `loading="lazy"` and `decoding="async"` on below-the-fold cards; `loading="eager"` on hero photography.

## 4. Key Files Updated

- `frontend/tailwind.config.js`
- `frontend/index.html`
- `frontend/src/styles/index.css`
- `frontend/src/components/common/FoodMedia.tsx`
- `frontend/src/components/ui/Primitives.tsx`
- `frontend/src/components/ui/DesignSystem.tsx`
- `frontend/src/components/common/ErrorBoundary.tsx`
- `frontend/src/components/map/LiveTrackingMap.tsx`
- `frontend/src/layouts/DashboardLayout.tsx`
