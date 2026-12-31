import {
  apiRequest,
  getEffectiveApiBaseUrl,
  isLiveBackendConfigured,
  parseFilenameFromDisposition,
  type ApiResult,
} from './apiClient';
import type {
  CybercrimeReport,
  NavRoute,
  NotificationItem,
  ReportEvidenceComment,
  SeverityLevel,
} from '../types/harmlock';

export type BackendReportStatus = 'Draft' | 'Generated';

export interface BackendIncident {
  id: number;
  title: string;
  description: string | null;
  status: string;
  created_at: string;
  evidence_count: number;
}

export interface BackendEvidence {
  id: number;
  incident_id: number;
  video_id: string | null;
  video_title: string | null;
  channel_id: string | null;
  channel_name: string | null;
  video_published_at: string | null;
  comment_id: string | null;
  comment_text: string;
  author_name: string | null;
  author_handle: string | null;
  video_url: string;
  comment_url: string | null;
  comment_published_at: string | null;
  ml_severity: SeverityLevel | null;
  ml_confidence: number | null;
  classification: string | null;
  explanation: string | null;
  moderation_state?: string | null;
  action_timestamp?: string | null;
  screenshot_url?: string | null;
  missing_fields?: string[];
  captured_at: string;
  sha256_hash: string;
  is_demo: boolean;
}

export interface BackendReportSummary {
  report_id: number;
  report_number: string;
  incident_id: number;
  incident_title: string;
  title: string;
  summary: string;
  remarks: string;
  status: BackendReportStatus;
  evidence_count: number;
  video_id: string | null;
  video_title: string | null;
  channel_name: string | null;
  video_url: string | null;
  video_published_at?: string | null;
  highest_severity: SeverityLevel | null;
  severity_counts: Record<string, number>;
  owner_role?: string | null;
  missing_fields?: string[];
  pdf_export_status?: string | null;
  created_at: string;
  updated_at: string;
  generated_at?: string | null;
}

export interface BackendReportDetail extends BackendReportSummary {
  incident_description: string | null;
  evidence: BackendEvidence[];
}

export interface CreateIncidentPayload {
  title: string;
  description?: string | null;
}

export interface SaveEvidencePayload {
  incident_id: number;
  comment_id?: string | null;
  comment_text: string;
  author_handle?: string | null;
  author_name?: string | null;
  video_url: string;
  video_id?: string | null;
  video_title?: string | null;
  channel_id?: string | null;
  channel_name?: string | null;
  video_published_at?: string | null;
  comment_url?: string | null;
  comment_published_at?: string | null;
  ml_severity?: SeverityLevel | null;
  ml_confidence?: number | null;
  classification?: string | null;
  explanation?: string | null;
  moderation_state?: string | null;
  action_timestamp?: string | null;
  screenshot_url?: string | null;
  is_demo?: boolean;
}

export interface DetectedCommentEvidencePayload {
  comment_id: string;
  comment_text: string;
  author_name?: string | null;
  author_handle?: string | null;
  comment_url?: string | null;
  published_at?: string | null;
  ml_severity?: SeverityLevel | null;
  ml_confidence?: number | null;
  classification?: string | null;
  explanation?: string | null;
  is_demo?: boolean;
}

export interface CollectVideoEvidencePayload {
  incident_id?: number | null;
  incident_title?: string | null;
  incident_description?: string | null;
  video_id: string;
  video_title: string;
  channel_id?: string | null;
  channel_name?: string | null;
  video_url: string;
  comments: DetectedCommentEvidencePayload[];
  include_benign?: boolean;
  selected_comment_ids?: string[] | null;
}

export interface CollectVideoEvidenceResponse {
  incident: BackendIncident;
  saved_count: number;
  skipped_duplicates: number;
  skipped_benign: number;
  skipped_unclassified: number;
  saved_evidence: BackendEvidence[];
  all_incident_evidence: BackendEvidence[];
}

export interface CreateReportPayload {
  incident_id: number;
  title: string;
  summary?: string;
  remarks?: string;
  status: BackendReportStatus;
  evidence_ids?: number[];
  video_id?: string | null;
  video_title?: string | null;
  video_url?: string | null;
  channel_name?: string | null;
  video_published_at?: string | null;
  owner_role?: string | null;
}

export interface UpdateReportPayload {
  title?: string;
  summary?: string;
  remarks?: string;
  status?: BackendReportStatus;
  evidence_ids?: number[];
  video_id?: string | null;
  video_title?: string | null;
  video_url?: string | null;
  channel_name?: string | null;
  video_published_at?: string | null;
}

function formatBackendTimestamp(iso: string): string {
  const date = new Date(iso);
  if (Number.isNaN(date.getTime())) return iso;
  return date.toLocaleString('en-GB', {
    day: '2-digit',
    month: 'short',
    year: 'numeric',
    hour: '2-digit',
    minute: '2-digit',
    hour12: true,
  });
}

export function mapBackendEvidenceToUi(item: BackendEvidence): ReportEvidenceComment {
  return {
    backendEvidenceId: item.id,
    videoId: item.video_id || undefined,
    videoTitle: item.video_title || undefined,
    channelId: item.channel_id || undefined,
    channelName: item.channel_name || undefined,
    commentId: item.comment_id || `EV-${item.id}`,
    authorName: item.author_name || item.author_handle || 'Not available',
    authorHandle: item.author_handle || item.author_name || 'Not available',
    commentText: item.comment_text,
    publishedAt: item.comment_published_at || formatBackendTimestamp(item.captured_at),
    commentPublishedAt: item.comment_published_at || undefined,
    capturedAt: formatBackendTimestamp(item.captured_at),
    commentUrl: item.comment_url || item.video_url,
    classification: item.classification || (item.ml_severity ? `ML Severity: ${item.ml_severity}` : 'Preserved Digital Evidence'),
    severity: item.ml_severity || 'Neither',
    mlSeverity: item.ml_severity || undefined,
    confidenceScore:
      item.ml_confidence !== null && item.ml_confidence !== undefined
        ? Math.round(item.ml_confidence * 1000) / 10
        : undefined,
    mlConfidence: item.ml_confidence ?? undefined,
    explanation: item.explanation || undefined,
    sha256Hash: item.sha256_hash,
    screenshotUrl: item.screenshot_url || undefined,
    missingFields: item.missing_fields || [],
    moderationState: item.moderation_state || undefined,
    actionTimestamp: item.action_timestamp || undefined,
    isDemo: item.is_demo,
  };
}

export function mapBackendReportToUi(
  report: BackendReportSummary | BackendReportDetail
): CybercrimeReport {
  const evidenceList = 'evidence' in report ? report.evidence.map(mapBackendEvidenceToUi) : [];
  const firstVideoUrl =
    report.video_url || ('evidence' in report ? report.evidence[0]?.video_url : '') || '';

  return {
    id: `api-rep-${report.report_id}`,
    backendReportId: report.report_id,
    backendIncidentId: report.incident_id,
    backendVideoId: report.video_id || undefined,
    backendChannelName: report.channel_name || undefined,
    severityCounts: report.severity_counts || undefined,
    hasMlSeverity: Boolean(report.highest_severity),
    isLive: true,
    reportNumber: report.report_number,
    title: report.title,
    status: report.status === 'Generated' ? 'Generated' : 'Draft',
    videoId: report.video_id || `incident-${report.incident_id}`,
    videoTitle: report.video_title || report.incident_title,
    videoUrl: firstVideoUrl,
    channelName:
      report.channel_name ||
      `${report.evidence_count} evidence item${report.evidence_count === 1 ? '' : 's'}`,
    videoPublishedAt: report.video_published_at || formatBackendTimestamp(report.created_at),
    highestSeverity: report.highest_severity || 'Neither',
    selectedComments: evidenceList,
    incidentSummary: report.summary || '',
    userRemarks: report.remarks || '',
    lastEditedAt: formatBackendTimestamp(report.updated_at),
    generatedAt:
      report.status === 'Generated'
        ? formatBackendTimestamp(report.generated_at || report.updated_at)
        : undefined,
    ownerRole: report.owner_role === 'creator' ? 'creator' : 'normal',
    missingFields: report.missing_fields || [],
    pdfExportStatus: report.pdf_export_status || undefined,
  };
}

export async function createIncident(
  payload: CreateIncidentPayload
): Promise<ApiResult<BackendIncident>> {
  return apiRequest<BackendIncident>('/api/incidents', {
    method: 'POST',
    body: JSON.stringify(payload),
  });
}

export async function listIncidents(): Promise<ApiResult<BackendIncident[]>> {
  return apiRequest<BackendIncident[]>('/api/incidents', {
    method: 'GET',
  });
}

export async function saveEvidence(
  payload: SaveEvidencePayload
): Promise<ApiResult<BackendEvidence>> {
  return apiRequest<BackendEvidence>('/api/evidence', {
    method: 'POST',
    body: JSON.stringify({ ...payload, is_demo: false }),
  });
}

export async function collectVideoEvidence(
  payload: CollectVideoEvidencePayload
): Promise<ApiResult<CollectVideoEvidenceResponse>> {
  return apiRequest<CollectVideoEvidenceResponse>('/api/evidence/collect-video', {
    method: 'POST',
    body: JSON.stringify(payload),
  });
}

export async function listEvidence(incidentId?: number): Promise<ApiResult<BackendEvidence[]>> {
  const query = incidentId ? `?incident_id=${encodeURIComponent(String(incidentId))}` : '';
  return apiRequest<BackendEvidence[]>(`/api/evidence${query}`, {
    method: 'GET',
  });
}

export async function getEvidence(evidenceId: number): Promise<ApiResult<BackendEvidence>> {
  return apiRequest<BackendEvidence>(`/api/evidence/${evidenceId}`, {
    method: 'GET',
  });
}

export async function createReport(
  payload: CreateReportPayload
): Promise<ApiResult<BackendReportDetail>> {
  return apiRequest<BackendReportDetail>('/api/reports', {
    method: 'POST',
    body: JSON.stringify(payload),
  });
}

export async function listReports(
  statusFilter?: BackendReportStatus
): Promise<ApiResult<BackendReportSummary[]>> {
  const query = statusFilter ? `?status=${encodeURIComponent(statusFilter)}` : '';
  return apiRequest<BackendReportSummary[]>(`/api/reports${query}`, {
    method: 'GET',
  });
}

export async function getReport(reportId: number): Promise<ApiResult<BackendReportDetail>> {
  return apiRequest<BackendReportDetail>(`/api/reports/${reportId}`, {
    method: 'GET',
  });
}

export async function updateReport(
  reportId: number,
  payload: UpdateReportPayload
): Promise<ApiResult<BackendReportDetail>> {
  return apiRequest<BackendReportDetail>(`/api/reports/${reportId}`, {
    method: 'PATCH',
    body: JSON.stringify(payload),
  });
}

export async function finalizeReport(
  reportId: number
): Promise<ApiResult<BackendReportDetail>> {
  return apiRequest<BackendReportDetail>(`/api/reports/${reportId}/finalize`, {
    method: 'POST',
  });
}

export async function deleteReportApi(
  reportId: number
): Promise<ApiResult<{ message: string }>> {
  return apiRequest<{ message: string }>(`/api/reports/${reportId}`, {
    method: 'DELETE',
  });
}

export interface BackendAlert {
  id: number;
  incident_id: number | null;
  video_id: string | null;
  title: string;
  description: string;
  category: string;
  severity: string;
  target_route: string;
  is_read: boolean;
  created_at: string;
}

const VALID_ALERT_CATEGORIES: NotificationItem['category'][] = [
  'new-video',
  'severe-detection',
  'channel-comment',
  'monitoring-update',
  'report-status',
  'channel-auth',
];

const VALID_ALERT_SEVERITIES: SeverityLevel[] = ['Severe', 'Moderate', 'Low', 'Neither'];

export function mapBackendAlertToUi(alert: BackendAlert): NotificationItem {
  const category = VALID_ALERT_CATEGORIES.includes(alert.category as NotificationItem['category'])
    ? (alert.category as NotificationItem['category'])
    : 'monitoring-update';
  const severity = VALID_ALERT_SEVERITIES.includes(alert.severity as SeverityLevel)
    ? (alert.severity as SeverityLevel)
    : 'Low';
  const targetRoute = (alert.target_route || 'dashboard') as NavRoute;

  return {
    id: `api-alert-${alert.id}`,
    title: alert.title,
    description: alert.description,
    category,
    severity,
    timestamp: formatBackendTimestamp(alert.created_at),
    read: alert.is_read,
    roleScope: 'both',
    targetRoute,
  };
}

export async function listAlerts(): Promise<ApiResult<BackendAlert[]>> {
  return apiRequest<BackendAlert[]>('/api/alerts', { method: 'GET' });
}

export async function updateAlertReadApi(
  alertId: number,
  isRead: boolean
): Promise<ApiResult<BackendAlert>> {
  return apiRequest<BackendAlert>(`/api/alerts/${alertId}`, {
    method: 'PATCH',
    body: JSON.stringify({ is_read: isRead }),
  });
}

export async function markAllAlertsReadApi(): Promise<ApiResult<{ message: string }>> {
  return apiRequest<{ message: string }>('/api/alerts/mark-all-read', {
    method: 'POST',
  });
}

export async function clearAlertsApi(): Promise<ApiResult<{ message: string }>> {
  return apiRequest<{ message: string }>('/api/alerts', {
    method: 'DELETE',
  });
}

export async function downloadBackendReportPdf(
  reportId: number,
  reportNumber?: string
): Promise<{ ok: boolean; error?: string }> {
  if (!isLiveBackendConfigured()) {
    return {
      ok: false,
      error: 'Live backend API is not configured. Cannot download backend PDF.',
    };
  }

  try {
    const response = await fetch(`${getEffectiveApiBaseUrl()}/api/reports/${reportId}/pdf`, {
      method: 'GET',
      credentials: 'include',
    });

    if (!response.ok) {
      const text = await response.text();
      let detail = `PDF download failed with HTTP ${response.status}.`;
      try {
        const parsed = JSON.parse(text) as { detail?: string };
        if (parsed.detail) detail = parsed.detail;
      } catch {
        if (text.trim()) detail = text.trim();
      }
      return { ok: false, error: detail };
    }

    const blob = await response.blob();
    const safeName = (reportNumber || `report-${reportId}`).replace(/[^A-Za-z0-9_-]+/g, '_');
    const filename = parseFilenameFromDisposition(
      response.headers.get('Content-Disposition'),
      `HarmLock_Report_${safeName}.pdf`
    );
    const url = window.URL.createObjectURL(blob);
    const link = document.createElement('a');
    link.href = url;
    link.download = filename;
    document.body.appendChild(link);
    link.click();
    link.remove();
    window.URL.revokeObjectURL(url);
    return { ok: true };
  } catch (err) {
    return {
      ok: false,
      error:
        err instanceof TypeError
          ? 'Unable to reach the HarmLock backend server to download the PDF.'
          : err instanceof Error
          ? err.message
          : 'Failed to download report PDF.',
    };
  }
}
