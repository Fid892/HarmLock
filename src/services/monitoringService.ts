import { apiRequest } from './apiClient';

export interface LiveMonitoringItem {
  id: number;
  sourceSearchId: number | null;
  personName: string | null;
  channelName: string | null;
  keyword: string | null;
  monitoringMode: 'daily' | 'from-date';
  fromDate: string | null;
  status: 'active' | 'paused';
  matchedVideosCount: number;
  createdAt: string;
  lastCheckedAt: string | null;
  automaticMonitoringEnabled: boolean;
}

export interface SaveMonitoringResponse {
  alreadySaved: boolean;
  monitoring: LiveMonitoringItem;
}

export function saveMonitoring(searchId: number) {
  return apiRequest<SaveMonitoringResponse>(
    '/api/monitoring',
    {
      method: 'POST',
      body: JSON.stringify({ search_id: searchId }),
    },
  );
}

export function getMonitoringItems() {
  return apiRequest<{ items: LiveMonitoringItem[] }>(
    '/api/monitoring',
    { method: 'GET' },
  );
}

export function updateMonitoringStatus(
  id: number,
  status: 'active' | 'paused',
) {
  return apiRequest<LiveMonitoringItem>(
    `/api/monitoring/${id}`,
    {
      method: 'PATCH',
      body: JSON.stringify({ status }),
    },
  );
}


export interface MonitoringScanResponse {
  notificationStatus?: 'ok' | 'failed' | 'skipped';
  notificationsCreated?: number;
  monitoring: LiveMonitoringItem;
  searchId: number;
  cacheHit: boolean;
  scanStatus: string;
  mlClassificationStatus: string;
  classificationSummary?: {
    totalItems: number;
    classifiedItems: number;
    unclassifiedItems: number;
    modelUnavailable: boolean;
  };
}

export function runMonitoring(id: number) {
  return apiRequest<MonitoringScanResponse>(
    `/api/monitoring/${id}/run`,
    { method: 'POST' }
  );
}

export interface DeleteMonitoringResponse {
  success: boolean;
  deletedId: number;
}

export function deleteMonitoring(id: number) {
  return apiRequest<DeleteMonitoringResponse>(
    `/api/monitoring/${id}`,
    { method: 'DELETE' }
  );
}
