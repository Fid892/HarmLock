import { API_CONFIG, apiRequest, isLiveBackendConfigured, type ApiResult } from './apiClient';
import type { CybercrimeReport, ReportEvidenceComment } from '../types/harmlock';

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
  comment_id: string | null;
  comment_text: string;
  author_handle: string | null;
  video_url: string;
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
  video_url: string | null;
  created_at: string;
  updated_at: string;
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
  comment_id: string;
  comment_text: string;
  author_handle: string;
  video_url: string;
  is_demo?: boolean;
}

export interface CreateReportPayload {
  incident_id: number;
  title: string;
  summary?: string;
  remarks?: string;
  status: BackendReportStatus;
  evidence_ids?: number[];
}

export interface UpdateReportPayload {
  title?: string;
  summary?: string;
  remarks?: string;
  status?: BackendReportStatus;
  evidence_ids?: number[];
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
    commentId: item.comment_id || `EV-${item.id}`,
    authorName: item.author_handle || 'Unknown Author',
    authorHandle: item.author_handle || 'N/A',
    commentText: item.comment_text,
    publishedAt: formatBackendTimestamp(item.captured_at),
    classification: 'Preserved Digital Evidence (SHA-256 verified)',
    severity: 'Moderate',
    sha256Hash: item.sha256_hash,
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
    isLive: true,
    reportNumber: report.report_number,
    title: report.title,
    status: report.status === 'Generated' ? 'Generated' : 'Draft',
    videoId: `incident-${report.incident_id}`,
    videoTitle: report.incident_title,
    videoUrl: firstVideoUrl,
    channelName: `${report.evidence_count} evidence item${report.evidence_count === 1 ? '' : 's'}`,
    videoPublishedAt: formatBackendTimestamp(report.created_at),
    highestSeverity: 'Moderate',
    selectedComments: evidenceList,
    incidentSummary: report.summary || '',
    userRemarks: report.remarks || '',
    lastEditedAt: formatBackendTimestamp(report.updated_at),
    generatedAt:
      report.status === 'Generated' ? formatBackendTimestamp(report.updated_at) : undefined,
    ownerRole: 'normal',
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

export async function listEvidence(incidentId?: number): Promise<ApiResult<BackendEvidence[]>> {
  const query = incidentId ? `?incident_id=${encodeURIComponent(String(incidentId))}` : '';
  return apiRequest<BackendEvidence[]>(`/api/evidence${query}`, {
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
    method: 'PUT',
    body: JSON.stringify(payload),
  });
}

export async function deleteReportApi(
  reportId: number
): Promise<ApiResult<{ message: string }>> {
  return apiRequest<{ message: string }>(`/api/reports/${reportId}`, {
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
    const response = await fetch(`${API_CONFIG.baseUrl}/api/reports/${reportId}/pdf`, {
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
    const url = window.URL.createObjectURL(blob);
    const link = document.createElement('a');
    link.href = url;
    link.download = `HarmLock_Report_${safeName}.pdf`;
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
