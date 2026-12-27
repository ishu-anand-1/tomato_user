# TOMATO LIVE — Responsive QA Report

**Date:** 2026-12-27  
**Verification Status:** **IMPLEMENTED — Awaiting visual browser verification** (automated shell/browser execution unavailable in sandbox).

---

## 1. Breakpoint & Role Layout Review

| Role / Surface | Mobile (`< 640px`) | Tablet (`640px–1024px`) | Desktop (`>= 1024px`) |
|---|---|---|---|
| **Landing Page** | Floating navbar collapses to drawer menu; stacked hero & CTA | 2-col feature & restaurant grids | 12-col editorial hero, 4-col grids |
| **Customer Portal** | Slide-out sidebar, sticky bottom cart bar, stacked cards | 2-col restaurant & menu grids | 3-col discovery, 2-col menu & order tracking |
| **AI Food Buddy** | Mobile history drawer toggle, full-width recommendation cards | Stacked 2-col dish cards | 4-col layout (history sidebar + chat panel) |
| **Restaurant Portal** | Responsive order cards, scrollable tabs & tables | 2-col order queue | 5-KPI bar, 3-col menu editor + live analytics |
| **Rider Portal** | Mobile-first online toggle, full-width offer/delivery action buttons | 2-col cards | Side-by-side delivery queue + Leaflet nav map + AI panel |
| **Admin Portal** | Scrollable tab bar & `overflow-x-auto` data tables | 2–4 col KPI grid | 4–6 col KPI/outbox strips, full fleet map, clean tables |

---

## 2. Manual Browser QA Checklist
- [ ] Confirm zero horizontal scroll at `375px`, `768px`, `1280px`, and `1440px`.
- [ ] Verify contrast on all warm light cards (`#20232B` on `#FFFFFF` / `#FAF8F4`).
- [ ] Test notification popover click-outside and `Escape` dismissal.
- [ ] Verify `Restaurant` queue card shows real assigned rider name + vehicle when `READY`.
- [ ] Verify `Rider` delivery button unlocks cleanly inside `100m` and backend rejects calls outside `100m`.
