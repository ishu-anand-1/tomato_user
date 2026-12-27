import React, { useCallback, useEffect, useState } from 'react';
import { useQuery } from '@tanstack/react-query';
import { Bike, Check, Clock, Navigation, PackageCheck, Power, Radio, X } from 'lucide-react';
import { DashboardLayout } from '../../layouts/DashboardLayout';
import { StatusBadge } from '../../components/ui/Primitives';
import { LiveTrackingMap } from '../../components/map/LiveTrackingMap';
import { RoleAssistantPanel } from '../../components/ai/RoleAssistantPanel';
import { useAuthStore } from '../../store/useAuthStore';
import { api, extractApiError } from '../../services/api';
import type { AvailableReadyOrder, RiderActiveOrder, RiderOffer, RiderProfile } from '../../types';

export const RiderDashboardPage: React.FC = () => {
  const user = useAuthStore((s) => s.user);
  const [gpsStatus, setGpsStatus] = useState<'idle' | 'active' | 'denied' | 'unsupported'>('idle');
  const [coords, setCoords] = useState<{ lat: number; lng: number }>({ lat: 25.5941, lng: 85.1376 });
  const [actionError, setActionError] = useState<string | null>(null);
  const [claimingOrderId, setClaimingOrderId] = useState<string | null>(null);
  const [tick, setTick] = useState(0);

  const { data: rider, refetch: refetchRider } = useQuery<RiderProfile>({
    queryKey: ['my-rider', user?.id],
    queryFn: async () => (await api.get('/api/riders/me')).data,
    enabled: !!user?.id,
    refetchInterval: 8000,
  });

  const { data: demoStatus } = useQuery<{ demo_mode: boolean; demo_rider_simulation: boolean }>({
    queryKey: ['demo-status'],
    queryFn: async () => (await api.get('/api/demo/status')).data,
    staleTime: 60000,
  });

  const { data: offersData, refetch: refetchOffers } = useQuery<{ offers: RiderOffer[] }>({
    queryKey: ['rider-offers', rider?.id],
    queryFn: async () => (await api.get(`/api/riders/${rider!.id}/offers`)).data,
    enabled: !!rider?.id,
    refetchInterval: 3000,
  });

  const { data: availableOrders = [], refetch: refetchAvailable } = useQuery<AvailableReadyOrder[]>({
    queryKey: ['rider-available-orders', rider?.id],
    queryFn: async () => (await api.get(`/api/riders/${rider!.id}/available-orders`)).data,
    enabled: !!rider?.id,
    refetchInterval: 4000,
  });

  const { data: assignments = [], refetch: refetchAssignments } = useQuery<RiderActiveOrder[]>({
    queryKey: ['rider-assignments', rider?.id],
    queryFn: async () => (await api.get(`/api/riders/${rider!.id}/assignments`)).data,
    enabled: !!rider?.id,
    refetchInterval: 3000,
  });

  const isDemoDrivingActiveOrder =
    !!demoStatus?.demo_rider_simulation && assignments.some((a) => a.status === 'PICKED_UP');

  const { data: history = [], refetch: refetchHistory } = useQuery<
    Array<{ order_id: string; order_number: string; restaurant_name: string; delivery_address: string; payout: string; delivered_at: string | null }>
  >({
    queryKey: ['rider-history', rider?.id],
    queryFn: async () => (await api.get(`/api/riders/${rider!.id}/history`)).data,
    enabled: !!rider?.id,
  });

  const activeOrderId = assignments[0]?.id;
  const { data: activeRoute } = useQuery<{ geometry: Array<[number, number]> }>({
    queryKey: ['rider-active-route', activeOrderId],
    queryFn: async () => (await api.get(`/api/orders/${activeOrderId}/route`)).data,
    enabled: !!activeOrderId,
    staleTime: 120000,
  });

  useEffect(() => {
    const id = window.setInterval(() => setTick((t) => t + 1), 1000);
    return () => clearInterval(id);
  }, []);

  const pushPing = useCallback(
    async (lat: number, lng: number, heading?: number | null, speed?: number | null, accuracy?: number | null) => {
      if (!rider?.id) return;
      try {
        await api.post(`/api/riders/${rider.id}/location`, {
          lat,
          lng,
          heading: heading ?? 0,
          speed: speed ?? 0,
          accuracy: accuracy ?? 10,
        });
        setCoords({ lat, lng });
      } catch (err) {
        setActionError(extractApiError(err));
      }
    },
    [rider?.id]
  );

  useEffect(() => {
    if (!rider?.is_online || !rider.id || isDemoDrivingActiveOrder) {
      if (isDemoDrivingActiveOrder) setGpsStatus('active');
      else setGpsStatus('idle');
      return;
    }

    const sampleAndSend = () => {
      if (!('geolocation' in navigator)) {
        setGpsStatus('unsupported');
        return;
      }
      navigator.geolocation.getCurrentPosition(
        (pos) => {
          setGpsStatus('active');
          pushPing(pos.coords.latitude, pos.coords.longitude, pos.coords.heading, pos.coords.speed, pos.coords.accuracy);
        },
        () => setGpsStatus('denied'),
        { enableHighAccuracy: true, timeout: 4000 }
      );
    };

    sampleAndSend();
    const timer = window.setInterval(sampleAndSend, 5000);
    return () => clearInterval(timer);
  }, [rider?.is_online, rider?.id, isDemoDrivingActiveOrder, pushPing]);

  const toggleOnline = async () => {
    if (!rider) return;
    setActionError(null);
    try {
      await api.post(`/api/riders/${rider.id}/status`, {
        is_online: !rider.is_online,
        lat: rider.current_lat ?? coords.lat,
        lng: rider.current_lng ?? coords.lng,
      });
      await refetchRider();
    } catch (err) {
      setActionError(extractApiError(err));
    }
  };

  const acceptOffer = async (offerId: string) => {
    if (!rider) return;
    setActionError(null);
    try {
      await api.post(`/api/riders/${rider.id}/offers/${offerId}/accept`);
      await Promise.all([refetchOffers(), refetchAvailable(), refetchAssignments(), refetchRider()]);
    } catch (err) {
      setActionError(extractApiError(err));
    }
  };

  const acceptAvailableOrder = async (orderId: string) => {
    if (!rider) return;
    setActionError(null);
    setClaimingOrderId(orderId);
    try {
      await api.post(`/api/riders/${rider.id}/orders/${orderId}/accept`);
      await Promise.all([refetchOffers(), refetchAvailable(), refetchAssignments(), refetchRider()]);
    } catch (err) {
      setActionError(extractApiError(err));
    } finally {
      setClaimingOrderId(null);
    }
  };

  const rejectOffer = async (offerId: string) => {
    if (!rider) return;
    setActionError(null);
    try {
      await api.post(`/api/riders/${rider.id}/offers/${offerId}/reject`, { reason: 'Declined from rider dashboard' });
      await Promise.all([refetchOffers(), refetchAvailable(), refetchRider()]);
    } catch (err) {
      setActionError(extractApiError(err));
    }
  };

  const updateDeliveryStatus = async (orderId: string, status: 'PICKED_UP' | 'DELIVERED') => {
    setActionError(null);
    try {
      await api.post(`/api/orders/${orderId}/status`, { status });
      await Promise.all([refetchAssignments(), refetchHistory(), refetchRider()]);
    } catch (err) {
      setActionError(extractApiError(err));
    }
  };

  const offers = offersData?.offers || [];
  const activeOrder = assignments[0] || null;
  const capacityUsedPct = rider
    ? Math.min(100, ((rider.active_orders_count + rider.reserved_capacity_count) / rider.capacity) * 100)
    : 0;

  return (
    <DashboardLayout title="Rider Dispatch Hub">
      <div className="space-y-6">
        <div className="forest-hero flex flex-col justify-between gap-4 rounded-3xl p-6 text-white shadow-glowGreen sm:flex-row sm:items-center">
          <div className="flex items-center gap-4">
            <div className={`flex h-12 w-12 items-center justify-center rounded-2xl ${rider?.is_online ? 'bg-sunshine text-forest-dark' : 'bg-white/15 text-white/75'}`}>
              <Bike className="h-6 w-6" />
            </div>
            <div>
              <div className="flex items-center gap-2">
                <h2 className="text-lg font-extrabold text-white">{rider?.full_name || 'Delivery Partner'}</h2>
                <span className={`h-2.5 w-2.5 rounded-full ${rider?.is_online ? 'animate-pulse bg-sunshine' : 'bg-white/40'}`} />
              </div>
              <p className="text-xs text-white/80">
                {rider?.vehicle_type} {rider?.vehicle_number ? `• ${rider.vehicle_number}` : ''} • GPS:{' '}
                <strong className={gpsStatus === 'active' ? 'text-sunshine' : gpsStatus === 'denied' ? 'text-[#FFD0AD]' : 'text-white'}>
                  {gpsStatus === 'active' ? 'Streaming (5s)' : gpsStatus === 'denied' ? 'Permission denied' : gpsStatus === 'unsupported' ? 'Unsupported' : 'Standby'}
                </strong>
              </p>
            </div>
          </div>

          <div className="flex flex-wrap gap-2.5">
            {demoStatus?.demo_rider_simulation && (
              <span className="inline-flex items-center rounded-full border border-sunshine/40 bg-sunshine/15 px-3 py-2 text-[10px] font-extrabold uppercase tracking-wider text-sunshine">
                Demo GPS Simulation Active
              </span>
            )}
            {rider?.is_online && (
              <button onClick={() => pushPing(coords.lat, coords.lng)} className="inline-flex items-center gap-1.5 rounded-full border border-white/25 bg-white/10 px-4 py-2 text-xs font-bold text-white hover:bg-white/20">
                <Radio className="h-3.5 w-3.5 text-sunshine" /> Send GPS Ping
              </button>
            )}
            <button
              onClick={toggleOnline}
              className={`btn-elastic inline-flex items-center gap-2 rounded-full px-5 py-2.5 text-xs font-extrabold ${
                rider?.is_online ? 'bg-tomato text-white shadow-glow' : 'bg-sunshine text-forest-dark'
              }`}
            >
              <Power className="h-4 w-4" />
              {rider?.is_online ? 'Go Offline' : 'Go Online'}
            </button>
          </div>
        </div>

        <div className="grid grid-cols-1 gap-4 sm:grid-cols-3">
          <div className="rounded-2xl border border-line bg-card p-5 shadow-card">
            <p className="text-[11px] font-bold uppercase tracking-wider text-ink-muted">Capacity Used</p>
            <p className="mt-1 text-2xl font-extrabold text-ink">
              {rider ? `${rider.active_orders_count + rider.reserved_capacity_count} / ${rider.capacity}` : '0 / 2'}
            </p>
            <div className="mt-2 h-2 w-full overflow-hidden rounded-full bg-elevated">
              <div className="cta-gradient h-full rounded-full transition-all" style={{ width: `${capacityUsedPct}%` }} />
            </div>
          </div>
          <div className="rounded-2xl border border-line bg-card p-5 shadow-card">
            <p className="text-[11px] font-bold uppercase tracking-wider text-ink-muted">Completed Deliveries</p>
            <p className="mt-1 text-2xl font-extrabold text-mint">{rider?.total_deliveries ?? 0}</p>
          </div>
          <div className="rounded-2xl border border-line bg-card p-5 shadow-card">
            <p className="text-[11px] font-bold uppercase tracking-wider text-ink-muted">Total Earnings</p>
            <p className="mt-1 text-2xl font-extrabold text-tomato-orange">₹{rider?.total_earnings ?? '0.00'}</p>
          </div>
        </div>

        {actionError && (
          <div className="rounded-xl border border-[#F7C6C6] bg-[#FDECEC] px-4 py-3 text-xs font-semibold text-crimson">
            {actionError}
          </div>
        )}

        <div className="grid grid-cols-1 gap-6 lg:grid-cols-2">
          <div className="space-y-5">
            <section>
              <h3 className="mb-3 flex items-center gap-2 text-base font-bold text-ink">
                <Clock className="h-4 w-4 text-tomato" /> Incoming Offers ({offers.length})
              </h3>
              {offers.length === 0 ? (
                <div className="rounded-2xl border border-dashed border-line bg-card/60 p-6 text-center text-xs text-ink-muted">
                  No active offers right now. Stay online with GPS active to receive nearby dispatches.
                </div>
              ) : (
                <div className="space-y-3">
                  {offers.map((off) => {
                    void tick;
                    const rem = Math.max(0, Math.floor((new Date(off.expires_at).getTime() - Date.now()) / 1000));
                    return (
                      <div key={off.offer_id} className="rounded-2xl border border-tomato bg-card p-5 shadow-glow">
                        <div className="flex items-start justify-between">
                          <div>
                            <p className="text-[11px] font-bold uppercase text-tomato">Delivery Offer</p>
                            <h4 className="text-base font-extrabold text-ink">{off.restaurant_name || 'Restaurant Pickup'}</h4>
                            <p className="mt-0.5 text-xs text-ink-muted">
                              {off.distance_km} km away • Est. pickup {off.estimated_pickup_minutes} min
                            </p>
                          </div>
                          <span className="rounded-xl bg-tomato/15 px-3 py-1 font-mono text-lg font-extrabold text-tomato">
                            {rem}s
                          </span>
                        </div>
                        <div className="mt-3 space-y-0.5 text-xs text-ink-muted">
                          <p><strong className="text-ink">Pickup:</strong> {off.pickup_address}</p>
                          <p><strong className="text-ink">Drop:</strong> {off.delivery_address}</p>
                          <p className="pt-1 font-bold text-mint">Est. Payout: ₹{off.payout_estimate}</p>
                        </div>
                        <div className="mt-4 flex gap-2">
                          <button onClick={() => rejectOffer(off.offer_id)} className="flex flex-1 items-center justify-center gap-1 rounded-xl border border-line bg-elevated py-2.5 text-xs font-bold text-ink">
                            <X className="h-4 w-4" /> Decline
                          </button>
                          <button disabled={rem === 0} onClick={() => acceptOffer(off.offer_id)} className="btn-elastic flex flex-1 items-center justify-center gap-1 rounded-xl bg-mint py-2.5 text-xs font-bold text-white disabled:opacity-40">
                            <Check className="h-4 w-4" /> Accept Offer
                          </button>
                        </div>
                      </div>
                    );
                  })}
                </div>
              )}
            </section>

            <section>
              <h3 className="mb-3 flex items-center gap-2 text-base font-bold text-ink">
                <PackageCheck className="h-4 w-4 text-mint" /> Available Ready Orders ({availableOrders.length})
              </h3>
              {!rider?.is_online && (
                <div className="mb-3 flex items-center justify-between gap-3 rounded-xl border border-amberwarn/35 bg-amberwarn/10 px-4 py-2.5 text-xs text-[#B7791F]">
                  <span>Go online to accept any ready order below.</span>
                  <button
                    onClick={toggleOnline}
                    className="shrink-0 rounded-lg bg-mint px-3 py-1 text-[11px] font-bold text-white"
                  >
                    Go Online
                  </button>
                </div>
              )}
              {availableOrders.length === 0 ? (
                <div className="rounded-2xl border border-dashed border-line bg-card/60 p-6 text-center text-xs text-ink-muted">
                  No unassigned ready orders right now. Orders appear here as soon as a restaurant marks paid food READY.
                </div>
              ) : (
                <div className="space-y-3">
                  {availableOrders.map((ord) => (
                    <div key={ord.order_id} className="rounded-2xl border border-line bg-card p-5 shadow-card hover:border-mint/40">
                      <div className="flex items-start justify-between gap-3">
                        <div>
                          <div className="flex flex-wrap items-center gap-2">
                            <span className="font-mono text-[11px] font-bold text-ink-muted">{ord.order_number}</span>
                            <StatusBadge status={ord.status} />
                            {ord.my_offer_id && (
                              <span className="rounded-full bg-tomato/15 px-2 py-0.5 text-[10px] font-bold text-tomato">
                                Dispatched to you
                              </span>
                            )}
                          </div>
                          <h4 className="mt-1 text-base font-extrabold text-ink">{ord.restaurant_name}</h4>
                          <p className="mt-0.5 text-xs text-ink-muted">
                            {ord.distance_km != null
                              ? `${ord.distance_km} km away • Est. pickup ${ord.estimated_pickup_minutes} min`
                              : 'Distance available after GPS ping'}
                          </p>
                        </div>
                        <span className="shrink-0 rounded-xl bg-mint/15 px-3 py-1 text-sm font-extrabold text-mint">
                          ₹{ord.payout_estimate}
                        </span>
                      </div>
                      <div className="mt-3 space-y-0.5 text-xs text-ink-muted">
                        <p><strong className="text-ink">Pickup:</strong> {ord.pickup_address}</p>
                        <p><strong className="text-ink">Drop:</strong> {ord.delivery_address}</p>
                      </div>
                      <div className="mt-4">
                        <button
                          disabled={!ord.can_accept || claimingOrderId === ord.order_id}
                          onClick={() => acceptAvailableOrder(ord.order_id)}
                          className="btn-elastic flex w-full items-center justify-center gap-1.5 rounded-full bg-forest py-2.5 text-xs font-extrabold text-white disabled:cursor-not-allowed disabled:opacity-45"
                        >
                          <Check className="h-4 w-4" />
                          {claimingOrderId === ord.order_id
                            ? 'Accepting...'
                            : ord.can_accept
                            ? 'Accept Order'
                            : ord.reason_cannot_accept || 'Unavailable'}
                        </button>
                      </div>
                    </div>
                  ))}
                </div>
              )}
            </section>

            <section>
              <h3 className="mb-3 flex items-center gap-2 text-base font-bold text-ink">
                <Navigation className="h-4 w-4 text-tomato-orange" /> Assigned Deliveries ({assignments.length})
              </h3>
              {assignments.length === 0 ? (
                <div className="rounded-2xl border border-dashed border-line bg-card/60 p-6 text-center text-xs text-ink-muted">
                  No assigned deliveries.
                </div>
              ) : (
                <div className="space-y-3">
                  {assignments.map((a) => (
                    <div key={a.id} className="rounded-2xl border border-line bg-card p-5 shadow-card">
                      <div className="flex items-center justify-between">
                        <span className="font-mono text-xs font-bold text-ink-muted">{a.order_number}</span>
                        <StatusBadge status={a.status} />
                      </div>
                      {/* Step-by-step Delivery Progress */}
                      <div className="mt-3 grid grid-cols-4 gap-1.5 text-[9px] font-bold uppercase tracking-wide">
                        {[
                          { label: 'Accepted', done: true },
                          { label: 'Pickup', done: a.status === 'PICKED_UP' },
                          { label: '100m Zone', done: a.status === 'PICKED_UP' && a.within_delivery_radius === true },
                          { label: 'Delivered', done: a.status === 'DELIVERED' },
                        ].map((step) => (
                          <div key={step.label} className="text-center">
                            <div className={`h-1.5 rounded-full ${step.done ? 'bg-mint' : 'bg-peach'}`} />
                            <span className={`mt-1 block ${step.done ? 'text-mint' : 'text-ink-muted'}`}>{step.label}</span>
                          </div>
                        ))}
                      </div>
                      <h4 className="mt-1 font-bold text-ink">{a.restaurant_name}</h4>
                      <p className="mt-1 text-xs text-ink-muted"><strong className="text-ink">Pickup:</strong> {a.pickup_address}</p>
                      <p className="text-xs text-ink-muted"><strong className="text-ink">Drop:</strong> {a.delivery_address}</p>
                      <div className="mt-4 space-y-2">
                        {a.status === 'READY' && (
                          <button onClick={() => updateDeliveryStatus(a.id, 'PICKED_UP')} className="btn-elastic cta-gradient w-full rounded-xl py-2.5 text-xs font-bold text-white shadow-glow">
                            Confirm Pickup (Start Live Drive)
                          </button>
                        )}
                        {a.status === 'PICKED_UP' && (() => {
                          const radiusM = a.delivery_radius_m ?? 100;
                          const distM = a.distance_to_drop_m;
                          const canDeliver = a.within_delivery_radius === true;
                          return (
                            <>
                              <div className={`flex items-center justify-between rounded-xl border px-3 py-2 text-[11px] font-semibold ${canDeliver ? 'border-mint/35 bg-mint/10 text-mint' : 'border-amberwarn/30 bg-amberwarn/10 text-[#B7791F]'}`}>
                                <span>
                                  {canDeliver
                                    ? `Arrived inside ${radiusM}m zone!`
                                    : distM != null
                                    ? `Driving toward customer • ${distM}m away`
                                    : 'Waiting for GPS distance...'}
                                </span>
                                <span className="font-mono text-[10px]">
                                  {canDeliver ? 'READY' : `≤${radiusM}m`}
                                </span>
                              </div>
                              <button
                                disabled={!canDeliver}
                                onClick={() => updateDeliveryStatus(a.id, 'DELIVERED')}
                                className="btn-elastic w-full rounded-full bg-forest py-2.5 text-xs font-extrabold text-white shadow-glowGreen disabled:cursor-not-allowed disabled:bg-elevated disabled:text-ink-muted disabled:shadow-none"
                              >
                                {canDeliver
                                  ? `Confirm Delivery Complete (Within ${radiusM}m)`
                                  : `Reach within ${radiusM}m to Unlock Delivery`}
                              </button>
                            </>
                          );
                        })()}
                      </div>
                    </div>
                  ))}
                </div>
              )}
            </section>
          </div>

          <div>
            <h3 className="mb-3 text-base font-bold text-ink">Live Navigation Map</h3>
            <LiveTrackingMap
              rider={rider?.current_lat != null && rider?.current_lng != null ? { lat: rider.current_lat, lng: rider.current_lng, label: 'Your Live Location' } : { lat: coords.lat, lng: coords.lng, label: 'Default Location' }}
              pickup={activeOrder ? { lat: activeOrder.pickup_lat, lng: activeOrder.pickup_lng, label: activeOrder.restaurant_name } : null}
              delivery={activeOrder ? { lat: activeOrder.delivery_lat, lng: activeOrder.delivery_lng, label: activeOrder.delivery_address } : null}
              routeGeometry={activeRoute?.geometry || null}
              heightClass="h-[460px]"
            />

            {/* Completed Delivery History */}
            <div className="mt-5 rounded-2xl border border-line bg-card p-5 shadow-card">
              <h4 className="mb-3 text-sm font-bold text-ink">Delivery History ({history.length})</h4>
              {history.length === 0 ? (
                <p className="text-xs text-ink-muted">Completed deliveries and payouts will appear here.</p>
              ) : (
                <div className="max-h-56 space-y-2 overflow-y-auto text-xs">
                  {history.map((h) => (
                    <div key={h.order_id} className="flex items-center justify-between rounded-xl border border-line bg-surface px-3.5 py-2.5">
                      <div>
                        <p className="font-semibold text-ink">{h.restaurant_name} <span className="font-mono text-[10px] text-ink-muted">({h.order_number})</span></p>
                        <p className="text-[11px] text-ink-muted">{h.delivered_at ? new Date(h.delivered_at).toLocaleString() : ''}</p>
                      </div>
                      <span className="font-bold text-mint">+₹{h.payout}</span>
                    </div>
                  ))}
                </div>
              )}
            </div>

            <div className="mt-5">
              <RoleAssistantPanel
                role="RIDER"
                activeOrderId={activeOrder?.id}
                onActionCompleted={() => {
                  refetchAssignments();
                  refetchOffers();
                  refetchHistory();
                  refetchRider();
                }}
              />
            </div>
          </div>
        </div>
      </div>
    </DashboardLayout>
  );
};
