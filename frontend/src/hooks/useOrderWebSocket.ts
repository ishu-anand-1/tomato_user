import { useEffect, useRef, useState } from 'react';
import { buildWsUrl, fetchWsTicket } from '../services/api';

export interface TrackingRiderInfo {
  id: string;
  full_name?: string | null;
  lat: number | null;
  lng: number | null;
  heading?: number | null;
  speed?: number | null;
  vehicle_type?: string;
  vehicle_number?: string | null;
  last_seen_at?: string | null;
  is_demo_simulation?: boolean;
}

export interface TrackingRouteInfo {
  provider: string;
  is_road_route: boolean;
  label: string;
  distance_km: number;
  geometry: Array<[number, number]>;
}

export interface TrackingSnapshot {
  type: string;
  event_id?: string;
  event_type?: string;
  sequence?: number;
  order_id: string;
  order_number?: string;
  status?: string;
  payment_status?: string;
  dispatch_status?: string;
  restaurant_name?: string;
  status_message?: string;
  pickup?: { lat: number; lng: number; address: string };
  delivery?: { lat: number; lng: number; address: string };
  rider?: TrackingRiderInfo | null;
  route?: TrackingRouteInfo | null;
  distance_km?: number | null;
  eta_minutes?: number | null;
  eta_is_approximate?: boolean;
  eta_status?: string;
  eta_note?: string;
  is_demo_simulation?: boolean;
  timestamp?: string;
}

export interface LiveEventEntry {
  event_type: string;
  message: string;
  timestamp: string;
}

export function useOrderWebSocket(orderId: string | undefined) {
  const [connected, setConnected] = useState(false);
  const [reconnecting, setReconnecting] = useState(false);
  const [tracking, setTracking] = useState<TrackingSnapshot | null>(null);
  const [lastUpdated, setLastUpdated] = useState<string | null>(null);
  const [eventsLog, setEventsLog] = useState<LiveEventEntry[]>([]);
  const reconnectRef = useRef<number | null>(null);
  const seenEventIdsRef = useRef<Set<string>>(new Set());
  const maxSeqRef = useRef<number>(0);

  useEffect(() => {
    if (!orderId) return;
    setTracking(null);
    setEventsLog([]);
    setLastUpdated(null);
    seenEventIdsRef.current.clear();
    maxSeqRef.current = 0;
    let active = true;
    let ws: WebSocket | null = null;
    let pingTimer: number | null = null;

    let attempt = 0;

    const connect = async () => {
      if (!active) return;
      const ticket = await fetchWsTicket();
      if (!active) return;
      const url = buildWsUrl(`/ws/orders/${orderId}/track`, ticket);
      ws = new WebSocket(url);

      ws.onopen = () => {
        if (!active) return;
        attempt = 0;
        setConnected(true);
        setReconnecting(false);
        pingTimer = window.setInterval(() => {
          if (ws?.readyState === WebSocket.OPEN) {
            ws.send('ping');
          }
        }, 20000);
      };

      ws.onmessage = (evt) => {
        try {
          const data = JSON.parse(evt.data) as TrackingSnapshot;
          if (data.type === 'ping' || data.type === 'pong') return;
          // Deduplicate repeated outbox/pubsub deliveries & ignore stale out-of-order sequences
          if (data.event_id) {
            if (seenEventIdsRef.current.has(data.event_id)) return;
            seenEventIdsRef.current.add(data.event_id);
          }
          if (typeof data.sequence === 'number' && data.sequence > 0) {
            if (data.sequence < maxSeqRef.current) return;
            maxSeqRef.current = data.sequence;
          }
          const nowIso = data.timestamp || new Date().toISOString();
          setLastUpdated(nowIso);

          if (data.status_message) {
            setEventsLog((prev) => {
              const evtName = data.event_type || data.type;
              if (prev.length > 0 && prev[0].message === data.status_message && prev[0].event_type === evtName) {
                return prev;
              }
              return [{ event_type: evtName, message: data.status_message!, timestamp: nowIso }, ...prev].slice(0, 12);
            });
          }

          setTracking((prev) => {
            if (data.type === 'snapshot') return data;
            const nextStatus = data.status || prev?.status;
            const movedPastPlaced = !!nextStatus && nextStatus !== 'PLACED';
            const clearStalePlacedEta =
              movedPastPlaced &&
              data.eta_note === undefined &&
              prev?.eta_status === 'UNAVAILABLE_PENDING_CONFIRMATION';
            return {
              ...(prev || { order_id: orderId, type: 'snapshot' }),
              ...data,
              rider: data.rider !== undefined ? { ...(prev?.rider || {}), ...data.rider } as TrackingRiderInfo : prev?.rider,
              route: data.route !== undefined ? data.route : prev?.route,
              status: nextStatus,
              payment_status: data.payment_status || prev?.payment_status,
              dispatch_status: data.dispatch_status || prev?.dispatch_status,
              status_message: data.status_message || prev?.status_message,
              eta_minutes: data.eta_minutes !== undefined ? data.eta_minutes : clearStalePlacedEta ? null : prev?.eta_minutes,
              eta_status: data.eta_status !== undefined ? data.eta_status : clearStalePlacedEta ? undefined : prev?.eta_status,
              eta_note: data.eta_note !== undefined ? data.eta_note : clearStalePlacedEta ? undefined : prev?.eta_note,
              is_demo_simulation: data.is_demo_simulation ?? prev?.is_demo_simulation,
            };
          });
        } catch {
          // ignore malformed messages
        }
      };

      ws.onclose = () => {
        if (!active) return;
        setConnected(false);
        setReconnecting(true);
        if (pingTimer) clearInterval(pingTimer);
        attempt = Math.min(attempt + 1, 6);
        const delayMs = Math.min(30000, 1500 * Math.pow(2, attempt) + Math.random() * 600);
        reconnectRef.current = window.setTimeout(connect, delayMs);
      };

      ws.onerror = () => {
        ws?.close();
      };
    };

    connect();

    return () => {
      active = false;
      if (pingTimer) clearInterval(pingTimer);
      if (reconnectRef.current) clearTimeout(reconnectRef.current);
      ws?.close();
    };
  }, [orderId]);

  return { connected, reconnecting, tracking, lastUpdated, eventsLog };
}
