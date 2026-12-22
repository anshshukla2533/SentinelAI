import { useState, type FormEvent } from 'react';
import { Link } from 'react-router-dom';
import { useAuth } from '../../auth';
import { duration, errorMessage, formatPercent, fullTime, parseDate, relativeTime } from '../../format';
import { useApi } from '../../hooks/useApi';
import { useWorkspaceData } from '../../hooks/useWorkspaceData';
import { addIncidentNote, updateIncidentStatus, type IncidentContext } from '../../services/incidents';
import type { IncidentRecord } from '../../types';
import { LineChart } from '../charts';
import { Notice, Skeleton, StatusBadge } from '../common';
import { LogTable } from '../logs';

export function IncidentList({ incidents, selectedId }: { incidents: IncidentRecord[]; selectedId?: number }) {
  const { machineName } = useWorkspaceData();
  return (
    <ul className="divide-y divide-line">
      {incidents.map((incident) => (
        <li key={incident.id}>
          <Link
            to={`/dashboard/alerts?id=${incident.id}`}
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
            </span>
          </Link>
        </li>
      ))}
    </ul>
  );
}

/** Render with key={incidentId} so notes and data never carry over between incidents. */
export function IncidentDetail({ incidentId }: { incidentId: number }) {
  const { getToken } = useAuth();
  const { machineName, refresh: refreshWorkspace } = useWorkspaceData();
  const { data: context, error, refresh } = useApi<IncidentContext>(`/incidents/${incidentId}/context`, 15000);
  const [note, setNote] = useState('');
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
    if (await run((token) => addIncidentNote(incidentId, note, token), 'Unable to save the note')) setNote('');
  };

  if (!context) return error ? <Notice tone="error">{error}</Notice> : <div className="panel"><Skeleton rows={6} /></div>;

  const { incident, events, logs, metrics, report } = context;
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
        <div className="mt-4 flex flex-wrap gap-2">
          {incident.status === 'resolved' ? (
            <button type="button" className="btn" disabled={busy} onClick={() => setStatus('open')}>Reopen</button>
          ) : (
            <>
              <button type="button" className="btn btn-primary" disabled={busy} onClick={() => setStatus('resolved')}>Resolve</button>
              {incident.status === 'open' ? <button type="button" className="btn" disabled={busy} onClick={() => setStatus('investigating')}>Mark investigating</button> : null}
            </>
          )}
        </div>
        {actionError || error ? <div className="mt-4"><Notice tone="error">{actionError || error}</Notice></div> : null}
      </div>

      <section className="panel p-4">
        <h3 className="font-semibold">Timeline</h3>
        <ol className="mt-3 space-y-3">
          {events.map((event) => (
            <li key={event.id} className="grid gap-x-4 sm:grid-cols-[6.5rem_1fr]">
              <time className="text-sm text-muted" title={fullTime(event.created_at)}>{relativeTime(event.created_at)}</time>
              <div className="min-w-0 text-sm">
                <p className="whitespace-pre-wrap break-words">{event.message}</p>
                {event.actor ? <p className="text-muted">{event.kind === 'note' ? 'Note by' : 'By'} {event.actor}</p> : null}
              </div>
            </li>
          ))}
          {events.length === 0 ? <li className="text-sm text-muted">This incident was opened before timelines were recorded.</li> : null}
        </ol>
        <form onSubmit={(event) => void submitNote(event)} className="mt-4 border-t border-line pt-4">
          <label htmlFor="incident-note" className="mb-1.5 block text-sm font-semibold">Add a note</label>
          <textarea id="incident-note" value={note} onChange={(event) => setNote(event.target.value)} maxLength={2000} rows={2} placeholder="What did you find or change?" className="input" />
          <button type="submit" disabled={busy || !note.trim()} className="btn mt-2">Save note</button>
        </form>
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
            <div className="mt-2 max-h-96 overflow-auto"><LogTable logs={logs.slice(0, 50)} /></div>
            <p className="border-t border-line px-4 py-3 text-sm text-muted">Showing {Math.min(50, logs.length)} of {context.logs_count}.</p>
          </>
        ) : <p className="p-4 text-sm text-muted">No logs were received around this incident.</p>}
      </section>
    </article>
  );
}
