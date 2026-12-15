import { apiRequest } from '../api';
import type { OrganizationRecord } from '../types';

export async function getCurrentOrganization(authToken?: string | null) {
  return apiRequest<OrganizationRecord>('/organizations/current', { authToken });
}

export async function renameOrganization(name: string, authToken?: string | null) {
  return apiRequest<OrganizationRecord>('/organizations/current', {
    method: 'PATCH',
    json: { name },
    authToken,
  });
}
