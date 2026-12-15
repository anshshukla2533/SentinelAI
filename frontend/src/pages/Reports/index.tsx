import { useMemo, useState } from 'react';
import { Card, EmptyStateMini, SectionCard, StatusBadge, relativeTime } from '../../components/common';
import { useAuth } from '../../auth';
import { useWorkspaceData } from '../../hooks/useWorkspaceData';
import { useWorkspaceFilter } from '../../workspaceFilter';
import { markReportNotificationSent } from '../../services/reports';
import type { ReportRecord } from '../../types';

const RISK_LEVELS = ['critical', 'warning', 'healthy'];

export function ReportsPage() {
  const { selectedMachineId } = useWorkspaceFilter();
  const data = useWorkspaceData(selectedMachineId);
  const { getToken } = useAuth();

  const [riskFilter, setRiskFilter] = useState('all');
  const [selectedId, setSelectedId] = useState<number | null>(null);
  const [updatingId, setUpdatingId] = useState<number | null>(null);
  const [error, setError] = useState('');

  const filteredReports = useMemo(
    () =>
      data.reports.filter((report) => riskFilter === 'all' || report.risk_level === riskFilter),
    [data.reports, riskFilter],
  );

  const selectedReport =
    filteredReports.find((report) => report.id === selectedId) ??
    filteredReports[0] ??
    null;

  const handleMarkSent = async (report: ReportRecord) => {
    setError('');
    setUpdatingId(report.id);
    try {
      const token = await getToken();
      await markReportNotificationSent(report.id, token);
      data.refresh();
    } catch (requestError) {
      setError(
        requestError instanceof Error ? requestError.message : 'Unable to mark notification as sent',
      );
    } finally {
      setUpdatingId(null);
    }
  };

  return (
    <div className="space-y-5">
      <SectionCard title="Reports" subtitle="Rule-based risk analysis and failure forecasts from your machines">
        {data.error ? <div className="mb-4 rounded-2xl border border-amber-300/20 bg-amber-300/10 px-4 py-3 text-sm text-amber-100">{data.error}</div> : null}
        {error ? <div className="mb-4 rounded-2xl border border-red-400/20 bg-red-500/10 px-4 py-3 text-sm text-red-100">{error}</div> : null}

        <div className="mb-4 flex flex-wrap items-end justify-between gap-3">
          <label className="block text-sm text-white/70">
            Risk level
            <select
              value={riskFilter}
              onChange={(event) => setRiskFilter(event.target.value)}
              className="mt-2 block rounded-xl border border-white/10 bg-[#0b1224] px-3 py-2 text-sm text-white outline-none focus:border-violet-300/40"
            >
              <option value="all">All levels</option>
              {RISK_LEVELS.map((level) => (
                <option key={level} value={level}>{level}</option>
              ))}
            </select>
          </label>
          <span className="text-sm text-white/45">{filteredReports.length} report(s)</span>
        </div>

        {filteredReports.length === 0 ? (
          <EmptyStateMini text={data.reports.length ? 'No reports match this risk filter.' : 'No reports yet. Reports appear after the agent requests analysis.'} />
        ) : (
          <div className="grid gap-5 xl:grid-cols-[1fr_1.15fr]">
            <Card title="Report history" subtitle="Select a report to view details">
              <div className="max-h-[34rem] space-y-3 overflow-y-auto pr-1">
                {filteredReports.map((report) => (
                  <button
                    key={report.id}
                    type="button"
                    onClick={() => setSelectedId(report.id)}
                    className={[
                      'w-full rounded-2xl border p-4 text-left transition',
                      selectedReport?.id === report.id
                        ? 'border-violet-400/50 bg-violet-500/10'
                        : 'border-white/10 bg-white/5 hover:bg-white/10',
                    ].join(' ')}
                  >
                    <div className="flex items-start justify-between gap-3">
                      <div>
                        <div className="font-semibold">{report.service_name}</div>
                        <div className="mt-1 text-xs text-white/50">
                          {report.hostname ?? 'unknown host'} · {relativeTime(report.created_at)}
                        </div>
                      </div>
                      <StatusBadge status={report.risk_level} />
                    </div>
                    <div className="mt-2 text-sm text-white/60">Risk score: {report.risk_score}</div>
                  </button>
                ))}
              </div>
            </Card>

            {selectedReport ? (
              <Card title="Report details" subtitle={`Report #${selectedReport.id}`}>
                <div className="space-y-4 text-sm">
                  <div className="flex flex-wrap items-center gap-2">
                    <StatusBadge status={selectedReport.risk_level} />
                    <span className="text-white/60">Score {selectedReport.risk_score}</span>
                    <span className="text-white/35">·</span>
                    <span className="text-white/60">{relativeTime(selectedReport.created_at)}</span>
                  </div>
                  <div>
                    <div className="text-xs uppercase tracking-[0.2em] text-white/40">Service</div>
                    <div className="mt-1 text-white/85">{selectedReport.service_name} ({selectedReport.hostname ?? 'unknown host'})</div>
                  </div>
                  <div>
                    <div className="text-xs uppercase tracking-[0.2em] text-white/40">Summary</div>
                    <div className="mt-1 whitespace-pre-wrap text-white/75">{selectedReport.summary}</div>
                  </div>
                  <div>
                    <div className="text-xs uppercase tracking-[0.2em] text-white/40">Recommendation</div>
                    <div className="mt-1 whitespace-pre-wrap text-white/75">{selectedReport.recommendation}</div>
                  </div>
                  {selectedReport.predicted_failure ? (
                    <div>
                      <div className="text-xs uppercase tracking-[0.2em] text-white/40">Predicted failure</div>
                      <div className="mt-1 whitespace-pre-wrap text-white/75">{selectedReport.predicted_failure}</div>
                      <div className="mt-1 text-xs text-white/50">
                        {selectedReport.time_to_failure ? `Time to failure: ${selectedReport.time_to_failure}` : ''}
                        {selectedReport.likely_failure_at ? ` · Likely at ${new Date(selectedReport.likely_failure_at).toLocaleString()}` : ''}
                      </div>
                    </div>
                  ) : null}
                  {selectedReport.prevention_steps ? (
                    <div>
                      <div className="text-xs uppercase tracking-[0.2em] text-white/40">Prevention steps</div>
                      <div className="mt-1 whitespace-pre-wrap text-white/75">{selectedReport.prevention_steps}</div>
                    </div>
                  ) : null}
                  <div className="rounded-2xl border border-white/10 bg-white/5 p-4">
                    <div className="text-xs uppercase tracking-[0.2em] text-white/40">Notification</div>
                    <div className="mt-1 text-white/70">
                      Target: {selectedReport.notification_target ?? 'not set'}
                    </div>
                    <div className="mt-1 text-white/70">
                      Sent: {selectedReport.notification_sent ? 'yes' : 'no'}
                    </div>
                    {selectedReport.notification_error ? (
                      <div className="mt-1 text-red-200">Error: {selectedReport.notification_error}</div>
                    ) : null}
                    {!selectedReport.notification_sent ? (
                      <button
                        type="button"
                        disabled={updatingId === selectedReport.id}
                        onClick={() => void handleMarkSent(selectedReport)}
                        className="mt-3 rounded-xl border border-white/10 bg-white/5 px-4 py-2 text-sm font-semibold text-white transition hover:bg-white/10 disabled:opacity-50"
                      >
                        Mark notification sent
                      </button>
                    ) : null}
                  </div>
                </div>
              </Card>
            ) : null}
          </div>
        )}
      </SectionCard>
    </div>
  );
}
