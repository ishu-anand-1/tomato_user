import React, { useState } from 'react';
import { Link, useNavigate, useParams } from 'react-router-dom';
import { useQuery } from '@tanstack/react-query';
import {
  ArrowLeft,
  Bike,
  Bot,
  Clock,
  CreditCard,
  MapPin,
  Package,
  Radio,
  Route,
  XCircle,
} from 'lucide-react';
import { DashboardLayout } from '../../layouts/DashboardLayout';
import { EmptyState, SkeletonCard, StatusBadge } from '../../components/ui/Primitives';
import { LiveTrackingMap } from '../../components/map/LiveTrackingMap';
import { DemoPaymentModal } from '../../components/payments/DemoPaymentModal';
import { useOrderWebSocket, type TrackingRiderInfo } from '../../hooks/useOrderWebSocket';
import { useAuthStore } from '../../store/useAuthStore';
import { api, extractApiError } from '../../services/api';
import type { Order } from '../../types';

export const CustomerOrdersPage: React.FC = () => {
  const { data: orders = [], isLoading } = useQuery<Order[]>({
    queryKey: ['my-orders'],
    queryFn: async () => (await api.get('/api/orders?limit=50')).data,
    refetchInterval: 10000,
  });

  return (
    <DashboardLayout title="My Orders">
      {isLoading ? (
        <div className="space-y-4">
          <SkeletonCard className="h-24" />
          <SkeletonCard className="h-24" />
        </div>
      ) : orders.length === 0 ? (
        <EmptyState
          icon={<Package className="h-7 w-7" />}
          title="No orders yet"
          description="Place your first order to track live deliveries here."
          action={<Link to="/customer/restaurants" className="btn-elastic cta-gradient rounded-xl px-5 py-2.5 text-sm font-bold text-white shadow-glow">Order Food</Link>}
        />
      ) : (
        <div className="space-y-4">
          {orders.map((o) => (
            <div
              key={o.id}
              className="flex flex-col justify-between gap-4 rounded-2xl border border-line bg-card p-5 shadow-card sm:flex-row sm:items-center"
            >
              <div>
                <div className="flex flex-wrap items-center gap-2">
                  <span className="font-mono text-xs font-semibold text-ink-muted">{o.order_number}</span>
                  <StatusBadge status={o.status} />
                  <StatusBadge status={o.payment_status} />
                </div>
                <h3 className="mt-1.5 text-base font-bold text-ink">{o.restaurant_name || 'Restaurant'}</h3>
                <p className="mt-0.5 text-xs text-ink-muted">
                  {o.items.length} item(s) • ₹{o.total} • {new Date(o.created_at).toLocaleString()}
                </p>
              </div>
              <div className="flex flex-wrap gap-2">
                <Link to={`/customer/orders/${o.id}`} className="rounded-xl border border-line bg-elevated px-3.5 py-2 text-xs font-semibold text-ink hover:border-tomato/50">
                  View Details
                </Link>
                <Link to={`/customer/orders/${o.id}/track`} className="cta-gradient inline-flex items-center gap-1.5 rounded-xl px-3.5 py-2 text-xs font-semibold text-white">
                  <MapPin className="h-3.5 w-3.5" /> Track Live
                </Link>
              </div>
            </div>
          ))}
        </div>
      )}
    </DashboardLayout>
  );
};

export const CustomerOrderDetailPage: React.FC = () => {
  const { id } = useParams();
  const navigate = useNavigate();
  const [actionError, setActionError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const [payModalOpen, setPayModalOpen] = useState(false);
  const [restRating, setRestRating] = useState(5);
  const [riderRating, setRiderRating] = useState(5);
  const [reviewComment, setReviewComment] = useState('');
  const [reviewMsg, setReviewMsg] = useState<string | null>(null);

  const { data: order, isLoading, refetch } = useQuery<Order>({
    queryKey: ['order', id],
    queryFn: async () => (await api.get(`/api/orders/${id}`)).data,
    enabled: !!id,
    refetchInterval: 8000,
  });

  const { data: existingReview, refetch: refetchReview } = useQuery<{
    id: string;
    restaurant_rating: number;
    rider_rating: number | null;
    comment: string | null;
  } | null>({
    queryKey: ['order-review', id],
    queryFn: async () => (await api.get(`/api/orders/${id}/review`)).data,
    enabled: !!id && order?.status === 'DELIVERED',
  });

  const submitReview = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!order) return;
    setActionError(null);
    setReviewMsg(null);
    try {
      await api.post(`/api/orders/${order.id}/review`, {
        restaurant_rating: restRating,
        rider_rating: order.assigned_rider_id ? riderRating : null,
        comment: reviewComment.trim() || null,
      });
      setReviewMsg('Thank you! Your rating has been saved.');
      await refetchReview();
    } catch (err) {
      setActionError(extractApiError(err));
    }
  };

  const handleCancel = async () => {
    if (!order) return;
    setBusy(true);
    setActionError(null);
    try {
      await api.post(`/api/orders/${order.id}/status`, {
        status: 'CANCELLED',
        note: 'Cancelled by customer',
      });
      await refetch();
    } catch (err) {
      setActionError(extractApiError(err));
    } finally {
      setBusy(false);
    }
  };

  return (
    <DashboardLayout title={`Order ${order?.order_number || ''}`}>
      <Link to="/customer/orders" className="mb-4 inline-flex items-center gap-1.5 text-xs font-semibold text-ink-muted hover:text-tomato">
        <ArrowLeft className="h-3.5 w-3.5" /> Back to Orders
      </Link>

      {isLoading || !order ? (
        <SkeletonCard className="h-80" />
      ) : (
        <div className="grid grid-cols-1 gap-6 lg:grid-cols-3">
          <div className="space-y-6 lg:col-span-2">
            <div className="rounded-3xl border border-line bg-card p-6 shadow-card">
              <div className="flex flex-wrap items-center justify-between gap-3">
                <div>
                  <p className="font-mono text-xs text-ink-muted">{order.order_number}</p>
                  <h2 className="text-xl font-extrabold text-ink">{order.restaurant_name}</h2>
                </div>
                <div className="flex gap-2">
                  <StatusBadge status={order.status} />
                  <StatusBadge status={order.payment_status} />
                </div>
              </div>

              {actionError && (
                <p className="mt-4 rounded-xl border border-[#F7C6C6] bg-[#FDECEC] p-3 text-xs text-crimson">{actionError}</p>
              )}

              <div className="mt-5 flex flex-wrap gap-3">
                {order.payment_status !== 'SUCCEEDED' && order.status === 'PLACED' && (
                  <button
                    onClick={() => setPayModalOpen(true)}
                    className="btn-elastic cta-gradient inline-flex items-center gap-1.5 rounded-xl px-5 py-2.5 text-xs font-extrabold text-white shadow-glow"
                  >
                    <CreditCard className="h-3.5 w-3.5" /> PAY ₹{order.total} NOW (Demo)
                  </button>
                )}
                <Link to={`/customer/orders/${order.id}/track`} className="inline-flex items-center gap-1.5 rounded-xl border border-line bg-elevated px-4 py-2 text-xs font-bold text-ink hover:border-tomato/50">
                  <MapPin className="h-3.5 w-3.5 text-tomato" /> Track Live
                </Link>
                {order.status === 'PLACED' && (
                  <button disabled={busy} onClick={handleCancel} className="inline-flex items-center gap-1.5 rounded-xl border border-crimson/40 bg-crimson/10 px-4 py-2 text-xs font-bold text-crimson hover:bg-crimson/20">
                    <XCircle className="h-3.5 w-3.5" /> Cancel Order
                  </button>
                )}
                <Link to={`/support?orderId=${order.id}`} className="inline-flex items-center gap-1.5 rounded-xl border border-line bg-elevated px-4 py-2 text-xs font-bold text-ink hover:border-tomato/50">
                  <Bot className="h-3.5 w-3.5 text-tomato-orange" /> Ask AI About Order
                </Link>
              </div>

              <div className="mt-6 border-t border-line pt-5">
                <h3 className="text-sm font-bold text-ink">Items</h3>
                <div className="mt-3 space-y-2 text-sm">
                  {order.items.map((item) => (
                    <div key={item.id} className="flex justify-between text-ink">
                      <span>{item.quantity} × {item.item_name_snapshot}</span>
                      <span className="font-semibold">₹{item.line_total}</span>
                    </div>
                  ))}
                  <div className="flex justify-between border-t border-line pt-2 text-xs text-ink-muted">
                    <span>Delivery Fee (surge {order.surge_multiplier}×)</span>
                    <span>₹{order.delivery_fee}</span>
                  </div>
                  <div className="flex justify-between text-xs text-ink-muted">
                    <span>Tax</span>
                    <span>₹{order.tax}</span>
                  </div>
                  <div className="flex justify-between pt-1 text-base font-extrabold">
                    <span className="text-ink">Total</span>
                    <span className="text-tomato-orange">₹{order.total}</span>
                  </div>
                </div>
              </div>

              {order.status === 'DELIVERED' && (
                <div className="mt-6 border-t border-line pt-5">
                  <h3 className="text-sm font-bold text-ink">Rate Your Delivery</h3>
                  {existingReview ? (
                    <div className="mt-3 rounded-xl border border-mint/25 bg-mint/10 p-3.5 text-xs text-ink">
                      <p className="font-bold text-mint">
                        Restaurant: {existingReview.restaurant_rating}/5
                        {existingReview.rider_rating ? ` • Rider: ${existingReview.rider_rating}/5` : ''}
                      </p>
                      {existingReview.comment && <p className="mt-1 text-ink-muted">{existingReview.comment}</p>}
                    </div>
                  ) : (
                    <form onSubmit={submitReview} className="mt-3 space-y-3 text-xs">
                      {reviewMsg && <p className="rounded-lg bg-mint/15 px-3 py-2 text-mint">{reviewMsg}</p>}
                      <div className="grid grid-cols-1 gap-3 sm:grid-cols-2">
                        <label className="block">
                          <span className="mb-1 block text-ink-muted">Restaurant Rating (1–5)</span>
                          <select value={restRating} onChange={(e) => setRestRating(Number(e.target.value))} className="dark-input w-full rounded-xl px-3 py-2">
                            {[5, 4, 3, 2, 1].map((n) => <option key={n} value={n}>{n} ★</option>)}
                          </select>
                        </label>
                        {order.assigned_rider_id && (
                          <label className="block">
                            <span className="mb-1 block text-ink-muted">Rider Rating (1–5)</span>
                            <select value={riderRating} onChange={(e) => setRiderRating(Number(e.target.value))} className="dark-input w-full rounded-xl px-3 py-2">
                              {[5, 4, 3, 2, 1].map((n) => <option key={n} value={n}>{n} ★</option>)}
                            </select>
                          </label>
                        )}
                      </div>
                      <textarea
                        rows={2}
                        value={reviewComment}
                        onChange={(e) => setReviewComment(e.target.value)}
                        placeholder="Share feedback on food quality or delivery..."
                        className="dark-input w-full rounded-xl px-3.5 py-2"
                      />
                      <button type="submit" className="btn-elastic cta-gradient rounded-xl px-5 py-2 font-bold text-white shadow-glow">
                        Submit Rating
                      </button>
                    </form>
                  )}
                </div>
              )}
            </div>
          </div>

          <div className="rounded-3xl border border-line bg-card p-6 shadow-card">
            <h3 className="text-sm font-bold text-ink">Delivery Timeline</h3>
            <div className="mt-4 space-y-4 border-l-2 border-forest/30 pl-4">
              {order.events.map((ev) => (
                <div key={ev.id} className="relative">
                  <span className="absolute -left-[21px] top-1 h-2.5 w-2.5 rounded-full bg-forest" />
                  <p className="text-xs font-bold text-forest-dark">{ev.event_type.replace(/_/g, ' ')}</p>
                  {ev.note && <p className="text-[11px] text-ink-muted">{ev.note}</p>}
                  <p className="text-[10px] text-ink-muted/70">
                    {new Date(ev.created_at).toLocaleTimeString()} • {ev.actor_role}
                  </p>
                </div>
              ))}
            </div>
          </div>

          <DemoPaymentModal
            open={payModalOpen}
            onClose={() => setPayModalOpen(false)}
            orderId={order.id}
            orderNumber={order.order_number}
            amount={order.total}
            onSuccess={() => {
              refetch();
              navigate(`/customer/orders/${order.id}/track`);
            }}
          />
        </div>
      )}
    </DashboardLayout>
  );
};

export const CustomerOrderTrackPage: React.FC = () => {
  const { id } = useParams();
  const [payModalOpen, setPayModalOpen] = useState(false);

  const { data: order, refetch: refetchOrder } = useQuery<Order>({
    queryKey: ['order', id],
    queryFn: async () => (await api.get(`/api/orders/${id}`)).data,
    enabled: !!id,
    refetchInterval: 6000,
  });

  const { data: routeData } = useQuery<{
    provider: string;
    is_road_route: boolean;
    label: string;
    distance_km: number;
    duration_minutes?: number;
    geometry: Array<[number, number]>;
  }>({
    queryKey: ['order-route', id],
    queryFn: async () => (await api.get(`/api/orders/${id}/route`)).data,
    enabled: !!id,
    staleTime: 120000,
  });

  const { connected, reconnecting, tracking, lastUpdated, eventsLog } = useOrderWebSocket(id);

  const liveStatus = tracking?.status || order?.status || 'PLACED';
  const livePayment = tracking?.payment_status || order?.payment_status || 'PENDING';
  const livePickup =
    tracking?.pickup ||
    (order ? { lat: order.pickup_lat, lng: order.pickup_lng, address: order.pickup_address } : null);
  const liveDelivery =
    tracking?.delivery ||
    (order ? { lat: order.delivery_lat, lng: order.delivery_lng, address: order.delivery_address } : null);

  const activeRiderObj: TrackingRiderInfo | null = tracking?.rider
    ? tracking.rider
    : order?.rider
    ? {
        id: order.rider.id,
        full_name: order.rider.full_name,
        lat: order.rider.current_lat,
        lng: order.rider.current_lng,
        heading: 0,
        vehicle_type: order.rider.vehicle_type,
        vehicle_number: order.rider.vehicle_number,
        last_seen_at: null,
        is_demo_simulation: tracking?.is_demo_simulation,
      }
    : null;
  const liveRiderPin =
    activeRiderObj && activeRiderObj.lat != null && activeRiderObj.lng != null
      ? {
          lat: activeRiderObj.lat,
          lng: activeRiderObj.lng,
          heading: activeRiderObj.heading ?? 0,
          label: `${activeRiderObj.full_name || 'Delivery Rider'} (${activeRiderObj.vehicle_type || 'BIKE'})`,
        }
      : null;

  const activeGeometry = tracking?.route?.geometry || routeData?.geometry || null;
  const routeLabel = tracking?.route?.label || routeData?.label || null;
  const remainingKm = tracking?.distance_km ?? routeData?.distance_km ?? null;

  // Stage-accurate ETA display (never shows stale PLACED message once order progresses)
  const displayEtaMinutes: number | null = (() => {
    if (tracking?.eta_minutes != null) return tracking.eta_minutes;
    if (liveStatus === 'DELIVERED') return 0;
    if (liveStatus === 'CANCELLED' || liveStatus === 'PLACED') return null;
    if (routeData?.duration_minutes != null) {
      if (liveStatus === 'ACCEPTED') {
        return (order?.estimated_prep_minutes || 15) + routeData.duration_minutes;
      }
      if (liveStatus === 'READY') {
        return 5 + routeData.duration_minutes;
      }
      if (liveStatus === 'PICKED_UP') {
        return routeData.duration_minutes;
      }
    }
    return null;
  })();

  const displayEtaNote: string = (() => {
    const rawNote = tracking?.eta_note;
    const isStalePlacedNote =
      liveStatus !== 'PLACED' && tracking?.eta_status === 'UNAVAILABLE_PENDING_CONFIRMATION';
    if (rawNote && !isStalePlacedNote) return rawNote;
    if (liveStatus === 'DELIVERED') return 'Order has been delivered.';
    if (liveStatus === 'CANCELLED') return 'Order was cancelled.';
    if (liveStatus === 'PLACED') {
      return 'ETA will be available once payment is confirmed and the restaurant accepts the order.';
    }
    if (liveStatus === 'ACCEPTED') {
      return 'Approximate estimate from restaurant preparation time and delivery route.';
    }
    if (liveStatus === 'READY') {
      return activeRiderObj
        ? 'Rider assigned and heading to pickup. Live GPS ETA updates every few seconds.'
        : 'Awaiting rider assignment; includes a 5-minute dispatch estimate.';
    }
    return 'ETA will be available when rider location is available.';
  })();

  // Honest distinct Tracking State
  const trackingState =
    liveStatus === 'DELIVERED' || liveStatus === 'CANCELLED'
      ? 'COMPLETED'
      : reconnecting && !connected
      ? 'RECONNECTING'
      : liveRiderPin
      ? 'LIVE'
      : activeRiderObj
      ? 'WAITING FOR GPS'
      : livePayment === 'SUCCEEDED'
      ? 'WAITING FOR RIDER'
      : 'NOT STARTED';

  const dispatchState =
    activeRiderObj
      ? 'RIDER ASSIGNED'
      : liveStatus === 'READY'
      ? tracking?.dispatch_status === 'OFFER_SENT'
        ? 'OFFER SENT'
        : 'SEARCHING'
      : 'NOT STARTED';

  const steps = ['PLACED', 'ACCEPTED', 'READY', 'PICKED_UP', 'DELIVERED'];
  const currentIdx = steps.indexOf(liveStatus);

  return (
    <DashboardLayout title="Live Order Tracking">
      <div className="mb-4 flex flex-wrap items-center justify-between gap-2">
        <div className="flex flex-wrap items-center gap-3">
          <Link to={`/customer/orders/${id}`} className="inline-flex items-center gap-1.5 text-xs font-semibold text-ink-muted hover:text-tomato">
            <ArrowLeft className="h-3.5 w-3.5" /> Order Details
          </Link>
          {order && (
            <span className="font-mono text-xs text-ink-muted">
              {order.order_number} • <strong className="text-ink">{order.restaurant_name}</strong>
            </span>
          )}
        </div>

        <div className="flex flex-wrap items-center gap-2">
          {(tracking?.is_demo_simulation || activeRiderObj?.is_demo_simulation) && (
            <span className="rounded-full border border-amberwarn/35 bg-amberwarn/10 px-2.5 py-1 text-[10px] font-bold uppercase tracking-wider text-amberwarn">
              Demo GPS Simulation Active
            </span>
          )}
          <span
            className={`inline-flex items-center gap-1.5 rounded-full border px-3 py-1 text-xs font-bold ${
              connected
                ? 'border-mint/30 bg-mint/10 text-mint'
                : 'border-amberwarn/30 bg-amberwarn/10 text-amberwarn'
            }`}
          >
            <Radio className={`h-3.5 w-3.5 ${connected ? 'animate-pulse' : ''}`} />
            {connected ? 'WebSocket Connected' : 'Reconnecting...'}
          </span>
        </div>
      </div>

      {/* Prominent Pay CTA if order is still unpaid */}
      {order && livePayment !== 'SUCCEEDED' && liveStatus === 'PLACED' && (
        <div className="mb-5 flex flex-col items-start justify-between gap-4 rounded-2xl border border-tomato/40 bg-tomato/10 p-4 sm:flex-row sm:items-center">
          <div>
            <p className="text-sm font-bold text-ink">Payment pending for {order.order_number}</p>
            <p className="text-xs text-ink-muted">
              Complete the simulated demo payment to trigger restaurant acceptance, dispatch & live bike tracking.
            </p>
          </div>
          <button
            onClick={() => setPayModalOpen(true)}
            className="btn-elastic cta-gradient inline-flex shrink-0 items-center gap-2 rounded-xl px-5 py-2.5 text-xs font-extrabold text-white shadow-glow"
          >
            <CreditCard className="h-4 w-4" /> PAY ₹{order.total} NOW
          </button>
        </div>
      )}

      {/* Distinct Multi-State Status Bar */}
      <div className="mb-5 grid grid-cols-2 gap-3 sm:grid-cols-4">
        {[
          { label: 'Payment', value: livePayment === 'SUCCEEDED' ? 'PAID' : livePayment === 'PENDING' ? 'NOT PAID' : livePayment },
          { label: 'Order', value: liveStatus },
          { label: 'Dispatch', value: dispatchState },
          { label: 'Tracking', value: trackingState },
        ].map((item) => (
          <div key={item.label} className="rounded-2xl border border-line bg-card px-4 py-3">
            <p className="text-[10px] font-bold uppercase tracking-wider text-ink-muted">{item.label}</p>
            <p className="mt-0.5 text-xs font-extrabold text-ink">{item.value}</p>
          </div>
        ))}
      </div>

      {tracking?.status_message && (
        <div className="mb-5 flex items-center gap-2.5 rounded-2xl border border-line bg-elevated px-4 py-3 text-sm font-medium text-ink">
          <span className="h-2 w-2 animate-pulse rounded-full bg-mint" />
          {tracking.status_message}
        </div>
      )}

      <div className="grid grid-cols-1 gap-6 lg:grid-cols-3">
        {/* Map Column */}
        <div className="space-y-3 lg:col-span-2">
          <LiveTrackingMap
            pickup={livePickup ? { lat: livePickup.lat, lng: livePickup.lng, label: order?.restaurant_name || 'Pickup' } : null}
            delivery={liveDelivery ? { lat: liveDelivery.lat, lng: liveDelivery.lng, label: 'Delivery Address' } : null}
            rider={liveRiderPin}
            routeGeometry={activeGeometry}
            heightClass="h-[460px]"
          />
          {routeLabel && (
            <div className="flex flex-wrap items-center justify-between gap-2 text-[11px] text-ink-muted">
              <span className="inline-flex items-center gap-1.5">
                <Route className="h-3.5 w-3.5 text-tomato-orange" /> {routeLabel}
              </span>
              {lastUpdated && (
                <span>Last event: {new Date(lastUpdated).toLocaleTimeString()}</span>
              )}
            </div>
          )}
        </div>

        {/* Right Info Stack */}
        <div className="space-y-4">
          {/* ETA Card */}
          <div className="rounded-3xl border border-line bg-card p-5 shadow-card">
            <div className="flex items-center justify-between">
              <span className="text-[11px] font-bold uppercase tracking-wider text-ink-muted">Estimated Arrival</span>
              <StatusBadge status={liveStatus} />
            </div>
            <div className="mt-4 flex items-center gap-3 rounded-2xl border border-line bg-surface p-4">
              <Clock className="h-8 w-8 shrink-0 text-tomato" />
              <div>
                <p className="text-2xl font-extrabold text-ink">
                  {displayEtaMinutes != null
                    ? liveStatus === 'DELIVERED'
                      ? 'Delivered'
                      : `~${displayEtaMinutes} min`
                    : liveStatus === 'CANCELLED'
                    ? 'Cancelled'
                    : 'Unavailable'}
                </p>
                {remainingKm != null && liveStatus !== 'DELIVERED' && liveStatus !== 'CANCELLED' && (
                  <p className="text-xs font-semibold text-tomato-orange">{remainingKm} km remaining</p>
                )}
                <p className="mt-0.5 text-[10px] leading-snug text-ink-muted">{displayEtaNote}</p>
              </div>
            </div>
          </div>

          {/* Rider Info Card */}
          <div className="rounded-3xl border border-line bg-card p-5 shadow-card">
            <h3 className="flex items-center gap-2 text-xs font-bold uppercase tracking-wider text-ink-muted">
              <Bike className="h-4 w-4 text-tomato" /> Delivery Partner
            </h3>
            {activeRiderObj ? (
              <div className="mt-3 space-y-1 text-xs">
                <p className="text-sm font-extrabold text-ink">
                  {activeRiderObj.full_name || 'Assigned Rider'}
                </p>
                <p className="text-ink-muted">
                  {activeRiderObj.vehicle_type || 'MOTORCYCLE'}
                  {activeRiderObj.vehicle_number ? ` • ${activeRiderObj.vehicle_number}` : ''}
                </p>
                {liveStatus === 'DELIVERED' ? (
                  <p className="text-[11px] text-mint">Delivery completed.</p>
                ) : activeRiderObj.last_seen_at ? (
                  Date.now() - new Date(activeRiderObj.last_seen_at).getTime() > 60000 ? (
                    <p className="text-[11px] font-semibold text-amberwarn">
                      Rider location is currently unavailable (last ping &gt;60s ago).
                    </p>
                  ) : (
                    <p className="text-[11px] text-mint">
                      Last GPS: {new Date(activeRiderObj.last_seen_at).toLocaleTimeString()}
                    </p>
                  )
                ) : (
                  <p className="text-[11px] text-amberwarn">
                    Rider location is currently unavailable.
                  </p>
                )}
              </div>
            ) : (
              <p className="mt-2 text-xs text-ink-muted">
                Waiting for rider assignment once the restaurant marks your food READY.
              </p>
            )}
          </div>

          {/* 5-Step Progress Timeline */}
          <div className="rounded-3xl border border-line bg-card p-5 shadow-card">
            <div className="space-y-2.5">
              {steps.map((s, idx) => (
                <div key={s} className="flex items-center gap-3 text-xs">
                  <span
                    className={`flex h-5 w-5 items-center justify-center rounded-full text-[10px] font-extrabold ${
                      idx <= currentIdx ? 'bg-forest text-white' : 'bg-cream text-ink-muted'
                    }`}
                  >
                    {idx + 1}
                  </span>
                  <span className={idx <= currentIdx ? 'font-bold text-ink' : 'text-ink-muted/60'}>
                    {s.replace(/_/g, ' ')}
                  </span>
                </div>
              ))}
            </div>

            {eventsLog.length > 0 && (
              <div className="mt-4 border-t border-line pt-3">
                <p className="mb-2 text-[10px] font-bold uppercase tracking-wider text-ink-muted">Live Event Stream</p>
                <div className="max-h-28 space-y-1.5 overflow-y-auto text-[11px]">
                  {eventsLog.map((e, i) => (
                    <div key={i} className="flex justify-between gap-2 text-ink-muted">
                      <span className="truncate">{e.message}</span>
                      <span className="shrink-0 font-mono text-[10px]">
                        {new Date(e.timestamp).toLocaleTimeString()}
                      </span>
                    </div>
                  ))}
                </div>
              </div>
            )}

            <Link to={`/support?orderId=${id}`} className="btn-elastic mt-5 flex w-full items-center justify-center gap-2 rounded-xl border border-line bg-elevated py-2.5 text-xs font-bold text-ink hover:border-tomato/50">
              <Bot className="h-4 w-4 text-tomato-orange" /> Ask AI Where My Order Is
            </Link>
          </div>
        </div>
      </div>

      {order && (
        <DemoPaymentModal
          open={payModalOpen}
          onClose={() => setPayModalOpen(false)}
          orderId={order.id}
          orderNumber={order.order_number}
          amount={order.total}
          onSuccess={() => {
            refetchOrder();
          }}
        />
      )}
    </DashboardLayout>
  );
};

export const CustomerProfilePage: React.FC = () => {
  const { user, refreshProfile } = useAuthStore();
  const [fullName, setFullName] = useState(user?.full_name || '');
  const [phone, setPhone] = useState(user?.phone || '');
  const [address, setAddress] = useState(user?.default_address || '');
  const [msg, setMsg] = useState<string | null>(null);

  const save = async (e: React.FormEvent) => {
    e.preventDefault();
    await api.patch('/api/auth/me', {
      full_name: fullName,
      phone: phone || null,
      default_address: address || null,
    });
    await refreshProfile();
    setMsg('Profile updated successfully.');
  };

  return (
    <DashboardLayout title="My Profile">
      <div className="mx-auto max-w-xl rounded-3xl border border-line bg-card p-7 shadow-card">
        <h2 className="text-xl font-extrabold text-ink">Account Settings</h2>
        <p className="mt-1 text-xs text-ink-muted">{user?.email} • Role: {user?.role}</p>
        {msg && <p className="mt-4 rounded-xl border border-mint/30 bg-mint/10 p-3 text-xs font-semibold text-mint">{msg}</p>}
        <form onSubmit={save} className="mt-5 space-y-4">
          <div>
            <label className="mb-1 block text-xs font-semibold text-ink-muted">Full Name</label>
            <input value={fullName} onChange={(e) => setFullName(e.target.value)} className="dark-input w-full rounded-xl px-4 py-2.5 text-sm" />
          </div>
          <div>
            <label className="mb-1 block text-xs font-semibold text-ink-muted">Phone</label>
            <input value={phone} onChange={(e) => setPhone(e.target.value)} className="dark-input w-full rounded-xl px-4 py-2.5 text-sm" />
          </div>
          <div>
            <label className="mb-1 block text-xs font-semibold text-ink-muted">Default Address</label>
            <input value={address} onChange={(e) => setAddress(e.target.value)} className="dark-input w-full rounded-xl px-4 py-2.5 text-sm" />
          </div>
          <button type="submit" className="btn-elastic cta-gradient rounded-xl px-6 py-2.5 text-sm font-bold text-white shadow-glow">
            Save Changes
          </button>
        </form>
      </div>
    </DashboardLayout>
  );
};
