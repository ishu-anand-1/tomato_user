import React, { useMemo, useState } from 'react';
import { Link, useParams } from 'react-router-dom';
import { useQuery } from '@tanstack/react-query';
import { ArrowLeft, Clock, MapPin, Minus, Plus, Search, ShoppingBag, Star, X } from 'lucide-react';
import { DashboardLayout } from '../../layouts/DashboardLayout';
import { EmptyState, SkeletonCard } from '../../components/ui/Primitives';
import { FoodImage } from '../../components/common/FoodMedia';
import { api } from '../../services/api';
import { useCartStore } from '../../store/useCartStore';
import type { MenuItem, RestaurantDetail } from '../../types';

export const RestaurantDetailPage: React.FC = () => {
  const { id } = useParams();
  const { entries, restaurantId, addItem, updateQty, itemCount, subtotal } = useCartStore();
  const [selectedCategory, setSelectedCategory] = useState<string>('ALL');
  const [vegOnly, setVegOnly] = useState(false);
  const [dishQuery, setDishQuery] = useState('');
  const [activeDish, setActiveDish] = useState<MenuItem | null>(null);
  const [modalQty, setModalQty] = useState(1);

  const { data: restaurant, isLoading } = useQuery<RestaurantDetail>({
    queryKey: ['restaurant', id],
    queryFn: async () => (await api.get(`/api/restaurants/${id}`)).data,
    enabled: !!id,
  });

  const qtyForItem = (menuItemId: string) =>
    restaurantId === id
      ? entries.find((e) => e.item.id === menuItemId)?.quantity || 0
      : 0;

  const filteredItems = useMemo(() => {
    if (!restaurant) return [];
    const q = dishQuery.trim().toLowerCase();
    return restaurant.menu_items.filter((item) => {
      if (selectedCategory !== 'ALL' && item.category_id !== selectedCategory) return false;
      if (vegOnly && !item.is_veg) return false;
      if (q && !item.name.toLowerCase().includes(q) && !(item.description || '').toLowerCase().includes(q)) {
        return false;
      }
      return true;
    });
  }, [restaurant, selectedCategory, vegOnly, dishQuery]);

  return (
    <DashboardLayout title={restaurant?.name || 'Restaurant Menu'}>
      <Link
        to="/customer/restaurants"
        className="mb-4 inline-flex items-center gap-1.5 text-xs font-bold text-ink-muted hover:text-forest"
      >
        <ArrowLeft className="h-3.5 w-3.5" /> Back to Restaurants
      </Link>

      {isLoading || !restaurant ? (
        <SkeletonCard className="h-64" />
      ) : (
        <div className="space-y-6 pb-24">
          <div className="overflow-hidden rounded-[28px] border border-line bg-white shadow-card">
            <div className="relative h-60 w-full bg-forest-dark">
              <FoodImage
                src={restaurant.image_url}
                alt={restaurant.name}
                hint={restaurant.cuisine_type}
                loading="eager"
                className="h-full w-full object-cover"
              />
              <div className="absolute inset-0 bg-gradient-to-t from-forest-dark/95 via-forest-dark/45 to-transparent" />
              <div className="absolute bottom-5 left-6 right-6 flex flex-col justify-between gap-3 text-white sm:flex-row sm:items-end">
                <div>
                  <div className="flex flex-wrap items-center gap-2">
                    <span className="text-xs font-extrabold uppercase tracking-wider text-sunshine">
                      {restaurant.cuisine_type}
                    </span>
                    <span
                      className={`rounded-full px-2.5 py-0.5 text-[10px] font-extrabold uppercase ${
                        restaurant.is_open ? 'bg-sunshine text-forest-dark' : 'bg-white/20 text-white'
                      }`}
                    >
                      {restaurant.is_open ? 'Open Now' : 'Closed'}
                    </span>
                  </div>
                  <h2 className="mt-1 text-2xl font-extrabold sm:text-3xl">{restaurant.name}</h2>
                  <p className="mt-1 flex items-center gap-1.5 text-xs text-white/85">
                    <MapPin className="h-3.5 w-3.5 text-sunshine" /> {restaurant.address}
                  </p>
                </div>
                <div className="flex flex-wrap items-center gap-2 text-xs font-extrabold">
                  <span className="inline-flex items-center gap-1 rounded-full bg-white px-3 py-1 text-forest-dark">
                    <Star className="h-3.5 w-3.5 fill-sunshine text-sunshine" /> {restaurant.rating}
                  </span>
                  <span className="inline-flex items-center gap-1 rounded-full bg-white/15 px-3 py-1 text-white backdrop-blur">
                    <Clock className="h-3.5 w-3.5 text-sunshine" /> {restaurant.avg_prep_minutes} min
                  </span>
                  <span className="inline-flex items-center gap-1 rounded-full bg-white/15 px-3 py-1 text-white backdrop-blur">
                    ₹{restaurant.delivery_fee} delivery
                  </span>
                </div>
              </div>
            </div>
          </div>

          {/* Menu Filters & Category Tabs */}
          <div className="space-y-3 rounded-3xl border border-line bg-white p-4 shadow-card">
            <div className="flex flex-col gap-3 sm:flex-row sm:items-center">
              <div className="relative flex-1">
                <Search className="absolute left-3.5 top-1/2 h-4 w-4 -translate-y-1/2 text-ink-muted" />
                <input
                  value={dishQuery}
                  onChange={(e) => setDishQuery(e.target.value)}
                  placeholder={`Search dishes in ${restaurant.name}...`}
                  className="dark-input w-full rounded-full py-2 pl-10 pr-4 text-xs"
                />
              </div>
              <label className="flex cursor-pointer items-center gap-2 rounded-full border border-line bg-cream px-4 py-2 text-xs font-bold text-forest-dark">
                <input
                  type="checkbox"
                  checked={vegOnly}
                  onChange={(e) => setVegOnly(e.target.checked)}
                  className="h-3.5 w-3.5 rounded accent-forest"
                />
                Veg only
              </label>
            </div>

            {restaurant.categories.length > 0 && (
              <div className="no-scrollbar flex gap-2 overflow-x-auto pb-1">
                <button
                  type="button"
                  onClick={() => setSelectedCategory('ALL')}
                  className={`shrink-0 rounded-full px-4 py-1.5 text-[11px] font-extrabold transition-all ${
                    selectedCategory === 'ALL'
                      ? 'bg-forest text-white shadow-sm'
                      : 'border border-line bg-cream text-ink-muted hover:text-forest-dark'
                  }`}
                >
                  All Items ({restaurant.menu_items.length})
                </button>
                {restaurant.categories.map((cat) => (
                  <button
                    key={cat.id}
                    type="button"
                    onClick={() => setSelectedCategory(cat.id)}
                    className={`shrink-0 rounded-full px-4 py-1.5 text-[11px] font-extrabold transition-all ${
                      selectedCategory === cat.id
                        ? 'bg-forest text-white shadow-sm'
                        : 'border border-line bg-cream text-ink-muted hover:text-forest-dark'
                    }`}
                  >
                    {cat.name}
                  </button>
                ))}
              </div>
            )}
          </div>

          {filteredItems.length === 0 ? (
            <EmptyState
              icon={<Search className="h-6 w-6" />}
              title="No matching dishes"
              description="Try clearing your search filter or disabling Veg only."
            />
          ) : (
            <div className="grid grid-cols-1 gap-4 md:grid-cols-2">
              {filteredItems.map((item) => {
                const qty = qtyForItem(item.id);
                const extraTags = [
                  ...(((item as { flavor_tags?: string[] | null }).flavor_tags || []).slice(0, 2)),
                  (item as { spice_level?: string | null }).spice_level,
                  (item as { preparation_style?: string | null }).preparation_style,
                ].filter(Boolean) as string[];

                return (
                  <div
                    key={item.id}
                    onClick={() => {
                      setActiveDish(item);
                      setModalQty(1);
                    }}
                    className="card-lift flex cursor-pointer justify-between gap-4 rounded-3xl border border-line bg-white p-4 shadow-card sm:p-5"
                  >
                    <div className="flex flex-1 flex-col justify-between">
                      <div>
                        <div className="flex items-start justify-between gap-2">
                          <div className="flex items-center gap-2">
                            <span
                              className={`h-3 w-3 shrink-0 rounded-sm border-2 ${
                                item.is_veg
                                  ? 'border-forest bg-forest-soft'
                                  : 'border-tomato bg-tomato-soft'
                              }`}
                              title={item.is_veg ? 'Vegetarian' : 'Non-Vegetarian'}
                            />
                            <h3 className="font-extrabold text-forest-dark">{item.name}</h3>
                          </div>
                          <span className="shrink-0 font-extrabold text-forest-dark">₹{item.price}</span>
                        </div>
                        {item.description && (
                          <p className="mt-1.5 line-clamp-2 text-xs leading-relaxed text-ink-muted">
                            {item.description}
                          </p>
                        )}
                        {extraTags.length > 0 && (
                          <div className="mt-2 flex flex-wrap gap-1">
                            {extraTags.slice(0, 3).map((t) => (
                              <span
                                key={t}
                                className="rounded-full bg-cream px-2 py-0.5 text-[9px] font-bold uppercase tracking-wide text-forest"
                              >
                                {t}
                              </span>
                            ))}
                          </div>
                        )}
                      </div>

                      <div className="mt-4 flex items-center justify-between">
                        <span className="text-[11px] font-semibold text-ink-muted">
                          Prep ~{item.prep_minutes} min
                        </span>
                        {!item.is_available ? (
                          <span className="rounded-full bg-cream px-3 py-1 text-xs font-bold text-ink-muted">
                            Sold out
                          </span>
                        ) : qty === 0 ? (
                          <button
                            onClick={(e) => {
                              e.stopPropagation();
                              addItem(
                                restaurant.id,
                                restaurant.name,
                                parseFloat(restaurant.delivery_fee),
                                item
                              );
                            }}
                            className="btn-elastic cta-gradient inline-flex items-center gap-1 rounded-full px-4 py-1.5 text-xs font-extrabold text-white shadow-sm"
                          >
                            <Plus className="h-3.5 w-3.5" /> Add
                          </button>
                        ) : (
                          <div
                            onClick={(e) => e.stopPropagation()}
                            className="flex items-center gap-2 rounded-full bg-forest px-2 py-1 text-white"
                          >
                            <button
                              onClick={() => updateQty(item.id, qty - 1)}
                              className="rounded-full p-1 hover:bg-white/20"
                            >
                              <Minus className="h-3.5 w-3.5" />
                            </button>
                            <span className="min-w-[18px] text-center text-xs font-extrabold">{qty}</span>
                            <button
                              onClick={() => updateQty(item.id, qty + 1)}
                              className="rounded-full p-1 hover:bg-white/20"
                            >
                              <Plus className="h-3.5 w-3.5" />
                            </button>
                          </div>
                        )}
                      </div>
                    </div>

                    <div className="h-28 w-28 shrink-0 overflow-hidden rounded-2xl border border-line bg-cream">
                      <FoodImage
                        src={item.image_url}
                        alt={item.name}
                        hint={restaurant.cuisine_type}
                        className="h-full w-full object-cover"
                      />
                    </div>
                  </div>
                );
              })}
            </div>
          )}
        </div>
      )}

      {activeDish && restaurant && (
        <div
          className="fixed inset-0 z-50 flex items-end justify-center bg-forest-dark/50 p-0 backdrop-blur-xs sm:items-center sm:p-4"
          onClick={() => setActiveDish(null)}
        >
          <div
            className="w-full max-w-lg overflow-hidden rounded-t-[28px] border border-line bg-white shadow-floating sm:rounded-[28px]"
            onClick={(e) => e.stopPropagation()}
          >
            <div className="relative h-56 w-full bg-cream">
              <FoodImage
                src={activeDish.image_url}
                alt={activeDish.name}
                hint={restaurant.cuisine_type}
                className="h-full w-full object-cover"
              />
              <button
                type="button"
                onClick={() => setActiveDish(null)}
                className="absolute right-4 top-4 flex h-9 w-9 items-center justify-center rounded-full bg-white text-forest-dark shadow-md"
                aria-label="Close dish details"
              >
                <X className="h-4 w-4" />
              </button>
            </div>
            <div className="p-6">
              <div className="flex items-start justify-between gap-3">
                <div>
                  <span
                    className={`inline-block rounded-full px-2.5 py-0.5 text-[10px] font-extrabold uppercase ${
                      activeDish.is_veg ? 'bg-forest-soft text-forest' : 'bg-tomato-soft text-tomato'
                    }`}
                  >
                    {activeDish.is_veg ? 'Vegetarian' : 'Non-Vegetarian'}
                  </span>
                  <h3 className="mt-2 text-xl font-extrabold text-forest-dark">{activeDish.name}</h3>
                </div>
                <span className="text-xl font-extrabold text-tomato">₹{activeDish.price}</span>
              </div>
              {activeDish.description && (
                <p className="mt-2.5 text-sm leading-relaxed text-ink-muted">{activeDish.description}</p>
              )}
              {(activeDish as { ingredients?: string | null }).ingredients && (
                <p className="mt-3 rounded-2xl bg-forest-soft px-3.5 py-2.5 text-xs text-forest-dark">
                  <strong className="text-forest">Ingredients:</strong>{' '}
                  {(activeDish as { ingredients?: string | null }).ingredients}
                </p>
              )}
              <div className="mt-4 flex items-center justify-between text-xs font-semibold text-ink-muted">
                <span className="inline-flex items-center gap-1">
                  <Clock className="h-3.5 w-3.5 text-forest" /> Prep ~{activeDish.prep_minutes} min
                </span>
                <span>{activeDish.is_available ? 'Available now' : 'Currently sold out'}</span>
              </div>
              <div className="mt-6 flex items-center gap-3">
                <div className="flex items-center gap-2 rounded-full border border-line bg-cream px-3 py-2">
                  <button
                    type="button"
                    onClick={() => setModalQty((q) => Math.max(1, q - 1))}
                    className="p-1 text-forest-dark"
                  >
                    <Minus className="h-4 w-4" />
                  </button>
                  <span className="min-w-[24px] text-center text-sm font-extrabold text-forest-dark">{modalQty}</span>
                  <button
                    type="button"
                    onClick={() => setModalQty((q) => Math.min(20, q + 1))}
                    className="p-1 text-forest-dark"
                  >
                    <Plus className="h-4 w-4" />
                  </button>
                </div>
                <button
                  type="button"
                  disabled={!activeDish.is_available}
                  onClick={() => {
                    for (let i = 0; i < modalQty; i += 1) {
                      addItem(restaurant.id, restaurant.name, parseFloat(restaurant.delivery_fee), activeDish);
                    }
                    setActiveDish(null);
                  }}
                  className="btn-elastic cta-gradient flex-1 rounded-full py-3 text-sm font-extrabold text-white shadow-glow disabled:opacity-40"
                >
                  Add {modalQty} to Cart • ₹{(parseFloat(activeDish.price) * modalQty).toFixed(0)}
                </button>
              </div>
            </div>
          </div>
        </div>
      )}

      {itemCount() > 0 && (
        <div className="fixed bottom-20 left-1/2 z-30 w-[calc(100%-2rem)] max-w-xl -translate-x-1/2 lg:bottom-6">
          <Link
            to="/customer/cart"
            className="btn-elastic flex items-center justify-between rounded-full bg-forest px-6 py-4 text-white shadow-glowGreen"
          >
            <div className="flex items-center gap-3">
              <ShoppingBag className="h-5 w-5 text-sunshine" />
              <span className="text-sm font-extrabold">
                {itemCount()} item{itemCount() > 1 ? 's' : ''} • ₹{subtotal().toFixed(2)}
              </span>
            </div>
            <span className="text-sm font-extrabold text-sunshine">View Cart →</span>
          </Link>
        </div>
      )}
    </DashboardLayout>
  );
};
