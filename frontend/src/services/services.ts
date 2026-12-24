import { apiRequest } from '../api';
import type { DependencyRecord, ServiceLimits, StatusPageRecord, UptimeRecord } from '../types';

/** A limit left out returns to its default. */
export async function saveServiceLimits(serviceId: number, limits: Partial<ServiceLimits>, authToken?: string | null) {
  return apiRequest<ServiceLimits>(`/services/${serviceId}/limits`, { method: 'PUT', json: limits, authToken });
}

export async function saveUptimeCheck(serviceId: number, url: string, authToken?: string | null) {
  return apiRequest<{ check: UptimeRecord }>(`/services/${serviceId}/uptime`, { method: 'PUT', json: { url }, authToken });
}

export async function deleteUptimeCheck(serviceId: number, authToken?: string | null) {
  return apiRequest<void>(`/services/${serviceId}/uptime`, { method: 'DELETE', authToken });
}

export async function saveRunbook(serviceId: number, text: string, authToken?: string | null) {
  return apiRequest<{ runbook: string | null }>(`/services/${serviceId}/runbook`, { method: 'PUT', json: { text }, authToken });
}

export async function saveStatusPage(page: StatusPageRecord, authToken?: string | null) {
  return apiRequest<StatusPageRecord>('/status-page', { method: 'PUT', json: page, authToken });
}

export async function saveTags(serviceId: number, tags: string[], authToken?: string | null) {
  return apiRequest<{ tags: string[] }>(`/services/${serviceId}/tags`, { method: 'PUT', json: { tags }, authToken });
}

export async function saveDependencies(serviceId: number, serviceIds: number[], authToken?: string | null) {
  return apiRequest<DependencyRecord>(`/services/${serviceId}/dependencies`, { method: 'PUT', json: { service_ids: serviceIds }, authToken });
}

export async function saveAdaptive(serviceId: number, enabled: boolean, authToken?: string | null) {
  return apiRequest<{ enabled: boolean }>(`/services/${serviceId}/adaptive`, { method: 'PUT', json: { enabled }, authToken });
}
