import React, { useState } from 'react';
import { useQuery } from '@tanstack/react-query';
import { Bike, Bot, CheckCircle2, ChefHat, Loader2, Send, ShieldCheck, Sparkles, Trash2 } from 'lucide-react';
import { api, extractApiError } from '../../services/api';
import type { AIHealthResponse, PendingAction, SupportAskResponse } from '../../types';

interface RoleAssistantPanelProps {
  role: 'RESTAURANT' | 'RIDER' | 'ADMIN';
  activeOrderId?: string;
  onActionCompleted?: () => void;
}

interface PanelMessage {
  role: 'user' | 'assistant';
  content: string;
  pendingAction?: PendingAction | null;
  provider?: string;
}

const ROLE_CONFIG = {
  RESTAURANT: {
    title: 'AI Kitchen Assistant',
    subtitle: 'Queue triage • Prep delays • 30-day revenue • Safe READY updates',
    accentBorder: 'border-forest-border',
    accentBadge: 'bg-forest-soft text-forest',
    icon: <ChefHat className="h-4 w-4 text-white" />,
    placeholder: 'Ask: pending orders, prep delays, top dishes, or "mark order ready"...',
    chips: [
      'Show pending orders',
      'Any preparation delays?',
      'Revenue & top dishes',
      'Mark order ready',
      'Ready orders waiting for rider',
    ],
  },
  RIDER: {
    title: 'AI Rider Assistant',
    subtitle: 'Active stop • Distance & geofence • Earnings • Safe pickup confirm',
    accentBorder: 'border-mint/30',
    accentBadge: 'bg-mint/15 text-mint',
    icon: <Bike className="h-4 w-4 text-white" />,
    placeholder: 'Ask: active delivery, distance, earnings, issues, or "confirm pickup"...',
    chips: [
      'My active delivery',
      'My earnings & history',
      'Check my online status',
      'Any GPS or offer issues?',
      'Confirm pickup',
    ],
  },
  ADMIN: {
    title: 'AI Ops Copilot',
    subtitle: 'SQL-aggregated KPIs • Dispatch & outbox health • Delays • Payment failures',
    accentBorder: 'border-blue-400/30',
    accentBadge: 'bg-blue-500/15 text-blue-600',
    icon: <ShieldCheck className="h-4 w-4 text-white" />,
    placeholder: 'Ask: platform overview, unassigned orders, delays, payment failures, health...',
    chips: [
      'Platform overview',
      'Show unassigned orders',
      'Delayed orders summary',
      'Top restaurants',
      'Payment failures',
      'Check system health',
    ],
  },
};

function renderBold(text: string): React.ReactNode {
  return text.split(/(\*\*[^*]+\*\*)/g).map((p, i) =>
    p.startsWith('**') && p.endsWith('**') ? (
      <strong key={i} className="font-bold text-ink">
        {p.slice(2, -2)}
      </strong>
    ) : (
      <React.Fragment key={i}>{p}</React.Fragment>
    )
  );
}

export const RoleAssistantPanel: React.FC<RoleAssistantPanelProps> = ({
  role,
  activeOrderId,
  onActionCompleted,
}) => {
  const cfg = ROLE_CONFIG[role];
  const [conversationId, setConversationId] = useState<string | undefined>(undefined);
  const [input, setInput] = useState('');
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [messages, setMessages] = useState<PanelMessage[]>([
    {
      role: 'assistant',
      content: `Ready to help! Tap a quick action below or ask anything in English or Hinglish about your live ${role.toLowerCase()} operations.`,
    },
  ]);

  const { data: health } = useQuery<AIHealthResponse>({
    queryKey: ['ai-support-health'],
    queryFn: async () => (await api.get('/api/support/health')).data,
    staleTime: 60000,
  });

  const ask = async (
    text: string,
    confirmAction?: { action: 'mark_order_ready' | 'confirm_order_pickup'; order_id: string }
  ) => {
    const trimmed = text.trim();
    if (!trimmed || loading) return;
    setError(null);
    setInput('');
    setMessages((prev) => [...prev, { role: 'user', content: trimmed }]);
    setLoading(true);
    try {
      const res = await api.post<SupportAskResponse>('/api/support/ask', {
        message: trimmed,
        order_id: confirmAction?.order_id || activeOrderId || undefined,
        conversation_id: conversationId,
        language: 'auto',
        confirm_action: confirmAction,
      });
      setConversationId(res.data.conversation_id);
      setMessages((prev) => [
        ...prev,
        {
          role: 'assistant',
          content: res.data.answer,
          pendingAction: res.data.pending_action,
          provider: res.data.provider,
        },
      ]);
      if (confirmAction && onActionCompleted) {
        onActionCompleted();
      }
    } catch (err) {
      setError(extractApiError(err));
    } finally {
      setLoading(false);
    }
  };

  return (
    <div className={`flex flex-col overflow-hidden rounded-3xl border ${cfg.accentBorder} bg-card shadow-card`}>
      <div className="flex flex-wrap items-center justify-between gap-3 border-b border-line bg-surface/60 px-5 py-3.5">
        <div className="flex items-center gap-3">
          <div className="cta-gradient flex h-9 w-9 items-center justify-center rounded-xl shadow-glow">
            {cfg.icon}
          </div>
          <div>
            <div className="flex items-center gap-2">
              <h3 className="text-sm font-bold text-ink">{cfg.title}</h3>
              <span className={`inline-flex items-center gap-1 rounded-full px-2 py-0.5 text-[10px] font-bold ${cfg.accentBadge}`}>
                <Sparkles className="h-2.5 w-2.5" /> {health?.status === 'ready' ? health.provider.toUpperCase() : 'LIVE DB'}
              </span>
            </div>
            <p className="text-[11px] text-ink-muted">{cfg.subtitle}</p>
          </div>
        </div>
        <button
          type="button"
          onClick={() => {
            setConversationId(undefined);
            setError(null);
            setMessages([{ role: 'assistant', content: 'Chat cleared. How can I help?' }]);
          }}
          title="Clear chat"
          className="rounded-lg border border-line bg-elevated p-1.5 text-ink-muted hover:text-crimson"
        >
          <Trash2 className="h-3.5 w-3.5" />
        </button>
      </div>

      <div className="max-h-80 space-y-3 overflow-y-auto p-4">
        {messages.map((m, i) => (
          <div key={i} className={`flex ${m.role === 'user' ? 'justify-end' : 'justify-start'}`}>
            <div
              className={`max-w-[90%] rounded-2xl px-3.5 py-2.5 text-xs leading-relaxed ${
                m.role === 'user'
                  ? 'cta-gradient rounded-br-sm text-white'
                  : 'rounded-bl-sm border border-line bg-elevated text-ink'
              }`}
            >
              <div className="whitespace-pre-wrap">{renderBold(m.content)}</div>
              {m.pendingAction && (
                <div className="mt-2.5 rounded-xl border border-mint/30 bg-mint/10 p-2.5">
                  <p className="text-[11px] text-ink">{m.pendingAction.description}</p>
                  <button
                    type="button"
                    disabled={loading}
                    onClick={() =>
                      ask(
                        `Confirm ${m.pendingAction!.target_status} for ${m.pendingAction!.order_number}`,
                        { action: m.pendingAction!.action, order_id: m.pendingAction!.order_id }
                      )
                    }
                    className="mt-2 inline-flex items-center gap-1 rounded-full bg-forest px-3.5 py-1.5 text-[11px] font-extrabold text-white disabled:opacity-50"
                  >
                    <CheckCircle2 className="h-3 w-3" /> {m.pendingAction.label}
                  </button>
                </div>
              )}
              {m.provider && (
                <p className="mt-1.5 text-[9px] text-ink-muted/75">{m.provider}</p>
              )}
            </div>
          </div>
        ))}
        {loading && (
          <div className="flex items-center gap-2 text-xs text-ink-muted">
            <Loader2 className="h-3.5 w-3.5 animate-spin text-tomato" /> Fetching live insights...
          </div>
        )}
        {error && (
          <p className="rounded-xl border border-[#F7C6C6] bg-[#FDECEC] px-3 py-2 text-[11px] text-crimson">
            {error}
          </p>
        )}
      </div>

      <div className="border-t border-line bg-surface/50 p-3.5">
        <div className="mb-2.5 flex flex-wrap gap-1.5">
          {cfg.chips.map((c) => (
            <button
              key={c}
              type="button"
              disabled={loading}
              onClick={() => ask(c)}
              className="rounded-full border border-line bg-elevated px-2.5 py-1 text-[10px] font-semibold text-ink-muted hover:border-tomato/50 hover:text-ink disabled:opacity-50"
            >
              {c}
            </button>
          ))}
        </div>
        <form
          onSubmit={(e) => {
            e.preventDefault();
            ask(input);
          }}
          className="flex gap-2"
        >
          <input
            value={input}
            onChange={(e) => setInput(e.target.value)}
            placeholder={cfg.placeholder}
            className="dark-input flex-1 rounded-xl px-3.5 py-2 text-xs"
          />
          <button
            type="submit"
            disabled={loading || !input.trim()}
            className="cta-gradient inline-flex items-center gap-1 rounded-xl px-4 py-2 text-xs font-bold text-white disabled:opacity-50"
          >
            <Send className="h-3.5 w-3.5" />
          </button>
        </form>
      </div>
    </div>
  );
};

export const AssistantBadgeIcon = Bot;
