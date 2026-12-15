import { useMemo, useState } from 'react';
import { ChevronDown, ChevronRight } from 'lucide-react';
import { Card, EmptyStateMini, SectionCard, StatusBadge, relativeTime } from '../../components/common';
import { AlertPriority } from '../../components/alerts';
import { DataTable } from '../../components/logs';
import { MetricTile } from '../../components/monitoring';
import { useAuth } from '../../auth';
import { useWorkspaceData } from '../../hooks/useWorkspaceData';
import { useWorkspaceFilter } from '../../workspaceFilter';
import {
  getIncidentContext,
  updateIncidentStatus,
  type IncidentContext,
} from '../../services/incidents';
import type { IncidentRecord } from '../../types';

export function AlertsPage() {
  const { selectedMachineId } = useWorkspaceFilter();
  const data = useWorkspaceData(selectedMachineId);
  const { getToken } = useAuth();
  const incidents = data.incidents;

  const [statusFilter, setStatusFilter] = useState('all');
  const [severityFilter, setSeverityFilter] = useState('all');
  const [expandedId, setExpandedId] = useState<number | null>(null);
  const [context, setContext] = useState<IncidentContext | null>(null);
  const [contextLoading, setContextLoading] = useState(false);
  const [contextError, setContextError] = useState('');
  const [updatingId, setUpdatingId] = useState<number | null>(null);
  const [actionError, setActionError] = useState('');

  const filteredIncidents = useMemo(
    () =>
      incidents.filter((incident) => {
        if (statusFilter !== 'all' && incident.status !== statusFilter) return false;
        if (severityFilter !== 'all' && incident.severity !== severityFilter) return false;
        return true;
      }),
    [incidents, statusFilter, severityFilter],
  );

  const mttr = useMemo(() => {
    const resolved = incidents.filter(
      (incident) =>
        incident.status === 'resolved' &&
        incident.created_at &&
        incident.resolved_at,
    );
    if (!resolved.length) return '--';
    const totalMs = resolved.reduce((total, incident) => {
      const created = new Date(incident.created_at as string).getTime();
      const resolvedAt = new Date(incident.resolved_at as string).getTime();
      return total + Math.max(0, resolvedAt - created);
    }, 0);
    const minutes = Math.round(totalMs / resolved.length / 60000);
    if (minutes < 60) return `${minutes}m`;
    return `${Math.floor(minutes / 60)}h ${minutes % 60}m`;
  }, [incidents]);

  const loadContext = async (incidentId: number) => {
    setContextLoading(true);
    setContextError('');
    setContext(null);
    try {
      const token = await getToken();
      const result = await getIncidentContext(incidentId, token);
      setContext(result);
    } catch (requestError) {
      setContextError(
        requestError instanceof Error ? requestError.message : 'Unable to load incident context',
      );
    } finally {
      setContextLoading(false);
    }
  };

  const toggleContext = (incident: IncidentRecord) => {
    if (expandedId === incident.id) {
      setExpandedId(null);
      setContext(null);
      return;
    }
    setExpandedId(incident.id);
    void loadContext(incident.id);
  };

  const handleStatusChange = async (incident: IncidentRecord, nextStatus: string) => {
    setActionError('');
    setUpdatingId(incident.id);
    try {
      const token = await getToken();
      await updateIncidentStatus(incident.id, nextStatus, token);
      data.refresh();
      if (expandedId === incident.id) {
        void loadContext(incident.id);
      }
    } catch (requestError) {
      setActionError(
        requestError instanceof Error ? requestError.message : 'Unable to update incident',
      );
    } finally {
      setUpdatingId(null);
    }
  };

  return (
    <div className="space-y-5">
      <SectionCard title="Alerts" subtitle="Detect, prioritize and respond to critical events in real time">
        {data.error ? <div className="mb-4 rounded-2xl border border-amber-300/20 bg-amber-300/10 px-4 py-3 text-sm text-amber-100">{data.error}</div> : null}
        {actionError ? <div className="mb-4 rounded-2xl border border-red-400/20 bg-red-500/10 px-4 py-3 text-sm text-red-100">{actionError}</div> : null}

        <div className="grid gap-4 xl:grid-cols-6">
          <MetricTile label="Critical Alerts" value={String(incidents.filter((item) => item.severity === 'critical').length)} tone="red" />
          <MetricTile label="Warning Alerts" value={String(incidents.filter((item) => item.severity === 'warning').length)} tone="amber" />
          <MetricTile label="Info Alerts" value={String(incidents.filter((item) => item.severity === 'info').length)} tone="cyan" />
          <MetricTile label="Resolved Alerts" value={String(incidents.filter((item) => item.status === 'resolved').length)} tone="emerald" />
          <MetricTile label="Total Alerts" value={String(incidents.length)} tone="violet" />
          <MetricTile label="MTTR" value={mttr} tone="cyan" />
        </div>

        <div className="mt-5 grid gap-5 xl:grid-cols-[1.35fr_0.7fr_0.95fr]">
          <Card title="Alerts by severity" subtitle="Live incident distribution">
            {incidents.length ? <div className="space-y-3">{(['critical', 'warning', 'info'] as const).map((severity) => <div key={severity} className="flex justify-between rounded-xl border border-white/10 bg-white/5 px-4 py-3"><span className="capitalize">{severity}</span><span className="font-semibold">{incidents.filter((item) => item.severity === severity).length}</span></div>)}</div> : <EmptyStateMini text="No alert data received yet." />}
          </Card>
          <Card title="Active alerts by priority" subtitle="Fast-response queue">
            <div className="space-y-3">
              {(['critical', 'warning', 'info'] as const).map((severity) => (
                <AlertPriority key={severity} label={`${severity[0].toUpperCase()}${severity.slice(1)} priority`} count={incidents.filter((item) => item.severity === severity && item.status !== 'resolved').length} tone={severity} />
              ))}
            </div>
          </Card>
          <Card title="Filters" subtitle="Narrow the incident list">
            <div className="space-y-3">
              <label className="block text-sm text-white/70">
                Status
                <select
                  value={statusFilter}
                  onChange={(event) => setStatusFilter(event.target.value)}
                  className="mt-2 w-full rounded-xl border border-white/10 bg-[#0b1224] px-3 py-2 text-sm text-white outline-none focus:border-violet-300/40"
                >
                  <option value="all">All statuses</option>
                  <option value="open">Open</option>
                  <option value="investigating">Investigating</option>
                  <option value="resolved">Resolved</option>
                </select>
              </label>
              <label className="block text-sm text-white/70">
                Severity
                <select
                  value={severityFilter}
                  onChange={(event) => setSeverityFilter(event.target.value)}
                  className="mt-2 w-full rounded-xl border border-white/10 bg-[#0b1224] px-3 py-2 text-sm text-white outline-none focus:border-violet-300/40"
                >
                  <option value="all">All severities</option>
                  <option value="critical">Critical</option>
                  <option value="warning">Warning</option>
                  <option value="info">Info</option>
                </select>
              </label>
            </div>
          </Card>
        </div>

        <div className="mt-5">
          <Card title="Alert list" subtitle="Recent incidents from the backend">
            {filteredIncidents.length > 0 ? (
              <div className="space-y-3">
                {filteredIncidents.map((incident) => (
                  <div key={incident.id} className="rounded-2xl border border-white/10 bg-white/5 p-4">
                    <div className="flex flex-wrap items-start justify-between gap-4">
                      <div>
                        <div className="font-semibold">{incident.title}</div>
                        <div className="mt-1 text-sm text-white/55">
                          {incident.service_name} · {relativeTime(incident.created_at)}
                          {incident.resolved_at ? ` · resolved ${relativeTime(incident.resolved_at)}` : ''}
                        </div>
                      </div>
                      <div className="flex items-center gap-2">
                        <StatusBadge status={incident.severity} />
                        <StatusBadge status={incident.status} />
                      </div>
                    </div>

                    <div className="mt-3 flex flex-wrap items-center gap-2">
                      {incident.status !== 'resolved' && incident.status !== 'investigating' ? (
                        <button
                          type="button"
                          disabled={updatingId === incident.id}
                          onClick={() => void handleStatusChange(incident, 'investigating')}
                          className="rounded-full border border-white/10 bg-white/5 px-3 py-1 text-xs font-semibold text-white/80 transition hover:bg-white/10 disabled:opacity-50"
                        >
                          Mark investigating
                        </button>
                      ) : null}
                      {incident.status !== 'resolved' ? (
                        <button
                          type="button"
                          disabled={updatingId === incident.id}
                          onClick={() => void handleStatusChange(incident, 'resolved')}
                          className="rounded-full border border-emerald-300/20 bg-emerald-400/10 px-3 py-1 text-xs font-semibold text-emerald-100 transition hover:bg-emerald-400/20 disabled:opacity-50"
                        >
                          Resolve
                        </button>
                      ) : (
                        <button
                          type="button"
                          disabled={updatingId === incident.id}
                          onClick={() => void handleStatusChange(incident, 'open')}
                          className="rounded-full border border-white/10 bg-white/5 px-3 py-1 text-xs font-semibold text-white/80 transition hover:bg-white/10 disabled:opacity-50"
                        >
                          Reopen
                        </button>
                      )}
                      <button
                        type="button"
                        onClick={() => toggleContext(incident)}
                        className="inline-flex items-center gap-1 rounded-full border border-white/10 bg-white/5 px-3 py-1 text-xs font-semibold text-white/80 transition hover:bg-white/10"
                      >
                        {expandedId === incident.id ? <ChevronDown className="h-3.5 w-3.5" /> : <ChevronRight className="h-3.5 w-3.5" />}
                        Context
                      </button>
                    </div>

                    {expandedId === incident.id ? (
                      <div className="mt-4 rounded-2xl border border-white/10 bg-black/20 p-4">
                        {contextLoading ? <div className="text-sm text-white/55">Loading incident context...</div> : null}
                        {contextError ? <div className="text-sm text-red-200">{contextError}</div> : null}
                        {!contextLoading && !contextError && context ? (
                          <div className="space-y-3">
                            <div className="text-xs text-white/50">
                              Window: {new Date(context.window_start).toLocaleString()} → {new Date(context.window_end).toLocaleString()}
                            </div>
                            <div className="text-sm text-white/65">
                              {context.metrics_count} metric samples · {context.logs_count} log entries
                            </div>
                            {context.logs.length ? (
                              <DataTable rows={context.logs.slice(0, 15)} />
                            ) : (
                              <EmptyStateMini text="No logs found in this incident window." />
                            )}
                          </div>
                        ) : null}
                      </div>
                    ) : null}
                  </div>
                ))}
              </div>
            ) : (
              <EmptyStateMini text={incidents.length ? 'No incidents match the selected filters.' : 'No incidents received yet.'} />
            )}
          </Card>
        </div>
      </SectionCard>
    </div>
  );
}
