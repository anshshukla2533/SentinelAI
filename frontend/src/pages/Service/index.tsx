import { useState } from 'react';
import { Link, useParams } from 'react-router-dom';
import { IncidentList } from '../../components/alerts';
import { EmptyState, Field, Notice, PageHeader, Panel, Skeleton, StatusBadge } from '../../components/common';
import { LogTable } from '../../components/logs';
import { MetricHistory } from '../../components/monitoring';
import { fullTime, relativeTime, reportReasons } from '../../format';
import { useAction } from '../../hooks/useAction';
import { useApi } from '../../hooks/useApi';
import { useWorkspaceData } from '../../hooks/useWorkspaceData';
import { saveRunbook, saveServiceLimits } from '../../services/services';
import type { IncidentRecord, LogRecord, ReportRecord, ServiceDetail, ServiceLimits } from '../../types';
import { Runbook } from '../../components/common/Runbook';
import { useWatchlist } from '../../hooks/useWatchlist';
import { useWorkspace } from '../../workspace';
import { Adaptive } from './Adaptive';
import { Relations } from './Relations';
import { Uptime } from './Uptime';

type LimitField = { key: keyof ServiceLimits; label: string; hint: string; min: number; max: number };

const USAGE_FIELDS: LimitField[] = [
  { key: 'cpu_limit', label: 'CPU limit (%)', hint: '100 turns this check off.', min: 10, max: 100 },
  { key: 'memory_limit', label: 'Memory limit (%)', hint: '100 turns this check off.', min: 10, max: 100 },
];
const RISK_FIELDS: LimitField[] = [
  { key: 'disk_limit', label: 'Disk limit (%)', hint: '100 turns this check off.', min: 10, max: 100 },
  { key: 'ignored_errors', label: 'Error logs to ignore', hint: 'Per risk check, before they add risk.', min: 0, max: 1000 },
  { key: 'forecast_hours', label: 'Look ahead (hours)', hint: 'How early a rising trend counts. 0 turns it off.', min: 0, max: 168 },
];

function toText(limits: ServiceLimits) {
  return Object.fromEntries(Object.entries(limits).map(([key, value]) => [key, String(value)])) as Record<keyof ServiceLimits, string>;
}

/** Typed values stay put while the page refreshes in the background. */
function LimitsForm({ service, fields, onSaved }: { service: ServiceDetail; fields: LimitField[]; onSaved: () => void }) {
  const { canManage } = useWorkspace();
  const { busy, feedback, run } = useAction();
  const [form, setForm] = useState(() => toText(service.limits));

  const save = (limits: Partial<ServiceLimits>, text: string) => void run(async (token) => {
    setForm(toText(await saveServiceLimits(service.id, limits, token)));
    onSaved();
    return { tone: 'success', text };
  });

  return (
    <form onSubmit={(event) => {
      event.preventDefault();
      save(Object.fromEntries(fields.map(({ key }) => [key, Number(form[key])])), 'Limits saved. They apply from the next report.');
    }}>
      {feedback ? <Notice tone={feedback.tone}>{feedback.text}</Notice> : null}
      <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-3">
        {fields.map(({ key, label, hint, min, max }) => (
          <Field key={key} label={label} hint={`${hint} Default ${service.default_limits[key]}.`} type="number" inputMode="numeric" step={1} min={min} max={max} required disabled={!canManage || busy} value={form[key]} onChange={(event) => setForm({ ...form, [key]: event.target.value })} />
        ))}
      </div>
      {canManage ? (
        <div className="mt-4 flex flex-wrap gap-2">
          <button type="submit" className="btn btn-primary" disabled={busy}>Save limits</button>
          <button type="button" className="btn" disabled={busy} onClick={() => save({}, 'Default limits restored.')}>Use defaults</button>
        </div>
      ) : <p className="mt-4 text-sm text-muted">Only workspace admins can change limits.</p>}
    </form>
  );
}

function ServiceView({ serviceId }: { serviceId: string }) {
  const { refresh: refreshWorkspace } = useWorkspaceData();
  const { watched, toggle } = useWatchlist();
  const { data: service, error, refresh } = useApi<ServiceDetail>(`/services/${encodeURIComponent(serviceId)}`, 15000);
  const scope = service ? `machine_id=${encodeURIComponent(service.machine_id)}&service_name=${encodeURIComponent(service.name)}` : '';
  const incidents = useApi<IncidentRecord[]>(service ? `/incidents?service_id=${service.id}&limit=10` : null, 15000);
  const reports = useApi<ReportRecord[]>(service ? `/reports?${scope}&limit=1` : null, 30000);
  const logs = useApi<LogRecord[]>(service ? `/logs?${scope}&limit=10` : null, 15000);

  if (!service) {
    if (!error) return <div className="panel"><Skeleton /></div>;
    return (
      <>
        <PageHeader title="Service" />
        <Notice tone="error">{error}</Notice>
        <Link to="/dashboard/devices" className="btn">All machines and services</Link>
      </>
    );
  }

  const hasMetrics = Boolean(service.latest_metric);
  const container = service.name.startsWith('docker:');
  const connection = service.machine_connection ?? '';
  const report = reports.data?.[0];
  const loadError = error || incidents.error || reports.error || logs.error;

  return (
    <div className="space-y-6">
      <PageHeader title={service.name}>
        <button type="button" className="btn" aria-pressed={watched.includes(service.id)} onClick={() => toggle(service.id)}>{watched.includes(service.id) ? 'Unpin from overview' : 'Pin to overview'}</button>
        <Link to={`/dashboard/logs?service=${encodeURIComponent(service.name)}&machine=${encodeURIComponent(service.machine_id)}`} className="btn">All logs</Link>
      </PageHeader>
      <p className="!mt-[-0.75rem] flex flex-wrap items-center gap-x-4 gap-y-1 text-sm text-muted">
        <StatusBadge status={['offline', 'revoked'].includes(connection) ? connection : service.status} />
        <span>On {service.machine_name ?? service.hostname}</span>
        <span title={fullTime(service.last_seen_at)}>Seen {relativeTime(service.last_seen_at)}</span>
      </p>
      {loadError ? <Notice tone="error">{loadError}</Notice> : null}

      {hasMetrics ? <MetricHistory machineId={service.machine_id} serviceName={service.name} /> : null}

      <div className="grid grid-cols-[minmax(0,1fr)] items-start gap-6 xl:grid-cols-2">
        <Panel title="Incidents" description="The ten most recent." flush>
          {!incidents.data ? <Skeleton rows={2} /> : incidents.data.length ? <IncidentList incidents={incidents.data} /> : <EmptyState title="No incidents recorded" />}
        </Panel>
        <Panel title="Latest risk check" action={report ? <Link to={`/dashboard/reports?id=${report.id}`} className="link text-sm">Open the full report</Link> : undefined}>
          {!reports.data ? <Skeleton rows={2} /> : report ? (
            <>
              <p className="flex flex-wrap items-center gap-3"><StatusBadge status={report.risk_level} /><span className="text-sm text-muted">{report.risk_score} of 100, checked {relativeTime(report.last_evaluated_at ?? report.created_at)}</span></p>
              <ul className="mt-3 list-disc space-y-1 pl-5 text-sm">{reportReasons(report.summary).map((reason) => <li key={reason}>{reason}</li>)}</ul>
            </>
          ) : <p className="text-sm text-muted">{hasMetrics ? 'The agent asks for a risk check every minute while it runs.' : 'Risk checks need metrics, which the agent sends for the whole machine.'}</p>}
        </Panel>
      </div>

      <div className="grid grid-cols-[minmax(0,1fr)] items-start gap-6 xl:grid-cols-2">
        <Uptime serviceId={service.id} onChange={() => { refresh(); refreshWorkspace(); }} />
        <Runbook description="What to do when this service fails. It appears in every incident and alert." text={service.runbook} onSave={async (text, token) => { await saveRunbook(service.id, text, token); refresh(); }} />
      </div>

      <Panel title="Alert limits" description={container ? undefined : 'Reaching a limit raises this service\'s risk or opens an incident.'}>
        {container
          ? <p className="text-sm text-muted">The agent reports only whether this container is running, so there is nothing to limit. An incident opens when it stops.</p>
          : <LimitsForm service={service} fields={hasMetrics ? [...USAGE_FIELDS, ...RISK_FIELDS] : USAGE_FIELDS} onSaved={() => { refresh(); refreshWorkspace(); }} />}
        {service.adaptive ? <Adaptive serviceId={service.id} state={service.adaptive} onSaved={refresh} /> : null}
      </Panel>

      <Relations service={service} onChange={() => { refresh(); refreshWorkspace(); }} />

      <Panel title="Recent logs" flush>
        {!logs.data ? <Skeleton rows={3} /> : logs.data.length ? <LogTable logs={logs.data} /> : <EmptyState title="No logs from this service" />}
      </Panel>
    </div>
  );
}

/** Remount per service so limits typed for one never show on another. */
export function ServicePage() {
  const { serviceId = '' } = useParams();
  return <ServiceView key={serviceId} serviceId={serviceId} />;
}
