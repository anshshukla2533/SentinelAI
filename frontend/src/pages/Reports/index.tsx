import { useState } from 'react';
import { Link, useSearchParams } from 'react-router-dom';
import { useAuth } from '../../auth';
import { EmptyState, Notice, PageHeader, Skeleton, StatusBadge } from '../../components/common';
import { errorMessage, fullTime, relativeTime, reportReasons } from '../../format';
import { useApi } from '../../hooks/useApi';
import { useWorkspaceData } from '../../hooks/useWorkspaceData';
import { markReportNotificationSent } from '../../services/reports';
import type { ReportRecord } from '../../types';
import { SavedViews } from '../../components/common/SavedViews';
import { useWorkspace } from '../../workspace';
import { useWorkspaceFilter } from '../../workspaceFilter';

function ReportDetail({ report, onChange }: { report: ReportRecord; onChange: () => void }) {
  const { getToken } = useAuth();
  const { machineName } = useWorkspaceData();
  const { canEdit } = useWorkspace();
  const [error, setError] = useState('');

  const markSent = async () => {
    setError('');
    try {
      await markReportNotificationSent(report.id, await getToken());
      onChange();
    } catch (requestError) {
      setError(errorMessage(requestError, 'Unable to update the report'));
    }
  };

  return (
    <article className="panel p-4 sm:p-6">
      <div className="flex flex-wrap items-start justify-between gap-4">
        <div>
          <h2 className="text-xl font-bold tracking-tight">{report.service_name}</h2>
          <p className="mt-1 text-sm text-muted">{machineName(report.machine_id)} · checked {relativeTime(report.last_evaluated_at ?? report.created_at)}</p>
        </div>
        <div className="text-right"><StatusBadge status={report.risk_level} /><p className="text-sm text-muted">Risk {report.risk_score} of 100</p></div>
      </div>

      <div className="mt-6 max-w-[70ch] space-y-6 text-[0.9375rem] leading-6">
        <section>
          <h3 className="font-semibold">Why this score</h3>
          <ul className="mt-2 list-disc space-y-1 pl-5">{reportReasons(report.summary).map((reason) => <li key={reason}>{reason}</li>)}</ul>
        </section>
        {report.predicted_failure ? (
          <section>
            <h3 className="font-semibold">What may fail</h3>
            <p className="mt-2">
              <span className="capitalize">{report.predicted_failure}</span>
              {report.time_to_failure ? `, ${report.time_to_failure === 'now' ? 'now' : `in about ${report.time_to_failure}`}` : ''}
              {report.likely_failure_at && report.time_to_failure !== 'now' ? ` (${fullTime(report.likely_failure_at)})` : ''}.
              {report.time_to_failure ? ' This extends the recent trend in a straight line.' : ''}
            </p>
          </section>
        ) : null}
        <section>
          <h3 className="font-semibold">What to do</h3>
          <p className="mt-2">{report.recommendation}</p>
          {report.prevention_steps ? <ul className="mt-2 list-disc space-y-1 pl-5">{report.prevention_steps.replace(/\.$/, '').split('; ').map((step) => <li key={step}>{step[0].toUpperCase() + step.slice(1)}</li>)}</ul> : null}
        </section>
        {report.notification_target ? (
          <section>
            <h3 className="font-semibold">Agent email</h3>
            <p className="mt-2">{report.notification_sent ? 'Sent to' : 'Not sent to'} {report.notification_target}{report.notification_error ? `: ${report.notification_error}` : '.'}</p>
            {canEdit && report.notification_error && !report.notification_sent ? <button type="button" className="btn btn-small mt-2" onClick={() => void markSent()}>Mark as handled</button> : null}
            {error ? <div className="mt-3"><Notice tone="error">{error}</Notice></div> : null}
          </section>
        ) : null}
      </div>
    </article>
  );
}

export function ReportsPage() {
  const { selectedMachineId } = useWorkspaceFilter();
  const { machineName } = useWorkspaceData();
  const [params, setParams] = useSearchParams();
  const level = params.get('level') ?? '';
  const filters = new URLSearchParams(params);
  filters.delete('id');
  const setLevel = (value: string) => {
    const next = new URLSearchParams(filters);
    if (value) next.set('level', value);
    else next.delete('level');
    setParams(next, { replace: true });
  };
  const scope = selectedMachineId ? `&machine_id=${encodeURIComponent(selectedMachineId)}` : '';
  const { data, error, loading, refresh } = useApi<ReportRecord[]>(`/reports?limit=100${scope}`, 30000);

  const visible = (data ?? []).filter((report) => !level || report.risk_level === level);
  const linkedId = Number(params.get('id')) || null;
  const listed = visible.find((report) => report.id === linkedId);
  // A linked report can be older than the loaded list.
  const linked = useApi<ReportRecord>(linkedId && data && !listed ? `/reports/${linkedId}` : null);
  const selected = listed ?? (linkedId && linked.data?.id === linkedId ? linked.data : null) ?? (linkedId && !linked.error ? null : visible[0]) ?? null;

  return (
    <>
      <PageHeader title="Risk reports" description="Scores come from fixed rules over recent metrics, error logs, and incidents, so every point can be explained.">
        <select aria-label="Risk level" value={level} onChange={(event) => setLevel(event.target.value)} className="input w-auto">
          <option value="">Any risk level</option>
          <option value="critical">Critical</option>
          <option value="warning">Warning</option>
          <option value="healthy">Healthy</option>
        </select>
      </PageHeader>
      <SavedViews />
      {error || linked.error ? <Notice tone="error">{error || linked.error}</Notice> : null}
      <div className="grid grid-cols-[minmax(0,1fr)] items-start gap-4 xl:grid-cols-[minmax(0,24rem)_minmax(0,1fr)]">
        <div className="panel max-h-[22rem] overflow-y-auto xl:max-h-[calc(100vh-12rem)]">
          {!data && loading ? <Skeleton /> : visible.length ? (
            <ul className="divide-y divide-line">
              {visible.map((report) => (
                <li key={report.id}>
                  <Link to={`/dashboard/reports?${new URLSearchParams({ ...Object.fromEntries(filters), id: String(report.id) })}`} aria-current={report.id === selected?.id ? 'true' : undefined} className={`flex items-center justify-between gap-4 px-4 py-3 transition-colors ${report.id === selected?.id ? 'bg-accent/10' : 'hover:bg-sunken/60'}`}>
                    <span className="min-w-0"><span className="block truncate font-semibold">{report.service_name}</span><span className="block truncate text-sm text-muted">{machineName(report.machine_id)} · {relativeTime(report.created_at)}</span></span>
                    <span className="text-right"><StatusBadge status={report.risk_level} /><span className="block text-sm text-muted">{report.risk_score}/100</span></span>
                  </Link>
                </li>
              ))}
            </ul>
          ) : <EmptyState title={data?.length ? 'No reports at this risk level' : 'No reports yet'} text={data?.length ? undefined : 'The agent asks for one every minute while it runs.'} />}
        </div>
        {selected ? <ReportDetail key={selected.id} report={selected} onChange={refresh} /> : null}
      </div>
    </>
  );
}
