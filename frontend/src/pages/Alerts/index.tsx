import { useState } from 'react';
import { useSearchParams } from 'react-router-dom';
import { IncidentDetail, IncidentList } from '../../components/alerts';
import { EmptyState, PageHeader, Segmented, Skeleton } from '../../components/common';
import { useAuth } from '../../auth';
import { useWorkspaceData } from '../../hooks/useWorkspaceData';

const STATUSES = [
  { value: 'active', label: 'Active' },
  { value: 'mine', label: 'Mine' },
  { value: 'resolved', label: 'Resolved' },
  { value: 'all', label: 'All' },
] as const;

export function AlertsPage() {
  const { incidents, activeIncidents, loading } = useWorkspaceData();
  const { user } = useAuth();
  const [params] = useSearchParams();
  const [status, setStatus] = useState<(typeof STATUSES)[number]['value']>('active');
  const [severity, setSeverity] = useState('');

  const source = status === 'active' ? activeIncidents : status === 'mine' ? activeIncidents.filter((item) => item.assignee_user_id === user?.id) : status === 'resolved' ? incidents.filter((item) => item.status === 'resolved') : incidents;
  const visible = source.filter((item) => !severity || item.severity === severity);
  const linkedId = Number(params.get('id')) || null;
  const selectedId = linkedId ?? visible[0]?.id;

  return (
    <>
      <PageHeader title="Incidents" description="Opened when a service fails, risk rises, or a machine stops reporting. They close on their own when the cause clears.">
        <Segmented label="Incident status" options={STATUSES} value={status} onChange={setStatus} />
        <select aria-label="Severity" value={severity} onChange={(event) => setSeverity(event.target.value)} className="input w-auto">
          <option value="">Any severity</option>
          <option value="critical">Critical</option>
          <option value="warning">Warning</option>
        </select>
      </PageHeader>
      <div className="grid grid-cols-[minmax(0,1fr)] items-start gap-4 xl:grid-cols-[minmax(0,24rem)_minmax(0,1fr)]">
        <div className="panel max-h-[22rem] overflow-y-auto xl:max-h-[calc(100vh-12rem)]">
          {loading && !incidents.length ? <Skeleton /> : visible.length ? <IncidentList incidents={visible} selectedId={selectedId} /> : (
            <EmptyState title={incidents.length ? 'No incidents match these filters' : 'No incidents yet'} text={incidents.length ? undefined : 'When something needs attention, it will be listed here.'} />
          )}
        </div>
        {selectedId ? <IncidentDetail key={selectedId} incidentId={selectedId} /> : null}
      </div>
    </>
  );
}
