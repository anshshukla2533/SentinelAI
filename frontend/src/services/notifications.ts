import { apiRequest } from '../api';
import type { ChannelRecord, DeliveryRecord } from '../types';

export type ChannelInput = Pick<ChannelRecord, 'type' | 'name' | 'destination' | 'min_severity' | 'events'>;

export async function createChannel(payload: ChannelInput, authToken?: string | null) {
  return apiRequest<ChannelRecord>('/notification-channels', { method: 'POST', json: payload, authToken });
}

export async function setChannelEnabled(channelId: number, enabled: boolean, authToken?: string | null) {
  return apiRequest<ChannelRecord>(`/notification-channels/${channelId}`, { method: 'PATCH', json: { enabled }, authToken });
}

export async function deleteChannel(channelId: number, authToken?: string | null) {
  return apiRequest<void>(`/notification-channels/${channelId}`, { method: 'DELETE', authToken });
}

export async function testChannel(channelId: number, authToken?: string | null) {
  return apiRequest<DeliveryRecord>(`/notification-channels/${channelId}/test`, { method: 'POST', authToken });
}
