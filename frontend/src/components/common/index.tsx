import type { ReactNode } from 'react';
import { ArrowRight, Check, Shield } from 'lucide-react';

export function LoadingScreen({ label }: { label: string }) {
  return (
    <div className="flex min-h-screen items-center justify-center bg-[#050816] text-white">
      <div className="rounded-2xl border border-white/10 bg-white/5 px-6 py-4 text-sm text-white/70">{label}</div>
    </div>
  );
}

export function BrandMark({ compact, dark }: { compact?: boolean; dark?: boolean } = {}) {
  return (
    <div
      className={[
        'flex items-center justify-center rounded-2xl shadow-lg',
        compact ? 'h-12 w-12' : 'h-14 w-14',
        dark ? 'bg-gradient-to-br from-violet-500 to-fuchsia-500 text-white' : 'bg-gradient-to-br from-violet-400 to-fuchsia-500 text-white',
      ].join(' ')}
    >
      <Shield className={compact ? 'h-6 w-6' : 'h-7 w-7'} />
    </div>
  );
}

export function HeroChip({ label }: { label: string }) {
  return (
    <div className="rounded-full border border-white/10 bg-white/5 px-4 py-3 text-center text-sm text-white/75">
      <Check className="mr-2 inline h-4 w-4 text-violet-300" />
      {label}
    </div>
  );
}

export function SectionCard({ title, subtitle, children }: { title: string; subtitle: string; children: ReactNode }) {
  return (
    <section className="rounded-[2rem] border border-white/10 bg-[linear-gradient(180deg,rgba(12,18,39,0.96),rgba(8,13,28,0.96))] p-5 shadow-[0_30px_80px_rgba(0,0,0,0.28)] sm:p-6">
      <div className="mb-5 flex flex-col gap-2">
        <div className="text-3xl font-black tracking-tight">{title}</div>
        <div className="text-sm text-white/55">{subtitle}</div>
      </div>
      {children}
    </section>
  );
}

export function Card({ title, subtitle, children }: { title: string; subtitle?: string; children: ReactNode }) {
  return (
    <section className="rounded-[1.6rem] border border-white/10 bg-white/[0.04] p-5 shadow-[0_18px_60px_rgba(0,0,0,0.18)]">
      <div className="mb-4">
        <div className="text-lg font-bold">{title}</div>
        {subtitle ? <div className="mt-1 text-sm text-white/55">{subtitle}</div> : null}
      </div>
      {children}
    </section>
  );
}

export function Field({
  label,
  value,
  onChange,
  readOnly,
}: {
  label: string;
  value: string;
  onChange?: (value: string) => void;
  readOnly?: boolean;
}) {
  return (
    <label className="block">
      <span className="mb-2 block text-sm font-semibold text-white/75">{label}</span>
      <input
        value={value}
        onChange={(event) => onChange?.(event.target.value)}
        readOnly={readOnly}
        className="w-full rounded-2xl border border-white/10 bg-white/5 px-4 py-3 text-white outline-none transition placeholder:text-white/35 focus:border-violet-300/40 focus:ring-4 focus:ring-violet-500/10"
      />
    </label>
  );
}

export function SuccessBanner({ title, text }: { title: string; text: string }) {
  return (
    <div className="rounded-2xl border border-emerald-400/20 bg-emerald-500/10 px-4 py-4 text-emerald-50">
      <div className="font-semibold">{title}</div>
      <div className="mt-1 text-sm text-emerald-100/80">{text}</div>
    </div>
  );
}

export function EmptyStateMini({ text }: { text: string }) {
  return <div className="rounded-2xl border border-dashed border-white/15 bg-white/5 px-4 py-5 text-sm text-white/55">{text}</div>;
}

export function ConfigRow({ label, value }: { label: string; value: string }) {
  return (
    <div className="flex items-start justify-between gap-4 rounded-2xl border border-white/10 bg-white/5 px-3 py-3">
      <span className="text-white/45">{label}</span>
      <span className="max-w-[18rem] break-all text-right font-mono text-xs text-white">{value}</span>
    </div>
  );
}

export function UsageBar({ label, value, tone }: { label: string; value: number; tone: 'violet' | 'cyan' }) {
  return (
    <div className="space-y-1">
      <div className="flex items-center justify-between text-xs text-white/55">
        <span>{label}</span>
        <span>{Math.round(value)}%</span>
      </div>
      <div className="h-1.5 rounded-full bg-white/10">
        <div className={`h-1.5 rounded-full ${tone === 'violet' ? 'bg-violet-500' : 'bg-cyan-500'}`} style={{ width: `${Math.max(8, Math.min(100, value))}%` }} />
      </div>
    </div>
  );
}

export function average(values: number[]) {
  if (values.length === 0) return 0;
  return values.reduce((sum, value) => sum + value, 0) / values.length;
}

export function relativeTime(value?: string | null) {
  if (!value) return 'just now';
  const date = new Date(value);
  if (Number.isNaN(date.getTime())) return 'recently';
  const diff = Date.now() - date.getTime();
  const minutes = Math.max(1, Math.round(diff / 60000));
  if (minutes < 60) return `${minutes}m ago`;
  const hours = Math.round(minutes / 60);
  if (hours < 24) return `${hours}h ago`;
  return `${Math.round(hours / 24)}d ago`;
}

export function StatusBadge({ status }: { status: string }) {
  const tone =
    status === 'healthy' || status === 'resolved'
      ? 'bg-emerald-500/15 text-emerald-200 border-emerald-400/20'
      : status === 'warning' || status === 'investigating'
        ? 'bg-amber-500/15 text-amber-200 border-amber-400/20'
        : status === 'critical' || status === 'open'
          ? 'bg-red-500/15 text-red-200 border-red-400/20'
          : status === 'info'
            ? 'bg-sky-500/15 text-sky-200 border-sky-400/20'
            : 'bg-white/10 text-white/80 border-white/10';

  return <span className={`inline-flex items-center rounded-full border px-3 py-1 text-xs font-semibold capitalize ${tone}`}>{status}</span>;
}

export function KeyValueRow({ label, value }: { label: string; value: string }) {
  return (
    <div className="flex items-center justify-between rounded-2xl border border-white/10 bg-white/5 px-4 py-4">
      <div className="text-sm text-white/55">{label}</div>
      <div className="text-sm font-semibold">{value}</div>
    </div>
  );
}

export function LandingFeature({ title, text, onLearnMore }: { title: string; text: string; onLearnMore?: () => void }) {
  return (
    <div className="rounded-3xl border border-slate-200 bg-white p-5 shadow-[0_20px_60px_rgba(15,23,42,0.05)]">
      <div className="text-base font-bold text-slate-900">{title}</div>
      <p className="mt-3 text-sm leading-6 text-slate-600">{text}</p>
      <button type="button" onClick={onLearnMore} className="mt-4 inline-flex items-center gap-2 text-sm font-semibold text-violet-600 transition hover:text-violet-800">
        Learn more
        <ArrowRight className="h-4 w-4" />
      </button>
    </div>
  );
}
