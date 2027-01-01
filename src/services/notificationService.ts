import { apiRequest } from './apiClient';
import type { NotificationItem } from '../types/harmlock';

export interface LiveNotificationItem extends NotificationItem {
  videoId?: string | null;
}

export interface NotificationListResponse {
  items: LiveNotificationItem[];
  unreadCount: number;
}

export interface NotificationReadResponse {
  success: boolean;
  notification: LiveNotificationItem;
}

export interface MarkAllReadResponse {
  success: boolean;
  updatedCount: number;
}

export interface NotificationPreferences {
  severeInstantAlerts: boolean;
  emailAlerts: boolean;
  channelCommentAlerts: boolean;
  reportStatusAlerts: boolean;
  emailDeliveryEnabled: boolean;
}

export type UpdateNotificationPreferences = Partial<
  Omit<NotificationPreferences, 'emailDeliveryEnabled'>
>;

export function getNotifications(signal?: AbortSignal) {
  return apiRequest<NotificationListResponse>(
    '/api/notifications',
    { signal }
  );
}

export function markNotificationAsRead(id: string) {
  return apiRequest<NotificationReadResponse>(
    `/api/notifications/${encodeURIComponent(id)}/read`,
    { method: 'PATCH' }
  );
}

export function markAllNotificationsAsRead() {
  return apiRequest<MarkAllReadResponse>(
    '/api/notifications/read-all',
    { method: 'PATCH' }
  );
}

export function getNotificationPreferences(signal?: AbortSignal) {
  return apiRequest<NotificationPreferences>(
    '/api/notifications/preferences',
    { signal }
  );
}

export function updateNotificationPreferences(
  preferences: UpdateNotificationPreferences
) {
  return apiRequest<NotificationPreferences>(
    '/api/notifications/preferences',
    {
      method: 'PATCH',
      body: JSON.stringify(preferences),
    }
  );
}
