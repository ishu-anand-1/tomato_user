import React, { useState } from 'react';
import { Check, Code2, Copy, ExternalLink, Lock, Radio } from 'lucide-react';
import { DashboardLayout } from '../../layouts/DashboardLayout';

interface ApiEndpointDoc {
  method: 'GET' | 'POST' | 'PATCH';
  path: string;
  role: string;
  summary: string;
  headers?: string;
  requestExample?: string;
  responseExample: string;
  errors: string;
}

const ENDPOINTS: ApiEndpointDoc[] = [
  {
    method: 'POST',
    path: '/api/orders',
    role: 'CUSTOMER',
    summary: 'Create an order idempotently with server-side Decimal pricing.',
    headers: 'Authorization: Bearer <jwt>\nIdempotency-Key: <unique-key>',
    requestExample: `{\n  "restaurant_id": "uuid",\n  "items": [{ "menu_item_id": "uuid", "quantity": 2 }],\n  "delivery_address": "Dakbunglow Chauraha, Patna",\n  "delivery_lat": 25.609,\n  "delivery_lng": 85.138\n}`,
    responseExample: `{\n  "id": "uuid",\n  "order_number": "TL-A1B2C3D4",\n  "status": "PLACED",\n  "payment_status": "PENDING",\n  "total": "420.00"\n}`,
    errors: '400 missing key • 403 non-customer • 409 closed / sold out / key conflict',
  },
  {
    method: 'POST',
    path: '/api/orders/{id}/status',
    role: 'CUSTOMER / RESTAURANT / RIDER / ADMIN',
    summary: 'Advance order along the strict lifecycle state machine.',
    headers: 'Authorization: Bearer <jwt>',
    requestExample: `{\n  "status": "ACCEPTED",\n  "note": "Preparing fresh"\n}`,
    responseExample: `{ "id": "uuid", "status": "ACCEPTED", "payment_status": "SUCCEEDED" }`,
    errors: '403 wrong role/owner • 409 unpaid accept or illegal transition',
  },
  {
    method: 'POST',
    path: '/api/payments/webhook',
    role: 'HMAC-SHA256 Signed',
    summary: 'Verify raw-body HMAC payment webhook idempotently.',
    headers: 'X-Signature: t=<unix-seconds>,v1=<hex-hmac>',
    requestExample: `{\n  "id": "evt_001",\n  "type": "payment.succeeded",\n  "data": { "order_id": "uuid", "amount": 420.0 }\n}`,
    responseExample: `{ "status": "processed", "event_id": "evt_001", "payment_status": "SUCCEEDED" }`,
    errors: '400 amount mismatch • 401 invalid/expired signature • 404 order not found',
  },
  {
    method: 'POST',
    path: '/api/riders/{id}/location',
    role: 'RIDER (owner) / ADMIN',
    summary: 'Ingest GPS ping (monotonic timestamp + jump guard + Redis GEO).',
    headers: 'Authorization: Bearer <jwt>',
    requestExample: `{ "lat": 25.6012, "lng": 85.1375, "heading": 90, "speed": 7.2, "accuracy": 5 }`,
    responseExample: `{ "rider_id": "uuid", "is_online": true, "is_available": true, "active_orders_notified": 1 }`,
    errors: '403 wrong rider • 422 impossible GPS jump • 429 per-rider rate limit',
  },
  {
    method: 'GET',
    path: '/api/riders/{id}/offers',
    role: 'RIDER (owner) / ADMIN',
    summary: 'List active non-expired 30s delivery offers for this rider.',
    headers: 'Authorization: Bearer <jwt>',
    responseExample: `{ "offers": [{ "offer_id": "uuid", "order_id": "uuid", "distance_km": 0.6, "remaining_seconds": 24 }] }`,
    errors: '403 wrong rider',
  },
  {
    method: 'POST',
    path: '/api/riders/{id}/offers/{offerId}/accept',
    role: 'RIDER (owner) / ADMIN',
    summary: 'Atomically accept offer inside PostgreSQL FOR UPDATE lock (idempotent retry).',
    headers: 'Authorization: Bearer <jwt>',
    responseExample: `{ "assignment_id": "uuid", "order_id": "uuid", "rider_id": "uuid", "status": "ASSIGNED" }`,
    errors: '403 wrong rider • 409 expired / offline / capacity / already assigned',
  },
  {
    method: 'GET',
    path: '/api/orders/{id}',
    role: 'Order Owner / ADMIN',
    summary: 'Fetch authoritative order details, snapshot items, rider, and timeline.',
    headers: 'Authorization: Bearer <jwt>',
    responseExample: `{ "id": "uuid", "status": "PICKED_UP", "payment_status": "SUCCEEDED", "total": "420.00", "items": [], "events": [] }`,
    errors: '403 unauthorized • 404 not found',
  },
  {
    method: 'POST',
    path: '/api/support/ask',
    role: 'Authenticated',
    summary: 'Grounded AI Support with automatic order context & RBAC tool calling.',
    headers: 'Authorization: Bearer <jwt>',
    requestExample: `{ "message": "Where is my order?" }`,
    responseExample: `{ "answer": "Your order TL-XXXX is...", "order_context_mode": "auto_detected", "provider": "Local Fallback", "grounded": true }`,
    errors: '401 unauthenticated • 429 rate limited',
  },
  {
    method: 'POST',
    path: '/api/eval/actors',
    role: 'EVAL_MODE=true only',
    summary: 'Provision DB-backed riders, restaurants, customers, and JWT tokens.',
    requestExample: `{ "riders": 2, "restaurants": 2, "customers": 2, "near": { "lat": 25.5941, "lng": 85.1376 }, "rider_capacity": 2 }`,
    responseExample: `{ "riders": [{ "id": "uuid", "token": "jwt", "capacity": 2 }], "restaurants": [...], "customers": [...] }`,
    errors: '403 when EVAL_MODE=false',
  },
];

const CopyButton: React.FC<{ value: string }> = ({ value }) => {
  const [copied, setCopied] = useState(false);
  const copy = () => {
    navigator.clipboard?.writeText(value);
    setCopied(true);
    setTimeout(() => setCopied(false), 1500);
  };
  return (
    <button
      type="button"
      onClick={copy}
      className="inline-flex items-center gap-1 rounded-lg border border-white/10 bg-elevated px-2 py-1 text-[10px] font-semibold text-ink-muted hover:text-ink"
    >
      {copied ? <Check className="h-3 w-3 text-mint" /> : <Copy className="h-3 w-3" />}
      {copied ? 'Copied' : 'Copy'}
    </button>
  );
};

export const DeveloperDocsPage: React.FC = () => {
  const swaggerUrl = `${window.location.protocol}//${window.location.hostname}:8000/docs`;
  const wsSnippet = `ws://localhost:8000/ws/orders/{order_id}/track?token=<jwt-access-token>
# Or use short-lived single-use ticket from POST /api/auth/ws-ticket:
ws://localhost:8000/ws/orders/{order_id}/track?ticket=<30s-ticket>

# SSE Fallback:
curl -N -H "Authorization: Bearer <jwt>" http://localhost:8000/api/orders/{order_id}/track`;

  return (
    <DashboardLayout title="Developer API Docs">
      <div className="space-y-6">
        <div className="flex flex-col justify-between gap-4 rounded-3xl border border-tomato/25 bg-gradient-to-br from-[#211019] via-card to-surface p-7 shadow-floating sm:flex-row sm:items-center">
          <div>
            <span className="inline-flex items-center gap-1.5 text-xs font-bold uppercase tracking-[0.2em] text-tomato-orange">
              <Code2 className="h-4 w-4" /> OpenAPI 3.1 Contract
            </span>
            <h2 className="mt-1.5 text-2xl font-extrabold text-ink">Interactive Swagger UI</h2>
            <p className="mt-1 text-sm text-ink-muted">
              Full schemas, JWT auth, error codes, and copyable examples for every endpoint.
            </p>
          </div>
          <a
            href={swaggerUrl}
            target="_blank"
            rel="noreferrer"
            className="btn-elastic cta-gradient inline-flex items-center gap-2 rounded-xl px-5 py-3 text-sm font-bold text-white shadow-glow"
          >
            Open /docs <ExternalLink className="h-4 w-4" />
          </a>
        </div>

        <div className="space-y-4">
          {ENDPOINTS.map((ep) => (
            <div key={ep.path} className="overflow-hidden rounded-2xl border border-white/10 bg-card shadow-card">
              <div className="flex flex-wrap items-center justify-between gap-2 border-b border-white/10 bg-surface px-5 py-3.5">
                <div className="flex items-center gap-3">
                  <span
                    className={`w-14 rounded-lg py-0.5 text-center font-mono text-[11px] font-bold ${
                      ep.method === 'POST' ? 'bg-tomato-soft text-tomato' : 'bg-blue-500/15 text-blue-300'
                    }`}
                  >
                    {ep.method}
                  </span>
                  <code className="font-mono text-xs font-semibold text-ink">{ep.path}</code>
                </div>
                <span className="inline-flex items-center gap-1 rounded-full border border-white/10 bg-elevated px-2.5 py-0.5 text-[10px] font-semibold text-ink-muted">
                  <Lock className="h-2.5 w-2.5 text-mint" /> {ep.role}
                </span>
              </div>

              <div className="space-y-3 p-5 text-xs">
                <p className="text-ink-muted">{ep.summary}</p>
                {ep.headers && (
                  <div>
                    <p className="mb-1 text-[10px] font-bold uppercase tracking-wider text-ink-muted">Headers</p>
                    <pre className="overflow-x-auto rounded-xl border border-white/5 bg-surface p-3 font-mono text-[11px] text-amberwarn">{ep.headers}</pre>
                  </div>
                )}
                <div className="grid grid-cols-1 gap-3 lg:grid-cols-2">
                  {ep.requestExample && (
                    <div>
                      <div className="mb-1 flex items-center justify-between">
                        <span className="text-[10px] font-bold uppercase tracking-wider text-ink-muted">Example Request</span>
                        <CopyButton value={ep.requestExample} />
                      </div>
                      <pre className="overflow-x-auto rounded-xl border border-white/5 bg-surface p-3 font-mono text-[11px] text-ink">{ep.requestExample}</pre>
                    </div>
                  )}
                  <div className={ep.requestExample ? '' : 'lg:col-span-2'}>
                    <div className="mb-1 flex items-center justify-between">
                      <span className="text-[10px] font-bold uppercase tracking-wider text-ink-muted">Example Response</span>
                      <CopyButton value={ep.responseExample} />
                    </div>
                    <pre className="overflow-x-auto rounded-xl border border-white/5 bg-surface p-3 font-mono text-[11px] text-mint">{ep.responseExample}</pre>
                  </div>
                </div>
                <p className="text-[11px] text-ink-muted">
                  <strong className="text-crimson">Errors:</strong> {ep.errors}
                </p>
              </div>
            </div>
          ))}
        </div>

        <div className="rounded-2xl border border-white/10 bg-card p-5 shadow-card">
          <div className="mb-3 flex items-center justify-between">
            <h3 className="flex items-center gap-2 text-sm font-bold text-ink">
              <Radio className="h-4 w-4 text-mint" /> WebSocket & SSE Live Tracking
            </h3>
            <CopyButton value={wsSnippet} />
          </div>
          <pre className="overflow-x-auto rounded-xl border border-white/5 bg-surface p-4 font-mono text-xs text-mint">
            {wsSnippet}
          </pre>
        </div>
      </div>
    </DashboardLayout>
  );
};
