import React, { useState } from 'react';
import { useQuery } from '@tanstack/react-query';
import { Bar, BarChart, CartesianGrid, ResponsiveContainer, Tooltip, XAxis, YAxis } from 'recharts';
import { BarChart3, Bot, Check, ChefHat, Pencil, Plus, Power, Trash2, UtensilsCrossed, X } from 'lucide-react';
import { DashboardLayout } from '../../layouts/DashboardLayout';
import { StatusBadge } from '../../components/ui/Primitives';
import { RoleAssistantPanel } from '../../components/ai/RoleAssistantPanel';
import { api, extractApiError } from '../../services/api';
import type { Order, RestaurantDetail } from '../../types';

export const RestaurantDashboardPage: React.FC = () => {
  const [tab, setTab] = useState<'orders' | 'menu' | 'analytics' | 'assistant'>('orders');
  const [stageFilter, setStageFilter] = useState<'ALL' | 'PLACED' | 'ACCEPTED' | 'READY' | 'PICKED_UP' | 'DELIVERED'>('ALL');
  const [error, setError] = useState<string | null>(null);
  const [itemName, setItemName] = useState('');
  const [itemPrice, setItemPrice] = useState('');
  const [itemDesc, setItemDesc] = useState('');
  const [itemVeg, setItemVeg] = useState(true);
  const [itemIngredients, setItemIngredients] = useState('');
  const [itemFlavorTags, setItemFlavorTags] = useState('');
  const [itemSpice, setItemSpice] = useState('');
  const [itemStyle, setItemStyle] = useState('');
  const [editingItemId, setEditingItemId] = useState<string | null>(null);
  const [editPrice, setEditPrice] = useState('');
  const [editName, setEditName] = useState('');
  const [newCategoryName, setNewCategoryName] = useState('');

  const { data: analytics } = useQuery<{
    daily: Array<{ date: string; orders: number; revenue: number }>;
    top_items: Array<{ name: string; quantity_sold: number; revenue: number }>;
  }>({
    queryKey: ['restaurant-analytics'],
    queryFn: async () => (await api.get('/api/restaurants/mine/analytics?days=30')).data,
    enabled: tab === 'analytics',
  });

  const addCategory = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!newCategoryName.trim()) return;
    await api.post('/api/restaurants/mine/categories', { name: newCategoryName.trim(), sort_order: 1 });
    setNewCategoryName('');
    await refetchRest();
  };

  const saveEditItem = async (itemId: string) => {
    setError(null);
    try {
      await api.patch(`/api/restaurants/mine/menu/${itemId}`, {
        name: editName.trim(),
        price: parseFloat(editPrice),
      });
      setEditingItemId(null);
      await refetchRest();
    } catch (err) {
      setError(extractApiError(err));
    }
  };

  const { data: restaurant, refetch: refetchRest } = useQuery<RestaurantDetail>({
    queryKey: ['my-restaurant'],
    queryFn: async () => (await api.get('/api/restaurants/mine')).data,
  });

  const { data: orders = [], refetch: refetchOrders } = useQuery<Order[]>({
    queryKey: ['restaurant-orders'],
    queryFn: async () => (await api.get('/api/orders?limit=100')).data,
    refetchInterval: 6000,
  });

  const [busyOrderId, setBusyOrderId] = useState<string | null>(null);

  const updateStatus = async (orderId: string, status: string, note?: string) => {
    setError(null);
    setBusyOrderId(orderId);
    try {
      await api.post(`/api/orders/${orderId}/status`, { status, note });
      await refetchOrders();
    } catch (err) {
      setError(extractApiError(err));
      // Immediately refresh queue so stale buttons disappear if order already transitioned
      await refetchOrders();
    } finally {
      setBusyOrderId(null);
    }
  };

  const toggleOpen = async () => {
    if (!restaurant) return;
    await api.patch('/api/restaurants/mine', { is_open: !restaurant.is_open });
    await refetchRest();
  };

  const addMenuItem = async (e: React.FormEvent) => {
    e.preventDefault();
    setError(null);
    try {
      await api.post('/api/restaurants/mine/menu', {
        name: itemName,
        price: parseFloat(itemPrice),
        description: itemDesc || null,
        is_veg: itemVeg,
        is_available: true,
        prep_minutes: 15,
        ingredients: itemIngredients.trim() || null,
        flavor_tags: itemFlavorTags
          ? itemFlavorTags.split(',').map((s) => s.trim().toLowerCase()).filter(Boolean)
          : null,
        spice_level: itemSpice || null,
        preparation_style: itemStyle.trim() || null,
      });
      setItemName('');
      setItemPrice('');
      setItemDesc('');
      setItemIngredients('');
      setItemFlavorTags('');
      setItemSpice('');
      setItemStyle('');
      await refetchRest();
    } catch (err) {
      setError(extractApiError(err));
    }
  };

  const toggleItemAvail = async (itemId: string, current: boolean) => {
    await api.patch(`/api/restaurants/mine/menu/${itemId}`, { is_available: !current });
    await refetchRest();
  };

  const deleteItem = async (itemId: string) => {
    await api.delete(`/api/restaurants/mine/menu/${itemId}`);
    await refetchRest();
  };

  const counts = {
    placed: orders.filter((o) => o.status === 'PLACED').length,
    accepted: orders.filter((o) => o.status === 'ACCEPTED').length,
    ready: orders.filter((o) => o.status === 'READY').length,
    delivered: orders.filter((o) => o.status === 'DELIVERED').length,
    revenue: orders
      .filter((o) => o.payment_status === 'SUCCEEDED' && o.status !== 'CANCELLED')
      .reduce((acc, o) => acc + parseFloat(o.total), 0),
  };

  return (
    <DashboardLayout title={restaurant?.name || 'Restaurant Ops'}>
      <div className="space-y-6">
        <div className="forest-hero flex flex-wrap items-center justify-between gap-4 rounded-3xl p-6 text-white shadow-glowGreen">
          <div>
            <span className="inline-block rounded-full bg-sunshine px-2.5 py-0.5 text-[10px] font-extrabold uppercase tracking-wider text-forest-dark">
              Kitchen Operations
            </span>
            <h2 className="mt-1.5 text-xl font-extrabold text-white sm:text-2xl">{restaurant?.name || 'My Kitchen'}</h2>
            <p className="text-xs text-white/80">{restaurant?.cuisine_type} • {restaurant?.address}</p>
          </div>
          <button
            onClick={toggleOpen}
            className={`btn-elastic inline-flex items-center gap-2 rounded-full px-5 py-2.5 text-xs font-extrabold ${
              restaurant?.is_open ? 'bg-sunshine text-forest-dark' : 'bg-white/15 text-white border border-white/25'
            }`}
          >
            <Power className="h-3.5 w-3.5" />
            {restaurant?.is_open ? 'Accepting Orders' : 'Kitchen Closed'}
          </button>
        </div>

        <div className="grid grid-cols-2 gap-4 lg:grid-cols-5">
          {[
            { label: 'Incoming', value: counts.placed, color: 'text-amberwarn' },
            { label: 'Preparing', value: counts.accepted, color: 'text-blue-400' },
            { label: 'Ready', value: counts.ready, color: 'text-tomato-orange' },
            { label: 'Delivered', value: counts.delivered, color: 'text-mint' },
            { label: 'Paid Revenue', value: `₹${counts.revenue.toFixed(0)}`, color: 'text-tomato' },
          ].map((k) => (
            <div key={k.label} className="rounded-2xl border border-line bg-card p-4 shadow-card">
              <p className="text-[11px] font-bold uppercase tracking-wider text-ink-muted">{k.label}</p>
              <p className={`mt-1 text-2xl font-extrabold ${k.color}`}>{k.value}</p>
            </div>
          ))}
        </div>

        {error && (
          <div className="rounded-xl border border-[#F7C6C6] bg-[#FDECEC] px-4 py-3 text-xs font-semibold text-crimson">
            {error}
          </div>
        )}

        <div className="flex gap-2">
          <button
            onClick={() => setTab('orders')}
            className={`inline-flex items-center gap-2 rounded-xl px-4 py-2 text-xs font-bold ${
              tab === 'orders' ? 'cta-gradient text-white shadow-glow' : 'border border-line bg-card text-ink-muted hover:text-ink'
            }`}
          >
            <ChefHat className="h-4 w-4" /> Live Order Queue ({orders.length})
          </button>
          <button
            onClick={() => setTab('menu')}
            className={`inline-flex items-center gap-2 rounded-xl px-4 py-2 text-xs font-bold ${
              tab === 'menu' ? 'cta-gradient text-white shadow-glow' : 'border border-line bg-card text-ink-muted hover:text-ink'
            }`}
          >
            <UtensilsCrossed className="h-4 w-4" /> Menu Management
          </button>
          <button
            onClick={() => setTab('analytics')}
            className={`inline-flex items-center gap-2 rounded-xl px-4 py-2 text-xs font-bold ${
              tab === 'analytics' ? 'cta-gradient text-white shadow-glow' : 'border border-line bg-card text-ink-muted hover:text-ink'
            }`}
          >
            <BarChart3 className="h-4 w-4" /> Analytics
          </button>
          <button
            onClick={() => setTab('assistant')}
            className={`inline-flex items-center gap-2 rounded-xl px-4 py-2 text-xs font-bold ${
              tab === 'assistant' ? 'cta-gradient text-white shadow-glow' : 'border border-line bg-card text-ink-muted hover:text-ink'
            }`}
          >
            <Bot className="h-4 w-4" /> AI Kitchen
          </button>
        </div>

        {tab === 'assistant' ? (
          <RoleAssistantPanel
            role="RESTAURANT"
            onActionCompleted={() => {
              refetchOrders();
            }}
          />
        ) : tab === 'orders' ? (
          <div className="space-y-4">
            {/* Kitchen Display Stage Filter Pills */}
            <div className="no-scrollbar flex gap-2 overflow-x-auto pb-1">
              {([
                { key: 'ALL', label: `All (${orders.length})` },
                { key: 'PLACED', label: `New (${counts.placed})` },
                { key: 'ACCEPTED', label: `Preparing (${counts.accepted})` },
                { key: 'READY', label: `Ready (${counts.ready})` },
                { key: 'PICKED_UP', label: `Picked Up (${orders.filter((o) => o.status === 'PICKED_UP').length})` },
                { key: 'DELIVERED', label: `Completed (${counts.delivered})` },
              ] as const).map((st) => (
                <button
                  key={st.key}
                  type="button"
                  onClick={() => setStageFilter(st.key)}
                  className={`shrink-0 rounded-full px-3.5 py-1.5 text-xs font-bold transition-all ${
                    stageFilter === st.key
                      ? 'bg-tomato text-white shadow-xs'
                      : 'border border-line bg-card text-ink-muted hover:text-ink'
                  }`}
                >
                  {st.label}
                </button>
              ))}
            </div>

            <div className="grid grid-cols-1 gap-4 md:grid-cols-2">
            {orders.filter((o) => stageFilter === 'ALL' || o.status === stageFilter).length === 0 ? (
              <p className="col-span-full rounded-3xl border border-dashed border-line bg-card p-10 text-center text-sm text-ink-muted">
                No orders in this kitchen stage right now.
              </p>
            ) : (
              orders.filter((o) => stageFilter === 'ALL' || o.status === stageFilter).map((order) => (
                <div key={order.id} className="flex flex-col justify-between rounded-2xl border border-line bg-card p-5 shadow-card">
                  <div>
                    <div className="flex items-center justify-between gap-2">
                      <div>
                        <span className="font-mono text-xs font-bold text-ink-muted">{order.order_number}</span>
                        <span className="ml-2 text-[10px] font-medium text-ink-muted">
                          {Math.max(0, Math.floor((Date.now() - new Date(order.created_at).getTime()) / 60000))}m ago
                        </span>
                      </div>
                      <div className="flex gap-1.5">
                        <StatusBadge status={order.payment_status} />
                        <StatusBadge status={order.status} />
                      </div>
                    </div>
                    <ul className="mt-3 space-y-1 text-sm text-ink">
                      {order.items.map((it) => (
                        <li key={it.id} className="flex justify-between">
                          <span>{it.quantity}× {it.item_name_snapshot}</span>
                          <span className="text-ink-muted">₹{it.line_total}</span>
                        </li>
                      ))}
                    </ul>
                    {order.special_instructions && (
                      <p className="mt-2 rounded-lg border border-amberwarn/30 bg-amberwarn/10 p-2 text-xs text-amberwarn">
                        Note: {order.special_instructions}
                      </p>
                    )}
                  </div>

                  <div className="mt-4 flex flex-wrap items-center justify-between gap-2 border-t border-line pt-3">
                    <span className="text-sm font-extrabold text-ink">₹{order.total}</span>
                    <div className="flex gap-2">
                      {order.status === 'PLACED' && (
                        <>
                          <button disabled={busyOrderId === order.id} onClick={() => updateStatus(order.id, 'CANCELLED', 'Rejected by restaurant')} className="inline-flex items-center gap-1 rounded-lg border border-crimson/40 bg-crimson/10 px-3 py-1.5 text-xs font-bold text-crimson disabled:opacity-40">
                            <X className="h-3.5 w-3.5" /> Reject
                          </button>
                          <button disabled={busyOrderId === order.id || order.payment_status !== 'SUCCEEDED'} onClick={() => updateStatus(order.id, 'ACCEPTED')} className="inline-flex items-center gap-1 rounded-full bg-forest px-3.5 py-1.5 text-xs font-extrabold text-white disabled:opacity-40">
                            <Check className="h-3.5 w-3.5" /> Accept
                          </button>
                        </>
                      )}
                      {order.status === 'ACCEPTED' && (
                        <button disabled={busyOrderId === order.id} onClick={() => updateStatus(order.id, 'READY')} className="btn-elastic cta-gradient rounded-lg px-4 py-1.5 text-xs font-bold text-white shadow-glow disabled:opacity-40">
                          {busyOrderId === order.id ? 'Updating...' : 'Mark READY → Dispatch'}
                        </button>
                      )}
                      {order.status === 'READY' && (
                        <div className="rounded-xl border border-forest-border bg-forest-soft px-3 py-1.5 text-[11px] font-bold text-forest">
                          {order.rider ? (
                            <>
                              Rider: <strong>{order.rider.full_name || 'Assigned Partner'}</strong>
                              {' '}({order.rider.vehicle_type}
                              {order.rider.vehicle_number ? ` • ${order.rider.vehicle_number}` : ''})
                            </>
                          ) : order.assigned_rider_id ? (
                            'Rider Assigned — Awaiting Pickup'
                          ) : (
                            'Dispatching nearest rider...'
                          )}
                        </div>
                      )}
                    </div>
                  </div>
                </div>
              ))
            )}
            </div>
          </div>
        ) : tab === 'analytics' ? (
          <div className="grid grid-cols-1 gap-6 lg:grid-cols-2">
            <div className="rounded-2xl border border-line bg-card p-6 shadow-card">
              <h3 className="mb-4 text-sm font-bold text-ink">Daily Paid Revenue (Last 30 Days)</h3>
              <div className="h-64 w-full">
                <ResponsiveContainer width="100%" height="100%">
                  <BarChart data={analytics?.daily || []}>
                    <CartesianGrid strokeDasharray="3 3" stroke="rgba(32,35,43,0.08)" />
                    <XAxis dataKey="date" tick={{ fontSize: 11, fill: '#A5A5B8' }} />
                    <YAxis tick={{ fontSize: 11, fill: '#A5A5B8' }} />
                    <Tooltip contentStyle={{ background: '#FFFFFF', border: '1px solid #E9E6E0', color: '#20232B' }} />
                    <Bar dataKey="revenue" fill="#075B43" radius={[8, 8, 0, 0]} />
                  </BarChart>
                </ResponsiveContainer>
              </div>
            </div>
            <div className="rounded-2xl border border-line bg-card p-6 shadow-card">
              <h3 className="mb-4 text-sm font-bold text-ink">Top-Selling Dishes</h3>
              <div className="space-y-2.5 text-xs">
                {(analytics?.top_items || []).length === 0 ? (
                  <p className="text-ink-muted">No sales data yet.</p>
                ) : (
                  (analytics?.top_items || []).map((t) => (
                    <div key={t.name} className="flex items-center justify-between rounded-xl border border-line bg-surface px-4 py-2.5">
                      <span className="font-semibold text-ink">{t.name}</span>
                      <span className="text-ink-muted">{t.quantity_sold} sold • <strong className="text-mint">₹{t.revenue.toFixed(0)}</strong></span>
                    </div>
                  ))
                )}
              </div>
            </div>
          </div>
        ) : (
          <div className="grid grid-cols-1 gap-6 lg:grid-cols-3">
            <div className="space-y-4">
              <form onSubmit={addCategory} className="space-y-2.5 rounded-2xl border border-line bg-card p-5 shadow-card">
                <h3 className="text-xs font-bold uppercase tracking-wider text-ink-muted">Add Menu Category</h3>
                <div className="flex gap-2">
                  <input value={newCategoryName} onChange={(e) => setNewCategoryName(e.target.value)} placeholder="e.g. Starters, Combos" className="dark-input flex-1 rounded-xl px-3 py-2 text-xs" />
                  <button type="submit" className="rounded-xl bg-elevated px-3 py-2 text-xs font-bold text-ink hover:text-tomato">Add</button>
                </div>
              </form>

              <form onSubmit={addMenuItem} className="h-fit space-y-3 rounded-2xl border border-line bg-card p-5 shadow-card">
                <h3 className="flex items-center gap-2 text-sm font-bold text-ink">
                  <Plus className="h-4 w-4 text-tomato" /> Add Menu Item
                </h3>
                <input required value={itemName} onChange={(e) => setItemName(e.target.value)} placeholder="Dish name" className="dark-input w-full rounded-xl px-3.5 py-2 text-sm" />
                <input required type="number" step="0.01" min="0" value={itemPrice} onChange={(e) => setItemPrice(e.target.value)} placeholder="Price (₹)" className="dark-input w-full rounded-xl px-3.5 py-2 text-sm" />
                <textarea rows={2} value={itemDesc} onChange={(e) => setItemDesc(e.target.value)} placeholder="Short description" className="dark-input w-full rounded-xl px-3.5 py-2 text-sm" />
                <input value={itemIngredients} onChange={(e) => setItemIngredients(e.target.value)} placeholder="Ingredients (optional, e.g. chicken, butter, cream)" className="dark-input w-full rounded-xl px-3.5 py-2 text-xs" />
                <div className="grid grid-cols-2 gap-2">
                  <input value={itemFlavorTags} onChange={(e) => setItemFlavorTags(e.target.value)} placeholder="Tags: buttery, creamy" className="dark-input w-full rounded-xl px-3 py-2 text-xs" />
                  <select value={itemSpice} onChange={(e) => setItemSpice(e.target.value)} className="dark-input w-full rounded-xl px-3 py-2 text-xs">
                    <option value="">Spice level</option>
                    <option value="mild">Mild</option>
                    <option value="medium">Medium</option>
                    <option value="spicy">Spicy</option>
                  </select>
                </div>
                <input value={itemStyle} onChange={(e) => setItemStyle(e.target.value)} placeholder="Style (e.g. gravy, tandoori, crispy)" className="dark-input w-full rounded-xl px-3.5 py-2 text-xs" />
                <label className="flex items-center gap-2 text-xs font-semibold text-ink-muted">
                  <input type="checkbox" checked={itemVeg} onChange={(e) => setItemVeg(e.target.checked)} className="accent-mint" />
                  Vegetarian dish
                </label>
                <button type="submit" className="btn-elastic cta-gradient w-full rounded-xl py-2.5 text-xs font-bold text-white shadow-glow">
                  Add Item
                </button>
              </form>
            </div>

            <div className="space-y-3 lg:col-span-2">
              {restaurant?.menu_items.map((item) => (
                <div key={item.id} className="flex flex-wrap items-center justify-between gap-4 rounded-2xl border border-line bg-card p-4">
                  {editingItemId === item.id ? (
                    <div className="flex flex-1 flex-wrap items-center gap-2">
                      <input value={editName} onChange={(e) => setEditName(e.target.value)} className="dark-input rounded-lg px-3 py-1.5 text-xs" />
                      <input type="number" step="0.01" value={editPrice} onChange={(e) => setEditPrice(e.target.value)} className="dark-input w-24 rounded-lg px-3 py-1.5 text-xs" />
                      <button onClick={() => saveEditItem(item.id)} className="rounded-full bg-forest px-3 py-1.5 text-xs font-bold text-white">Save</button>
                      <button onClick={() => setEditingItemId(null)} className="rounded-lg border border-white/10 px-2.5 py-1.5 text-xs text-ink-muted">Cancel</button>
                    </div>
                  ) : (
                    <div>
                      <h4 className="font-bold text-ink">{item.name}</h4>
                      <p className="text-xs text-ink-muted">₹{item.price} • {item.is_veg ? 'Veg' : 'Non-Veg'}</p>
                    </div>
                  )}
                  <div className="flex items-center gap-2">
                    <button
                      onClick={() => {
                        setEditingItemId(item.id);
                        setEditName(item.name);
                        setEditPrice(String(item.price));
                      }}
                      className="rounded-lg p-1.5 text-ink-muted hover:bg-elevated hover:text-ink"
                      title="Edit dish"
                    >
                      <Pencil className="h-3.5 w-3.5" />
                    </button>
                    <button
                      onClick={() => toggleItemAvail(item.id, item.is_available)}
                      className={`rounded-lg px-3 py-1.5 text-xs font-bold ${
                        item.is_available ? 'bg-mint/15 text-mint' : 'bg-elevated text-ink-muted'
                      }`}
                    >
                      {item.is_available ? 'In Stock' : 'Paused'}
                    </button>
                    <button onClick={() => deleteItem(item.id)} className="rounded-lg p-1.5 text-ink-muted hover:bg-crimson/15 hover:text-crimson">
                      <Trash2 className="h-4 w-4" />
                    </button>
                  </div>
                </div>
              ))}
            </div>
          </div>
        )}
      </div>
    </DashboardLayout>
  );
};
