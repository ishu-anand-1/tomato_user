import React, { useMemo, useState } from 'react';
import { Link, useSearchParams } from 'react-router-dom';
import { useQuery } from '@tanstack/react-query';
import {
  Bot,
  Check,
  CheckCircle2,
  Cpu,
  Database,
  History,
  Loader2,
  MapPin,
  MessageSquare,
  Plus,
  RefreshCw,
  Send,
  ShoppingCart,
  Sparkles,
  Star,
  Store,
  Trash2,
  X,
} from 'lucide-react';
import { DashboardLayout } from '../../layouts/DashboardLayout';
import { FoodImage } from '../../components/common/FoodMedia';
import { useAuthStore } from '../../store/useAuthStore';
import { useCartStore } from '../../store/useCartStore';
import { api, extractApiError } from '../../services/api';
import type {
  AIHealthResponse,
  Order,
  PendingAction,
  RecommendedDishCard,
  SupportAskResponse,
  SupportOrderCard,
  ToolCallTrace,
} from '../../types';

interface ChatBubble {
  role: 'user' | 'assistant';
  content: string;
  timestamp: string;
  provider?: string;
  providerStatus?: string;
  dataSource?: string;
  contextMode?: string;
  orderNumber?: string | null;
  ambiguousOrders?: SupportOrderCard[];
  recommendations?: RecommendedDishCard[];
  pendingAction?: PendingAction | null;
  delayClassification?: string | null;
  toolCalls?: ToolCallTrace[];
}

const CONTEXT_LABELS: Record<string, string> = {
  auto_detected: 'Auto-detected',
  user_selected: 'Selected order',
  matched_order_number: 'Matched order #',
  multiple_active: 'Choose an order',
  food_recommendation: 'Food Match',
  general: 'General help',
  none: 'Account',
};

function renderFormattedText(text: string): React.ReactNode {
  const parts = text.split(/(\*\*[^*]+\*\*|\*[^*]+\*)/g);
  return parts.map((p, i) => {
    if (p.startsWith('**') && p.endsWith('**')) {
      return (
        <strong key={i} className="font-bold text-ink">
          {p.slice(2, -2)}
        </strong>
      );
    }
    if (p.startsWith('*') && p.endsWith('*') && p.length > 2) {
      return (
        <em key={i} className="italic text-ink-muted">
          {p.slice(1, -1)}
        </em>
      );
    }
    return <React.Fragment key={i}>{p}</React.Fragment>;
  });
}

export const SupportPage: React.FC = () => {
  const { user } = useAuthStore();
  const addItem = useCartStore((s) => s.addItem);
  const cartRestaurantId = useCartStore((s) => s.restaurantId);
  const cartCount = useCartStore((s) => s.itemCount());
  const isAdmin = user?.role === 'ADMIN';
  const [searchParams] = useSearchParams();
  const [selectedOrderId, setSelectedOrderId] = useState(searchParams.get('orderId') || '');
  const [conversationId, setConversationId] = useState<string | undefined>(undefined);
  const [input, setInput] = useState('');
  const [lastFailedMessage, setLastFailedMessage] = useState<string | null>(null);
  const [lastPrompt, setLastPrompt] = useState<string>('');
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [historyOpen, setHistoryOpen] = useState(false);
  const [addedItemIds, setAddedItemIds] = useState<Record<string, boolean>>({});
  const [cartNotice, setCartNotice] = useState<string | null>(null);
  const [messages, setMessages] = useState<ChatBubble[]>([
    {
      role: 'assistant',
      content:
        user?.role === 'RESTAURANT'
          ? 'Hi! I am your **AI Kitchen Assistant**. Ask about incoming orders, prep delays, revenue, top dishes, or ask me to mark a preparing order READY.'
          : user?.role === 'RIDER'
          ? 'Hi! I am your **AI Rider Assistant**. Ask about your active delivery, pickup/drop distance, availability, earnings, or confirm a pickup.'
          : user?.role === 'ADMIN'
          ? 'Hi! I am your **AI Ops Copilot**. Ask for platform KPIs, unassigned orders, delayed deliveries, dispatch metrics, payment failures, or system health.'
          : 'Hi! I am **TOMATO LIVE AI** — your smart food buddy & order assistant! Tell me what you\'re craving (e.g. *"bhai mujhe chicken khane ka man hea thora buttry type"*, *"something crispy and spicy"*, *"under 200"*) or ask about your live order status.',
      timestamp: new Date().toISOString(),
      provider: 'system',
    },
  ]);

  const { data: aiHealth } = useQuery<AIHealthResponse>({
    queryKey: ['ai-support-health'],
    queryFn: async () => (await api.get('/api/support/health')).data,
    staleTime: 60000,
  });

  const { data: orders = [] } = useQuery<Order[]>({
    queryKey: ['support-orders'],
    queryFn: async () => (await api.get('/api/orders?limit=25')).data,
  });

  const { data: conversations = [], refetch: refetchConversations } = useQuery<
    Array<{ id: string; title: string; order_id: string | null; updated_at: string }>
  >({
    queryKey: ['support-conversations'],
    queryFn: async () => (await api.get('/api/support/conversations?limit=30')).data,
  });

  const handleAddRecommendedDish = (dish: RecommendedDishCard, qty: number = 1) => {
    if (!dish.is_available || !dish.restaurant_open) {
      setCartNotice(`${dish.name} is currently unavailable.`);
      return;
    }
    const switching = cartRestaurantId && cartRestaurantId !== dish.restaurant_id && cartCount > 0;
    for (let i = 0; i < qty; i += 1) {
      addItem(dish.restaurant_id, dish.restaurant_name, parseFloat(dish.delivery_fee || '0'), {
        id: dish.menu_item_id,
        restaurant_id: dish.restaurant_id,
        category_id: null,
        name: dish.name,
        description: dish.description,
        price: dish.price,
        image_url: dish.image_url,
        is_veg: dish.is_veg,
        is_available: dish.is_available,
        prep_minutes: dish.prep_minutes,
      });
    }
    setAddedItemIds((prev) => ({ ...prev, [dish.menu_item_id]: true }));
    setCartNotice(
      switching
        ? `Cart updated to ${dish.restaurant_name}: added ${qty}× ${dish.name}`
        : `Added ${qty}× ${dish.name} to your cart!`
    );
    window.setTimeout(() => {
      setAddedItemIds((prev) => ({ ...prev, [dish.menu_item_id]: false }));
    }, 2200);
  };

  // Contextual quick suggestions (food cravings + order status aware)
  const suggestedChips = useMemo(() => {
    if (user?.role === 'RESTAURANT') {
      return ['Show pending orders', 'Any preparation delays?', 'Revenue & top dishes', 'Mark order ready'];
    }
    if (user?.role === 'RIDER') {
      return ['My active delivery', 'My earnings & history', 'Check my online status', 'Any GPS or offer issues?'];
    }
    if (user?.role === 'ADMIN') {
      return ['Platform overview', 'Show unassigned orders', 'Any payment failures?', 'Check system health'];
    }
    const active = selectedOrderId
      ? orders.find((o) => o.id === selectedOrderId)
      : orders.find((o) => !['DELIVERED', 'CANCELLED'].includes(o.status));
    if (active && ['ACCEPTED', 'READY', 'PICKED_UP'].includes(active.status)) {
      return [
        'Where is my order?',
        'When will my food arrive?',
        'Recommend buttery chicken',
        'Show crispy starters',
        'Find food under ₹200',
      ];
    }
    return [
      'Recommend buttery chicken',
      'Find spicy chicken',
      'Show crispy starters',
      'Find food under ₹200',
      'Suggest something creamy',
      "Recommend today's dinner",
    ];
  }, [user?.role, orders, selectedOrderId]);

  const loadConversation = async (convId: string, convOrderId: string | null) => {
    setError(null);
    setLastFailedMessage(null);
    setHistoryOpen(false);
    try {
      const res = await api.get<
        Array<{
          role: 'user' | 'assistant';
          content: string;
          provider?: string;
          delay_classification?: string | null;
          tool_calls?: ToolCallTrace[];
          created_at: string;
        }>
      >(`/api/support/conversations/${convId}/messages`);
      setConversationId(convId);
      setSelectedOrderId(convOrderId || '');
      setMessages(
        res.data.map((m) => ({
          role: m.role,
          content: m.content,
          timestamp: m.created_at,
          provider: m.provider,
          delayClassification: m.delay_classification,
          toolCalls: m.tool_calls,
        }))
      );
    } catch (err) {
      setError(extractApiError(err));
    }
  };

  const deleteSavedConversation = async (convId: string, e: React.MouseEvent) => {
    e.stopPropagation();
    try {
      await api.delete(`/api/support/conversations/${convId}`);
      if (conversationId === convId) clearChat();
      refetchConversations();
    } catch (err) {
      setError(extractApiError(err));
    }
  };

  const clearChat = () => {
    setConversationId(undefined);
    setError(null);
    setLastFailedMessage(null);
    setCartNotice(null);
    setMessages([
      {
        role: 'assistant',
        content: 'Started a fresh chat! Tell me what you feel like eating or ask about your orders.',
        timestamp: new Date().toISOString(),
        provider: 'system',
      },
    ]);
  };

  const sendMessage = async (
    text: string,
    overrideOrderId?: string,
    confirmAction?: { action: 'mark_order_ready' | 'confirm_order_pickup'; order_id: string }
  ) => {
    const trimmed = text.trim();
    if (!trimmed || loading) return;
    const effectiveOrderId = overrideOrderId !== undefined ? overrideOrderId : selectedOrderId;
    setError(null);
    setLastFailedMessage(null);
    setLastPrompt(trimmed);
    setInput('');
    setMessages((prev) => [
      ...prev,
      { role: 'user', content: trimmed, timestamp: new Date().toISOString() },
    ]);
    setLoading(true);
    try {
      const res = await api.post<SupportAskResponse>('/api/support/ask', {
        message: trimmed,
        order_id: effectiveOrderId || undefined,
        conversation_id: conversationId,
        language: 'auto',
        confirm_action: confirmAction,
      });
      setConversationId(res.data.conversation_id);
      if (res.data.order_id && !effectiveOrderId) {
        setSelectedOrderId(res.data.order_id);
      }
      // Execute validated cart action returned by backend (real DB item & availability verified)
      if (res.data.cart_action) {
        handleAddRecommendedDish(res.data.cart_action.item, res.data.cart_action.quantity);
      }
      refetchConversations();
      setMessages((prev) => [
        ...prev,
        {
          role: 'assistant',
          content: res.data.answer,
          timestamp: res.data.created_at,
          provider: res.data.provider,
          providerStatus: res.data.provider_status,
          dataSource: res.data.data_source || 'Live Data',
          contextMode: res.data.order_context_mode,
          orderNumber: res.data.order_number,
          ambiguousOrders: res.data.ambiguous_orders,
          recommendations: res.data.recommendations,
          pendingAction: res.data.pending_action,
          delayClassification: res.data.delay_classification,
          toolCalls: res.data.tool_calls,
        },
      ]);
    } catch (err) {
      setError(extractApiError(err));
      setLastFailedMessage(trimmed);
    } finally {
      setLoading(false);
    }
  };

  const healthDotColor =
    aiHealth?.status === 'ready'
      ? 'bg-mint shadow-[0_0_8px_#20D68A]'
      : aiHealth?.status === 'disabled'
      ? 'bg-crimson'
      : 'bg-amberwarn';

  return (
    <DashboardLayout title="AI Food Assistant & Support">
      <div className="mx-auto grid h-[calc(100vh-9rem)] max-w-6xl grid-cols-1 gap-4 lg:grid-cols-4">
        {/* Desktop History Sidebar */}
        <aside className="hidden flex-col overflow-hidden rounded-3xl border border-line bg-card shadow-card lg:flex">
          <div className="flex items-center justify-between border-b border-line px-4 py-3.5">
            <span className="text-xs font-bold uppercase tracking-wider text-ink-muted">History</span>
            <button
              onClick={clearChat}
              className="inline-flex items-center gap-1 rounded-lg bg-elevated px-2.5 py-1 text-[11px] font-bold text-ink hover:text-tomato"
            >
              <Plus className="h-3 w-3" /> New
            </button>
          </div>
          <div className="flex-1 space-y-1.5 overflow-y-auto p-3">
            {conversations.length === 0 ? (
              <p className="p-3 text-center text-[11px] text-ink-muted">No saved chats yet.</p>
            ) : (
              conversations.map((c) => (
                <div
                  key={c.id}
                  onClick={() => loadConversation(c.id, c.order_id)}
                  className={`group flex cursor-pointer items-start justify-between gap-2 rounded-xl px-3 py-2.5 text-left text-xs transition-all ${
                    conversationId === c.id
                      ? 'border border-tomato/30 bg-tomato/15 font-bold text-ink'
                      : 'text-ink-muted hover:bg-elevated hover:text-ink'
                  }`}
                >
                  <div className="flex min-w-0 items-start gap-2">
                    <MessageSquare className="mt-0.5 h-3.5 w-3.5 shrink-0 text-tomato-orange" />
                    <span className="line-clamp-2">{c.title}</span>
                  </div>
                  <button
                    type="button"
                    onClick={(e) => deleteSavedConversation(c.id, e)}
                    title="Delete conversation"
                    className="shrink-0 rounded p-0.5 text-ink-muted opacity-60 hover:text-crimson hover:opacity-100"
                  >
                    <Trash2 className="h-3.5 w-3.5" />
                  </button>
                </div>
              ))
            )}
          </div>
        </aside>

        {/* Mobile History Drawer */}
        {historyOpen && (
          <div className="fixed inset-0 z-50 flex bg-black/60 backdrop-blur-sm lg:hidden" onClick={() => setHistoryOpen(false)}>
            <div className="flex h-full w-72 flex-col bg-surface p-4 shadow-floating" onClick={(e) => e.stopPropagation()}>
              <div className="mb-3 flex items-center justify-between border-b border-line pb-3">
                <span className="text-xs font-bold uppercase tracking-wider text-ink-muted">Chat History</span>
                <button onClick={() => setHistoryOpen(false)} className="text-ink-muted hover:text-ink">
                  <X className="h-4 w-4" />
                </button>
              </div>
              <button
                onClick={() => { clearChat(); setHistoryOpen(false); }}
                className="mb-3 inline-flex items-center justify-center gap-1.5 rounded-xl bg-elevated py-2 text-xs font-bold text-ink"
              >
                <Plus className="h-3.5 w-3.5" /> New Conversation
              </button>
              <div className="flex-1 space-y-1.5 overflow-y-auto">
                {conversations.map((c) => (
                  <div
                    key={c.id}
                    onClick={() => loadConversation(c.id, c.order_id)}
                    className="flex cursor-pointer items-center justify-between gap-2 rounded-xl border border-line bg-card px-3 py-2 text-xs text-ink"
                  >
                    <span className="truncate">{c.title}</span>
                    <button onClick={(e) => deleteSavedConversation(c.id, e)} className="text-ink-muted hover:text-crimson">
                      <Trash2 className="h-3.5 w-3.5" />
                    </button>
                  </div>
                ))}
              </div>
            </div>
          </div>
        )}

        {/* Main Chat Panel */}
        <div className="flex flex-col overflow-hidden rounded-3xl border border-line bg-card shadow-floating lg:col-span-3">
          <div className="flex flex-col justify-between gap-3 border-b border-line bg-surface/60 px-5 py-4 sm:flex-row sm:items-center">
            <div className="flex items-center gap-3">
              <div className="cta-gradient flex h-10 w-10 items-center justify-center rounded-xl text-white shadow-glow">
                <Bot className="h-5 w-5" />
              </div>
              <div>
                <h2 className="text-sm font-bold text-ink">
                  {user?.role === 'RESTAURANT'
                    ? 'AI Kitchen Assistant'
                    : user?.role === 'RIDER'
                    ? 'AI Rider Assistant'
                    : user?.role === 'ADMIN'
                    ? 'AI Ops Copilot'
                    : 'Tomato Live AI Food Buddy'}
                </h2>
                <p className="flex items-center gap-1.5 text-[11px] text-ink-muted">
                  <span className={`inline-block h-2 w-2 rounded-full ${healthDotColor}`} />
                  {aiHealth?.status_label || 'Connecting...'}
                </p>
              </div>
            </div>

            <div className="flex items-center gap-2">
              <button
                type="button"
                onClick={() => setHistoryOpen(true)}
                className="rounded-xl border border-line bg-elevated p-2 text-ink-muted lg:hidden"
                aria-label="Open chat history"
              >
                <History className="h-4 w-4" />
              </button>
              <select
                value={selectedOrderId}
                onChange={(e) => setSelectedOrderId(e.target.value)}
                aria-label="Select order context"
                className="dark-input max-w-[190px] rounded-xl px-3 py-2 text-xs font-medium sm:max-w-none"
              >
                <option value="">Auto-detect order / food</option>
                {orders.map((o) => (
                  <option key={o.id} value={o.id}>
                    {o.order_number} — {o.status} (₹{o.total})
                  </option>
                ))}
              </select>
              <button
                type="button"
                onClick={clearChat}
                title="Start fresh chat"
                className="rounded-xl border border-line bg-elevated p-2 text-ink-muted hover:text-crimson"
              >
                <Trash2 className="h-4 w-4" />
              </button>
            </div>
          </div>

          {cartNotice && (
            <div className="flex items-center justify-between border-b border-mint/25 bg-mint/10 px-5 py-2 text-xs font-semibold text-mint">
              <span className="flex items-center gap-2">
                <CheckCircle2 className="h-4 w-4" /> {cartNotice}
              </span>
              <Link to="/customer/cart" className="underline hover:opacity-80">
                View Cart ({cartCount}) →
              </Link>
            </div>
          )}

          <div className="flex-1 space-y-4 overflow-y-auto p-5">
            {messages.map((m, idx) => (
              <div key={idx} className={`flex ${m.role === 'user' ? 'justify-end' : 'justify-start'}`}>
                <div
                  className={`max-w-[92%] rounded-2xl px-4 py-3 text-sm leading-relaxed ${
                    m.role === 'user'
                      ? 'cta-gradient rounded-br-sm text-white shadow-glow'
                      : 'rounded-bl-sm border border-line bg-elevated text-ink'
                  }`}
                >
                  {isAdmin && m.toolCalls && m.toolCalls.length > 0 && (
                    <div className="mb-2 flex flex-wrap gap-1.5">
                      {m.toolCalls.map((tc, i) => (
                        <span
                          key={i}
                          className="inline-flex items-center gap-1 rounded-md bg-[#EBF4FF] px-2 py-0.5 font-mono text-[10px] font-semibold text-[#1D5BA6]"
                        >
                          <Cpu className="h-3 w-3" /> {tc.tool}
                        </span>
                      ))}
                    </div>
                  )}

                  {m.delayClassification && m.delayClassification !== 'UNKNOWN' && (
                    <div className="mb-2">
                      <span className="inline-flex items-center gap-1 rounded-full bg-amberwarn/15 px-2.5 py-0.5 text-[10px] font-bold text-amberwarn">
                        <Sparkles className="h-3 w-3" /> {m.delayClassification.replace(/_/g, ' ')}
                      </span>
                    </div>
                  )}

                  <div className="whitespace-pre-wrap">{renderFormattedText(m.content)}</div>

                  {/* Smart Food Recommendation Cards (Real PostgreSQL Menu Items) */}
                  {m.recommendations && m.recommendations.length > 0 && (
                    <div className="mt-4 grid grid-cols-1 gap-3 sm:grid-cols-2">
                      {m.recommendations.map((dish) => {
                        const justAdded = !!addedItemIds[dish.menu_item_id];
                        return (
                          <div
                            key={`${dish.menu_item_id}-${dish.restaurant_id}`}
                            className="flex flex-col overflow-hidden rounded-2xl border border-line bg-surface shadow-card transition-all hover:border-tomato/40"
                          >
                            <div className="relative h-28 w-full overflow-hidden bg-cream">
                              <FoodImage
                                src={dish.image_url}
                                alt={dish.name}
                                hint={dish.restaurant_name}
                                className="h-full w-full object-cover"
                              />
                              <span
                                className={`absolute right-2 top-2 rounded-full px-2 py-0.5 text-[10px] font-extrabold text-white ${
                                  dish.restaurant_open ? 'bg-forest' : 'bg-forest-dark/80'
                                }`}
                              >
                                {dish.restaurant_open ? 'Open' : 'Closed'}
                              </span>
                            </div>

                            <div className="flex flex-1 flex-col justify-between p-3.5">
                              <div>
                                <div className="flex items-start justify-between gap-2">
                                  <div className="flex items-center gap-1.5">
                                    <span
                                      className={`h-2.5 w-2.5 shrink-0 rounded-sm border ${
                                        dish.is_veg ? 'border-mint bg-mint/30' : 'border-crimson bg-crimson/30'
                                      }`}
                                      title={dish.is_veg ? 'Vegetarian' : 'Non-Vegetarian'}
                                    />
                                    <h4 className="text-xs font-bold text-ink">{dish.name}</h4>
                                  </div>
                                  <span className="shrink-0 text-xs font-extrabold text-tomato-orange">
                                    ₹{dish.price}
                                  </span>
                                </div>

                                <div className="mt-1 flex flex-wrap items-center gap-2 text-[10px] text-ink-muted">
                                  <span className="inline-flex items-center gap-1">
                                    <Store className="h-3 w-3 text-tomato" /> {dish.restaurant_name}
                                  </span>
                                  {dish.restaurant_rating && (
                                    <span className="inline-flex items-center gap-0.5 text-mint">
                                      <Star className="h-2.5 w-2.5 fill-current" /> {dish.restaurant_rating}
                                    </span>
                                  )}
                                  {dish.distance_km != null && (
                                    <span className="inline-flex items-center gap-0.5">
                                      <MapPin className="h-2.5 w-2.5" /> {dish.distance_km} km
                                    </span>
                                  )}
                                </div>

                                {dish.tags && dish.tags.length > 0 && (
                                  <div className="mt-2 flex flex-wrap gap-1">
                                    {dish.tags.slice(0, 4).map((t) => (
                                      <span
                                        key={t}
                                        className="rounded-md bg-surface px-1.5 py-0.5 text-[9px] font-semibold uppercase tracking-wide text-ink-muted"
                                      >
                                        {t}
                                      </span>
                                    ))}
                                    {dish.is_alternative && (
                                      <span className="rounded-md bg-amberwarn/15 px-1.5 py-0.5 text-[9px] font-bold uppercase text-amberwarn">
                                        Alternative
                                      </span>
                                    )}
                                  </div>
                                )}

                                {dish.match_reason && (
                                  <p className="mt-1.5 text-[10px] text-ink-muted/90">{dish.match_reason}</p>
                                )}
                              </div>

                              <div className="mt-3 flex items-center gap-2 border-t border-line pt-2.5">
                                <button
                                  type="button"
                                  disabled={!dish.is_available || !dish.restaurant_open}
                                  onClick={() => handleAddRecommendedDish(dish, 1)}
                                  className={`btn-elastic inline-flex flex-1 items-center justify-center gap-1 rounded-xl px-2.5 py-1.5 text-[11px] font-bold transition-all disabled:cursor-not-allowed disabled:opacity-40 ${
                                    justAdded
                                      ? 'bg-mint text-white'
                                      : 'cta-gradient text-white shadow-glow'
                                  }`}
                                >
                                  {justAdded ? (
                                    <>
                                      <Check className="h-3 w-3" /> Added
                                    </>
                                  ) : (
                                    <>
                                      <ShoppingCart className="h-3 w-3" /> Add to Cart
                                    </>
                                  )}
                                </button>
                                <Link
                                  to={`/customer/restaurants/${dish.restaurant_id}`}
                                  className="rounded-xl border border-line bg-elevated px-2.5 py-1.5 text-[11px] font-semibold text-ink hover:border-tomato/50"
                                >
                                  View
                                </Link>
                              </div>
                            </div>
                          </div>
                        );
                      })}
                    </div>
                  )}

                  {/* Safe action confirmation button */}
                  {m.pendingAction && (
                    <div className="mt-3 rounded-xl border border-mint/30 bg-mint/10 p-3 text-xs">
                      <p className="text-ink">{m.pendingAction.description}</p>
                      <button
                        type="button"
                        disabled={loading}
                        onClick={() =>
                          sendMessage(
                            `Confirm ${m.pendingAction!.target_status} for ${m.pendingAction!.order_number}`,
                            m.pendingAction!.order_id,
                            { action: m.pendingAction!.action, order_id: m.pendingAction!.order_id }
                          )
                        }
                        className="mt-2 inline-flex items-center gap-1.5 rounded-full bg-forest px-3.5 py-1.5 font-extrabold text-white hover:opacity-90 disabled:opacity-50"
                      >
                        <CheckCircle2 className="h-3.5 w-3.5" /> {m.pendingAction.label}
                      </button>
                    </div>
                  )}

                  {/* Multiple active order disambiguation cards */}
                  {m.ambiguousOrders && m.ambiguousOrders.length > 0 && (
                    <div className="mt-3 grid grid-cols-1 gap-2 sm:grid-cols-2">
                      {m.ambiguousOrders.map((ord) => (
                        <button
                          key={ord.id}
                          type="button"
                          onClick={() => {
                            setSelectedOrderId(ord.id);
                            sendMessage(lastPrompt || 'Where is my order?', ord.id);
                          }}
                          className="rounded-xl border border-line bg-surface p-3 text-left text-xs transition-all hover:border-tomato/50"
                        >
                          <div className="flex items-center justify-between font-bold">
                            <span className="font-mono text-tomato-orange">{ord.order_number}</span>
                            <span className="text-[10px] text-mint">{ord.status}</span>
                          </div>
                          <p className="mt-0.5 truncate text-ink">{ord.restaurant_name || 'Restaurant'}</p>
                          <p className="mt-0.5 text-[10px] text-ink-muted">
                            ₹{ord.total} • {new Date(ord.created_at).toLocaleDateString()}
                          </p>
                        </button>
                      ))}
                    </div>
                  )}

                  <div className="mt-2.5 flex flex-wrap items-center gap-x-3 gap-y-1 text-[10px] text-ink-muted/80">
                    <span>{new Date(m.timestamp).toLocaleTimeString()}</span>
                    {m.provider && m.provider !== 'system' && <span>{m.provider}</span>}
                    {isAdmin && m.dataSource && (
                      <span className="inline-flex items-center gap-1">
                        <Database className="h-2.5 w-2.5" /> {m.dataSource}
                      </span>
                    )}
                    {m.contextMode && m.contextMode !== 'none' && (
                      <span>
                        {CONTEXT_LABELS[m.contextMode] || m.contextMode}
                        {m.orderNumber ? ` (${m.orderNumber})` : ''}
                      </span>
                    )}
                  </div>
                </div>
              </div>
            ))}

            {loading && (
              <div className="flex items-center gap-2 text-xs text-ink-muted">
                <Loader2 className="h-4 w-4 animate-spin text-tomato" /> Understanding your craving &amp; checking live menus...
              </div>
            )}

            {error && (
              <div className="flex flex-wrap items-center justify-between gap-2 rounded-xl border border-[#F7C6C6] bg-[#FDECEC] p-3 text-xs text-crimson">
                <span>{error}</span>
                {lastFailedMessage && (
                  <button
                    type="button"
                    onClick={() => sendMessage(lastFailedMessage)}
                    className="inline-flex items-center gap-1 rounded-full bg-crimson px-3 py-1 font-bold text-white hover:opacity-90"
                  >
                    <RefreshCw className="h-3 w-3" /> Retry
                  </button>
                )}
              </div>
            )}
          </div>

          <div className="border-t border-line bg-surface/60 p-4">
            <div className="mb-3 flex flex-wrap gap-2">
              {suggestedChips.map((q) => (
                <button
                  key={q}
                  type="button"
                  disabled={loading}
                  onClick={() => sendMessage(q)}
                  className="rounded-full border border-line bg-elevated px-3 py-1 text-[11px] font-semibold text-ink-muted hover:border-tomato/50 hover:text-ink disabled:opacity-50"
                >
                  {q}
                </button>
              ))}
            </div>

            <form
              onSubmit={(e) => {
                e.preventDefault();
                sendMessage(input);
              }}
              className="flex gap-2"
            >
              <input
                value={input}
                onChange={(e) => setInput(e.target.value)}
                placeholder='Try: "bhai mujhe chicken khane ka man hea thora buttry type" or "under 200"...'
                className="dark-input flex-1 rounded-xl px-4 py-2.5 text-sm"
              />
              <button
                type="submit"
                disabled={loading || !input.trim()}
                className="btn-elastic cta-gradient inline-flex items-center gap-1.5 rounded-xl px-5 py-2.5 text-sm font-bold text-white shadow-glow disabled:opacity-50"
              >
                <Send className="h-4 w-4" /> Send
              </button>
            </form>
          </div>
        </div>
      </div>
    </DashboardLayout>
  );
};
