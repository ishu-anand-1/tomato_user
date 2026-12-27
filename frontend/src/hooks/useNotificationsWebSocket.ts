import { useEffect, useRef } from 'react';
import { buildWsUrl, fetchWsTicket } from '../services/api';

/**
 * Authenticated live notification WebSocket hook using single-use tickets & exponential backoff.
 * Triggers `onEvent` whenever backend pushes a notification to the logged-in user's channel.
 */
export function useNotificationsWebSocket(
  enabled: boolean,
  onEvent: (payload: Record<string, unknown>) => void
) {
  const cbRef = useRef(onEvent);
  cbRef.current = onEvent;

  useEffect(() => {
    if (!enabled) return;
    let active = true;
    let ws: WebSocket | null = null;
    let pingTimer: number | null = null;
    let reconnectTimer: number | null = null;
    let attempt = 0;

    const connect = async () => {
      if (!active) return;
      const ticket = await fetchWsTicket();
      if (!active) return;
      const url = buildWsUrl('/ws/notifications', ticket);
      ws = new WebSocket(url);

      ws.onopen = () => {
        if (!active) return;
        attempt = 0;
        pingTimer = window.setInterval(() => {
          if (ws?.readyState === WebSocket.OPEN) {
            ws.send('ping');
          }
        }, 25000);
      };

      ws.onmessage = (evt) => {
        try {
          const data = JSON.parse(evt.data) as Record<string, unknown>;
          if (data.type === 'ping' || data.type === 'pong' || data.type === 'connected') return;
          cbRef.current(data);
        } catch {
          // ignore malformed messages
        }
      };

      ws.onclose = () => {
        if (!active) return;
        if (pingTimer) clearInterval(pingTimer);
        attempt = Math.min(attempt + 1, 6);
        const delayMs = Math.min(30000, 1500 * Math.pow(2, attempt) + Math.random() * 600);
        reconnectTimer = window.setTimeout(connect, delayMs);
      };

      ws.onerror = () => {
        ws?.close();
      };
    };

    connect();

    return () => {
      active = false;
      if (pingTimer) clearInterval(pingTimer);
      if (reconnectTimer) clearTimeout(reconnectTimer);
      ws?.close();
    };
  }, [enabled]);
}
