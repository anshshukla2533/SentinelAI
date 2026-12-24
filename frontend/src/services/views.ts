import { apiRequest } from '../api';
import type { SharedView } from '../types';

export async function createView(view: Omit<SharedView, 'id'>, authToken?: string | null) {
  const { name, path, search } = view;
  return apiRequest<SharedView>('/views', { method: 'POST', json: { name, path, search }, authToken });
}

export async function deleteView(viewId: number, authToken?: string | null) {
  return apiRequest<void>(`/views/${viewId}`, { method: 'DELETE', authToken });
}
