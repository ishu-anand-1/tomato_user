import React from 'react';
import { Flame } from 'lucide-react';

export const BrandLogo: React.FC<{ compact?: boolean; inverted?: boolean }> = ({
  compact = false,
  inverted = false,
}) => (
  <div className="flex items-center gap-2.5 select-none">
    <div className="relative flex h-9 w-9 shrink-0 items-center justify-center rounded-xl cta-gradient text-white shadow-glow">
      <Flame className="h-5 w-5" />
      <span
        className={`absolute -right-0.5 -top-0.5 h-2.5 w-2.5 rounded-full border-2 bg-sunshine ${
          inverted ? 'border-forest-dark' : 'border-white'
        }`}
      />
    </div>
    {!compact && (
      <div className="leading-none">
        <span
          className={`font-display text-base font-extrabold tracking-tight sm:text-lg ${
            inverted ? 'text-white' : 'text-forest-dark'
          }`}
        >
          TOMATO <span className={inverted ? 'text-sunshine' : 'text-tomato'}>LIVE</span>
        </span>
        <span
          className={`mt-0.5 block text-[9px] font-semibold uppercase tracking-[0.16em] ${
            inverted ? 'text-white/75' : 'text-ink-muted'
          }`}
        >
          Fresh • Fast • Live
        </span>
      </div>
    )}
  </div>
);

export const ThemeToggle: React.FC = () => (
  <span
    className="inline-flex h-8 items-center gap-1.5 rounded-full border border-forest-border bg-forest-soft px-2.5 text-[10px] font-bold uppercase tracking-wider text-forest"
    title="Real-time platform connected"
  >
    <span className="h-1.5 w-1.5 animate-pulse rounded-full bg-forest" />
    Live
  </span>
);

const STATUS_STYLES: Record<string, string> = {
  PLACED: 'bg-sunshine-soft text-[#8C6200] border-[#F0D97F]',
  ACCEPTED: 'bg-[#EBF4FF] text-[#1D5BA6] border-[#C4DCF8]',
  READY: 'bg-[#FFF0EC] text-[#C83D1B] border-[#F9CFC4]',
  PICKED_UP: 'bg-[#F3EEFF] text-[#5B36A8] border-[#D7C8F7]',
  DELIVERED: 'bg-forest-soft text-forest border-forest-border',
  CANCELLED: 'bg-[#FDECEC] text-[#B83232] border-[#F6C5C5]',
  SUCCEEDED: 'bg-forest-soft text-forest border-forest-border',
  PENDING: 'bg-sunshine-soft text-[#8C6200] border-[#F0D97F]',
  FAILED: 'bg-[#FDECEC] text-[#B83232] border-[#F6C5C5]',
};

export const StatusBadge: React.FC<{ status: string }> = ({ status }) => {
  const cls = STATUS_STYLES[status] || 'bg-cream text-ink-muted border-line';
  return (
    <span
      className={`inline-flex items-center gap-1.5 rounded-full border px-2.5 py-0.5 text-[11px] font-bold tracking-wide ${cls}`}
    >
      <span className="h-1.5 w-1.5 rounded-full bg-current" />
      {status.replace(/_/g, ' ')}
    </span>
  );
};

export const SkeletonCard: React.FC<{ className?: string }> = ({ className = 'h-32' }) => (
  <div className={`animate-pulse rounded-2xl border border-line bg-cream ${className}`} />
);

export const EmptyState: React.FC<{
  icon: React.ReactNode;
  title: string;
  description: string;
  action?: React.ReactNode;
}> = ({ icon, title, description, action }) => (
  <div className="flex flex-col items-center justify-center rounded-3xl border border-dashed border-forest-border bg-white px-6 py-14 text-center shadow-card">
    <div className="mb-4 flex h-14 w-14 items-center justify-center rounded-2xl bg-forest-soft text-forest">
      {icon}
    </div>
    <h3 className="text-lg font-bold text-forest-dark">{title}</h3>
    <p className="mt-1.5 max-w-md text-sm text-ink-muted">{description}</p>
    {action && <div className="mt-5">{action}</div>}
  </div>
);
