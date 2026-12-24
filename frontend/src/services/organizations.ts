import { apiRequest } from '../api';
import type { CreatedInvitation, OrganizationRecord } from '../types';

export async function renameOrganization(name: string, authToken?: string | null) {
  return apiRequest<OrganizationRecord>('/organizations/current', { method: 'PATCH', json: { name }, authToken });
}

export async function createOrganization(name: string, authToken?: string | null) {
  return apiRequest<OrganizationRecord>('/organizations', { method: 'POST', json: { name }, authToken });
}

/** The typed name is checked again on the server. */
export async function deleteOrganization(name: string, authToken?: string | null) {
  return apiRequest<void>('/organizations/current', { method: 'DELETE', json: { name }, authToken });
}

export async function transferOwnership(userId: number, authToken?: string | null) {
  return apiRequest<{ user_id: number; role: string }>('/organizations/current/owner', { method: 'POST', json: { user_id: userId }, authToken });
}

export async function inviteMember(payload: { email: string; role: string }, authToken?: string | null) {
  return apiRequest<CreatedInvitation>('/organizations/current/invitations', { method: 'POST', json: payload, authToken });
}

export async function cancelInvitation(invitationId: number, authToken?: string | null) {
  return apiRequest<void>(`/organizations/current/invitations/${invitationId}`, { method: 'DELETE', authToken });
}

export async function changeMemberRole(userId: number, role: string, authToken?: string | null) {
  return apiRequest<{ user_id: number; role: string }>(`/organizations/current/members/${userId}`, { method: 'PATCH', json: { role }, authToken });
}

export async function removeMember(userId: number, authToken?: string | null) {
  return apiRequest<void>(`/organizations/current/members/${userId}`, { method: 'DELETE', authToken });
}

export async function previewInvitation(token: string, authToken?: string | null) {
  return apiRequest<{ organization_name: string; role: string; invited_by: string }>('/invitations/preview', {
    method: 'POST',
    json: { token },
    authToken,
    anyWorkspace: true,
  });
}

export async function acceptInvitation(token: string, authToken?: string | null) {
  return apiRequest<OrganizationRecord>('/invitations/accept', { method: 'POST', json: { token }, authToken, anyWorkspace: true });
}
