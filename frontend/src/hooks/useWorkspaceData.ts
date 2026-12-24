import { createContext, createElement, useCallback, useContext, useMemo, type ReactNode } from 'react';
import type { ActivityRecord, IncidentRecord, MachineRecord, MemberRecord, ServiceSummary } from '../types';
import { useWorkspaceFilter } from '../workspaceFilter';
import { useApi } from './useApi';

const POLL_MS = 15000;

type WorkspaceData = {
  machines: MachineRecord[];
  services: ServiceSummary[];
  incidents: IncidentRecord[];
  activeIncidents: IncidentRecord[];
  activity: ActivityRecord | null;
  members: MemberRecord[] | null;
  refreshMembers: () => void;
  machineName: (machineId?: string) => string;
  loading: boolean;
  error: string;
  updatedAt: number | null;
  refresh: () => void;
};

const WorkspaceDataContext = createContext<WorkspaceData | null>(null);

/** One shared set of polls for every dashboard page. */
export function WorkspaceDataProvider({ children }: { children: ReactNode }) {
  const { selectedMachineId } = useWorkspaceFilter();
  const scope = selectedMachineId ? `&machine_id=${encodeURIComponent(selectedMachineId)}` : '';
  const machines = useApi<MachineRecord[]>('/machines?limit=500', POLL_MS);
  const services = useApi<ServiceSummary[]>(`/services?limit=200${scope}`, POLL_MS);
  const incidents = useApi<IncidentRecord[]>(`/incidents?limit=200${scope}`, POLL_MS);
  const activity = useApi<ActivityRecord>('/machines/activity', POLL_MS * 2);

  const members = useApi<MemberRecord[]>('/organizations/current/members', POLL_MS * 4);

  const { refresh: refreshMachines } = machines;
  const { refresh: refreshServices } = services;
  const { refresh: refreshIncidents } = incidents;
  const refresh = useCallback(() => {
    refreshMachines();
    refreshServices();
    refreshIncidents();
  }, [refreshMachines, refreshServices, refreshIncidents]);

  const value = useMemo<WorkspaceData>(() => {
    const machineList = machines.data ?? [];
    const incidentList = incidents.data ?? [];
    const names = new Map(machineList.map((machine) => [machine.id, machine.name]));
    return {
      machines: machineList,
      services: services.data ?? [],
      incidents: incidentList,
      activeIncidents: incidentList.filter((incident) => incident.status !== 'resolved'),
      activity: activity.data,
      members: members.data,
      refreshMembers: members.refresh,
      machineName: (machineId) => names.get(machineId ?? '') ?? 'Unknown machine',
      loading: machines.loading || services.loading || incidents.loading,
      error: machines.error || services.error || incidents.error,
      updatedAt: machines.updatedAt,
      refresh,
    };
  }, [machines, services, incidents, activity, members, refresh]);

  return createElement(WorkspaceDataContext.Provider, { value }, children);
}

export function useWorkspaceData() {
  const context = useContext(WorkspaceDataContext);
  if (!context) throw new Error('useWorkspaceData must be used inside WorkspaceDataProvider');
  return context;
}
