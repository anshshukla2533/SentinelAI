import { apiRequest } from '../api';
import type { MaintenanceRecord } from '../types';

export async function createMaintenanceWindow(
  payload: { machine_id: string; reason: string; starts_at: string | null; ends_at: string },
  authToken?: string | null,
) {
  return apiRequest<MaintenanceRecord>('/maintenance-windows', { method: 'POST', json: payload, authToken });
}

export async function endMaintenanceWindow(windowId: number, authToken?: string | null) {
  return apiRequest<void>(`/maintenance-windows/${windowId}`, { method: 'DELETE', authToken });
}
