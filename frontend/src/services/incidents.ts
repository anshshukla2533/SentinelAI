import { apiRequest } from '../api';
import type { IncidentEventRecord, IncidentRecord, LogRecord, MetricRecord, RelatedService, ReportRecord } from '../types';

export type IncidentContext = {
  incident: IncidentRecord;
  window_start: string;
  window_end: string;
  metrics_count: number;
  logs_count: number;
  metrics: MetricRecord[];
  logs: LogRecord[];
  events: IncidentEventRecord[];
  report: ReportRecord | null;
  runbook: string | null;
  steps: string[];
  on_status_page: boolean;
  affects: RelatedService[];
  possible_causes: RelatedService[];
};

export async function updateIncidentStatus(incidentId: number, status: string, authToken?: string | null) {
  return apiRequest<{ message: string; id: number; status: string; resolved_at?: string | null }>(
    `/incidents/${incidentId}/status`,
    { method: 'PATCH', json: { status }, authToken },
  );
}

export async function assignIncident(incidentId: number, userId: number | null, authToken?: string | null) {
  return apiRequest<{ id: number; assignee_user_id: number | null }>(`/incidents/${incidentId}/assignee`, {
    method: 'PUT',
    json: { user_id: userId },
    authToken,
  });
}

export async function addIncidentNote(incidentId: number, message: string, isPublic: boolean, authToken?: string | null) {
  return apiRequest<IncidentEventRecord>(`/incidents/${incidentId}/notes`, {
    method: 'POST',
    json: { message, public: isPublic },
    authToken,
  });
}

export async function checkStep(incidentId: number, step: string, done: boolean, authToken?: string | null) {
  return apiRequest<{ done_steps: string[] }>(`/incidents/${incidentId}/steps`, { method: 'PUT', json: { step, done }, authToken });
}

export async function exportIncident(incidentId: number, authToken?: string | null) {
  return apiRequest<{ filename: string; markdown: string }>(`/incidents/${incidentId}/export`, { authToken });
}
