import { useCallback, useEffect, useState } from 'react';
import { apiRequest } from '../api';
import { useAuth } from '../auth';
import type { IncidentRecord, LogRecord, MachineRecord, MetricRecord, ReportRecord, ServiceSummary } from '../types';

export type LogFilters = {
  level?: string;
  serviceName?: string;
};

export function useWorkspaceData(selectedMachineId?: string, logFilters?: LogFilters) {
  const { getToken, status } = useAuth();
  const [machines, setMachines] = useState<MachineRecord[]>([]);
  const [services, setServices] = useState<ServiceSummary[]>([]);
  const [metrics, setMetrics] = useState<MetricRecord[]>([]);
  const [logs, setLogs] = useState<LogRecord[]>([]);
  const [incidents, setIncidents] = useState<IncidentRecord[]>([]);
  const [reports, setReports] = useState<ReportRecord[]>([]);
  const [error, setError] = useState('');
  const [refreshKey, setRefreshKey] = useState(0);

  const refresh = useCallback(() => {
    setRefreshKey((value) => value + 1);
  }, []);

  const logLevel = logFilters?.level;
  const logServiceName = logFilters?.serviceName;

  useEffect(() => {
    let active = true;

    const load = async () => {
      try {
        const token = await getToken();
        const machineQuery = selectedMachineId ? `&machine_id=${encodeURIComponent(selectedMachineId)}` : '';
        const logParams = new URLSearchParams({ limit: '100' });
        if (selectedMachineId) logParams.set('machine_id', selectedMachineId);
        if (logLevel) logParams.set('level', logLevel);
        if (logServiceName) logParams.set('service_name', logServiceName);

        const [
          machineResult,
          serviceResult,
          logResult,
          incidentResult,
          reportResult,
          metricResult,
        ] = await Promise.all([
          apiRequest<MachineRecord[]>('/machines', { authToken: token }),
          apiRequest<ServiceSummary[]>(`/services?${machineQuery.slice(1)}`, { authToken: token }),
          apiRequest<LogRecord[]>(`/logs?${logParams.toString()}`, { authToken: token }),
          apiRequest<IncidentRecord[]>(`/incidents?limit=100${machineQuery}`, { authToken: token }),
          apiRequest<ReportRecord[]>(`/reports?limit=40${machineQuery}`, { authToken: token }),
          apiRequest<MetricRecord[]>(`/metrics?limit=200${machineQuery}`, { authToken: token }),
        ]);

        if (!active) return;

        setMachines(machineResult);
        setServices(serviceResult);
        setLogs(logResult);
        setIncidents(incidentResult);
        setReports(reportResult);
        setMetrics(metricResult);
        setError('');
      } catch (requestError) {
        if (!active) return;
        setError(requestError instanceof Error ? requestError.message : 'Failed to load workspace data');
      }
    };

    void load();
    const intervalId = window.setInterval(() => {
      if (!document.hidden) void load();
    }, 15000);
    const handleVisibilityChange = () => {
      if (!document.hidden) void load();
    };
    document.addEventListener('visibilitychange', handleVisibilityChange);

    return () => {
      active = false;
      window.clearInterval(intervalId);
      document.removeEventListener('visibilitychange', handleVisibilityChange);
    };
  }, [getToken, status, selectedMachineId, logLevel, logServiceName, refreshKey]);

  return { machines, services, logs, incidents, reports, metrics, error, refresh };
}
