import React, { useState } from 'react';
import { Link, useNavigate } from 'react-router-dom';
import { Loader2, Minus, Plus, ShieldCheck, ShoppingBag, Trash2 } from 'lucide-react';
import { DashboardLayout } from '../../layouts/DashboardLayout';
import { EmptyState } from '../../components/ui/Primitives';
import { FoodImage } from '../../components/common/FoodMedia';
import { DemoPaymentModal } from '../../components/payments/DemoPaymentModal';
import { useCartStore } from '../../store/useCartStore';
import { useAuthStore } from '../../store/useAuthStore';
import { api, extractApiError } from '../../services/api';
import type { Order } from '../../types';

export const CartPage: React.FC = () => {
  const { restaurantName, deliveryFee, entries, updateQty, removeItem, clearCart, subtotal } =
    useCartStore();
  const sub = subtotal();
  const tax = sub * 0.05;
  const total = sub + deliveryFee + tax;

  return (
    <DashboardLayout title="Your Cart">
      {entries.length === 0 ? (
        <EmptyState
          icon={<ShoppingBag className="h-7 w-7" />}
          title="Your cart is empty"
          description="Explore nearby restaurants and add delicious dishes to place your order."
          action={
            <Link
              to="/customer/restaurants"
              className="btn-elastic cta-gradient rounded-full px-6 py-2.5 text-sm font-extrabold text-white shadow-glow"
            >
              Browse Restaurants
            </Link>
          }
        />
      ) : (
        <div className="grid grid-cols-1 gap-6 lg:grid-cols-3">
          <div className="space-y-3 lg:col-span-2">
            <div className="flex items-center justify-between">
              <h2 className="text-lg font-extrabold text-forest-dark">From {restaurantName}</h2>
              <button onClick={clearCart} className="text-xs font-bold text-crimson hover:underline">
                Clear Cart
              </button>
            </div>
            {entries.map(({ item, quantity }) => (
              <div
                key={item.id}
                className="flex flex-wrap items-center justify-between gap-4 rounded-3xl border border-line bg-white p-4 shadow-card"
              >
                <div className="flex items-center gap-3.5">
                  <div className="h-16 w-16 shrink-0 overflow-hidden rounded-2xl border border-line bg-cream">
                    <FoodImage src={item.image_url} alt={item.name} className="h-full w-full object-cover" />
                  </div>
                  <div>
                    <h3 className="font-extrabold text-forest-dark">{item.name}</h3>
                    <p className="text-xs font-semibold text-ink-muted">₹{item.price} each</p>
                  </div>
                </div>
                <div className="flex items-center gap-3">
                  <div className="flex items-center gap-2 rounded-full border border-line bg-cream px-2 py-1">
                    <button onClick={() => updateQty(item.id, quantity - 1)} className="p-1 text-forest-dark">
                      <Minus className="h-3.5 w-3.5" />
                    </button>
                    <span className="min-w-[20px] text-center text-sm font-extrabold text-forest-dark">{quantity}</span>
                    <button onClick={() => updateQty(item.id, quantity + 1)} className="p-1 text-forest-dark">
                      <Plus className="h-3.5 w-3.5" />
                    </button>
                  </div>
                  <span className="w-20 text-right font-extrabold text-forest-dark">
                    ₹{(parseFloat(item.price) * quantity).toFixed(2)}
                  </span>
                  <button
                    onClick={() => removeItem(item.id)}
                    className="rounded-lg p-1.5 text-ink-muted hover:text-crimson"
                    aria-label="Remove item"
                  >
                    <Trash2 className="h-4 w-4" />
                  </button>
                </div>
              </div>
            ))}
          </div>

          <div className="h-fit rounded-3xl border border-line bg-white p-6 shadow-card">
            <h3 className="text-base font-extrabold text-forest-dark">Order Summary</h3>
            <div className="mt-4 space-y-2.5 text-sm">
              <div className="flex justify-between text-ink-muted">
                <span>Subtotal</span>
                <span className="font-semibold text-ink">₹{sub.toFixed(2)}</span>
              </div>
              <div className="flex justify-between text-ink-muted">
                <span>Est. Delivery Fee</span>
                <span className="font-semibold text-ink">₹{deliveryFee.toFixed(2)}</span>
              </div>
              <div className="flex justify-between text-ink-muted">
                <span>Tax (5% GST)</span>
                <span className="font-semibold text-ink">₹{tax.toFixed(2)}</span>
              </div>
              <div className="flex justify-between border-t border-line pt-3 text-base font-extrabold">
                <span className="text-forest-dark">Estimated Total</span>
                <span className="text-tomato">₹{total.toFixed(2)}</span>
              </div>
            </div>
            <p className="mt-3 text-[11px] text-ink-muted">
              Final total including any active surge multiplier is recalculated authoritatively by the backend.
            </p>
            <Link
              to="/customer/checkout"
              className="btn-elastic cta-gradient mt-5 flex w-full items-center justify-center rounded-full py-3.5 text-sm font-extrabold text-white shadow-glow"
            >
              Proceed to Checkout →
            </Link>
          </div>
        </div>
      )}
    </DashboardLayout>
  );
};

export const CheckoutPage: React.FC = () => {
  const navigate = useNavigate();
  const { user } = useAuthStore();
  const { restaurantId, restaurantName, deliveryFee, entries, subtotal, clearCart } = useCartStore();
  const [address, setAddress] = useState(user?.default_address || 'Dakbunglow Chauraha, Patna');
  const [lat, setLat] = useState(String(user?.default_lat ?? 25.609));
  const [lng, setLng] = useState(String(user?.default_lng ?? 85.138));
  const [instructions, setInstructions] = useState('');
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [createdOrder, setCreatedOrder] = useState<Order | null>(null);
  const [payModalOpen, setPayModalOpen] = useState(false);

  const sub = subtotal();
  const tax = sub * 0.05;
  const estTotal = sub + deliveryFee + tax;

  const handlePlaceAndPay = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!restaurantId || entries.length === 0) return;

    if (createdOrder) {
      setPayModalOpen(true);
      return;
    }

    setLoading(true);
    setError(null);
    try {
      const idemKey = `ui-${crypto.randomUUID()}`;
      const orderRes = await api.post<Order>(
        '/api/orders',
        {
          restaurant_id: restaurantId,
          items: entries.map((entry) => ({
            menu_item_id: entry.item.id,
            quantity: entry.quantity,
          })),
          delivery_address: address,
          delivery_lat: parseFloat(lat),
          delivery_lng: parseFloat(lng),
          special_instructions: instructions || undefined,
        },
        { headers: { 'Idempotency-Key': idemKey } }
      );
      setCreatedOrder(orderRes.data);
      setPayModalOpen(true);
    } catch (err) {
      setError(extractApiError(err));
    } finally {
      setLoading(false);
    }
  };

  if (entries.length === 0 && !createdOrder) {
    return (
      <DashboardLayout title="Checkout">
        <EmptyState
          icon={<ShoppingBag className="h-7 w-7" />}
          title="Nothing to checkout"
          description="Add dishes to your cart first."
          action={<Link to="/customer/restaurants" className="text-sm font-bold text-tomato">Browse Restaurants</Link>}
        />
      </DashboardLayout>
    );
  }

  const displayTotal = createdOrder ? createdOrder.total : estTotal.toFixed(2);

  return (
    <DashboardLayout title="Checkout & Demo Payment">
      <div className="grid grid-cols-1 gap-6 lg:grid-cols-3">
        <div className="rounded-3xl border border-line bg-white p-7 shadow-card lg:col-span-2">
          <div className="mb-4 inline-flex items-center gap-1.5 rounded-full border border-[#F0D97F] bg-sunshine-soft px-3.5 py-1 text-[10px] font-extrabold uppercase tracking-wider text-[#8C6200]">
            <ShieldCheck className="h-3.5 w-3.5" /> DEMO / SIMULATED CHECKOUT — No real card or UPI needed
          </div>
          <h2 className="text-xl font-extrabold text-forest-dark">Delivery Details</h2>
          {error && (
            <div className="mt-4 rounded-xl border border-[#F6C5C5] bg-[#FDECEC] px-4 py-3 text-xs font-semibold text-crimson">
              {error}
            </div>
          )}

          <form onSubmit={handlePlaceAndPay} className="mt-5 space-y-4">
            <div>
              <label className="mb-1 block text-xs font-bold text-forest-dark">Delivery Address</label>
              <input
                required
                disabled={!!createdOrder}
                value={address}
                onChange={(e) => setAddress(e.target.value)}
                className="dark-input w-full rounded-xl px-4 py-2.5 text-sm disabled:opacity-60"
              />
            </div>
            <div className="grid grid-cols-2 gap-3">
              <div>
                <label className="mb-1 block text-xs font-bold text-forest-dark">Latitude</label>
                <input
                  required
                  disabled={!!createdOrder}
                  type="number"
                  step="any"
                  value={lat}
                  onChange={(e) => setLat(e.target.value)}
                  className="dark-input w-full rounded-xl px-3.5 py-2.5 text-sm disabled:opacity-60"
                />
              </div>
              <div>
                <label className="mb-1 block text-xs font-bold text-forest-dark">Longitude</label>
                <input
                  required
                  disabled={!!createdOrder}
                  type="number"
                  step="any"
                  value={lng}
                  onChange={(e) => setLng(e.target.value)}
                  className="dark-input w-full rounded-xl px-3.5 py-2.5 text-sm disabled:opacity-60"
                />
              </div>
            </div>
            <div>
              <label className="mb-1 block text-xs font-bold text-forest-dark">Special Instructions (Optional)</label>
              <textarea
                rows={2}
                disabled={!!createdOrder}
                value={instructions}
                onChange={(e) => setInstructions(e.target.value)}
                placeholder="Ring the bell, leave at gate, extra spicy..."
                className="dark-input w-full rounded-xl px-4 py-2.5 text-sm disabled:opacity-60"
              />
            </div>

            <button
              type="submit"
              disabled={loading}
              className="btn-elastic cta-gradient flex w-full items-center justify-center gap-2 rounded-full py-4 text-sm font-extrabold text-white shadow-glow disabled:opacity-60"
            >
              {loading ? <Loader2 className="h-4 w-4 animate-spin" /> : `PAY ₹${displayTotal} NOW`}
            </button>
          </form>
        </div>

        <div className="h-fit rounded-3xl border border-line bg-white p-6 shadow-card">
          <p className="text-[11px] font-extrabold uppercase tracking-wider text-forest">
            {createdOrder ? createdOrder.restaurant_name : restaurantName}
          </p>
          <h3 className="mt-0.5 text-base font-extrabold text-forest-dark">Order Breakdown</h3>
          <div className="mt-4 space-y-2 border-b border-line pb-4 text-xs">
            {(createdOrder
              ? createdOrder.items.map((i) => ({ id: i.id, name: i.item_name_snapshot, qty: i.quantity, total: i.line_total }))
              : entries.map((e) => ({ id: e.item.id, name: e.item.name, qty: e.quantity, total: (parseFloat(e.item.price) * e.quantity).toFixed(2) }))
            ).map((row) => (
              <div key={row.id} className="flex justify-between text-ink">
                <span>{row.qty} × {row.name}</span>
                <span className="font-bold">₹{row.total}</span>
              </div>
            ))}
          </div>
          <div className="mt-4 space-y-2 text-xs">
            <div className="flex justify-between text-ink-muted">
              <span>Subtotal</span>
              <span className="font-semibold text-ink">₹{createdOrder ? createdOrder.subtotal : sub.toFixed(2)}</span>
            </div>
            <div className="flex justify-between text-ink-muted">
              <span>Delivery Fee</span>
              <span className="font-semibold text-ink">₹{createdOrder ? createdOrder.delivery_fee : deliveryFee.toFixed(2)}</span>
            </div>
            <div className="flex justify-between text-ink-muted">
              <span>Tax (5% GST)</span>
              <span className="font-semibold text-ink">₹{createdOrder ? createdOrder.tax : tax.toFixed(2)}</span>
            </div>
            <div className="flex justify-between border-t border-line pt-3 text-base font-extrabold">
              <span className="text-forest-dark">Total Payable</span>
              <span className="text-tomato">₹{displayTotal}</span>
            </div>
          </div>
          <p className="mt-3 text-[11px] text-ink-muted">
            Supports Demo UPI, Demo Card, and Demo COD inside the payment modal with failure &amp; retry simulation.
          </p>
        </div>
      </div>

      {createdOrder && (
        <DemoPaymentModal
          open={payModalOpen}
          onClose={() => setPayModalOpen(false)}
          orderId={createdOrder.id}
          orderNumber={createdOrder.order_number}
          amount={createdOrder.total}
          onSuccess={() => {
            clearCart();
            navigate(`/customer/orders/${createdOrder.id}/track`);
          }}
        />
      )}
    </DashboardLayout>
  );
};
