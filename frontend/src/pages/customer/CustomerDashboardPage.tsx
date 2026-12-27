import React, { useState } from 'react';
import { Link, useNavigate } from 'react-router-dom';
import { useQuery } from '@tanstack/react-query';
import {
  ArrowRight,
  Bot,
  Clock,
  MapPin,
  Package,
  Search,
  Sparkles,
  Star,
  Store,
} from 'lucide-react';
import { DashboardLayout } from '../../layouts/DashboardLayout';
import { SkeletonCard, StatusBadge } from '../../components/ui/Primitives';
import { CATEGORY_CARDS, FOOD_PHOTOS, FoodImage } from '../../components/common/FoodMedia';
import { useAuthStore } from '../../store/useAuthStore';
import { api } from '../../services/api';
import type { Order, RestaurantSummary } from '../../types';

export const CustomerDashboardPage: React.FC = () => {
  const { user } = useAuthStore();
  const navigate = useNavigate();
  const [searchInput, setSearchInput] = useState('');

  const { data: restaurants = [], isLoading: loadingRest } = useQuery<RestaurantSummary[]>({
    queryKey: ['restaurants', 'home'],
    queryFn: async () => (await api.get('/api/restaurants?include_eval=false')).data,
  });

  const { data: orders = [], isLoading: loadingOrders } = useQuery<Order[]>({
    queryKey: ['my-orders'],
    queryFn: async () => (await api.get('/api/orders?limit=10')).data,
    refetchInterval: 15000,
  });

  const activeOrders = orders.filter((o) => !['DELIVERED', 'CANCELLED'].includes(o.status));
  const deliveredCount = orders.filter((o) => o.status === 'DELIVERED').length;
  const heroRestaurant = restaurants.find((r) => r.image_url) || restaurants[0];

  const handleSearch = (e: React.FormEvent) => {
    e.preventDefault();
    const q = searchInput.trim();
    navigate(q ? `/customer/restaurants?search=${encodeURIComponent(q)}` : '/customer/restaurants');
  };

  return (
    <DashboardLayout title="Home">
      <div className="space-y-8">
        {/* Top Greeting, Address & Quick Search */}
        <div className="flex flex-col justify-between gap-4 sm:flex-row sm:items-center">
          <div>
            <p className="flex items-center gap-1.5 text-xs font-bold text-forest">
              <MapPin className="h-3.5 w-3.5 text-tomato" />
              <span className="max-w-xs truncate sm:max-w-md">
                {user?.default_address || 'Set your delivery address in Profile'}
              </span>
            </p>
            <h2 className="mt-1 text-2xl font-extrabold tracking-tight text-forest-dark sm:text-3xl">
              Hey {user?.full_name.split(' ')[0] || 'Foodie'}, what&apos;s on your mind?
            </h2>
          </div>

          <form onSubmit={handleSearch} className="flex w-full max-w-md items-center gap-2">
            <div className="relative flex-1">
              <Search className="absolute left-3.5 top-1/2 h-4 w-4 -translate-y-1/2 text-ink-muted" />
              <input
                value={searchInput}
                onChange={(e) => setSearchInput(e.target.value)}
                placeholder="Search butter chicken, biryani, pizza..."
                className="dark-input w-full rounded-full py-2.5 pl-10 pr-4 text-sm shadow-xs"
              />
            </div>
            <button
              type="submit"
              className="btn-elastic cta-gradient shrink-0 rounded-full px-5 py-2.5 text-xs font-extrabold text-white shadow-glow"
            >
              Search
            </button>
          </form>
        </div>

        {/* Bold Forest Green Hero Promo Banner */}
        <div className="forest-hero relative overflow-hidden rounded-[28px] p-6 text-white shadow-glowGreen sm:p-9">
          <div className="pointer-events-none absolute -right-12 -top-12 h-56 w-56 rounded-full border-[28px] border-sunshine/15" />
          <div className="relative grid grid-cols-1 items-center gap-6 md:grid-cols-12">
            <div className="md:col-span-7">
              <span className="inline-flex items-center gap-1.5 rounded-full bg-sunshine px-3 py-1 text-[10px] font-extrabold uppercase tracking-wider text-forest-dark">
                <Sparkles className="h-3.5 w-3.5" /> Fresh Food • Live Tracking
              </span>
              <h3 className="mt-4 text-2xl font-extrabold leading-tight sm:text-4xl">
                Delicious meals, <span className="text-sunshine">delivered fresh</span> right now.
              </h3>
              <p className="mt-2.5 max-w-lg text-sm leading-relaxed text-white/80">
                Explore real local kitchens, filter by budget or veg preference, or tell AI Food Buddy what you crave in Hinglish or English.
              </p>
              <div className="mt-6 flex flex-wrap gap-3">
                <Link
                  to="/customer/restaurants"
                  className="btn-elastic cta-gradient inline-flex items-center gap-2 rounded-full px-6 py-3 text-sm font-extrabold text-white shadow-glow"
                >
                  Order Now <ArrowRight className="h-4 w-4" />
                </Link>
                <Link
                  to="/support"
                  className="btn-elastic inline-flex items-center gap-2 rounded-full bg-white px-5 py-3 text-sm font-bold text-forest-dark"
                >
                  <Bot className="h-4 w-4 text-tomato" /> Ask AI Food Buddy
                </Link>
              </div>
            </div>

            <div className="md:col-span-5">
              <div className="relative mx-auto aspect-[4/3] max-w-sm overflow-hidden rounded-3xl border-4 border-white shadow-floating">
                <FoodImage
                  src={heroRestaurant?.image_url || FOOD_PHOTOS.biryani}
                  alt={heroRestaurant?.name || 'Featured Dish'}
                  hint={heroRestaurant?.cuisine_type}
                  loading="eager"
                  className="h-full w-full object-cover"
                />
              </div>
            </div>
          </div>
        </div>

        {/* Colorful Food Category Strip */}
        <section>
          <div className="mb-3 flex items-center justify-between">
            <h3 className="text-lg font-extrabold text-forest-dark">Browse by Craving</h3>
            <Link to="/customer/restaurants" className="text-xs font-bold text-forest hover:text-tomato">
              Explore all →
            </Link>
          </div>
          <div className="no-scrollbar flex gap-3 overflow-x-auto pb-2">
            {CATEGORY_CARDS.map((cat) => (
              <Link
                key={cat.label}
                to={`/customer/restaurants?search=${encodeURIComponent(cat.query)}`}
                className={`card-lift flex shrink-0 flex-col items-center gap-2 rounded-3xl border border-line px-4 py-3 ${cat.bg}`}
              >
                <div className="h-14 w-14 overflow-hidden rounded-full border-2 border-white shadow-sm">
                  <FoodImage src={cat.photo} alt={cat.label} className="h-full w-full object-cover" />
                </div>
                <span className={`text-xs font-extrabold ${cat.accent}`}>{cat.label}</span>
              </Link>
            ))}
          </div>
        </section>

        {/* Compact Order Summary Strip */}
        <div className="grid grid-cols-2 gap-4 lg:grid-cols-4">
          <div className="rounded-2xl border border-line bg-white p-5 shadow-card">
            <p className="text-[11px] font-bold uppercase tracking-wider text-ink-muted">Active Orders</p>
            <p className="mt-1.5 text-3xl font-extrabold text-tomato">{activeOrders.length}</p>
          </div>
          <div className="rounded-2xl border border-line bg-white p-5 shadow-card">
            <p className="text-[11px] font-bold uppercase tracking-wider text-ink-muted">Total Orders</p>
            <p className="mt-1.5 text-3xl font-extrabold text-forest-dark">{orders.length}</p>
          </div>
          <div className="rounded-2xl border border-line bg-white p-5 shadow-card">
            <p className="text-[11px] font-bold uppercase tracking-wider text-ink-muted">Delivered</p>
            <p className="mt-1.5 text-3xl font-extrabold text-forest">{deliveredCount}</p>
          </div>
          <Link
            to="/support"
            className="card-lift flex flex-col justify-between rounded-2xl bg-sunshine p-5 shadow-card"
          >
            <p className="text-[11px] font-extrabold uppercase tracking-wider text-forest-dark/75">
              AI Food Buddy
            </p>
            <p className="mt-1 inline-flex items-center gap-1.5 text-sm font-extrabold text-forest-dark">
              Find my meal <ArrowRight className="h-4 w-4" />
            </p>
          </Link>
        </div>

        {/* Active Deliveries */}
        <section>
          <div className="mb-4 flex items-center justify-between">
            <h3 className="text-lg font-extrabold text-forest-dark">Active Deliveries</h3>
            <Link to="/customer/orders" className="text-xs font-bold text-forest hover:text-tomato">
              View All Orders →
            </Link>
          </div>
          {loadingOrders ? (
            <SkeletonCard className="h-24" />
          ) : activeOrders.length === 0 ? (
            <div className="rounded-3xl border border-dashed border-forest-border bg-white p-8 text-center text-sm text-ink-muted shadow-card">
              <Package className="mx-auto mb-2 h-7 w-7 text-forest" />
              No active orders right now. Pick a craving above to place your first order!
            </div>
          ) : (
            <div className="grid grid-cols-1 gap-4 md:grid-cols-2">
              {activeOrders.map((order) => (
                <div
                  key={order.id}
                  className="card-lift flex flex-col justify-between rounded-3xl border border-line bg-white p-5 shadow-card"
                >
                  <div className="flex items-start justify-between gap-3">
                    <div>
                      <p className="font-mono text-xs font-bold text-ink-muted">{order.order_number}</p>
                      <h4 className="mt-0.5 text-base font-extrabold text-forest-dark">
                        {order.restaurant_name || 'Restaurant'}
                      </h4>
                    </div>
                    <StatusBadge status={order.status} />
                  </div>
                  <div className="mt-4 flex items-center justify-between border-t border-line pt-3">
                    <span className="text-sm font-extrabold text-forest-dark">₹{order.total}</span>
                    <div className="flex gap-2">
                      <Link
                        to={`/customer/orders/${order.id}`}
                        className="rounded-full border border-line bg-cream px-3.5 py-1.5 text-xs font-bold text-forest-dark hover:border-forest/40"
                      >
                        Details
                      </Link>
                      <Link
                        to={`/customer/orders/${order.id}/track`}
                        className="cta-gradient inline-flex items-center gap-1 rounded-full px-4 py-1.5 text-xs font-extrabold text-white shadow-sm"
                      >
                        <MapPin className="h-3.5 w-3.5" /> Track Live
                      </Link>
                    </div>
                  </div>
                </div>
              ))}
            </div>
          )}
        </section>

        {/* Featured Restaurants */}
        <section>
          <div className="mb-4 flex items-center justify-between">
            <h3 className="text-lg font-extrabold text-forest-dark">Featured Restaurants</h3>
            <Link to="/customer/restaurants" className="text-xs font-bold text-forest hover:text-tomato">
              See All →
            </Link>
          </div>
          {loadingRest ? (
            <div className="grid grid-cols-1 gap-5 sm:grid-cols-2 lg:grid-cols-3">
              <SkeletonCard className="h-60" />
              <SkeletonCard className="h-60" />
              <SkeletonCard className="h-60" />
            </div>
          ) : restaurants.length === 0 ? (
            <div className="rounded-3xl border border-dashed border-forest-border bg-white p-10 text-center text-sm text-ink-muted shadow-card">
              <Store className="mx-auto mb-2 h-8 w-8 text-forest" />
              <p className="font-bold text-forest-dark">No partner kitchens available right now</p>
              <p className="mt-1 text-xs">Check back shortly or browse all restaurants.</p>
            </div>
          ) : (
            <div className="grid grid-cols-1 gap-5 sm:grid-cols-2 lg:grid-cols-3">
              {restaurants.slice(0, 6).map((r) => (
                <Link
                  key={r.id}
                  to={`/customer/restaurants/${r.id}`}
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
                      className={`absolute right-3 top-3 rounded-full px-2.5 py-0.5 text-[10px] font-extrabold uppercase tracking-wider text-white ${
                        r.is_open ? 'bg-forest' : 'bg-forest-dark/80'
                      }`}
                    >
                      {r.is_open ? 'Open' : 'Closed'}
                    </span>
                  </div>
                  <div className="p-4">
                    <div className="flex items-start justify-between gap-2">
                      <h4 className="font-extrabold text-forest-dark group-hover:text-forest">{r.name}</h4>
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
        </section>
      </div>
    </DashboardLayout>
  );
};
