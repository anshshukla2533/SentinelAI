import { apiRequest } from '../api';
import type { ChannelRecord, DeliveryRecord } from '../types';

export type ChannelInput = Pick<ChannelRecord, 'type' | 'name' | 'destination' | 'min_severity' | 'events' | 'daily_digest'>;

export async function createChannel(payload: ChannelInput, authToken?: string | null) {
  return apiRequest<ChannelRecord>('/notification-channels', { method: 'POST', json: payload, authToken });
}

export async function updateChannel(channelId: number, changes: { enabled?: boolean; daily_digest?: boolean }, authToken?: string | null) {
  return apiRequest<ChannelRecord>(`/notification-channels/${channelId}`, { method: 'PATCH', json: changes, authToken });
}

export async function deleteChannel(channelId: number, authToken?: string | null) {
  return apiRequest<void>(`/notification-channels/${channelId}`, { method: 'DELETE', authToken });
}

export async function testChannel(channelId: number, authToken?: string | null) {
  return apiRequest<DeliveryRecord>(`/notification-channels/${channelId}/test`, { method: 'POST', authToken });
}
