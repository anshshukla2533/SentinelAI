import { useState } from 'react';
import { Field, Notice, Panel, Skeleton } from '../../components/common';
import { RelatedList } from '../../components/device/RelatedList';
import { useAction } from '../../hooks/useAction';
import { useApi } from '../../hooks/useApi';
import { saveDependencies, saveTags } from '../../services/services';
import type { DependencyRecord, ServiceDetail, ServiceSummary } from '../../types';
import { useWorkspace } from '../../workspace';

function Choose({ service, chosen, onSave, onCancel, busy }: { service: ServiceDetail; chosen: number[]; onSave: (ids: number[]) => void; onCancel: () => void; busy: boolean }) {
  const { data, error } = useApi<ServiceSummary[]>('/services?limit=500');
  const [ids, setIds] = useState(chosen);
  const others = data?.filter((item) => item.id !== service.id);
  if (!others) return error ? <Notice tone="error">{error}</Notice> : <Skeleton rows={2} />;
  return (
    <form onSubmit={(event) => { event.preventDefault(); onSave(ids); }}>
      <fieldset>
        <legend className="text-sm font-semibold">{service.name} needs</legend>
        {others.length ? (
          <ul className="mt-1 max-h-72 overflow-y-auto">
            {others.map((item) => (
              <li key={item.id}>
                <label className="flex min-h-[2.5rem] items-center gap-2 text-sm">
                  <input type="checkbox" className="h-4 w-4 shrink-0 accent-[rgb(var(--accent))]" checked={ids.includes(item.id)} onChange={(event) => setIds(event.target.checked ? [...ids, item.id] : ids.filter((id) => id !== item.id))} />
                  <span className="min-w-0 break-words">{item.name} <span className="text-muted">on {item.machine_name ?? item.hostname}</span></span>
                </label>
              </li>
            ))}
          </ul>
        ) : <p className="mt-1 text-sm text-muted">There are no other services yet.</p>}
      </fieldset>
      <div className="mt-3 flex gap-2">
        <button type="submit" className="btn btn-primary" disabled={busy || !others.length}>Save</button>
        <button type="button" className="btn" disabled={busy} onClick={onCancel}>Cancel</button>
      </div>
    </form>
  );
}

export function Relations({ service, onChange }: { service: ServiceDetail; onChange: () => void }) {
  const { canEdit } = useWorkspace();
  const { data, error, refresh } = useApi<DependencyRecord>(`/services/${service.id}/dependencies`, 30000);
  const { busy, feedback, run } = useAction();
  const [choosing, setChoosing] = useState(false);
  const [tags, setTags] = useState<string | null>(null);

  const submitTags = () => void run(async (token) => {
    await saveTags(service.id, (tags ?? '').split(','), token);
    setTags(null);
    onChange();
    return { tone: 'success', text: 'Tags saved.' };
  });
  const submitNeeds = (ids: number[]) => void run(async (token) => {
    await saveDependencies(service.id, ids, token);
    setChoosing(false);
    refresh();
    return { tone: 'success', text: 'Dependencies saved.' };
  });

  return (
    <Panel title="Tags and dependencies" description="Tags group services on the Machines page. Dependencies show in an incident what else is affected and what may have caused it.">
      {feedback ? <Notice tone={feedback.tone}>{feedback.text}</Notice> : null}
      {error ? <Notice tone="error">{error}</Notice> : null}
      {tags === null ? (
        <div className="flex flex-wrap items-center gap-2 text-sm">
          {service.tags.length ? <ul aria-label="Tags" className="flex flex-wrap gap-2">{service.tags.map((tag) => <li key={tag} className="rounded-md border border-line px-2 py-0.5">{tag}</li>)}</ul> : <span className="text-muted">No tags.</span>}
          {canEdit ? <button type="button" className="btn btn-small" onClick={() => setTags(service.tags.join(', '))}>Edit tags</button> : null}
        </div>
      ) : (
        <form onSubmit={(event) => { event.preventDefault(); submitTags(); }}>
          <Field label="Tags" value={tags} onChange={(event) => setTags(event.target.value)} autoFocus maxLength={400} placeholder="production, payments" hint="Separate them with commas. Up to 10." />
          <div className="mt-3 flex gap-2">
            <button type="submit" className="btn btn-primary" disabled={busy}>Save tags</button>
            <button type="button" className="btn" disabled={busy} onClick={() => setTags(null)}>Cancel</button>
          </div>
        </form>
      )}

      <div className="mt-5 border-t border-line pt-4">
        {!data ? (error ? null : <Skeleton rows={2} />) : choosing ? (
          <Choose service={service} chosen={data.needs.filter((item) => item.direct).map((item) => item.id)} busy={busy} onSave={submitNeeds} onCancel={() => setChoosing(false)} />
        ) : (
          <>
            {data.needs.length ? <><h3 className="text-sm font-semibold">Needs</h3><RelatedList services={data.needs} /></> : <p className="text-sm text-muted">No dependencies recorded.</p>}
            {data.needed_by.length ? <><h3 className="mt-4 text-sm font-semibold">Needed by</h3><RelatedList services={data.needed_by} /></> : null}
            {canEdit ? <button type="button" className="btn btn-small mt-3" onClick={() => setChoosing(true)}>{data.needs.length ? 'Change dependencies' : 'Add dependencies'}</button> : null}
          </>
        )}
      </div>
    </Panel>
  );
}
