import { apiRequest } from '../api';
import type { ServiceLimits } from '../types';

/** A limit left out returns to its default. */
export async function saveServiceLimits(serviceId: number, limits: Partial<ServiceLimits>, authToken?: string | null) {
  return apiRequest<ServiceLimits>(`/services/${serviceId}/limits`, { method: 'PUT', json: limits, authToken });
}
