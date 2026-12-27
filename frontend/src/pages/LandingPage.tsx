import React, { useEffect, useMemo, useRef, useState } from 'react';
import { Link, useNavigate } from 'react-router-dom';
import { useQuery } from '@tanstack/react-query';
import { AnimatePresence, motion } from 'framer-motion';
import gsap from 'gsap';
import { ScrollTrigger } from 'gsap/ScrollTrigger';
import {
  ArrowRight,
  Bike,
  Bot,
  ChevronDown,
  Clock,
  CreditCard,
  Instagram,
  Linkedin,
  MapPin,
  Menu,
  Navigation,
  Plus,
  Radio,
  Search,
  ShieldCheck,
  Sparkles,
  Star,
  Store,
  Twitter,
  UtensilsCrossed,
  X,
  Zap,
} from 'lucide-react';
import { BrandLogo } from '../components/ui/Primitives';
import { CATEGORY_CARDS, FOOD_PHOTOS, FoodImage } from '../components/common/FoodMedia';
import { useAuthStore } from '../store/useAuthStore';
import { useCartStore } from '../store/useCartStore';
import { getHomeForRole } from '../app/ProtectedRoute';
import { api } from '../services/api';
import type { MenuItem, RestaurantDetail, RestaurantSummary } from '../types';

gsap.registerPlugin(ScrollTrigger);

const NAV_LINKS = [
  { label: 'Home', href: '#home' },
  { label: 'Features', href: '#features' },
  { label: 'How It Works', href: '#how-it-works' },
  { label: 'Restaurants', href: '#restaurants' },
  { label: 'About', href: '#about' },
  { label: 'FAQ', href: '#faq' },
];

const FAQ_ITEMS = [
  {
    q: 'How does TOMATO LIVE track my delivery in real time?',
    a: 'Once a rider picks up your meal, authenticated WebSockets stream live GPS updates directly to your order map along with your route and ETA whenever rider location data is available.',
  },
  {
    q: 'How do AI food recommendations work?',
    a: 'Tell our AI Food Buddy what you are craving in English, Hindi, or Hinglish—like buttery chicken, crispy starters, or dishes under ₹200—and it searches real available menu items from partner kitchens.',
  },
  {
    q: 'How are orders protected from duplicate charges or double assignments?',
    a: 'Orders use idempotency keys, server-side price calculations, and verified payment webhooks. Dispatch enforces row-level database locks so one order can never be assigned to two riders.',
  },
  {
    q: 'Can restaurants and riders manage everything from their dashboards?',
    a: 'Yes. Restaurants get a live kitchen board, menu manager, and revenue analytics. Riders get online/offline control, live countdown offers, GPS navigation, and earnings history.',
  },
];

interface PopularDishEntry {
  item: MenuItem;
  restaurantId: string;
  restaurantName: string;
  restaurantRating: string;
  restaurantOpen: boolean;
  deliveryFee: string;
}

export const LandingPage: React.FC = () => {
  const { user } = useAuthStore();
  const addItem = useCartStore((s) => s.addItem);
  const navigate = useNavigate();
  const rootRef = useRef<HTMLDivElement>(null);
  const [scrolled, setScrolled] = useState(false);
  const [mobileMenuOpen, setMobileMenuOpen] = useState(false);
  const [openFaq, setOpenFaq] = useState<number | null>(0);
  const [heroSearch, setHeroSearch] = useState('');

  // Real partner restaurants from PostgreSQL
  const { data: restaurants = [] } = useQuery<RestaurantSummary[]>({
    queryKey: ['landing-restaurants'],
    queryFn: async () => (await api.get('/api/restaurants?include_eval=false')).data,
    retry: false,
    staleTime: 60000,
  });

  const topRestaurantIds = useMemo(() => restaurants.slice(0, 4).map((r) => r.id), [restaurants]);

  // Real popular dishes fetched from the first few live partner kitchens
  const { data: popularDishes = [] } = useQuery<PopularDishEntry[]>({
    queryKey: ['landing-popular-dishes', topRestaurantIds],
    enabled: topRestaurantIds.length > 0,
    staleTime: 60000,
    queryFn: async () => {
      const details = await Promise.all(
        topRestaurantIds.map(async (id) => {
          try {
            return (await api.get<RestaurantDetail>(`/api/restaurants/${id}`)).data;
          } catch {
            return null;
          }
        })
      );
      const list: PopularDishEntry[] = [];
      for (const rest of details) {
        if (!rest) continue;
        for (const item of rest.menu_items.filter((m) => m.is_available).slice(0, 2)) {
          list.push({
            item,
            restaurantId: rest.id,
            restaurantName: rest.name,
            restaurantRating: rest.rating,
            restaurantOpen: rest.is_open,
            deliveryFee: rest.delivery_fee,
          });
        }
      }
      return list.slice(0, 8);
    },
  });

  useEffect(() => {
    const onScroll = () => setScrolled(window.scrollY > 18);
    window.addEventListener('scroll', onScroll, { passive: true });
    return () => window.removeEventListener('scroll', onScroll);
  }, []);

  useEffect(() => {
    const prefersReduced = window.matchMedia('(prefers-reduced-motion: reduce)').matches;
    if (prefersReduced || !rootRef.current) return;
    const ctx = gsap.context(() => {
      gsap.utils.toArray<HTMLElement>('.reveal-section').forEach((el) => {
        gsap.from(el, {
          y: 26,
          opacity: 0,
          duration: 0.6,
          ease: 'power3.out',
          scrollTrigger: { trigger: el, start: 'top 88%', once: true },
        });
      });
    }, rootRef);
    return () => ctx.revert();
  }, []);

  const handleHeroSearch = (e: React.FormEvent) => {
    e.preventDefault();
    const q = heroSearch.trim();
    if (user?.role === 'CUSTOMER') {
      navigate(q ? `/customer/restaurants?search=${encodeURIComponent(q)}` : '/customer/restaurants');
    } else {
      navigate(q ? `/register` : '/login');
    }
  };

  const handleQuickAdd = (dish: PopularDishEntry) => {
    if (!user) {
      navigate('/login');
      return;
    }
    if (user.role !== 'CUSTOMER') {
      navigate(getHomeForRole(user.role));
      return;
    }
    addItem(dish.restaurantId, dish.restaurantName, parseFloat(dish.deliveryFee || '0'), dish.item);
    navigate('/customer/cart');
  };

  return (
    <div id="home" ref={rootRef} className="min-h-screen bg-ivory text-ink">
      {/* STICKY WHITE NAVIGATION BAR */}
      <header
        className={`sticky top-0 z-50 w-full transition-all duration-200 ${
          scrolled ? 'glass-nav shadow-card' : 'border-b border-line bg-white'
        }`}
      >
        <div className="mx-auto flex min-h-[68px] max-w-7xl items-center justify-between px-4 py-3 sm:px-6 lg:px-8">
          <a href="#home" className="shrink-0">
            <BrandLogo />
          </a>

          <nav className="hidden items-center gap-7 text-sm font-semibold text-ink-muted lg:flex">
            {NAV_LINKS.map((item) => (
              <a
                key={item.href}
                href={item.href}
                className="transition-colors hover:text-forest"
              >
                {item.label}
              </a>
            ))}
          </nav>

          <div className="hidden items-center gap-3 lg:flex">
            {user ? (
              <Link
                to={getHomeForRole(user.role)}
                className="btn-elastic cta-gradient inline-flex items-center gap-1.5 rounded-full px-5 py-2.5 text-xs font-extrabold text-white shadow-glow"
              >
                Open Dashboard <ArrowRight className="h-3.5 w-3.5" />
              </Link>
            ) : (
              <>
                <Link
                  to="/login"
                  className="rounded-full px-4 py-2 text-sm font-bold text-forest-dark transition-colors hover:bg-forest-soft hover:text-forest"
                >
                  Login
                </Link>
                <Link
                  to="/register"
                  className="btn-elastic cta-gradient inline-flex items-center gap-1.5 rounded-full px-5 py-2.5 text-sm font-extrabold text-white shadow-glow"
                >
                  Get Started <ArrowRight className="h-4 w-4" />
                </Link>
              </>
            )}
          </div>

          <button
            type="button"
            onClick={() => setMobileMenuOpen((v) => !v)}
            aria-label="Toggle navigation menu"
            className="flex h-10 w-10 items-center justify-center rounded-xl border border-line bg-cream text-forest-dark lg:hidden"
          >
            {mobileMenuOpen ? <X className="h-5 w-5" /> : <Menu className="h-5 w-5" />}
          </button>
        </div>

        <AnimatePresence>
          {mobileMenuOpen && (
            <motion.div
              initial={{ opacity: 0, height: 0 }}
              animate={{ opacity: 1, height: 'auto' }}
              exit={{ opacity: 0, height: 0 }}
              className="overflow-hidden border-t border-line bg-white lg:hidden"
            >
              <div className="space-y-1 px-4 py-4">
                {NAV_LINKS.map((item) => (
                  <a
                    key={item.href}
                    href={item.href}
                    onClick={() => setMobileMenuOpen(false)}
                    className="block rounded-xl px-3.5 py-2.5 text-sm font-semibold text-ink hover:bg-forest-soft hover:text-forest"
                  >
                    {item.label}
                  </a>
                ))}
                <div className="mt-3 flex gap-2.5 border-t border-line pt-3">
                  {user ? (
                    <Link
                      to={getHomeForRole(user.role)}
                      onClick={() => setMobileMenuOpen(false)}
                      className="cta-gradient flex-1 rounded-full py-2.5 text-center text-sm font-bold text-white"
                    >
                      Open Dashboard
                    </Link>
                  ) : (
                    <>
                      <Link
                        to="/login"
                        onClick={() => setMobileMenuOpen(false)}
                        className="flex-1 rounded-full border border-line bg-cream py-2.5 text-center text-sm font-bold text-forest-dark"
                      >
                        Login
                      </Link>
                      <Link
                        to="/register"
                        onClick={() => setMobileMenuOpen(false)}
                        className="cta-gradient flex-1 rounded-full py-2.5 text-center text-sm font-bold text-white"
                      >
                        Get Started
                      </Link>
                    </>
                  )}
                </div>
              </div>
            </motion.div>
          )}
        </AnimatePresence>
      </header>

      {/* BOLD DEEP FOREST GREEN HERO SECTION */}
      <section className="forest-hero relative overflow-hidden py-14 sm:py-20 lg:py-24">
        <div className="pointer-events-none absolute -right-28 top-10 h-96 w-96 rounded-full border-[40px] border-sunshine/10" />
        <div className="pointer-events-none absolute -left-20 bottom-6 h-64 w-64 rounded-full bg-tomato/15 blur-3xl" />

        <div className="relative mx-auto grid max-w-7xl grid-cols-1 items-center gap-12 px-4 sm:px-6 lg:grid-cols-12 lg:gap-10 lg:px-8">
          {/* Left Editorial Copy */}
          <motion.div
            initial={{ opacity: 0, y: 20 }}
            animate={{ opacity: 1, y: 0 }}
            transition={{ duration: 0.6, ease: 'easeOut' }}
            className="lg:col-span-6"
          >
            <div className="inline-flex items-center gap-2 rounded-full border border-sunshine/35 bg-white/10 px-4 py-1.5 text-xs font-bold tracking-wide text-sunshine backdrop-blur-sm">
              <Sparkles className="h-3.5 w-3.5" />
              Fresh Food • Smart Delivery • Live Tracking
            </div>

            <h1 className="mt-6 text-4xl font-extrabold leading-[1.06] tracking-tight text-white sm:text-5xl lg:text-[62px]">
              Delicious food.
              <br />
              Delivered <span className="text-sunshine">fresh</span>
              <br />
              to your doorstep.
            </h1>

            <p className="mt-5 max-w-lg text-base leading-relaxed text-white/80 sm:text-lg">
              Discover your favourite restaurants, order delicious meals and track every delivery in real time.
            </p>

            {/* Quick inline search bar */}
            <form
              onSubmit={handleHeroSearch}
              className="mt-7 flex max-w-lg items-center gap-2 rounded-full bg-white p-1.5 shadow-floating"
            >
              <div className="relative flex-1">
                <Search className="absolute left-3.5 top-1/2 h-4 w-4 -translate-y-1/2 text-ink-muted" />
                <input
                  value={heroSearch}
                  onChange={(e) => setHeroSearch(e.target.value)}
                  placeholder="Craving butter chicken, biryani, pizza..."
                  className="w-full rounded-full bg-transparent py-2.5 pl-10 pr-3 text-sm font-medium text-ink placeholder:text-ink-subtle focus:outline-none"
                />
              </div>
              <button
                type="submit"
                className="btn-elastic cta-gradient shrink-0 rounded-full px-5 py-2.5 text-xs font-extrabold text-white shadow-glow sm:text-sm"
              >
                Explore Food
              </button>
            </form>

            {/* Primary CTA Buttons */}
            <div className="mt-5 flex flex-wrap items-center gap-3">
              <a
                href="#restaurants"
                className="btn-elastic inline-flex items-center gap-2 rounded-full bg-sunshine px-6 py-3 text-sm font-extrabold text-forest-dark shadow-md"
              >
                Browse Kitchens <ArrowRight className="h-4 w-4" />
              </a>
              <Link
                to="/register"
                className="btn-elastic inline-flex items-center gap-2 rounded-full border border-white/30 bg-white/10 px-6 py-3 text-sm font-bold text-white backdrop-blur-sm hover:bg-white/20"
              >
                Get Started
              </Link>
            </div>

            {/* Real Product Benefits */}
            <div className="mt-9 grid max-w-lg grid-cols-3 gap-3 border-t border-white/15 pt-6">
              {[
                { icon: <Zap className="h-4 w-4 text-sunshine" />, label: 'Fast delivery' },
                { icon: <Radio className="h-4 w-4 text-sunshine" />, label: 'Live rider tracking' },
                { icon: <Bot className="h-4 w-4 text-sunshine" />, label: 'Smart AI assistance' },
              ].map((b) => (
                <div key={b.label} className="flex items-center gap-2 text-xs font-semibold text-white/90 sm:text-[13px]">
                  <span className="flex h-8 w-8 shrink-0 items-center justify-center rounded-xl bg-white/12">
                    {b.icon}
                  </span>
                  <span className="leading-tight">{b.label}</span>
                </div>
              ))}
            </div>
          </motion.div>

          {/* Right Dominant Food Photography Collage */}
          <motion.div
            initial={{ opacity: 0, scale: 0.96 }}
            animate={{ opacity: 1, scale: 1 }}
            transition={{ duration: 0.65, delay: 0.08 }}
            className="relative lg:col-span-6"
          >
            <div className="relative mx-auto max-w-xl">
              <div className="grid grid-cols-12 gap-3 sm:gap-4">
                {/* Large Left Vertical Card: Biryani */}
                <div className="col-span-7 overflow-hidden rounded-[26px] border-4 border-white/90 bg-forest-dark shadow-floating">
                  <div className="relative h-64 sm:h-80">
                    <FoodImage
                      src={FOOD_PHOTOS.biryani}
                      alt="Aromatic Chicken Biryani"
                      loading="eager"
                      className="h-full w-full object-cover"
                    />
                    <div className="absolute inset-x-0 bottom-0 bg-gradient-to-t from-black/70 via-black/20 to-transparent p-4">
                      <span className="inline-block rounded-full bg-sunshine px-2.5 py-0.5 text-[10px] font-extrabold uppercase tracking-wider text-forest-dark">
                        Signature Favourite
                      </span>
                      <p className="mt-1 text-base font-extrabold text-white">Dum Chicken Biryani</p>
                    </div>
                  </div>
                </div>

                {/* Right Stacked Column: Burger & Fried Chicken */}
                <div className="col-span-5 flex flex-col gap-3 sm:gap-4">
                  <div className="overflow-hidden rounded-[22px] border-4 border-white/90 bg-forest-dark shadow-floating">
                    <div className="relative h-32 sm:h-[152px]">
                      <FoodImage
                        src={FOOD_PHOTOS.burger}
                        alt="Gourmet Chicken Burger"
                        loading="eager"
                        className="h-full w-full object-cover"
                      />
                    </div>
                  </div>
                  <div className="overflow-hidden rounded-[22px] border-4 border-white/90 bg-forest-dark shadow-floating">
                    <div className="relative h-28 sm:h-[152px]">
                      <FoodImage
                        src={FOOD_PHOTOS.friedChicken}
                        alt="Crispy Fried Chicken"
                        loading="eager"
                        className="h-full w-full object-cover"
                      />
                    </div>
                  </div>
                </div>

                {/* Bottom Wide Highlight Card: Pizza & Butter Chicken */}
                <div className="col-span-5 overflow-hidden rounded-[22px] border-4 border-white/90 bg-forest-dark shadow-floating">
                  <div className="h-28 sm:h-32">
                    <FoodImage
                      src={FOOD_PHOTOS.butterChicken}
                      alt="Creamy Butter Chicken"
                      loading="eager"
                      className="h-full w-full object-cover"
                    />
                  </div>
                </div>
                <div className="col-span-7 overflow-hidden rounded-[22px] border-4 border-white/90 bg-forest-dark shadow-floating">
                  <div className="relative h-28 sm:h-32">
                    <FoodImage
                      src={FOOD_PHOTOS.pizza}
                      alt="Wood-fired Fresh Pizza"
                      loading="eager"
                      className="h-full w-full object-cover"
                    />
                    <div className="absolute inset-x-0 bottom-0 bg-gradient-to-t from-black/65 to-transparent px-3.5 py-2">
                      <p className="text-xs font-extrabold text-white">Stone-Baked Pizzas</p>
                    </div>
                  </div>
                </div>
              </div>

              {/* Tasteful small floating pill card — real feature, no fake numbers */}
              <div className="animate-floatSlow glass-float absolute -left-2 top-8 hidden items-center gap-2.5 rounded-2xl px-3.5 py-2.5 shadow-floating sm:flex">
                <span className="flex h-9 w-9 items-center justify-center rounded-xl bg-forest text-sunshine">
                  <Navigation className="h-4 w-4" />
                </span>
                <div className="leading-tight">
                  <p className="text-xs font-extrabold text-forest-dark">Live GPS Tracking</p>
                  <p className="text-[10px] font-medium text-ink-muted">Kitchen to doorstep</p>
                </div>
              </div>

              <div className="animate-floatAlt glass-float absolute -right-2 bottom-10 hidden items-center gap-2.5 rounded-2xl px-3.5 py-2.5 shadow-floating sm:flex">
                <span className="flex h-9 w-9 items-center justify-center rounded-xl bg-tomato text-white">
                  <Bot className="h-4 w-4" />
                </span>
                <div className="leading-tight">
                  <p className="text-xs font-extrabold text-forest-dark">AI Food Buddy</p>
                  <p className="text-[10px] font-medium text-ink-muted">English • Hindi • Hinglish</p>
                </div>
              </div>
            </div>
          </motion.div>
        </div>
      </section>

      {/* POPULAR CATEGORIES */}
      <section className="reveal-section bg-ivory py-14 sm:py-20">
        <div className="mx-auto max-w-7xl px-4 sm:px-6 lg:px-8">
          <div className="mb-8 flex flex-col justify-between gap-3 sm:flex-row sm:items-end">
            <div>
              <span className="text-xs font-extrabold uppercase tracking-[0.2em] text-tomato">
                What Are You Craving?
              </span>
              <h2 className="mt-1.5 text-3xl font-extrabold text-forest-dark sm:text-4xl">
                Popular categories
              </h2>
            </div>
            <Link
              to={user ? '/customer/restaurants' : '/login'}
              className="inline-flex items-center gap-1 text-sm font-bold text-forest hover:text-tomato"
            >
              Explore all menus <ArrowRight className="h-4 w-4" />
            </Link>
          </div>

          <div className="grid grid-cols-2 gap-4 sm:grid-cols-4 lg:grid-cols-8">
            {CATEGORY_CARDS.map((cat) => (
              <Link
                key={cat.label}
                to={
                  user?.role === 'CUSTOMER'
                    ? `/customer/restaurants?search=${encodeURIComponent(cat.query)}`
                    : '/register'
                }
                className={`card-lift group flex flex-col items-center rounded-3xl border border-line p-3 text-center transition-all ${cat.bg}`}
              >
                <div className="h-20 w-20 overflow-hidden rounded-full border-2 border-white shadow-sm">
                  <FoodImage
                    src={cat.photo}
                    alt={cat.label}
                    className="h-full w-full object-cover transition-transform duration-300 group-hover:scale-110"
                  />
                </div>
                <span className={`mt-3 text-xs font-extrabold ${cat.accent}`}>{cat.label}</span>
              </Link>
            ))}
          </div>
        </div>
      </section>

      {/* POPULAR DISHES (REAL DATABASE MENU ITEMS) */}
      <section className="reveal-section border-y border-line bg-cream py-16 sm:py-20">
        <div className="mx-auto max-w-7xl px-4 sm:px-6 lg:px-8">
          <div className="mb-10 flex flex-col justify-between gap-3 sm:flex-row sm:items-end">
            <div>
              <span className="text-xs font-extrabold uppercase tracking-[0.2em] text-forest">
                Fresh From Live Kitchens
              </span>
              <h2 className="mt-1.5 text-3xl font-extrabold text-forest-dark sm:text-4xl">
                Popular dishes
              </h2>
            </div>
            <Link
              to={user ? '/customer/restaurants' : '/register'}
              className="text-sm font-bold text-tomato hover:underline"
            >
              View full catalog →
            </Link>
          </div>

          {popularDishes.length === 0 ? (
            <div className="rounded-3xl border border-dashed border-forest-border bg-white p-10 text-center shadow-card">
              <div className="mx-auto mb-3 flex h-14 w-14 items-center justify-center rounded-2xl bg-forest-soft text-forest">
                <UtensilsCrossed className="h-7 w-7" />
              </div>
              <h3 className="text-lg font-extrabold text-forest-dark">
                Live menu items appear directly from partner kitchens
              </h3>
              <p className="mx-auto mt-1.5 max-w-md text-sm text-ink-muted">
                We never invent fake dishes or prices. Sign in or connect your backend to browse real dishes ready for instant ordering.
              </p>
              <Link
                to="/register"
                className="btn-elastic cta-gradient mt-5 inline-flex items-center gap-2 rounded-full px-6 py-2.5 text-xs font-extrabold text-white shadow-glow"
              >
                Create Account <ArrowRight className="h-3.5 w-3.5" />
              </Link>
            </div>
          ) : (
            <div className="grid grid-cols-1 gap-5 sm:grid-cols-2 lg:grid-cols-4">
              {popularDishes.map((entry) => (
                <div
                  key={entry.item.id}
                  className="card-lift flex flex-col overflow-hidden rounded-3xl border border-line bg-white shadow-card"
                >
                  <div className="relative h-44 w-full overflow-hidden bg-cream">
                    <FoodImage
                      src={entry.item.image_url}
                      alt={entry.item.name}
                      hint={entry.restaurantName}
                      className="h-full w-full object-cover transition-transform duration-500 hover:scale-105"
                    />
                    <span
                      className={`absolute left-3 top-3 rounded-full px-2.5 py-0.5 text-[10px] font-extrabold uppercase ${
                        entry.item.is_veg
                          ? 'bg-forest text-white'
                          : 'bg-tomato text-white'
                      }`}
                    >
                      {entry.item.is_veg ? 'Veg' : 'Non-Veg'}
                    </span>
                    <span className="absolute right-3 top-3 inline-flex items-center gap-1 rounded-full bg-white/95 px-2 py-0.5 text-[11px] font-extrabold text-forest-dark shadow-sm">
                      <Star className="h-3 w-3 fill-sunshine text-sunshine" /> {entry.restaurantRating}
                    </span>
                  </div>

                  <div className="flex flex-1 flex-col justify-between p-4">
                    <div>
                      <p className="text-[11px] font-semibold text-forest">{entry.restaurantName}</p>
                      <h3 className="mt-0.5 line-clamp-1 text-base font-extrabold text-forest-dark">
                        {entry.item.name}
                      </h3>
                      <p className="mt-1 line-clamp-2 text-xs text-ink-muted">
                        {entry.item.description || 'Prepared fresh to order by our partner kitchen.'}
                      </p>
                    </div>
                    <div className="mt-4 flex items-center justify-between border-t border-line pt-3">
                      <div>
                        <span className="text-base font-extrabold text-forest-dark">
                          ₹{entry.item.price}
                        </span>
                        <span className="ml-2 text-[10px] font-semibold text-ink-muted">
                          {entry.restaurantOpen ? 'Available' : 'Closed'}
                        </span>
                      </div>
                      <button
                        type="button"
                        disabled={!entry.item.is_available || !entry.restaurantOpen}
                        onClick={() => handleQuickAdd(entry)}
                        className="btn-elastic cta-gradient inline-flex items-center gap-1 rounded-full px-3.5 py-1.5 text-xs font-extrabold text-white shadow-glow disabled:cursor-not-allowed disabled:opacity-40"
                      >
                        <Plus className="h-3.5 w-3.5" /> Add
                      </button>
                    </div>
                  </div>
                </div>
              ))}
            </div>
          )}
        </div>
      </section>

      {/* COLOURFUL EDITORIAL PROMOTIONAL BANNERS (NO INVENTED DISCOUNTS) */}
      <section className="reveal-section bg-ivory py-16 sm:py-20">
        <div className="mx-auto max-w-7xl px-4 sm:px-6 lg:px-8">
          <div className="grid grid-cols-1 gap-5 lg:grid-cols-12">
            {/* Sunshine Yellow Banner */}
            <div className="flex flex-col justify-between overflow-hidden rounded-[28px] bg-sunshine p-7 shadow-card sm:p-9 lg:col-span-7">
              <div className="grid grid-cols-1 items-center gap-6 sm:grid-cols-12">
                <div className="sm:col-span-7">
                  <span className="inline-flex items-center gap-1.5 rounded-full bg-forest-dark px-3 py-1 text-[10px] font-extrabold uppercase tracking-wider text-sunshine">
                    <Bot className="h-3 w-3" /> Smart Food Buddy
                  </span>
                  <h3 className="mt-4 text-2xl font-extrabold leading-tight text-forest-dark sm:text-3xl">
                    Tell AI what you&apos;re craving in Hindi, Hinglish or English.
                  </h3>
                  <p className="mt-2.5 text-sm font-medium text-forest-dark/80">
                    Ask for buttery chicken, spicy starters, or meals under your budget—every match comes straight from live restaurant menus.
                  </p>
                  <Link
                    to={user ? '/support' : '/register'}
                    className="btn-elastic mt-6 inline-flex items-center gap-2 rounded-full bg-forest-dark px-6 py-3 text-xs font-extrabold text-white"
                  >
                    Try AI Assistant <ArrowRight className="h-4 w-4" />
                  </Link>
                </div>
                <div className="sm:col-span-5">
                  <div className="h-44 overflow-hidden rounded-3xl border-4 border-white shadow-floating">
                    <FoodImage
                      src={FOOD_PHOTOS.butterChicken}
                      alt="Creamy Butter Chicken recommendation"
                      className="h-full w-full object-cover"
                    />
                  </div>
                </div>
              </div>
            </div>

            {/* Tomato Orange Banner */}
            <div className="flex flex-col justify-between overflow-hidden rounded-[28px] bg-tomato p-7 text-white shadow-glow sm:p-9 lg:col-span-5">
              <div>
                <span className="inline-flex items-center gap-1.5 rounded-full bg-white/20 px-3 py-1 text-[10px] font-extrabold uppercase tracking-wider text-white">
                  <Radio className="h-3 w-3" /> Live Dispatch
                </span>
                <h3 className="mt-4 text-2xl font-extrabold leading-tight sm:text-3xl">
                  Watch your order move live from kitchen to gate.
                </h3>
                <p className="mt-2.5 text-sm text-white/90">
                  Real-time rider GPS, route polyline, timeline events, and transparent ETA updates on every active delivery.
                </p>
              </div>
              <div className="mt-6 flex items-center justify-between gap-4">
                <Link
                  to={user ? '/customer/orders' : '/register'}
                  className="btn-elastic inline-flex items-center gap-2 rounded-full bg-white px-6 py-3 text-xs font-extrabold text-tomato"
                >
                  Order &amp; Track <ArrowRight className="h-4 w-4" />
                </Link>
                <div className="hidden h-16 w-16 overflow-hidden rounded-2xl border-2 border-white/80 sm:block">
                  <FoodImage src={FOOD_PHOTOS.burger} alt="Burger" className="h-full w-full object-cover" />
                </div>
              </div>
            </div>
          </div>

          {/* Forest Green Partner Banner */}
          <div className="forest-hero mt-5 flex flex-col items-start justify-between gap-6 rounded-[28px] p-7 text-white shadow-glowGreen sm:flex-row sm:items-center sm:p-10">
            <div className="max-w-xl">
              <span className="inline-flex items-center gap-1.5 rounded-full bg-sunshine px-3 py-1 text-[10px] font-extrabold uppercase tracking-wider text-forest-dark">
                Partner With TOMATO LIVE
              </span>
              <h3 className="mt-3 text-2xl font-extrabold sm:text-3xl">
                Run a modern kitchen or earn on your own delivery schedule.
              </h3>
              <p className="mt-2 text-sm text-white/80">
                Dedicated portals for restaurant kitchen operations, mobile-first riders, and city operations admins.
              </p>
            </div>
            <div className="flex flex-wrap gap-3">
              <Link
                to="/register"
                className="btn-elastic rounded-full bg-sunshine px-6 py-3 text-xs font-extrabold text-forest-dark"
              >
                Partner Restaurant
              </Link>
              <Link
                to="/register"
                className="btn-elastic rounded-full border border-white/30 bg-white/10 px-6 py-3 text-xs font-extrabold text-white hover:bg-white/20"
              >
                Become a Rider
              </Link>
            </div>
          </div>
        </div>
      </section>

      {/* FEATURED RESTAURANTS (LIVE FROM API) */}
      <section id="restaurants" className="reveal-section border-y border-line bg-cream py-16 sm:py-20">
        <div className="mx-auto max-w-7xl px-4 sm:px-6 lg:px-8">
          <div className="mb-10 flex flex-col justify-between gap-3 sm:flex-row sm:items-end">
            <div>
              <span className="text-xs font-extrabold uppercase tracking-[0.2em] text-tomato">
                Trusted Kitchens
              </span>
              <h2 className="mt-1.5 text-3xl font-extrabold text-forest-dark sm:text-4xl">
                Featured restaurants
              </h2>
            </div>
            <Link
              to={user ? '/customer/restaurants' : '/register'}
              className="text-sm font-bold text-forest hover:text-tomato"
            >
              See all restaurants →
            </Link>
          </div>

          {restaurants.length === 0 ? (
            <div className="rounded-3xl border border-dashed border-forest-border bg-white p-12 text-center shadow-card">
              <Store className="mx-auto mb-3 h-10 w-10 text-forest" />
              <h3 className="text-lg font-extrabold text-forest-dark">No featured restaurants loaded yet</h3>
              <p className="mx-auto mt-1.5 max-w-md text-sm text-ink-muted">
                Restaurants are fetched live from PostgreSQL. Register as a restaurant partner or sign in once the backend is running.
              </p>
            </div>
          ) : (
            <div className="grid grid-cols-1 gap-5 sm:grid-cols-2 lg:grid-cols-4">
              {restaurants.slice(0, 4).map((r) => (
                <Link
                  key={r.id}
                  to={user ? `/customer/restaurants/${r.id}` : '/login'}
                  className="card-lift group overflow-hidden rounded-3xl border border-line bg-white shadow-card"
                >
                  <div className="relative h-44 w-full overflow-hidden bg-cream">
                    <FoodImage
                      src={r.image_url}
                      alt={r.name}
                      hint={r.cuisine_type}
                      className="h-full w-full object-cover transition-transform duration-500 group-hover:scale-105"
                    />
                    <span
                      className={`absolute right-3 top-3 rounded-full px-2.5 py-0.5 text-[10px] font-extrabold uppercase text-white ${
                        r.is_open ? 'bg-forest' : 'bg-forest-dark/75'
                      }`}
                    >
                      {r.is_open ? 'Open' : 'Closed'}
                    </span>
                  </div>
                  <div className="p-4">
                    <div className="flex items-start justify-between gap-2">
                      <h3 className="text-base font-extrabold text-forest-dark group-hover:text-forest">
                        {r.name}
                      </h3>
                      <span className="inline-flex shrink-0 items-center gap-1 rounded-lg bg-forest-soft px-2 py-0.5 text-xs font-extrabold text-forest">
                        <Star className="h-3 w-3 fill-current" /> {r.rating}
                      </span>
                    </div>
                    <p className="mt-1 text-xs font-semibold text-tomato">{r.cuisine_type}</p>
                    <div className="mt-3 flex items-center justify-between border-t border-line pt-3 text-xs text-ink-muted">
                      <span className="inline-flex items-center gap-1">
                        <Clock className="h-3.5 w-3.5 text-forest" /> ~{r.avg_prep_minutes} min
                      </span>
                      <span className="font-bold text-forest-dark">₹{r.delivery_fee} delivery</span>
                    </div>
                  </div>
                </Link>
              ))}
            </div>
          )}
        </div>
      </section>

      {/* HOW IT WORKS (3 STEPS) */}
      <section id="how-it-works" className="reveal-section bg-ivory py-16 sm:py-24">
        <div className="mx-auto max-w-7xl px-4 sm:px-6 lg:px-8">
          <div className="mx-auto max-w-2xl text-center">
            <span className="text-xs font-extrabold uppercase tracking-[0.2em] text-forest">
              Simple &amp; Transparent
            </span>
            <h2 className="mt-1.5 text-3xl font-extrabold text-forest-dark sm:text-4xl">
              How it works
            </h2>
          </div>

          <div className="mt-12 grid grid-cols-1 gap-6 md:grid-cols-3">
            {[
              {
                step: '01',
                icon: <UtensilsCrossed className="h-6 w-6" />,
                title: 'Explore food',
                desc: 'Browse real local kitchens, filter by cuisine, veg/non-veg, or budget, or ask AI Food Buddy what you crave.',
                badge: 'bg-sunshine text-forest-dark',
              },
              {
                step: '02',
                icon: <CreditCard className="h-6 w-6" />,
                title: 'Place your order',
                desc: 'Review transparent server-calculated totals and confirm payment securely without duplicate charges.',
                badge: 'bg-tomato text-white',
              },
              {
                step: '03',
                icon: <Bike className="h-6 w-6" />,
                title: 'Track your delivery',
                desc: 'Follow every stage from kitchen acceptance to pickup and watch your rider arrive live on the map.',
                badge: 'bg-forest text-white',
              },
            ].map((item) => (
              <div
                key={item.step}
                className="card-lift rounded-3xl border border-line bg-white p-7 shadow-card"
              >
                <div className="flex items-center justify-between">
                  <span className={`flex h-12 w-12 items-center justify-center rounded-2xl ${item.badge}`}>
                    {item.icon}
                  </span>
                  <span className="font-display text-4xl font-extrabold text-forest/15">
                    {item.step}
                  </span>
                </div>
                <h3 className="mt-6 text-xl font-extrabold text-forest-dark">{item.title}</h3>
                <p className="mt-2 text-sm leading-relaxed text-ink-muted">{item.desc}</p>
              </div>
            ))}
          </div>
        </div>
      </section>

      {/* FEATURES */}
      <section id="features" className="reveal-section border-y border-line bg-cream py-16 sm:py-24">
        <div className="mx-auto max-w-7xl px-4 sm:px-6 lg:px-8">
          <div className="mx-auto max-w-2xl text-center">
            <span className="text-xs font-extrabold uppercase tracking-[0.2em] text-tomato">
              Built Right
            </span>
            <h2 className="mt-1.5 text-3xl font-extrabold text-forest-dark sm:text-4xl">
              Everything modern delivery needs
            </h2>
          </div>

          <div className="mt-12 grid grid-cols-1 gap-5 sm:grid-cols-2 lg:grid-cols-5">
            {[
              { icon: <Zap className="h-5 w-5" />, title: 'Smart dispatch', desc: 'Proximity search with atomic capacity locking so orders go to the right rider.' },
              { icon: <MapPin className="h-5 w-5" />, title: 'Real-time GPS', desc: 'Validated rider coordinates with freshness checks and stale-ping rejection.' },
              { icon: <Bot className="h-5 w-5" />, title: 'AI recommendations', desc: 'Natural Hindi, Hinglish, and English dish discovery tied to real menus.' },
              { icon: <ShieldCheck className="h-5 w-5" />, title: 'Secure payments', desc: 'Server-side pricing, idempotent checkout, and signed webhook verification.' },
              { icon: <Radio className="h-5 w-5" />, title: 'Live order tracking', desc: 'WebSocket live timeline, route polyline, and honest ETA updates.' },
            ].map((f) => (
              <div key={f.title} className="card-lift rounded-3xl border border-line bg-white p-5 shadow-card">
                <span className="mb-4 flex h-11 w-11 items-center justify-center rounded-2xl bg-forest-soft text-forest">
                  {f.icon}
                </span>
                <h3 className="text-base font-extrabold text-forest-dark">{f.title}</h3>
                <p className="mt-2 text-xs leading-relaxed text-ink-muted">{f.desc}</p>
              </div>
            ))}
          </div>
        </div>
      </section>

      {/* ABOUT & FAQ */}
      <section id="about" className="reveal-section bg-ivory py-16 sm:py-24">
        <div className="mx-auto grid max-w-7xl grid-cols-1 items-start gap-12 px-4 sm:px-6 lg:grid-cols-12 lg:px-8">
          <div className="lg:col-span-5">
            <span className="text-xs font-extrabold uppercase tracking-[0.2em] text-forest">
              About TOMATO LIVE
            </span>
            <h2 className="mt-2 text-3xl font-extrabold text-forest-dark sm:text-4xl">
              Fresh food meets honest, real-time operations.
            </h2>
            <p className="mt-4 text-sm leading-relaxed text-ink-muted sm:text-base">
              TOMATO LIVE connects customers, local restaurants, delivery riders, and operations teams inside a single unified platform. Every menu item, payment confirmation, rider assignment, and tracking update is backed by real database state—never fake mockups.
            </p>
            <div className="mt-6 overflow-hidden rounded-3xl border border-line shadow-card">
              <div className="h-56">
                <FoodImage src={FOOD_PHOTOS.salad} alt="Fresh healthy food bowl" className="h-full w-full object-cover" />
              </div>
            </div>
          </div>

          <div id="faq" className="lg:col-span-7">
            <span className="text-xs font-extrabold uppercase tracking-[0.2em] text-tomato">
              FAQ
            </span>
            <h3 className="mt-2 text-2xl font-extrabold text-forest-dark sm:text-3xl">
              Frequently asked questions
            </h3>
            <div className="mt-6 space-y-3">
              {FAQ_ITEMS.map((item, idx) => (
                <div key={item.q} className="overflow-hidden rounded-2xl border border-line bg-white shadow-card">
                  <button
                    type="button"
                    onClick={() => setOpenFaq(openFaq === idx ? null : idx)}
                    className="flex w-full items-center justify-between gap-4 px-5 py-4 text-left text-sm font-bold text-forest-dark"
                  >
                    <span>{item.q}</span>
                    <ChevronDown
                      className={`h-4 w-4 shrink-0 text-forest transition-transform ${
                        openFaq === idx ? 'rotate-180' : ''
                      }`}
                    />
                  </button>
                  {openFaq === idx && (
                    <div className="border-t border-line px-5 py-3.5 text-sm leading-relaxed text-ink-muted">
                      {item.a}
                    </div>
                  )}
                </div>
              ))}
            </div>
          </div>
        </div>
      </section>

      {/* DEEP FOREST GREEN FOOTER */}
      <footer className="bg-forest-dark text-white">
        <div className="mx-auto max-w-7xl px-4 py-14 sm:px-6 lg:px-8">
          <div className="grid grid-cols-1 gap-10 sm:grid-cols-2 lg:grid-cols-5">
            <div className="lg:col-span-2">
              <BrandLogo inverted />
              <p className="mt-4 max-w-sm text-sm leading-relaxed text-white/75">
                Fresh Food. Fast Delivery. Live Tracking. Real restaurants, live rider dispatch, and smart AI food recommendations.
              </p>
              <div className="mt-5 flex gap-3">
                {[
                  { Icon: Instagram, label: 'Instagram' },
                  { Icon: Twitter, label: 'Twitter' },
                  { Icon: Linkedin, label: 'LinkedIn' },
                ].map(({ Icon, label }) => (
                  <a
                    key={label}
                    href="#home"
                    aria-label={label}
                    className="flex h-9 w-9 items-center justify-center rounded-xl bg-white/10 text-white/80 transition-colors hover:bg-sunshine hover:text-forest-dark"
                  >
                    <Icon className="h-4 w-4" />
                  </a>
                ))}
              </div>
            </div>

            <div>
              <h4 className="text-xs font-extrabold uppercase tracking-wider text-sunshine">
                Explore
              </h4>
              <ul className="mt-4 space-y-2.5 text-sm text-white/75">
                <li><a href="#home" className="hover:text-white">Home</a></li>
                <li><a href="#restaurants" className="hover:text-white">Restaurants</a></li>
                <li><a href="#how-it-works" className="hover:text-white">How It Works</a></li>
                <li><a href="#faq" className="hover:text-white">FAQ</a></li>
              </ul>
            </div>

            <div>
              <h4 className="text-xs font-extrabold uppercase tracking-wider text-sunshine">
                Partners
              </h4>
              <ul className="mt-4 space-y-2.5 text-sm text-white/75">
                <li><Link to="/register" className="hover:text-white">Restaurant Partners</Link></li>
                <li><Link to="/register" className="hover:text-white">Rider Fleet</Link></li>
                <li><Link to="/support" className="hover:text-white">Customer Support</Link></li>
                <li><Link to="/login" className="hover:text-white">Partner Login</Link></li>
              </ul>
            </div>

            <div>
              <h4 className="text-xs font-extrabold uppercase tracking-wider text-sunshine">
                Legal &amp; Trust
              </h4>
              <ul className="mt-4 space-y-2.5 text-sm text-white/75">
                <li><a href="#faq" className="hover:text-white">Privacy Policy</a></li>
                <li><a href="#faq" className="hover:text-white">Terms of Service</a></li>
                <li><a href="#features" className="hover:text-white">Payment Security</a></li>
                <li><Link to="/developer/docs" className="hover:text-white">Platform Info</Link></li>
              </ul>
            </div>
          </div>

          <div className="mt-12 flex flex-col items-center justify-between gap-3 border-t border-white/10 pt-6 text-xs text-white/60 sm:flex-row">
            <p>© {new Date().getFullYear()} TOMATO LIVE. All rights reserved.</p>
            <p>Fresh Food. Fast Delivery. Live Tracking.</p>
          </div>
        </div>
      </footer>
    </div>
  );
};
