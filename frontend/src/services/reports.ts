import { apiRequest } from '../api';

export async function markReportNotificationSent(
  reportId: number,
  authToken?: string | null,
) {
  return apiRequest<{ message: string; id: number; notification_sent: boolean }>(
    `/reports/${reportId}/notification/sent`,
    {
      method: 'POST',
      authToken,
    },
  );
}
