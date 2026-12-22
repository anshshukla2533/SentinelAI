import { useEffect, useId, useRef, useState, type InputHTMLAttributes, type ReactNode, type SelectHTMLAttributes } from 'react';
import { AlertOctagon, AlertTriangle, Check, CheckCircle2, CircleDashed, CircleSlash, Copy, Info, WifiOff } from 'lucide-react';

export function LoadingScreen({ label }: { label: string }) {
  return (
    <div role="status" className="flex min-h-screen items-center justify-center text-muted">
      {label}
    </div>
  );
}

/** The reporting strip in miniature: three heartbeats and one missed. */
export function BrandMark({ className = 'h-7 w-7' }: { className?: string }) {
  return (
    <svg viewBox="0 0 24 24" className={className} aria-hidden="true">
      <g fill="currentColor">
        <rect x="2" y="11" width="4" height="10" rx="1" />
        <rect x="8" y="7" width="4" height="14" rx="1" />
        <rect x="20" y="4" width="3" height="17" rx="1" />
      </g>
      <rect x="14" y="18" width="4" height="3" rx="1" fill="#ff8080" />
    </svg>
  );
}

export function PageHeader({ title, description, children }: { title: string; description?: string; children?: ReactNode }) {
  return (
    <div className="mb-6 flex flex-wrap items-end justify-between gap-4">
      <div>
        <h1 className="text-2xl font-bold tracking-tight">{title}</h1>
        {description ? <p className="mt-1 max-w-[65ch] text-muted">{description}</p> : null}
      </div>
      {children ? <div className="flex flex-wrap items-center gap-2">{children}</div> : null}
    </div>
  );
}

export function Panel({ title, description, action, children, flush }: {
  title: string;
  description?: string;
  action?: ReactNode;
  children: ReactNode;
  /** Let tables run to the panel edge. */
  flush?: boolean;
}) {
  return (
    <section className="panel min-w-0">
      <div className="flex flex-wrap items-center justify-between gap-3 px-4 pb-1 pt-4">
        <div>
          <h2 className="font-semibold">{title}</h2>
          {description ? <p className="mt-0.5 max-w-[65ch] text-sm text-muted">{description}</p> : null}
        </div>
        {action}
      </div>
      <div className={flush ? 'mt-2 overflow-x-auto' : 'p-4'}>{children}</div>
    </section>
  );
}

const STATUS: Record<string, { tone: string; icon: typeof Check; label?: string }> = {
  healthy: { tone: 'text-ok', icon: CheckCircle2 },
  online: { tone: 'text-ok', icon: CheckCircle2 },
  resolved: { tone: 'text-ok', icon: CheckCircle2 },
  sent: { tone: 'text-ok', icon: CheckCircle2 },
  operational: { tone: 'text-ok', icon: CheckCircle2, label: 'Working' },
  answering: { tone: 'text-ok', icon: CheckCircle2, label: 'Answering' },
  not_answering: { tone: 'text-crit', icon: AlertOctagon, label: 'Not answering' },
  outage: { tone: 'text-crit', icon: AlertOctagon, label: 'Down' },
  degraded: { tone: 'text-warn', icon: AlertTriangle, label: 'Problems' },
  maintenance: { tone: 'text-info', icon: Info },
  unknown: { tone: 'text-muted', icon: CircleDashed, label: 'No recent data' },
  waiting: { tone: 'text-muted', icon: CircleDashed, label: 'Waiting for the first result' },
  warning: { tone: 'text-warn', icon: AlertTriangle },
  stale: { tone: 'text-warn', icon: AlertTriangle, label: 'Late' },
  investigating: { tone: 'text-info', icon: Info },
  pending: { tone: 'text-warn', icon: CircleDashed },
  critical: { tone: 'text-crit', icon: AlertOctagon },
  error: { tone: 'text-crit', icon: AlertOctagon },
  open: { tone: 'text-crit', icon: AlertOctagon },
  failed: { tone: 'text-crit', icon: AlertOctagon },
  offline: { tone: 'text-crit', icon: WifiOff },
  info: { tone: 'text-info', icon: Info },
  never_connected: { tone: 'text-muted', icon: CircleDashed, label: 'Never connected' },
  revoked: { tone: 'text-muted', icon: CircleSlash },
};

export function StatusBadge({ status }: { status: string }) {
  const { tone, icon: Icon, label } = STATUS[status] ?? { tone: 'text-muted', icon: CircleDashed, label: undefined };
  return (
    <span className={`inline-flex items-center gap-1.5 whitespace-nowrap text-sm font-semibold ${tone}`}>
      <Icon className="h-4 w-4 shrink-0" aria-hidden="true" />
      {label ?? status[0].toUpperCase() + status.slice(1)}
    </span>
  );
}

export function Notice({ tone, children }: { tone: 'error' | 'success' | 'warning'; children: ReactNode }) {
  const style = { error: 'border-crit/40 bg-crit/10', success: 'border-ok/40 bg-ok/10', warning: 'border-warn/40 bg-warn/10' }[tone];
  return (
    <div role={tone === 'error' ? 'alert' : 'status'} className={`mb-4 rounded-md border px-4 py-3 text-sm ${style}`}>
      {children}
    </div>
  );
}

export function EmptyState({ title, text, action }: { title: string; text?: string; action?: ReactNode }) {
  return (
    <div className="px-4 py-10 text-center">
      <p className="font-semibold">{title}</p>
      {text ? <p className="mx-auto mt-1 max-w-[52ch] text-sm text-muted">{text}</p> : null}
      {action ? <div className="mt-4">{action}</div> : null}
    </div>
  );
}

export function Skeleton({ rows = 4 }: { rows?: number }) {
  return (
    <div role="status" aria-label="Loading" className="space-y-3 p-4">
      {Array.from({ length: rows }, (_, index) => (
        <div key={index} className="h-5 animate-pulse rounded bg-sunken" style={{ width: `${92 - index * 11}%` }} />
      ))}
    </div>
  );
}

export function Field({ label, hint, ...input }: { label: string; hint?: string } & InputHTMLAttributes<HTMLInputElement>) {
  const id = useId();
  return (
    <div className="min-w-0">
      <label htmlFor={id} className="mb-1.5 block text-sm font-semibold">{label}</label>
      <input id={id} aria-describedby={hint ? `${id}-hint` : undefined} className="input" {...input} />
      {hint ? <p id={`${id}-hint`} className="mt-1.5 text-[0.8125rem] text-muted">{hint}</p> : null}
    </div>
  );
}

export function SelectField({ label, children, ...select }: { label: string } & SelectHTMLAttributes<HTMLSelectElement>) {
  const id = useId();
  return (
    <div className="min-w-0">
      <label htmlFor={id} className="mb-1.5 block text-sm font-semibold">{label}</label>
      <select id={id} className="input" {...select}>{children}</select>
    </div>
  );
}

export function Segmented<T extends string>({ label, options, value, onChange }: {
  label: string;
  options: readonly { value: T; label: string }[];
  value: T;
  onChange: (value: T) => void;
}) {
  return (
    <div role="group" aria-label={label} className="inline-flex rounded-md border border-line bg-panel p-0.5">
      {options.map((option) => (
        <button
          key={option.value}
          type="button"
          aria-pressed={option.value === value}
          onClick={() => onChange(option.value)}
          className={`min-h-[2.25rem] rounded px-3 text-sm font-semibold transition-colors ${option.value === value ? 'bg-accent text-on-accent' : 'text-muted hover:text-ink'}`}
        >
          {option.label}
        </button>
      ))}
    </div>
  );
}

/** Asks for a second click in place, so destructive actions never fire by accident. */
export function ConfirmButton({ label, confirmLabel, onConfirm, disabled }: {
  label: string;
  confirmLabel: string;
  onConfirm: () => void;
  disabled?: boolean;
}) {
  const [asking, setAsking] = useState(false);
  const confirmRef = useRef<HTMLButtonElement>(null);
  useEffect(() => {
    if (asking) confirmRef.current?.focus();
  }, [asking]);

  if (!asking) {
    return <button type="button" disabled={disabled} onClick={() => setAsking(true)} className="btn btn-small">{label}</button>;
  }
  return (
    <span className="inline-flex flex-wrap gap-2">
      <button ref={confirmRef} type="button" className="btn btn-small btn-danger" onClick={() => { setAsking(false); onConfirm(); }}>{confirmLabel}</button>
      <button type="button" className="btn btn-small" onClick={() => setAsking(false)}>Cancel</button>
    </span>
  );
}

export function CodeBlock({ code, label }: { code: string; label: string }) {
  const [status, setStatus] = useState<'idle' | 'copied' | 'failed'>('idle');
  const copy = async () => {
    try {
      await navigator.clipboard.writeText(code);
      setStatus('copied');
    } catch {
      setStatus('failed');
    }
    window.setTimeout(() => setStatus('idle'), 1800);
  };
  return (
    <div className="on-rail overflow-hidden rounded-md bg-rail text-rail-ink">
      <div className="flex items-center justify-between gap-3 border-b border-rail-ink/15 py-1.5 pl-4 pr-2 text-[0.8125rem] text-rail-muted">
        <span>{label}</span>
        <button type="button" onClick={() => void copy()} className="inline-flex min-h-[2rem] items-center gap-1.5 rounded px-2 font-semibold text-rail-ink hover:bg-rail-ink/10">
          {status === 'copied' ? <Check className="h-3.5 w-3.5" /> : <Copy className="h-3.5 w-3.5" />}
          <span aria-live="polite">{status === 'copied' ? 'Copied' : status === 'failed' ? 'Select and copy' : 'Copy'}</span>
        </button>
      </div>
      <pre tabIndex={0} className="overflow-x-auto p-4 text-[0.8125rem] leading-6"><code>{code}</code></pre>
    </div>
  );
}
