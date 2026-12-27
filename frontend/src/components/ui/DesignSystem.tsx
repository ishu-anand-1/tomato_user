import React from 'react';
import { AlertCircle, CheckCircle2, Info, X } from 'lucide-react';

export const PageHeader: React.FC<{
  eyebrow?: string;
  title: string;
  description?: string;
  actions?: React.ReactNode;
}> = ({ eyebrow, title, description, actions }) => (
  <div className="flex flex-col justify-between gap-4 sm:flex-row sm:items-end">
    <div>
      {eyebrow && (
        <span className="text-[11px] font-bold uppercase tracking-[0.18em] text-forest">
          {eyebrow}
        </span>
      )}
      <h2 className="mt-1 text-2xl font-extrabold tracking-tight text-forest-dark sm:text-[28px]">
        {title}
      </h2>
      {description && <p className="mt-1 max-w-2xl text-sm text-ink-muted">{description}</p>}
    </div>
    {actions && <div className="flex flex-wrap items-center gap-2.5">{actions}</div>}
  </div>
);

export const StatCard: React.FC<{
  label: string;
  value: React.ReactNode;
  hint?: string;
  icon?: React.ReactNode;
  tone?: 'default' | 'primary' | 'success' | 'warning' | 'danger';
}> = ({ label, value, hint, icon, tone = 'default' }) => {
  const toneClass: Record<string, string> = {
    default: 'text-forest-dark',
    primary: 'text-tomato',
    success: 'text-forest',
    warning: 'text-[#9A6800]',
    danger: 'text-crimson',
  };
  return (
    <div className="rounded-2xl border border-line bg-white p-5 shadow-card transition-shadow hover:shadow-floating">
      <div className="flex items-start justify-between gap-3">
        <p className="text-[11px] font-bold uppercase tracking-wider text-ink-muted">{label}</p>
        {icon && (
          <span className="flex h-8 w-8 items-center justify-center rounded-xl bg-forest-soft text-forest">
            {icon}
          </span>
        )}
      </div>
      <p className={`mt-2 text-2xl font-extrabold tracking-tight sm:text-3xl ${toneClass[tone]}`}>
        {value}
      </p>
      {hint && <p className="mt-1 text-[11px] text-ink-muted">{hint}</p>}
    </div>
  );
};

export const SectionCard: React.FC<{
  title?: string;
  subtitle?: string;
  action?: React.ReactNode;
  children: React.ReactNode;
  className?: string;
}> = ({ title, subtitle, action, children, className = '' }) => (
  <section className={`rounded-3xl border border-line bg-white p-5 shadow-card sm:p-6 ${className}`}>
    {(title || action) && (
      <div className="mb-4 flex flex-wrap items-center justify-between gap-2">
        <div>
          {title && <h3 className="text-base font-bold text-forest-dark">{title}</h3>}
          {subtitle && <p className="mt-0.5 text-xs text-ink-muted">{subtitle}</p>}
        </div>
        {action}
      </div>
    )}
    {children}
  </section>
);

export const ToastBanner: React.FC<{
  variant: 'success' | 'error' | 'info';
  message: string;
  onDismiss?: () => void;
}> = ({ variant, message, onDismiss }) => {
  const styles = {
    success: 'border-forest-border bg-forest-soft text-forest',
    error: 'border-[#F6C5C5] bg-[#FDECEC] text-crimson',
    info: 'border-[#C4DCF8] bg-[#EBF4FF] text-[#1D5BA6]',
  }[variant];
  const Icon = variant === 'success' ? CheckCircle2 : variant === 'error' ? AlertCircle : Info;
  return (
    <div className={`flex items-center justify-between gap-3 rounded-2xl border px-4 py-3 text-xs font-semibold ${styles}`}>
      <span className="flex items-center gap-2">
        <Icon className="h-4 w-4 shrink-0" />
        {message}
      </span>
      {onDismiss && (
        <button type="button" onClick={onDismiss} className="rounded p-0.5 opacity-70 hover:opacity-100">
          <X className="h-3.5 w-3.5" />
        </button>
      )}
    </div>
  );
};

export const ConfirmationDialog: React.FC<{
  open: boolean;
  title: string;
  description: string;
  confirmLabel?: string;
  cancelLabel?: string;
  destructive?: boolean;
  onConfirm: () => void;
  onCancel: () => void;
}> = ({
  open,
  title,
  description,
  confirmLabel = 'Confirm',
  cancelLabel = 'Cancel',
  destructive = false,
  onConfirm,
  onCancel,
}) => {
  if (!open) return null;
  return (
    <div className="fixed inset-0 z-50 flex items-center justify-center bg-forest-dark/45 p-4 backdrop-blur-sm">
      <div className="w-full max-w-sm rounded-3xl border border-line bg-white p-6 shadow-floating">
        <h3 className="text-lg font-extrabold text-forest-dark">{title}</h3>
        <p className="mt-2 text-sm text-ink-muted">{description}</p>
        <div className="mt-6 flex justify-end gap-2.5">
          <button
            type="button"
            onClick={onCancel}
            className="rounded-xl border border-line bg-cream px-4 py-2 text-xs font-semibold text-ink hover:bg-elevated"
          >
            {cancelLabel}
          </button>
          <button
            type="button"
            onClick={onConfirm}
            className={`rounded-xl px-4 py-2 text-xs font-bold text-white shadow-sm ${
              destructive ? 'bg-crimson hover:opacity-90' : 'cta-gradient'
            }`}
          >
            {confirmLabel}
          </button>
        </div>
      </div>
    </div>
  );
};
