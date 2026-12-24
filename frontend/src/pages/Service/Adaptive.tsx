import { Notice } from '../../components/common';
import { useAction } from '../../hooks/useAction';
import { saveAdaptive } from '../../services/services';
import type { ServiceDetail } from '../../types';
import { useWorkspace } from '../../workspace';

export function Adaptive({ serviceId, state, onSaved }: { serviceId: number; state: NonNullable<ServiceDetail['adaptive']>; onSaved: () => void }) {
  const { canManage } = useWorkspace();
  const { busy, feedback, run } = useAction();
  const known = ([['CPU', state.cpu], ['Memory', state.memory]] as const).flatMap(([label, value]) => (value ? [{ label, ...value }] : []));
  const missing = state.needed_days - state.days;
  return (
    <div className="mt-6 border-t border-line pt-4">
      {feedback ? <Notice tone={feedback.tone}>{feedback.text}</Notice> : null}
      <label className="flex min-h-[2.5rem] items-center gap-3 text-sm font-semibold">
        <input type="checkbox" className="h-4 w-4 shrink-0 accent-[rgb(var(--accent))]" disabled={!canManage || busy} checked={state.enabled} onChange={(event) => { const enabled = event.target.checked; void run(async (token) => { await saveAdaptive(serviceId, enabled, token); onSaved(); return null; }); }} />
        Also warn about unusual load
      </label>
      <p className="max-w-[75ch] text-sm text-muted">Compares the last 10 minutes with the same time of day on the last 14 days. The limits above still apply.</p>
      {known.length ? (
        <ul className="mt-2 text-sm">{known.map(({ label, usual, limit }) => <li key={label}>{label} is usually about {Math.round(usual)}% at this time. {limit > 100 ? 'It varies too much to call anything unusual.' : `Above ${Math.round(limit)}% is unusual.`}</li>)}</ul>
      ) : <p className="mt-2 text-sm">Still learning: it has data for {state.days} of the {state.needed_days} days it needs{missing > 0 && state.enabled ? ', and gives no warnings until then' : ''}.</p>}
    </div>
  );
}
