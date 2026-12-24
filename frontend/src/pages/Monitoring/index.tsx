import { EmptyState, PageHeader, Panel } from '../../components/common';
import { SavedViews } from '../../components/common/SavedViews';
import { ServiceTable } from '../../components/device';
import { MetricHistory } from '../../components/monitoring';
import { useWorkspaceData } from '../../hooks/useWorkspaceData';
import { useWorkspaceFilter } from '../../workspaceFilter';

export function MonitoringPage() {
  const { selectedMachineId } = useWorkspaceFilter();
  const { services, machineName } = useWorkspaceData();
  return (
    <div className="space-y-6">
      <PageHeader title="Metrics" description={selectedMachineId ? `Resource use on ${machineName(selectedMachineId)}.` : 'Resource use across all machines. Choose a machine in the top bar to narrow it down.'} />
      <SavedViews />
      <MetricHistory machineId={selectedMachineId} />
      <Panel title="Latest values" flush>
        {services.length ? <ServiceTable services={services} /> : <EmptyState title="No telemetry received yet" />}
      </Panel>
    </div>
  );
}
