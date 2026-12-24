import { apiRequest } from '../api';
import type { ApiTokenRecord } from '../types';

export async function createToken(name: string, days: number | null, authToken?: string | null) {
  return apiRequest<ApiTokenRecord & { token: string }>('/api-tokens', { method: 'POST', json: { name, days }, authToken });
}

export async function revokeToken(tokenId: number, authToken?: string | null) {
  return apiRequest<void>(`/api-tokens/${tokenId}`, { method: 'DELETE', authToken });
}
