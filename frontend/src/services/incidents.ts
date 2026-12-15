import { apiRequest } from '../api';
import type { IncidentRecord, LogRecord, MetricRecord } from '../types';

export type IncidentContext = {
  incident: IncidentRecord;
  window_start: string;
  window_end: string;
  metrics_count: number;
  logs_count: number;
  metrics: MetricRecord[];
  logs: LogRecord[];
};

export async function updateIncidentStatus(
  incidentId: number,
  status: string,
  authToken?: string | null,
) {
  return apiRequest<{ message: string; id: number; status: string; resolved_at?: string | null }>(
    `/incidents/${incidentId}/status`,
    {
      method: 'PATCH',
      json: { status },
      authToken,
    },
  );
}

export async function getIncidentContext(
  incidentId: number,
  authToken?: string | null,
  windowMinutes = 30,
) {
  return apiRequest<IncidentContext>(
    `/incidents/${incidentId}/context?window_minutes=${windowMinutes}`,
    { authToken },
  );
}
