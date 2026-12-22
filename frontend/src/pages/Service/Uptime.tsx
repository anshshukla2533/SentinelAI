import { useState } from 'react';
import { ConfirmButton, Field, Notice, Panel, Skeleton, StatusBadge } from '../../components/common';
import { LineChart } from '../../components/charts';
import { fullTime, parseDate, relativeTime } from '../../format';
import { useAction } from '../../hooks/useAction';
import { useApi } from '../../hooks/useApi';
import { deleteUptimeCheck, saveUptimeCheck } from '../../services/services';
import type { UptimeRecord } from '../../types';
import { useWorkspace } from '../../workspace';

const DAY = 86400000;
const percent = (value: number | null) => (value === null ? 'No data yet' : `${value}%`);

export function Uptime({ serviceId, onChange }: { serviceId: number; onChange: () => void }) {
  const { canManage } = useWorkspace();
  const { data, error, refresh, updatedAt } = useApi<{ check: UptimeRecord | null }>(`/services/${serviceId}/uptime`, 15000);
  const { busy, feedback, run } = useAction();
  const [url, setUrl] = useState<string | null>(null);
  const check = data?.check;

  const save = () => void run(async (token) => {
    await saveUptimeCheck(serviceId, (url ?? '').trim(), token);
    setUrl(null);
    refresh();
    return { tone: 'success', text: 'Address saved. The first result appears within a minute.' };
  });
  const remove = () => void run(async (token) => {
    await deleteUptimeCheck(serviceId, token);
    refresh();
    onChange();
    return { tone: 'success', text: 'Uptime check removed.' };
  });

  return (
    <Panel title="Uptime" description="The Sentinel server opens this address every minute, even when the agent is silent. Two failures in a row open an incident.">
      {feedback ? <Notice tone={feedback.tone}>{feedback.text}</Notice> : null}
      {error ? <Notice tone="error">{error}</Notice> : null}
      {!data ? (error ? null : <Skeleton rows={2} />) : (
        <>
          {check ? (
            <>
              <div className="flex flex-wrap items-center gap-x-4 gap-y-1">
                <StatusBadge status={check.ok === null ? 'waiting' : check.ok ? 'answering' : 'not_answering'} />
                <span className="min-w-0 break-all text-sm">{check.url}</span>
                {check.last_checked_at ? <span className="text-sm text-muted">Checked {relativeTime(check.last_checked_at)}</span> : null}
              </div>
              {check.ok === false && check.error ? <p className="mt-2 text-sm">{check.error}.</p> : null}
              <dl className="mt-4 grid max-w-md grid-cols-[auto_1fr] gap-x-6 gap-y-1 text-sm">
                <dt className="text-muted">Last 24 hours</dt><dd className="font-semibold">{percent(check.uptime_24h)}</dd>
                <dt className="text-muted">Last 7 days</dt><dd className="font-semibold">{percent(check.uptime_7d)}</dd>
                {check.latency_ms === null ? null : <><dt className="text-muted">Response time</dt><dd className="font-semibold">{check.latency_ms} ms</dd></>}
                {check.tls_expires_at ? <><dt className="text-muted">Certificate ends</dt><dd className="font-semibold">{parseDate(check.tls_expires_at).toLocaleDateString()}</dd></> : null}
              </dl>
              {check.points.length && updatedAt ? (
                <div className="mt-4">
                  <LineChart plain title="Response time, last 24 hours" series={['Average']} points={check.points.map((point) => ({ time: parseDate(point.time).getTime(), values: [point.latency_ms] }))} start={updatedAt - DAY} end={updatedAt} bucketMs={900000} format={(value) => `${Math.round(value)} ms`} />
                </div>
              ) : null}
              {check.failures.length ? (
                <>
                  <h3 className="mt-4 text-sm font-semibold">Recent failures</h3>
                  <ul className="mt-1 space-y-1 text-sm">{check.failures.map((item) => <li key={item.time}><span className="text-muted">{fullTime(item.time)}</span> {item.error}</li>)}</ul>
                </>
              ) : null}
            </>
          ) : url === null ? <p className="text-sm text-muted">No address is checked for this service.</p> : null}

          {!canManage ? null : url === null ? (
            <div className="mt-4 flex flex-wrap gap-2">
              <button type="button" className="btn btn-small" disabled={busy} onClick={() => setUrl(check?.url ?? '')}>{check ? 'Change address' : 'Add an address'}</button>
              {check ? <ConfirmButton label="Remove" confirmLabel="Remove check and results" disabled={busy} onConfirm={remove} /> : null}
            </div>
          ) : (
            <form className="mt-4 max-w-xl" onSubmit={(event) => { event.preventDefault(); save(); }}>
              <Field label="Address" value={url} onChange={(event) => setUrl(event.target.value)} maxLength={2048} required autoFocus autoComplete="off" spellCheck={false} placeholder="https://example.com/health" hint="Use tcp://host:port to check only that a port accepts connections. Everyone in this workspace can see the address." />
              <div className="mt-3 flex gap-2">
                <button type="submit" className="btn btn-primary" disabled={busy || !url.trim()}>Save address</button>
                <button type="button" className="btn" disabled={busy} onClick={() => setUrl(null)}>Cancel</button>
              </div>
            </form>
          )}
        </>
      )}
    </Panel>
  );
}
