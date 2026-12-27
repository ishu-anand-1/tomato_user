import React, { useState } from 'react';
import { useQuery } from '@tanstack/react-query';
import {
  Area,
  AreaChart,
  Bar,
  BarChart,
  CartesianGrid,
  Cell,
  Pie,
  PieChart,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from 'recharts';
import { Activity, ShieldCheck, Zap } from 'lucide-react';
import { DashboardLayout } from '../../layouts/DashboardLayout';
import { StatusBadge } from '../../components/ui/Primitives';
import { LiveTrackingMap } from '../../components/map/LiveTrackingMap';
import { RoleAssistantPanel } from '../../components/ai/RoleAssistantPanel';
import { api } from '../../services/api';
import type { AdminMetrics, Order } from '../../types';

const PIE_COLORS = ['#075B43', '#F4512A', '#FFD84D', '#0E8A63', '#2B6CB0', '#66706A'];

export const AdminDashboardPage: React.FC = () => {
  const [tab, setTab] = useState<'overview' | 'orders' | 'users' | 'restaurants' | 'riders' | 'payments' | 'audit' | 'assistant'>('overview');
  const [days, setDays] = useState<number>(30);

  const { data: metrics } = useQuery<AdminMetrics>({
    queryKey: ['admin-metrics', days],
    queryFn: async () => (await api.get(`/api/admin/metrics?days=${days}`)).data,
    refetchInterval: 10000,
  });

  const { data: dispatchOv } = useQuery<{
    awaiting_dispatch_orders: number;
    active_pending_offers: number;
    expired_offers_total: number;
    outbox_pending: number;
    outbox_failed: number;
    celery_queue_depth: number | null;
  }>({
    queryKey: ['admin-dispatch-overview'],
    queryFn: async () => (await api.get('/api/admin/dispatch-overview')).data,
    refetchInterval: 6000,
  });

  const { data: usersList = [], refetch: refetchUsers } = useQuery<any[]>({
    queryKey: ['admin-users'],
    queryFn: async () => (await api.get('/api/admin/users?limit=150')).data,
    enabled: tab === 'users',
  });

  const { data: restaurantsList = [], refetch: refetchRests } = useQuery<any[]>({
    queryKey: ['admin-restaurants'],
    queryFn: async () => (await api.get('/api/admin/restaurants')).data,
    enabled: tab === 'restaurants',
  });

  const toggleUserActive = async (userId: string, current: boolean) => {
    await api.patch(`/api/admin/users/${userId}`, { is_active: !current });
    await refetchUsers();
  };

  const toggleRestApproved = async (restId: string, current: boolean) => {
    await api.patch(`/api/admin/restaurants/${restId}`, { is_approved: !current });
    await refetchRests();
  };

  const { data: orders = [] } = useQuery<Order[]>({
    queryKey: ['admin-orders'],
    queryFn: async () => (await api.get('/api/orders?limit=100')).data,
    enabled: tab === 'orders' || tab === 'overview',
    refetchInterval: 12000,
  });

  const { data: riders = [] } = useQuery<any[]>({
    queryKey: ['admin-riders'],
    queryFn: async () => (await api.get('/api/admin/riders')).data,
    refetchInterval: 10000,
  });

  const { data: payments = [] } = useQuery<any[]>({
    queryKey: ['admin-payments'],
    queryFn: async () => (await api.get('/api/admin/payments')).data,
    enabled: tab === 'payments',
  });

  const { data: auditLogs = [] } = useQuery<any[]>({
    queryKey: ['admin-audit'],
    queryFn: async () => (await api.get('/api/admin/audit-logs')).data,
    enabled: tab === 'audit',
  });

  const { data: simData, refetch: refetchSims } = useQuery<{
    demo_mode: boolean;
    simulations: Array<{
      order_id: string;
      stage?: string;
      rider_name?: string;
      progress?: string;
      remaining_km?: number;
      started_at?: string;
    }>;
  }>({
    queryKey: ['admin-simulations'],
    queryFn: async () => (await api.get('/api/demo/simulations')).data,
    refetchInterval: 5000,
  });

  const stopSim = async (orderId: string) => {
    await api.post(`/api/demo/simulations/${orderId}/stop`);
    await refetchSims();
  };

  const fleetPins = riders
    .filter((r) => r.is_online && r.current_lat != null && r.current_lng != null)
    .map((r) => ({ id: r.id, label: r.full_name, lat: r.current_lat, lng: r.current_lng, isAvailable: r.is_available }));

  return (
    <DashboardLayout title="Admin Operations Center">
      <div className="space-y-6">
        <div className="forest-hero flex flex-wrap items-center justify-between gap-4 rounded-3xl p-6 text-white shadow-glowGreen">
          <div className="flex items-center gap-3.5">
            <span className="flex h-12 w-12 items-center justify-center rounded-2xl bg-sunshine text-forest-dark">
              <ShieldCheck className="h-6 w-6" />
            </span>
            <div>
              <h2 className="text-lg font-extrabold text-white">Live Fleet &amp; Dispatch Telemetry</h2>
              <p className="text-xs text-white/80">
                PostgreSQL:{' '}
                <strong className={metrics?.system_health.postgresql === 'up' ? 'text-sunshine' : 'text-[#FFB3A1]'}>
                  {metrics?.system_health.postgresql || '...'}
                </strong>{' '}
                • Redis:{' '}
                <strong className={metrics?.system_health.redis === 'up' ? 'text-sunshine' : 'text-[#FFB3A1]'}>
                  {metrics?.system_health.redis || '...'}
                </strong>{' '}
                • AI: <strong className="text-sunshine">{metrics?.system_health.ai_provider || '...'}</strong>
              </p>
            </div>
          </div>

          {metrics?.surge_info && (
            <div className="flex items-center gap-2 rounded-full border border-white/20 bg-white/10 px-4 py-2 text-xs text-white backdrop-blur-sm">
              <Zap className="h-4 w-4 text-sunshine" />
              <span>
                Surge: <strong>{metrics.surge_info.multiplier}×</strong> ({metrics.surge_info.tier}) • ratio{' '}
                {metrics.surge_info.demand_supply_ratio}
              </span>
            </div>
          )}
        </div>

        <div className="flex flex-wrap items-center justify-between gap-2">
          <div className="flex flex-wrap gap-2">
            {(['overview', 'orders', 'users', 'restaurants', 'riders', 'payments', 'audit', 'assistant'] as const).map((t) => (
              <button
                key={t}
                onClick={() => setTab(t)}
                className={`rounded-xl px-4 py-2 text-xs font-bold capitalize transition-all ${
                  tab === t ? 'cta-gradient text-white shadow-glow' : 'border border-line bg-card text-ink-muted hover:text-ink'
                }`}
              >
                {t === 'audit' ? 'Audit Logs' : t === 'assistant' ? 'AI Copilot' : t}
              </button>
            ))}
          </div>
          {tab === 'overview' && (
            <select
              value={days}
              onChange={(e) => setDays(Number(e.target.value))}
              className="dark-input rounded-xl px-3 py-1.5 text-xs font-semibold"
            >
              <option value={7}>Last 7 days</option>
              <option value={30}>Last 30 days</option>
              <option value={90}>Last 90 days</option>
            </select>
          )}
        </div>

        {tab === 'overview' && (
          <div className="space-y-6">
            <div className="grid grid-cols-2 gap-4 md:grid-cols-4">
              {[
                { label: 'Total Orders', value: metrics?.total_orders ?? 0 },
                { label: 'Active Orders', value: metrics?.active_orders ?? 0, accent: 'text-tomato-orange' },
                { label: 'Online / Avail Riders', value: `${metrics?.active_riders ?? 0} / ${metrics?.available_riders ?? 0}`, accent: 'text-mint' },
                { label: 'Revenue (Paid)', value: `₹${metrics?.revenue ?? '0.00'}`, accent: 'text-tomato' },
                { label: 'Completed', value: metrics?.completed_orders ?? 0 },
                { label: 'Cancelled', value: metrics?.cancelled_orders ?? 0 },
                { label: 'Avg Delivery Time', value: metrics?.avg_delivery_minutes != null ? `${metrics.avg_delivery_minutes} min` : 'N/A' },
                { label: 'Dispatch Success', value: metrics?.dispatch_success_rate != null ? `${metrics.dispatch_success_rate}%` : 'N/A' },
              ].map((kpi) => (
                <div key={kpi.label} className="rounded-2xl border border-line bg-card p-5 shadow-card">
                  <p className="text-[11px] font-bold uppercase tracking-wider text-ink-muted">{kpi.label}</p>
                  <p className={`mt-1.5 text-2xl font-extrabold ${kpi.accent || 'text-ink'}`}>{kpi.value}</p>
                </div>
              ))}
            </div>

            {/* Live Dispatch & Outbox Queue Monitoring */}
            {dispatchOv && (
              <div className="grid grid-cols-2 gap-3 sm:grid-cols-3 lg:grid-cols-6">
                {[
                  { label: 'Awaiting Dispatch', value: dispatchOv.awaiting_dispatch_orders, accent: 'text-amberwarn' },
                  { label: 'Active Offers', value: dispatchOv.active_pending_offers, accent: 'text-tomato-orange' },
                  { label: 'Expired Offers', value: dispatchOv.expired_offers_total },
                  { label: 'Outbox Pending', value: dispatchOv.outbox_pending, accent: 'text-blue-400' },
                  { label: 'Outbox Failed', value: dispatchOv.outbox_failed, accent: dispatchOv.outbox_failed > 0 ? 'text-crimson' : 'text-mint' },
                  { label: 'Celery Queue', value: dispatchOv.celery_queue_depth ?? 'N/A', accent: 'text-mint' },
                ].map((q) => (
                  <div key={q.label} className="rounded-2xl border border-line bg-surface px-4 py-3">
                    <p className="text-[10px] font-bold uppercase tracking-wider text-ink-muted">{q.label}</p>
                    <p className={`mt-0.5 text-lg font-extrabold ${q.accent || 'text-ink'}`}>{q.value}</p>
                  </div>
                ))}
              </div>
            )}

            <div className="rounded-3xl border border-line bg-card p-5 shadow-card">
              <div className="mb-3 flex items-center justify-between">
                <h3 className="flex items-center gap-2 text-base font-bold text-ink">
                  <Activity className="h-4 w-4 text-tomato" /> Live Online Fleet ({fleetPins.length})
                </h3>
                <span className="text-xs text-ink-muted">Green = Available • Amber = Busy / Reserved</span>
              </div>
              <LiveTrackingMap fleetRiders={fleetPins} heightClass="h-[360px]" />
            </div>

            {simData?.demo_mode && (
              <div className="rounded-3xl border border-amberwarn/30 bg-card p-5 shadow-card">
                <div className="mb-3 flex flex-wrap items-center justify-between gap-2">
                  <h3 className="text-sm font-bold text-ink">
                    Active Demo GPS Simulations ({simData.simulations.length})
                  </h3>
                  <span className="rounded-full bg-amberwarn/15 px-2.5 py-0.5 text-[10px] font-bold uppercase text-amberwarn">
                    DEMO MODE ENABLED
                  </span>
                </div>
                {simData.simulations.length === 0 ? (
                  <p className="text-xs text-ink-muted">No active demo bike simulations right now.</p>
                ) : (
                  <div className="space-y-2">
                    {simData.simulations.map((s) => (
                      <div key={s.order_id} className="flex flex-wrap items-center justify-between gap-3 rounded-xl border border-line bg-surface px-4 py-2.5 text-xs">
                        <div>
                          <span className="font-mono font-bold text-ink">{s.order_id.slice(0, 8)}...</span>
                          <span className="ml-2 text-tomato-orange">{s.stage || 'RUNNING'}</span>
                          {s.rider_name && <span className="ml-2 text-ink-muted">• {s.rider_name}</span>}
                          {s.progress && <span className="ml-2 font-mono text-mint">• {s.progress}</span>}
                        </div>
                        <button
                          onClick={() => stopSim(s.order_id)}
                          className="rounded-lg border border-crimson/40 bg-crimson/10 px-3 py-1 text-[11px] font-bold text-crimson hover:bg-crimson/20"
                        >
                          Stop Simulation
                        </button>
                      </div>
                    ))}
                  </div>
                )}
              </div>
            )}

            <div className="grid grid-cols-1 gap-6 lg:grid-cols-2">
              <div className="rounded-3xl border border-line bg-card p-6 shadow-card">
                <h3 className="mb-4 text-sm font-bold text-ink">Revenue Over Time</h3>
                <div className="h-64 w-full">
                  <ResponsiveContainer width="100%" height="100%">
                    <AreaChart data={metrics?.revenue_over_time || []}>
                      <CartesianGrid strokeDasharray="3 3" stroke="rgba(25,35,31,0.08)" />
                      <XAxis dataKey="date" tick={{ fontSize: 11, fill: '#66706A' }} />
                      <YAxis tick={{ fontSize: 11, fill: '#66706A' }} />
                      <Tooltip contentStyle={{ background: '#FFFFFF', border: '1px solid #EAECE6', color: '#19231F' }} />
                      <Area type="monotone" dataKey="revenue" stroke="#075B43" fill="rgba(7,91,67,0.18)" />
                    </AreaChart>
                  </ResponsiveContainer>
                </div>
              </div>

              <div className="rounded-3xl border border-line bg-card p-6 shadow-card">
                <h3 className="mb-4 text-sm font-bold text-ink">Order Status Distribution</h3>
                <div className="h-64 w-full">
                  <ResponsiveContainer width="100%" height="100%">
                    <PieChart>
                      <Pie data={metrics?.status_distribution || []} dataKey="count" nameKey="status" innerRadius={50} outerRadius={85} label>
                        {(metrics?.status_distribution || []).map((_, idx) => (
                          <Cell key={idx} fill={PIE_COLORS[idx % PIE_COLORS.length]} />
                        ))}
                      </Pie>
                      <Tooltip contentStyle={{ background: '#FFFFFF', border: '1px solid #E9E6E0', color: '#20232B' }} />
                    </PieChart>
                  </ResponsiveContainer>
                </div>
              </div>

              <div className="rounded-3xl border border-line bg-card p-6 shadow-card lg:col-span-2">
                <h3 className="mb-4 text-sm font-bold text-ink">Delay Reasons Classification</h3>
                <div className="h-56 w-full">
                  <ResponsiveContainer width="100%" height="100%">
                    <BarChart data={metrics?.delay_distribution || []}>
                      <CartesianGrid strokeDasharray="3 3" stroke="rgba(25,35,31,0.08)" />
                      <XAxis dataKey="reason" tick={{ fontSize: 11, fill: '#66706A' }} />
                      <YAxis allowDecimals={false} tick={{ fontSize: 11, fill: '#66706A' }} />
                      <Tooltip contentStyle={{ background: '#FFFFFF', border: '1px solid #EAECE6', color: '#19231F' }} />
                      <Bar dataKey="count" fill="#F4512A" radius={[8, 8, 0, 0]} />
                    </BarChart>
                  </ResponsiveContainer>
                </div>
              </div>
            </div>
          </div>
        )}

        {tab === 'orders' && (
          <div className="overflow-x-auto rounded-2xl border border-line bg-card">
            <table className="w-full text-left text-xs">
              <thead className="border-b border-line bg-surface text-[11px] uppercase text-ink-muted">
                <tr>
                  <th className="px-4 py-3">Order</th>
                  <th className="px-4 py-3">Restaurant</th>
                  <th className="px-4 py-3">Status</th>
                  <th className="px-4 py-3">Payment</th>
                  <th className="px-4 py-3">Total</th>
                  <th className="px-4 py-3">Delay</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-line text-ink">
                {orders.map((o) => (
                  <tr key={o.id} className="hover:bg-elevated/50">
                    <td className="px-4 py-3 font-mono font-semibold">{o.order_number}</td>
                    <td className="px-4 py-3">{o.restaurant_name}</td>
                    <td className="px-4 py-3"><StatusBadge status={o.status} /></td>
                    <td className="px-4 py-3"><StatusBadge status={o.payment_status} /></td>
                    <td className="px-4 py-3 font-bold">₹{o.total}</td>
                    <td className="px-4 py-3 text-ink-muted">{o.delay_reason}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}

        {tab === 'users' && (
          <div className="overflow-x-auto rounded-2xl border border-line bg-card">
            <table className="w-full text-left text-xs">
              <thead className="border-b border-line bg-surface text-[11px] uppercase text-ink-muted">
                <tr>
                  <th className="px-4 py-3">Name</th>
                  <th className="px-4 py-3">Email</th>
                  <th className="px-4 py-3">Role</th>
                  <th className="px-4 py-3">Status</th>
                  <th className="px-4 py-3">Action</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-line text-ink">
                {usersList.map((u) => (
                  <tr key={u.id} className="hover:bg-elevated/50">
                    <td className="px-4 py-3 font-semibold">{u.full_name}</td>
                    <td className="px-4 py-3 font-mono text-ink-muted">{u.email}</td>
                    <td className="px-4 py-3 font-bold text-tomato-orange">{u.role}</td>
                    <td className="px-4 py-3">
                      <span className={`rounded-full px-2 py-0.5 text-[10px] font-bold ${u.is_active ? 'bg-[#EAF7F1] text-mint' : 'bg-crimson/15 text-crimson'}`}>
                        {u.is_active ? 'ACTIVE' : 'SUSPENDED'}
                      </span>
                    </td>
                    <td className="px-4 py-3">
                      <button
                        onClick={() => toggleUserActive(u.id, u.is_active)}
                        className="rounded-lg border border-line bg-elevated px-2.5 py-1 text-[11px] font-bold hover:border-tomato/50"
                      >
                        {u.is_active ? 'Suspend' : 'Activate'}
                      </button>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}

        {tab === 'restaurants' && (
          <div className="overflow-x-auto rounded-2xl border border-line bg-card">
            <table className="w-full text-left text-xs">
              <thead className="border-b border-line bg-surface text-[11px] uppercase text-ink-muted">
                <tr>
                  <th className="px-4 py-3">Restaurant</th>
                  <th className="px-4 py-3">Cuisine</th>
                  <th className="px-4 py-3">Open</th>
                  <th className="px-4 py-3">Approved</th>
                  <th className="px-4 py-3">Rating</th>
                  <th className="px-4 py-3">Action</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-line text-ink">
                {restaurantsList.map((r) => (
                  <tr key={r.id} className="hover:bg-elevated/50">
                    <td className="px-4 py-3 font-semibold">{r.name} <span className="text-ink-muted">({r.owner_name})</span></td>
                    <td className="px-4 py-3 text-ink-muted">{r.cuisine_type}</td>
                    <td className="px-4 py-3">{r.is_open ? 'Yes' : 'No'}</td>
                    <td className="px-4 py-3">
                      <span className={`rounded-full px-2 py-0.5 text-[10px] font-bold ${r.is_approved ? 'bg-[#EAF7F1] text-mint' : 'bg-amberwarn/15 text-amberwarn'}`}>
                        {r.is_approved ? 'VERIFIED' : 'PENDING'}
                      </span>
                    </td>
                    <td className="px-4 py-3 font-bold">{r.rating}</td>
                    <td className="px-4 py-3">
                      <button
                        onClick={() => toggleRestApproved(r.id, r.is_approved)}
                        className="rounded-lg border border-line bg-elevated px-2.5 py-1 text-[11px] font-bold hover:border-tomato/50"
                      >
                        {r.is_approved ? 'Revoke' : 'Approve'}
                      </button>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}

        {tab === 'riders' && (
          <div className="overflow-x-auto rounded-2xl border border-line bg-card">
            <table className="w-full text-left text-xs">
              <thead className="border-b border-line bg-surface text-[11px] uppercase text-ink-muted">
                <tr>
                  <th className="px-4 py-3">Rider</th>
                  <th className="px-4 py-3">Status</th>
                  <th className="px-4 py-3">Load / Cap</th>
                  <th className="px-4 py-3">Deliveries</th>
                  <th className="px-4 py-3">Earnings</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-line text-ink">
                {riders.map((r) => (
                  <tr key={r.id} className="hover:bg-elevated/50">
                    <td className="px-4 py-3 font-semibold">{r.full_name} <span className="text-ink-muted">({r.vehicle_type})</span></td>
                    <td className="px-4 py-3">
                      <span className={`rounded-full px-2 py-0.5 text-[10px] font-bold ${r.is_online ? 'bg-[#EAF7F1] text-mint' : 'bg-elevated text-ink-muted'}`}>
                        {r.is_online ? 'ONLINE' : 'OFFLINE'}
                      </span>
                    </td>
                    <td className="px-4 py-3 font-mono">{r.active_orders_count}+{r.reserved_capacity_count} / {r.capacity}</td>
                    <td className="px-4 py-3">{r.total_deliveries}</td>
                    <td className="px-4 py-3 font-bold text-tomato-orange">₹{r.total_earnings}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}

        {tab === 'payments' && (
          <div className="overflow-x-auto rounded-2xl border border-line bg-card">
            <table className="w-full text-left text-xs">
              <thead className="border-b border-line bg-surface text-[11px] uppercase text-ink-muted">
                <tr>
                  <th className="px-4 py-3">Event ID</th>
                  <th className="px-4 py-3">Order ID</th>
                  <th className="px-4 py-3">Amount</th>
                  <th className="px-4 py-3">Status</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-line text-ink">
                {payments.map((p) => (
                  <tr key={p.id} className="hover:bg-elevated/50">
                    <td className="px-4 py-3 font-mono">{p.provider_event_id || 'pending'}</td>
                    <td className="px-4 py-3 font-mono text-ink-muted">{p.order_id.slice(0, 8)}...</td>
                    <td className="px-4 py-3 font-bold">₹{p.amount}</td>
                    <td className="px-4 py-3"><StatusBadge status={p.status} /></td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}

        {tab === 'audit' && (
          <div className="overflow-x-auto rounded-2xl border border-line bg-card">
            <table className="w-full text-left text-xs">
              <thead className="border-b border-line bg-surface text-[11px] uppercase text-ink-muted">
                <tr>
                  <th className="px-4 py-3">Time</th>
                  <th className="px-4 py-3">Action</th>
                  <th className="px-4 py-3">Actor</th>
                  <th className="px-4 py-3">Resource</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-line text-ink">
                {auditLogs.map((a) => (
                  <tr key={a.id} className="hover:bg-elevated/50">
                    <td className="px-4 py-3 text-ink-muted">{new Date(a.created_at).toLocaleString()}</td>
                    <td className="px-4 py-3 font-mono font-semibold">{a.action}</td>
                    <td className="px-4 py-3">{a.actor_role || 'SYSTEM'}</td>
                    <td className="px-4 py-3 font-mono text-ink-muted">{a.resource_type}:{a.resource_id?.slice(0, 8)}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}

        {tab === 'assistant' && <RoleAssistantPanel role="ADMIN" />}
      </div>
    </DashboardLayout>
  );
};
