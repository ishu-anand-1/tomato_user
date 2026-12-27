import React, { useEffect, useState } from 'react';
import { Link, useSearchParams } from 'react-router-dom';
import { useQuery } from '@tanstack/react-query';
import { Clock, Search, SlidersHorizontal, Star, Store } from 'lucide-react';
import { DashboardLayout } from '../../layouts/DashboardLayout';
import { EmptyState, SkeletonCard } from '../../components/ui/Primitives';
import { FoodImage } from '../../components/common/FoodMedia';
import { api } from '../../services/api';
import type { RestaurantSummary } from '../../types';

export const RestaurantsPage: React.FC = () => {
  const [searchParams, setSearchParams] = useSearchParams();
  const [search, setSearch] = useState(searchParams.get('search') || '');
  const [openOnly, setOpenOnly] = useState(false);
  const [vegOnly, setVegOnly] = useState(false);
  const [hideEval, setHideEval] = useState(true);
  const [maxPrice, setMaxPrice] = useState('');
  const [sort, setSort] = useState<'rating_desc' | 'price_asc' | 'price_desc' | 'prep_asc'>('rating_desc');

  useEffect(() => {
    const q = searchParams.get('search') || '';
    if (q !== search) setSearch(q);
  }, [searchParams]);

  const { data: restaurants = [], isLoading } = useQuery<RestaurantSummary[]>({
    queryKey: ['restaurants', search, openOnly, vegOnly, hideEval, maxPrice, sort],
    queryFn: async () => {
      const params = new URLSearchParams();
      if (search.trim()) params.set('search', search.trim());
      if (openOnly) params.set('open_only', 'true');
      if (vegOnly) params.set('veg_only', 'true');
      if (maxPrice) params.set('max_price', maxPrice);
      params.set('sort', sort);
      params.set('include_eval', hideEval ? 'false' : 'true');
      return (await api.get(`/api/restaurants?${params.toString()}`)).data;
    },
  });

  return (
    <DashboardLayout title="Explore Restaurants & Food">
      <div className="space-y-6">
        <div className="space-y-3 rounded-3xl border border-line bg-white p-4 shadow-card sm:p-5">
          <div className="flex flex-col gap-3 lg:flex-row lg:items-center">
            <div className="relative flex-1">
              <Search className="absolute left-3.5 top-1/2 h-4 w-4 -translate-y-1/2 text-ink-muted" />
              <input
                value={search}
                onChange={(e) => setSearch(e.target.value)}
                placeholder="Search restaurants, dishes (e.g. chicken lolipop, biryani), or cuisines..."
                className="dark-input w-full rounded-full py-2.5 pl-10 pr-4 text-sm"
              />
            </div>

            <div className="flex flex-wrap items-center gap-2.5">
              <select
                value={maxPrice}
                onChange={(e) => setMaxPrice(e.target.value)}
                aria-label="Filter by budget"
                className="dark-input rounded-full px-4 py-2.5 text-xs font-bold"
              >
                <option value="">Any Budget</option>
                <option value="150">Under ₹150</option>
                <option value="250">Under ₹250</option>
                <option value="400">Under ₹400</option>
                <option value="600">Under ₹600</option>
              </select>

              <div className="inline-flex items-center gap-1.5 rounded-full border border-line bg-cream px-3.5">
                <SlidersHorizontal className="h-3.5 w-3.5 text-forest" />
                <select
                  value={sort}
                  onChange={(e) => setSort(e.target.value as typeof sort)}
                  aria-label="Sort results"
                  className="bg-transparent py-2.5 text-xs font-bold text-forest-dark focus:outline-none"
                >
                  <option value="rating_desc">Rating: High → Low</option>
                  <option value="price_asc">Price: Low → High</option>
                  <option value="price_desc">Price: High → Low</option>
                  <option value="prep_asc">Fastest Delivery Prep</option>
                </select>
              </div>
            </div>
          </div>

          <div className="flex flex-wrap items-center gap-5 border-t border-line pt-3 text-xs font-semibold text-ink-muted">
            <label className="flex cursor-pointer items-center gap-2">
              <input
                type="checkbox"
                checked={openOnly}
                onChange={(e) => setOpenOnly(e.target.checked)}
                className="h-3.5 w-3.5 rounded accent-forest"
              />
              Open now only
            </label>
            <label className="flex cursor-pointer items-center gap-2">
              <input
                type="checkbox"
                checked={vegOnly}
                onChange={(e) => setVegOnly(e.target.checked)}
                className="h-3.5 w-3.5 rounded accent-forest"
              />
              Veg dishes available
            </label>
            <label className="flex cursor-pointer items-center gap-2">
              <input
                type="checkbox"
                checked={hideEval}
                onChange={(e) => setHideEval(e.target.checked)}
                className="h-3.5 w-3.5 rounded accent-tomato"
              />
              Hide eval test kitchens
            </label>
            {(search || maxPrice || openOnly || vegOnly) && (
              <button
                type="button"
                onClick={() => {
                  setSearch('');
                  setMaxPrice('');
                  setOpenOnly(false);
                  setVegOnly(false);
                  setSort('rating_desc');
                  setSearchParams({});
                }}
                className="ml-auto font-bold text-tomato hover:underline"
              >
                Reset filters
              </button>
            )}
          </div>
        </div>

        {isLoading ? (
          <div className="grid grid-cols-1 gap-5 sm:grid-cols-2 lg:grid-cols-3">
            {[1, 2, 3, 4, 5, 6].map((n) => <SkeletonCard key={n} className="h-64" />)}
          </div>
        ) : restaurants.length === 0 ? (
          <EmptyState
            icon={<Store className="h-7 w-7" />}
            title="No matching restaurants or dishes"
            description="Try a different dish name, higher budget, or disable 'Open now only'."
          />
        ) : (
          <div className="grid grid-cols-1 gap-5 sm:grid-cols-2 lg:grid-cols-3">
            {restaurants.map((r) => (
              <Link
                key={r.id}
                to={`/customer/restaurants/${r.id}`}
                className="card-lift group overflow-hidden rounded-3xl border border-line bg-white shadow-card"
              >
                <div className="relative h-48 w-full overflow-hidden bg-cream">
                  <FoodImage
                    src={r.image_url}
                    alt={r.name}
                    hint={r.cuisine_type}
                    className="h-full w-full object-cover transition-transform duration-500 group-hover:scale-105"
                  />
                  <span
                    className={`absolute right-3 top-3 rounded-full px-2.5 py-0.5 text-[10px] font-extrabold uppercase text-white ${
                      r.is_open ? 'bg-forest' : 'bg-forest-dark/80'
                    }`}
                  >
                    {r.is_open ? 'Open' : 'Closed'}
                  </span>
                </div>
                <div className="p-4">
                  <div className="flex items-start justify-between gap-2">
                    <h3 className="text-base font-extrabold text-forest-dark group-hover:text-forest">{r.name}</h3>
                    <span className="inline-flex shrink-0 items-center gap-1 rounded-lg bg-forest-soft px-2 py-0.5 text-xs font-extrabold text-forest">
                      <Star className="h-3 w-3 fill-current" /> {r.rating}
                    </span>
                  </div>
                  <p className="mt-1 text-xs font-semibold text-tomato">
                    {r.cuisine_type}
                    {r.min_item_price != null && (
                      <span className="ml-2 text-ink-muted">• From ₹{Number(r.min_item_price).toFixed(0)}</span>
                    )}
                  </p>
                  <p className="mt-1 line-clamp-2 text-xs text-ink-muted">
                    {r.description || r.address}
                  </p>

                  {r.matching_items && r.matching_items.length > 0 && (
                    <div className="mt-2.5 flex flex-wrap gap-1.5">
                      {r.matching_items.map((mi, idx) => (
                        <span
                          key={idx}
                          className="rounded-full bg-sunshine-soft px-2.5 py-0.5 text-[10px] font-bold text-[#8C6200]"
                        >
                          {mi.name} • ₹{Number(mi.price).toFixed(0)}
                        </span>
                      ))}
                    </div>
                  )}

                  <div className="mt-3 flex items-center justify-between border-t border-line pt-3 text-xs text-ink-muted">
                    <span className="inline-flex items-center gap-1">
                      <Clock className="h-3.5 w-3.5 text-forest" /> {r.avg_prep_minutes} min prep
                    </span>
                    <span className="font-bold text-forest-dark">₹{r.delivery_fee} delivery</span>
                  </div>
                </div>
              </Link>
            ))}
          </div>
        )}
      </div>
    </DashboardLayout>
  );
};
