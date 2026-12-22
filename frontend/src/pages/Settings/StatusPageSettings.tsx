import { useState } from 'react';
import { Link } from 'react-router-dom';
import { Field, Notice, Panel, Skeleton } from '../../components/common';
import { fullTime, parseDate } from '../../format';
import { useAction } from '../../hooks/useAction';
import { useApi } from '../../hooks/useApi';
import { saveStatusPage } from '../../services/services';
import type { ServiceSummary, StatusPageRecord } from '../../types';
import { useWorkspace } from '../../workspace';

/** The value a date and time input needs, in the time zone of this browser. */
function localTime(value: string | null) {
  if (!value) return '';
  const date = parseDate(value);
  return new Date(date.getTime() - date.getTimezoneOffset() * 60000).toISOString().slice(0, 16);
}

function StatusPageForm({ page, services, onSaved }: { page: StatusPageRecord; services: ServiceSummary[]; onSaved: () => void }) {
  const { busy, feedback, run } = useAction();
  const [title, setTitle] = useState(page.title);
  const [slug, setSlug] = useState(page.slug ?? '');
  const [ends, setEnds] = useState(() => localTime(page.expires_at));
  const [names, setNames] = useState<Record<number, string>>(() => Object.fromEntries(page.services.map((item) => [item.id, item.name])));
  const chosen = services.filter((service) => names[service.id] !== undefined);

  const toggle = (service: ServiceSummary, on: boolean) => {
    const next = { ...names };
    if (on) next[service.id] = service.name;
    else delete next[service.id];
    setNames(next);
  };
  const save = (enabled: boolean) => void run(async (token) => {
    const saved = await saveStatusPage({ title, slug: slug.trim() || null, enabled, expires_at: ends ? new Date(ends).toISOString() : null, services: chosen.map((service) => ({ id: service.id, name: names[service.id] })) }, token);
    setSlug(saved.slug ?? '');
    onSaved();
    return { tone: 'success', text: enabled ? 'The page is public. Changes can take 15 seconds to show.' : 'The page is off. Its address no longer works.' };
  });

  return (
    <form onSubmit={(event) => { event.preventDefault(); save(true); }}>
      {feedback ? <Notice tone={feedback.tone}>{feedback.text}</Notice> : null}
      {page.enabled && page.expired ? <Notice tone="warning">This page ended on {fullTime(page.expires_at)}. Choose a new end date to publish it again.</Notice> : page.enabled ? <p className="mb-4 break-all text-sm">Public at <Link to={`/status/${page.slug}`} className="link">{`${window.location.origin}/status/${page.slug}`}</Link></p> : null}
      <div className="grid gap-4 sm:grid-cols-2">
        <Field label="Page title" value={title} onChange={(event) => setTitle(event.target.value)} maxLength={120} required />
        <Field label="Page address" value={slug} onChange={(event) => setSlug(event.target.value)} maxLength={64} placeholder="acme" autoComplete="off" hint="After /status/. Leave empty for one that is hard to guess." />
        <Field label="Ends on" type="datetime-local" value={ends} onChange={(event) => setEnds(event.target.value)} hint="The page turns itself off then. Leave empty to keep it public." />
      </div>
      <fieldset className="mt-4">
        <legend className="text-sm font-semibold">Services to show</legend>
        {services.length ? (
          <ul className="mt-1 divide-y divide-line">
            {services.map((service) => (
              <li key={service.id} className="flex flex-wrap items-center gap-x-4 gap-y-2 py-2">
                <label className="inline-flex min-h-[2.5rem] min-w-0 flex-1 basis-48 items-center gap-2 text-sm">
                  <input type="checkbox" className="h-4 w-4 shrink-0 accent-[rgb(var(--accent))]" checked={names[service.id] !== undefined} onChange={(event) => toggle(service, event.target.checked)} />
                  <span className="min-w-0 break-words">{service.name} <span className="text-muted">on {service.machine_name ?? service.hostname}</span></span>
                </label>
                {names[service.id] !== undefined ? <input className="input w-full sm:w-56" aria-label={`Public name of ${service.name}`} value={names[service.id]} onChange={(event) => setNames({ ...names, [service.id]: event.target.value })} maxLength={120} required /> : null}
              </li>
            ))}
          </ul>
        ) : <p className="mt-1 text-sm text-muted">Services appear here once an agent reports them.</p>}
      </fieldset>
      <div className="mt-4 flex flex-wrap gap-2">
        <button type="submit" className="btn btn-primary" disabled={busy || !chosen.length || !title.trim()}>{page.enabled ? 'Save changes' : 'Publish page'}</button>
        {page.enabled ? <button type="button" className="btn" disabled={busy} onClick={() => save(false)}>Turn off</button> : null}
      </div>
    </form>
  );
}

export function StatusPageSettings() {
  const { canManage } = useWorkspace();
  const page = useApi<StatusPageRecord>('/status-page');
  const services = useApi<ServiceSummary[]>(canManage ? '/services?limit=500' : null);
  const error = page.error || services.error;
  return (
    <Panel title="Public status page" description="Anyone with the address sees the services you choose, their uptime, and updates you mark as public. Never machine names, logs, or internal notes.">
      {error ? <Notice tone="error">{error}</Notice> : null}
      {!page.data || (canManage && !services.data) ? (error ? null : <Skeleton rows={2} />) : canManage ? (
        <StatusPageForm page={page.data} services={services.data ?? []} onSaved={page.refresh} />
      ) : page.data.enabled && !page.data.expired ? <Link to={`/status/${page.data.slug}`} className="link break-all text-sm">{`${window.location.origin}/status/${page.data.slug}`}</Link> : <p className="text-sm text-muted">The page is off.</p>}
    </Panel>
  );
}
