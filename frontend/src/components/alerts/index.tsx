import { useState, type FormEvent } from 'react';
import { Link } from 'react-router-dom';
import { useAuth } from '../../auth';
import { downloadText, duration, errorMessage, formatPercent, fullTime, parseDate, relativeTime } from '../../format';
import { useApi } from '../../hooks/useApi';
import { useWorkspaceData } from '../../hooks/useWorkspaceData';
import { addIncidentNote, assignIncident, checkStep, exportIncident, updateIncidentStatus, type IncidentContext } from '../../services/incidents';
import type { IncidentRecord } from '../../types';
import { useWorkspace } from '../../workspace';
import { LineChart } from '../charts';
import { Notice, Skeleton, StatusBadge } from '../common';
import { RelatedList } from '../device/RelatedList';
import { RunbookText } from '../common/RunbookText';
import { LogTable } from '../logs';

export function IncidentList({ incidents, selectedId, filters }: {
  incidents: IncidentRecord[];
  selectedId?: number;
  /** Filters to keep in the address when an incident is opened. */
  filters?: URLSearchParams;
}) {
  const { machineName, members } = useWorkspaceData();
  return (
    <ul className="divide-y divide-line">
      {incidents.map((incident) => (
        <li key={incident.id}>
          <Link
            to={`/dashboard/alerts?${new URLSearchParams({ ...Object.fromEntries(filters ?? []), id: String(incident.id) })}`}
            aria-current={incident.id === selectedId ? 'true' : undefined}
            className={`block px-4 py-3 transition-colors ${incident.id === selectedId ? 'bg-accent/10' : 'hover:bg-sunken/60'}`}
          >
            <span className="flex flex-wrap items-center justify-between gap-x-4 gap-y-1">
              <span className="font-semibold">{incident.title}</span>
              <StatusBadge status={incident.status === 'resolved' ? 'resolved' : incident.severity} />
            </span>
            <span className="mt-0.5 block text-sm text-muted">
              {machineName(incident.machine_id)} · {relativeTime(incident.created_at)}
              {incident.status === 'investigating' ? ' · investigating' : ''}
              {incident.assignee_user_id ? ` · ${members?.find((member) => member.user_id === incident.assignee_user_id)?.email ?? 'assigned'}` : ''}
            </span>
          </Link>
        </li>
      ))}
    </ul>
  );
}

function CopyLinkButton({ incidentId }: { incidentId: number }) {
  const { workspace } = useWorkspace();
  const [label, setLabel] = useState('Copy link');
  const copy = async () => {
    const query = new URLSearchParams({ id: String(incidentId), workspace: workspace.id });
    try {
      await navigator.clipboard.writeText(`${window.location.origin}/dashboard/alerts?${query}`);
      setLabel('Link copied');
    } catch {
      setLabel('Copying was blocked');
    }
    window.setTimeout(() => setLabel('Copy link'), 1800);
  };
  return <button type="button" className="btn" onClick={() => void copy()}><span aria-live="polite">{label}</span></button>;
}

/** Render with key={incidentId} so notes and data never carry over between incidents. */
export function IncidentDetail({ incidentId }: { incidentId: number }) {
  const { getToken } = useAuth();
  const { machineName, members, refresh: refreshWorkspace } = useWorkspaceData();
  const { data: context, error, refresh } = useApi<IncidentContext>(`/incidents/${incidentId}/context`, 15000);
  const { canEdit } = useWorkspace();
  const [note, setNote] = useState('');
  const [isPublic, setIsPublic] = useState(false);
  // Shown at once, until the next data from the server replaces it.
  const [localSteps, setLocalSteps] = useState<{ done: string[]; over: IncidentContext } | null>(null);
  const [copied, setCopied] = useState(false);
  const [busy, setBusy] = useState(false);
  const [actionError, setActionError] = useState('');

  const run = async (action: (token: string | null) => Promise<unknown>, fallback: string) => {
    setBusy(true);
    setActionError('');
    try {
      await action(await getToken());
      refresh();
      refreshWorkspace();
      return true;
    } catch (requestError) {
      setActionError(errorMessage(requestError, fallback));
      return false;
    } finally {
      setBusy(false);
    }
  };

  const setStatus = (status: string) => void run((token) => updateIncidentStatus(incidentId, status, token), 'Unable to update the incident');

  const submitNote = async (event: FormEvent) => {
    event.preventDefault();
    if (await run((token) => addIncidentNote(incidentId, note, isPublic, token), 'Unable to save the note')) {
      setNote('');
      setIsPublic(false);
    }
  };

  const download = () => void run(async (token) => {
    const file = await exportIncident(incidentId, token);
    downloadText(file.filename, file.markdown, 'text/markdown');
  }, 'Unable to create the report');
  const copyReport = () => void run(async (token) => {
    await navigator.clipboard.writeText((await exportIncident(incidentId, token)).markdown);
    setCopied(true);
    window.setTimeout(() => setCopied(false), 1800);
  }, 'Copying was blocked. Download the report instead.');

  if (!context) return error ? <Notice tone="error">{error}</Notice> : <div className="panel"><Skeleton rows={6} /></div>;

  const { incident, events, logs, metrics, report, runbook, steps } = context;
  const done = localSteps?.over === context ? localSteps.done : incident.done_steps ?? [];
  const setStep = async (step: string, checked: boolean) => {
    setLocalSteps({ done: checked ? [...done, step] : done.filter((item) => item !== step), over: context });
    if (!await run((token) => checkStep(incidentId, step, checked, token), 'Unable to save the step')) setLocalSteps(null);
  };
  const samples = metrics.map((metric) => ({
    time: parseDate(metric.created_at ?? context.window_start).getTime(),
    values: [metric.cpu, metric.memory],
  }));

  return (
    <article className="space-y-4">
      <div className="panel p-4">
        <h2 className="text-xl font-bold tracking-tight">{incident.title}</h2>
        <div className="mt-2 flex flex-wrap items-center gap-x-5 gap-y-1">
          <StatusBadge status={incident.severity} />
          <StatusBadge status={incident.status} />
          <span className="text-sm text-muted">
            {machineName(incident.machine_id)} · {incident.status === 'resolved' ? 'lasted' : 'open for'} {duration(incident.created_at ?? context.window_start, incident.resolved_at)}
          </span>
        </div>
        <div className="mt-4 flex flex-wrap items-center gap-2">
          {!canEdit ? null : incident.status === 'resolved' ? (
            <button type="button" className="btn" disabled={busy} onClick={() => setStatus('open')}>Reopen</button>
          ) : (
            <>
              <button type="button" className="btn btn-primary" disabled={busy} onClick={() => setStatus('resolved')}>Resolve</button>
              {incident.status === 'open' ? <button type="button" className="btn" disabled={busy} onClick={() => setStatus('investigating')}>Mark investigating</button> : null}
            </>
          )}
          {incident.service_id ? <Link to={`/dashboard/services/${incident.service_id}`} className="btn">Open service</Link> : null}
          <CopyLinkButton incidentId={incidentId} />
          {members && (members.length > 1 || incident.assignee_user_id) ? (
            <label className="flex min-w-0 max-w-full items-center gap-2 text-sm text-muted">
              Assigned to
              <select
                className="input w-auto min-w-0"
                disabled={busy || !canEdit}
                value={incident.assignee_user_id ?? ''}
                onChange={(event) => { const userId = Number(event.target.value) || null; void run((token) => assignIncident(incidentId, userId, token), 'Unable to assign the incident'); }}
              >
                <option value="">Nobody</option>
                {members.filter((member) => member.role !== 'viewer' || member.user_id === incident.assignee_user_id).map((member) => <option key={member.user_id} value={member.user_id}>{member.email}</option>)}
              </select>
            </label>
          ) : null}
        </div>
        {actionError || error ? <div className="mt-4"><Notice tone="error">{actionError || error}</Notice></div> : null}
      </div>

      {context.possible_causes.length || context.affects.length ? (
        <section className="panel p-4">
          <h3 className="font-semibold">Related services</h3>
          {context.possible_causes.length ? <><p className="mt-2 text-sm">These have problems too, and may be the cause:</p><RelatedList services={context.possible_causes} /></> : null}
          {context.affects.length ? <><p className="mt-2 text-sm">These need it, so they may be affected:</p><RelatedList services={context.affects} /></> : null}
        </section>
      ) : null}

      {runbook ? (
        <section className="panel p-4">
          <h3 className="font-semibold">Runbook</h3>
          <div className="mt-2"><RunbookText text={runbook} withoutSteps /></div>
          {steps.length ? (
            <ul className="mt-2">
              {steps.map((step) => (
                <li key={step}>
                  <label className="flex min-h-[2.5rem] items-center gap-3 text-sm">
                    <input type="checkbox" className="h-4 w-4 shrink-0 accent-[rgb(var(--accent))]" disabled={busy || !canEdit} checked={done.includes(step)} onChange={(event) => void setStep(step, event.target.checked)} />
                    <span className={`min-w-0 break-words ${done.includes(step) ? 'text-muted line-through' : ''}`}>{step}</span>
                  </label>
                </li>
              ))}
            </ul>
          ) : null}
        </section>
      ) : null}

      <section className="panel p-4">
        <div className="flex flex-wrap items-center justify-between gap-2">
          <h3 className="font-semibold">Timeline</h3>
          <div className="flex flex-wrap gap-2">
            <button type="button" className="btn btn-small" disabled={busy} onClick={download}>Download report</button>
            <button type="button" className="btn btn-small" disabled={busy} onClick={copyReport}><span aria-live="polite">{copied ? 'Report copied' : 'Copy report'}</span></button>
          </div>
        </div>
        <ol className="mt-3 space-y-3">
          {events.map((event) => (
            <li key={event.id} className="grid gap-x-4 sm:grid-cols-[6.5rem_1fr]">
              <time className="text-sm text-muted" title={fullTime(event.created_at)}>{relativeTime(event.created_at)}</time>
              <div className="min-w-0 text-sm">
                <p className="whitespace-pre-wrap break-words">{event.message}</p>
                {event.actor ? <p className="text-muted">{event.public ? 'Public update by' : event.kind === 'note' ? 'Note by' : 'By'} {event.actor}</p> : null}
              </div>
            </li>
          ))}
          {events.length === 0 ? <li className="text-sm text-muted">This incident was opened before timelines were recorded.</li> : null}
        </ol>
        {canEdit ? <form onSubmit={(event) => void submitNote(event)} className="mt-4 border-t border-line pt-4">
          <label htmlFor="incident-note" className="mb-1.5 block text-sm font-semibold">Add a note</label>
          <textarea id="incident-note" value={note} onChange={(event) => setNote(event.target.value)} maxLength={2000} rows={2} placeholder="What did you find or change?" className="input" />
          {context.on_status_page ? (
            <label className="mt-1 flex min-h-[2.5rem] items-center gap-2 text-sm">
              <input type="checkbox" className="h-4 w-4 accent-[rgb(var(--accent))]" checked={isPublic} onChange={(event) => setIsPublic(event.target.checked)} />
              Show this note on the public status page
            </label>
          ) : null}
          <button type="submit" disabled={busy || !note.trim()} className="btn mt-2">{isPublic ? 'Publish update' : 'Save note'}</button>
        </form> : null}
      </section>

      {report ? (
        <section className="panel p-4 text-sm">
          <h3 className="text-base font-semibold">Risk report: {report.risk_score}/100</h3>
          <p className="mt-2 max-w-[70ch]">{report.recommendation}</p>
          <Link to={`/dashboard/reports?id=${report.id}`} className="link mt-2 inline-block">Open the full report</Link>
        </section>
      ) : null}

      {samples.length ? (
        <LineChart
          title="CPU and memory around the incident"
          series={['CPU', 'Memory']}
          points={samples}
          start={samples[0].time}
          end={samples[samples.length - 1].time}
          bucketMs={60000}
          format={formatPercent}
          percent
        />
      ) : null}

      <section className="panel">
        <h3 className="px-4 pt-4 font-semibold">Logs from this period</h3>
        {logs.length ? (
          <>
            <div className="mt-2 max-h-96 overflow-auto" tabIndex={0}><LogTable logs={logs.slice(0, 50)} /></div>
            <p className="border-t border-line px-4 py-3 text-sm text-muted">Showing {Math.min(50, logs.length)} of {context.logs_count}.</p>
          </>
        ) : <p className="p-4 text-sm text-muted">No logs were received around this incident.</p>}
      </section>
    </article>
  );
}
