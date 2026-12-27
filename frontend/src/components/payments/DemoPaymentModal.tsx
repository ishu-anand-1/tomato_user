import React, { useState } from 'react';
import { motion, AnimatePresence } from 'framer-motion';
import {
  AlertTriangle,
  Banknote,
  CheckCircle2,
  CreditCard,
  Loader2,
  MapPin,
  RefreshCw,
  ShieldCheck,
  Smartphone,
  X,
} from 'lucide-react';
import { api, extractApiError } from '../../services/api';

export type DemoMethod = 'DEMO_UPI' | 'DEMO_CARD' | 'DEMO_COD';

export interface DemoPaymentSuccessInfo {
  payment_id: string;
  transaction_ref: string;
  order_id: string;
  order_number: string;
  amount: string;
  method: string;
  automation_started: boolean;
}

interface DemoPaymentModalProps {
  open: boolean;
  onClose: () => void;
  orderId: string;
  orderNumber?: string;
  amount: string;
  initialMethod?: DemoMethod;
  onSuccess: (info: DemoPaymentSuccessInfo) => void;
}

const METHODS: Array<{ id: DemoMethod; label: string; desc: string; icon: React.ReactNode }> = [
  { id: 'DEMO_UPI', label: 'Demo UPI', desc: 'Instant simulated UPI approval', icon: <Smartphone className="h-4 w-4" /> },
  { id: 'DEMO_CARD', label: 'Demo Card', desc: 'Simulated debit/credit (no card details)', icon: <CreditCard className="h-4 w-4" /> },
  { id: 'DEMO_COD', label: 'Demo Cash on Delivery', desc: 'Simulated pay-on-delivery confirmation', icon: <Banknote className="h-4 w-4" /> },
];

export const DemoPaymentModal: React.FC<DemoPaymentModalProps> = ({
  open,
  onClose,
  orderId,
  orderNumber,
  amount,
  initialMethod = 'DEMO_UPI',
  onSuccess,
}) => {
  const [method, setMethod] = useState<DemoMethod>(initialMethod);
  const [stage, setStage] = useState<'select' | 'processing' | 'success' | 'failed'>('select');
  const [errorMsg, setErrorMsg] = useState<string | null>(null);
  const [successInfo, setSuccessInfo] = useState<DemoPaymentSuccessInfo | null>(null);

  const runPayment = async (simulateFail: boolean) => {
    setStage('processing');
    setErrorMsg(null);
    try {
      // 1. Create (or reuse) authoritative Payment row in PostgreSQL
      const createRes = await api.post('/api/demo/payments/create', {
        order_id: orderId,
        method,
      });
      const paymentId = createRes.data.payment_id as string;

      // Brief visual beat so user clearly sees processing state
      await new Promise((r) => setTimeout(r, 900));

      if (simulateFail) {
        const failRes = await api.post(`/api/demo/payments/${paymentId}/simulate-failure`, {
          reason: 'Simulated payment decline (Demo Mode). No money was charged.',
        });
        setErrorMsg(failRes.data.message);
        setStage('failed');
        return;
      }

      // 2. Settle via shared internal payment-success handler + trigger demo restaurant/rider flow
      const okRes = await api.post(`/api/demo/payments/${paymentId}/simulate-success`);
      const info: DemoPaymentSuccessInfo = {
        payment_id: okRes.data.payment_id,
        transaction_ref: okRes.data.transaction_ref,
        order_id: okRes.data.order_id,
        order_number: okRes.data.order_number,
        amount: String(okRes.data.amount),
        method: okRes.data.method,
        automation_started: Boolean(okRes.data.automation_started),
      };
      setSuccessInfo(info);
      setStage('success');
    } catch (err) {
      setErrorMsg(extractApiError(err));
      setStage('failed');
    }
  };

  const resetAndClose = () => {
    setStage('select');
    setErrorMsg(null);
    setSuccessInfo(null);
    onClose();
  };

  return (
    <AnimatePresence>
      {open && (
        <div className="fixed inset-0 z-50 flex items-center justify-center bg-[#20232B]/40 p-4 backdrop-blur-sm">
          <motion.div
            initial={{ opacity: 0, scale: 0.94, y: 12 }}
            animate={{ opacity: 1, scale: 1, y: 0 }}
            exit={{ opacity: 0, scale: 0.95, y: 10 }}
            className="glass-panel relative w-full max-w-md overflow-hidden rounded-3xl p-6 shadow-floating"
          >
            {stage !== 'processing' && (
              <button
                onClick={resetAndClose}
                aria-label="Close payment modal"
                className="absolute right-4 top-4 rounded-lg p-1.5 text-ink-muted hover:bg-white/10 hover:text-ink"
              >
                <X className="h-4 w-4" />
              </button>
            )}

            {/* Demo safety banner */}
            <div className="mb-4 inline-flex items-center gap-1.5 rounded-full border border-[#F0D97F] bg-sunshine-soft px-3 py-1 text-[10px] font-extrabold uppercase tracking-wider text-[#8C6200]">
              <ShieldCheck className="h-3.5 w-3.5" /> DEMO / SIMULATED • No Real Money
            </div>

            {stage === 'select' && (
              <div>
                <h3 className="text-xl font-extrabold text-ink">Complete Demo Payment</h3>
                <p className="mt-1 text-xs text-ink-muted">
                  {orderNumber ? `Order ${orderNumber} • ` : ''}Amount verified by backend PostgreSQL.
                </p>

                <div className="mt-4 space-y-2.5">
                  {METHODS.map((m) => (
                    <button
                      key={m.id}
                      type="button"
                      onClick={() => setMethod(m.id)}
                      className={`flex w-full items-center gap-3 rounded-2xl border p-3.5 text-left transition-all ${
                        method === m.id
                          ? 'border-tomato bg-tomato/10 text-ink shadow-glow'
                          : 'border-line bg-surface text-ink-muted hover:border-white/25'
                      }`}
                    >
                      <div className={`flex h-9 w-9 items-center justify-center rounded-xl ${method === m.id ? 'cta-gradient text-white' : 'bg-elevated text-ink-muted'}`}>
                        {m.icon}
                      </div>
                      <div>
                        <p className="text-sm font-bold text-ink">{m.label}</p>
                        <p className="text-[11px] text-ink-muted">{m.desc}</p>
                      </div>
                    </button>
                  ))}
                </div>

                <div className="mt-5 flex items-center justify-between rounded-2xl border border-line bg-surface px-4 py-3 text-sm">
                  <span className="text-ink-muted">Total Payable</span>
                  <span className="text-lg font-extrabold text-tomato-orange">₹{amount}</span>
                </div>

                <button
                  onClick={() => runPayment(false)}
                  className="btn-elastic cta-gradient mt-4 w-full rounded-2xl py-3.5 text-sm font-extrabold text-white shadow-glow"
                >
                  PAY ₹{amount} NOW
                </button>
                <button
                  type="button"
                  onClick={() => runPayment(true)}
                  className="mt-2.5 w-full rounded-xl border border-line bg-elevated py-2 text-[11px] font-semibold text-ink-muted hover:border-crimson/40 hover:text-crimson"
                >
                  Simulate Payment Failure (Test Retry)
                </button>
              </div>
            )}

            {stage === 'processing' && (
              <div className="py-10 text-center">
                <div className="mx-auto flex h-16 w-16 items-center justify-center rounded-2xl bg-tomato/15 text-tomato">
                  <Loader2 className="h-9 w-9 animate-spin" />
                </div>
                <h3 className="mt-5 text-lg font-extrabold text-ink">Processing Demo Payment...</h3>
                <p className="mt-1.5 text-xs text-ink-muted">
                  Creating transaction in PostgreSQL & verifying order total...
                </p>
              </div>
            )}

            {stage === 'success' && successInfo && (
              <div className="py-4 text-center">
                <motion.div
                  initial={{ scale: 0 }}
                  animate={{ scale: 1 }}
                  transition={{ type: 'spring', stiffness: 260, damping: 18 }}
                  className="mx-auto flex h-16 w-16 items-center justify-center rounded-full bg-mint/20 text-mint shadow-[0_0_28px_rgba(32,214,138,0.45)]"
                >
                  <CheckCircle2 className="h-10 w-10" />
                </motion.div>
                <h3 className="mt-4 text-2xl font-extrabold text-ink">Payment Successful!</h3>
                <p className="mt-1 text-xs text-mint">Demo Payment confirmed in database</p>

                <div className="mt-5 space-y-2 rounded-2xl border border-line bg-surface p-4 text-left text-xs">
                  <div className="flex justify-between">
                    <span className="text-ink-muted">Transaction ID</span>
                    <span className="font-mono font-bold text-ink">{successInfo.transaction_ref}</span>
                  </div>
                  <div className="flex justify-between">
                    <span className="text-ink-muted">Order ID</span>
                    <span className="font-mono text-ink">{successInfo.order_number}</span>
                  </div>
                  <div className="flex justify-between">
                    <span className="text-ink-muted">Paid Amount</span>
                    <span className="font-bold text-mint">₹{successInfo.amount}</span>
                  </div>
                  <div className="flex justify-between">
                    <span className="text-ink-muted">Payment Method</span>
                    <span className="font-semibold text-ink">{successInfo.method.replace('_', ' ')} (Demo)</span>
                  </div>
                </div>

                {successInfo.automation_started && (
                  <p className="mt-3 rounded-xl border border-forest-border bg-forest-soft px-3 py-2 text-[11px] font-semibold text-forest">
                    Demo Restaurant Automation &amp; Live Bike GPS Simulation started!
                  </p>
                )}

                <button
                  onClick={() => {
                    onSuccess(successInfo);
                    resetAndClose();
                  }}
                  className="btn-elastic cta-gradient mt-5 inline-flex w-full items-center justify-center gap-2 rounded-2xl py-3.5 text-sm font-extrabold text-white shadow-glow"
                >
                  <MapPin className="h-4 w-4" /> Track My Order
                </button>
              </div>
            )}

            {stage === 'failed' && (
              <div className="py-5 text-center">
                <div className="mx-auto flex h-14 w-14 items-center justify-center rounded-full bg-crimson/20 text-crimson">
                  <AlertTriangle className="h-8 w-8" />
                </div>
                <h3 className="mt-4 text-xl font-extrabold text-ink">Payment Failed</h3>
                <p className="mt-1.5 text-xs text-ink-muted">
                  {errorMsg || 'Transaction could not be completed. Your order remains unpaid.'}
                </p>
                <div className="mt-5 flex gap-2.5">
                  <button
                    onClick={resetAndClose}
                    className="flex-1 rounded-xl border border-line bg-elevated py-2.5 text-xs font-bold text-ink"
                  >
                    Cancel
                  </button>
                  <button
                    onClick={() => setStage('select')}
                    className="btn-elastic cta-gradient inline-flex flex-1 items-center justify-center gap-1.5 rounded-xl py-2.5 text-xs font-bold text-white shadow-glow"
                  >
                    <RefreshCw className="h-3.5 w-3.5" /> Retry Payment
                  </button>
                </div>
              </div>
            )}
          </motion.div>
        </div>
      )}
    </AnimatePresence>
  );
};
