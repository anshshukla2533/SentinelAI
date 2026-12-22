import { Link } from 'react-router-dom';
import { IncidentList } from '../../components/alerts';
import { EmptyState, PageHeader, Panel, Skeleton, StatusBadge } from '../../components/common';
import { ServiceTable } from '../../components/device';
import { MetricHistory, ReportingStrip, StripLegend } from '../../components/monitoring';
import { plural, relativeTime } from '../../format';
import { useWorkspaceData } from '../../hooks/useWorkspaceData';
import { useWatchlist } from '../../hooks/useWatchlist';
import { useWorkspace } from '../../workspace';
import { useWorkspaceFilter } from '../../workspaceFilter';

export function DashboardPage() {
  const { canManage } = useWorkspace();
  const { selectedMachineId } = useWorkspaceFilter();
  const { watched } = useWatchlist();
  const { machines, services, activeIncidents, activity, loading, updatedAt } = useWorkspaceData();
  const fleet = machines.filter((machine) => machine.status !== 'revoked' && (!selectedMachineId || machine.id === selectedMachineId));
  const pinned = services.filter((service) => watched.includes(service.id));
  const online = fleet.filter((machine) => machine.connection_status === 'online').length;

  if (loading && !machines.length) return <div className="panel"><Skeleton rows={7} /></div>;

  if (!machines.length) {
    return (
      <>
        <PageHeader title={canManage ? 'Connect your first machine' : 'No machines yet'} />
        <div className="panel">
          <EmptyState
            title="Nothing is being monitored yet"
            text={canManage ? 'Register a machine, then run the agent on it. Its metrics, logs, and health appear here within seconds.' : 'A workspace admin needs to add the first machine.'}
            action={canManage ? <Link to="/dashboard/add-system" className="btn btn-primary">Add machine</Link> : undefined}
          />
        </div>
      </>
    );
  }

  const headline = activeIncidents.length
    ? `${plural(activeIncidents.length, 'incident')} ${activeIncidents.length === 1 ? 'needs' : 'need'} attention`
    : online && online === fleet.length
      ? 'Everything is reporting normally'
      : 'No active incidents';

  return (
    <div className="space-y-6">
      <PageHeader title={headline} description={`${online} of ${plural(fleet.length, 'machine')} online${updatedAt ? `. Updated ${relativeTime(new Date(updatedAt).toISOString())}.` : ''}`} />

      {activeIncidents.length ? (
        <Panel title="Active incidents" flush action={<Link to="/dashboard/alerts" className="link text-sm">View all</Link>}>
          <IncidentList incidents={activeIncidents.slice(0, 5)} />
        </Panel>
      ) : null}

      {pinned.length ? <Panel title="Pinned services" flush><ServiceTable services={pinned} /></Panel> : null}

      <Panel title="Machines" flush action={<Link to="/dashboard/devices" className="link text-sm">Manage</Link>}>
        <ul className="divide-y divide-line">
          {fleet.map((machine) => (
            <li key={machine.id} className="grid items-center gap-x-6 gap-y-2 px-4 py-3 sm:grid-cols-[minmax(0,13rem)_9rem_1fr]">
              <div className="min-w-0"><p className="truncate font-semibold">{machine.name}</p><p className="truncate text-sm text-muted">{machine.hostname}</p></div>
              <div><StatusBadge status={machine.connection_status} /><p className="text-[0.8125rem] text-muted">Seen {relativeTime(machine.last_seen_at)}</p></div>
              <ReportingStrip slots={activity?.machines[machine.id]} name={machine.name} />
            </li>
          ))}
        </ul>
        <div className="border-t border-line px-4 py-3"><StripLegend /></div>
      </Panel>

      <MetricHistory machineId={selectedMachineId} compact />
    </div>
  );
}
