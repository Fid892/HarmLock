import type {
  CybercrimeReport,
  ReportEvidenceComment,
  SavedEvidenceRecord,
  SeverityLevel,
  UserRole,
} from '../types/harmlock';
import { apiRequest, downloadReportPdf, setAuthTokenProvider } from './apiClient';

export { setAuthTokenProvider };

export interface BackendUser {
  id: number;
  email: string;
}

export interface BackendIncident {
  id: number;
  user_id?: number;
  title: string;
  description?: string | null;
  status?: string;
  created_at?: string;
  evidence_count?: number;
  report_count?: number;
}

export interface BackendEvidenceDto {
  evidence_id: number;
  incident_id: number;
  user_id: number;
  comment_id: string | null;
  comment_text: string;
  author_name: string | null;
  author_handle: string | null;
  comment_published_at: string | null;
  video_id: string | null;
  video_title: string | null;
  channel_name: string | null;
  video_published_at: string | null;
  video_url: string;
  classification: string | null;
  severity: SeverityLevel | null;
  confidence_score: number | null;
  explanation: string | null;
  moderation_state: string | null;
  action_timestamp: string | null;
  screenshot_url: string | null;
  source_metadata?: Record<string, unknown> | null;
  missing_fields: string[];
  captured_at: string;
  sha256_hash: string;
  is_demo: boolean;
}

export interface BackendReportDto {
  report_id: number;
  report_number: string;
  user_id: number;
  incident_id: number;
  title: string;
  summary: string;
  remarks: string;
  status: 'Draft' | 'Generated';
  video_id: string | null;
  video_title: string | null;
  video_url: string | null;
  channel_name: string | null;
  video_published_at: string | null;
  highest_severity: SeverityLevel | null;
  owner_role: string | null;
  missing_fields: string[];
  pdf_export_status: string | null;
  created_at: string | null;
  updated_at: string | null;
  generated_at: string | null;
  evidence_count: number;
  evidence: BackendEvidenceDto[];
}

export interface CreateIncidentInput {
  user_id: number;
  title: string;
  description?: string;
}

export interface SaveEvidenceInput {
  incident_id: number;
  user_id: number;
  comment_id?: string | null;
  comment_text: string;
  author_name?: string | null;
  author_handle?: string | null;
  comment_published_at?: string | null;
  video_id?: string | null;
  video_title?: string | null;
  channel_name?: string | null;
  video_published_at?: string | null;
  video_url: string;
  classification?: string | null;
  severity?: SeverityLevel | null;
  confidence_score?: number | null;
  explanation?: string | null;
  moderation_state?: string | null;
  action_timestamp?: string | null;
  screenshot_url?: string | null;
  source_metadata?: Record<string, unknown> | null;
  is_demo: false;
}

export interface CreateReportInput {
  user_id: number;
  incident_id: number;
  title: string;
  summary?: string;
  remarks?: string;
  status: 'Draft' | 'Generated';
  evidence_ids?: number[];
  video_id?: string | null;
  video_title?: string | null;
  video_url?: string | null;
  channel_name?: string | null;
  video_published_at?: string | null;
  highest_severity?: SeverityLevel | null;
  owner_role?: UserRole | null;
}

export interface UpdateReportInput {
  user_id: number;
  title?: string;
  summary?: string;
  remarks?: string;
  video_id?: string | null;
  video_title?: string | null;
  video_url?: string | null;
  channel_name?: string | null;
  video_published_at?: string | null;
}

/**
 * Optional F1 integration hook: when the authentication module stores an
 * authenticated backend user ID in session/context, F8-F11 can consume it
 * directly instead of calling POST /users first.
 */
export interface AuthenticatedIdentity {
  backendUserId?: number;
  email: string;
  role?: UserRole;
}

export async function resolveBackendUser(
  identity: AuthenticatedIdentity
): Promise<BackendUser> {
  if (identity.backendUserId && identity.backendUserId > 0) {
    return { id: identity.backendUserId, email: identity.email.trim() };
  }
  return getOrCreateBackendUser(identity.email);
}

export async function getOrCreateBackendUser(
  email: string
): Promise<BackendUser> {
  if (!email.trim()) {
    throw new Error('Authenticated user email is required.');
  }

  const result = await apiRequest<BackendUser>('/users', {
    method: 'POST',
    body: JSON.stringify({ email: email.trim() }),
  });

  if (!result.ok || !result.data?.id) {
    throw new Error(result.error || 'Could not create or retrieve backend user.');
  }

  return result.data;
}

export async function listBackendIncidents(
  userId: number
): Promise<BackendIncident[]> {
  const result = await apiRequest<{ incidents: BackendIncident[] }>(
    `/incidents?user_id=${encodeURIComponent(String(userId))}`
  );
  if (!result.ok || !result.data) {
    throw new Error(result.error || 'Could not load backend incidents.');
  }
  return result.data.incidents;
}

export async function createBackendIncident(
  input: CreateIncidentInput
): Promise<BackendIncident> {
  if (!input.title.trim()) {
    throw new Error('Incident title is required.');
  }

  const result = await apiRequest<BackendIncident>('/incidents', {
    method: 'POST',
    body: JSON.stringify({
      user_id: input.user_id,
      title: input.title.trim(),
      description: input.description?.trim() || null,
    }),
  });

  if (!result.ok || !result.data?.id) {
    throw new Error(result.error || 'Could not create backend incident.');
  }

  return result.data;
}

export async function saveGenuineEvidence(
  input: SaveEvidenceInput
): Promise<BackendEvidenceDto> {
  if (!input.comment_text.trim() || !input.video_url.trim()) {
    throw new Error('Comment text and source video URL are required.');
  }

  if (input.is_demo !== false) {
    throw new Error('Demo evidence cannot be saved as genuine evidence.');
  }

  const result = await apiRequest<BackendEvidenceDto>('/evidence', {
    method: 'POST',
    body: JSON.stringify(input),
  });

  if (
    !result.ok ||
    !result.data?.evidence_id ||
    !result.data?.sha256_hash ||
    !result.data?.captured_at
  ) {
    throw new Error(result.error || 'Evidence could not be verified as saved.');
  }

  return result.data;
}

export async function listGenuineEvidence(
  userId: number,
  incidentId?: number
): Promise<BackendEvidenceDto[]> {
  const params = new URLSearchParams({ user_id: String(userId) });
  if (incidentId !== undefined) {
    params.set('incident_id', String(incidentId));
  }
  const result = await apiRequest<{ evidence: BackendEvidenceDto[] }>(
    `/evidence?${params.toString()}`
  );
  if (!result.ok || !result.data) {
    throw new Error(result.error || 'Could not load saved evidence.');
  }
  return result.data.evidence;
}

export async function createBackendReport(
  input: CreateReportInput
): Promise<BackendReportDto> {
  if (!input.title.trim()) {
    throw new Error('Report title is required.');
  }

  const result = await apiRequest<BackendReportDto>('/reports', {
    method: 'POST',
    body: JSON.stringify(input),
  });

  if (!result.ok || !result.data?.report_id) {
    throw new Error(result.error || 'Could not create cybercrime report.');
  }

  return result.data;
}

export async function listBackendReports(
  userId: number,
  status?: 'Draft' | 'Generated'
): Promise<BackendReportDto[]> {
  const params = new URLSearchParams({ user_id: String(userId) });
  if (status) params.set('status', status);

  const result = await apiRequest<{ reports: BackendReportDto[] }>(
    `/reports?${params.toString()}`
  );
  if (!result.ok || !result.data) {
    throw new Error(result.error || 'Could not load reports from backend.');
  }
  return result.data.reports;
}

export async function getBackendReport(
  reportId: number,
  userId: number
): Promise<BackendReportDto> {
  const result = await apiRequest<BackendReportDto>(
    `/reports/${reportId}?user_id=${encodeURIComponent(String(userId))}`
  );
  if (!result.ok || !result.data?.report_id) {
    throw new Error(result.error || 'Could not retrieve report details.');
  }
  return result.data;
}

export async function updateBackendReport(
  reportId: number,
  input: UpdateReportInput
): Promise<BackendReportDto> {
  const result = await apiRequest<BackendReportDto>(`/reports/${reportId}`, {
    method: 'PUT',
    body: JSON.stringify(input),
  });
  if (!result.ok || !result.data?.report_id) {
    throw new Error(result.error || 'Could not update report.');
  }
  return result.data;
}

export async function finalizeBackendReport(
  reportId: number,
  userId: number
): Promise<BackendReportDto> {
  const result = await apiRequest<BackendReportDto>(
    `/reports/${reportId}/finalize?user_id=${encodeURIComponent(String(userId))}`,
    { method: 'POST' }
  );
  if (!result.ok || !result.data?.report_id) {
    throw new Error(result.error || 'Could not finalize report.');
  }
  return result.data;
}

export async function deleteBackendDraftReport(
  reportId: number,
  userId: number
): Promise<void> {
  const result = await apiRequest<{ message: string; report_id: number }>(
    `/reports/${reportId}?user_id=${encodeURIComponent(String(userId))}`,
    { method: 'DELETE' }
  );
  if (!result.ok) {
    throw new Error(result.error || 'Could not delete draft report.');
  }
}

export async function downloadBackendReportPdf(
  reportId: number,
  userId: number,
  reportNumber?: string
): Promise<{ ok: boolean; filename?: string; error?: string }> {
  return downloadReportPdf(reportId, userId, reportNumber);
}

// ---------------- UI MAPPERS (NO FABRICATION OF MISSING METADATA) ----------------

export function formatIsoTimestamp(iso?: string | null): string {
  if (!iso) return 'Not available';
  const parsed = new Date(iso);
  if (Number.isNaN(parsed.getTime())) return iso;
  return parsed.toLocaleString('en-GB', {
    day: '2-digit',
    month: 'short',
    year: 'numeric',
    hour: '2-digit',
    minute: '2-digit',
    hour12: true,
  });
}

export function mapBackendEvidenceToSavedRecord(
  dto: BackendEvidenceDto
): SavedEvidenceRecord {
  return {
    evidenceId: dto.evidence_id,
    incidentId: dto.incident_id,
    userId: dto.user_id,
    commentId: dto.comment_id,
    commentText: dto.comment_text,
    authorName: dto.author_name,
    authorHandle: dto.author_handle,
    commentPublishedAt: dto.comment_published_at,
    videoId: dto.video_id,
    videoTitle: dto.video_title,
    channelName: dto.channel_name,
    videoPublishedAt: dto.video_published_at,
    videoUrl: dto.video_url,
    classification: dto.classification,
    severity: dto.severity,
    confidenceScore: dto.confidence_score,
    explanation: dto.explanation,
    moderationState: dto.moderation_state,
    actionTimestamp: dto.action_timestamp,
    screenshotUrl: dto.screenshot_url,
    missingFields: dto.missing_fields || [],
    capturedAt: dto.captured_at,
    sha256Hash: dto.sha256_hash,
    isDemo: dto.is_demo,
  };
}

export function mapBackendEvidenceToReportComment(
  dto: BackendEvidenceDto
): ReportEvidenceComment {
  return {
    commentId: dto.comment_id || `EV-${dto.evidence_id}`,
    authorName: dto.author_name || 'Not available',
    authorHandle: dto.author_handle || 'Not available',
    commentText: dto.comment_text,
    publishedAt: dto.comment_published_at || 'Not available',
    classification: dto.classification || 'Not classified',
    severity: dto.severity || 'Low',
    confidenceScore: dto.confidence_score ?? undefined,
    explanation: dto.explanation ?? undefined,
    moderationState: dto.moderation_state ?? undefined,
    actionTimestamp: dto.action_timestamp ?? undefined,
    backendEvidenceId: dto.evidence_id,
    videoUrl: dto.video_url,
    capturedAt: dto.captured_at,
    sha256Hash: dto.sha256_hash,
    screenshotUrl: dto.screenshot_url ?? undefined,
    missingFields: dto.missing_fields || [],
    isDemo: dto.is_demo,
  };
}

export function mapBackendReportToUi(dto: BackendReportDto): CybercrimeReport {
  return {
    id: `backend-rep-${dto.report_id}`,
    reportNumber: dto.report_number,
    title: dto.title,
    status: dto.status,
    videoId: dto.video_id || '',
    videoTitle: dto.video_title || 'Video title not available',
    videoUrl: dto.video_url || '',
    channelName: dto.channel_name || 'Not available',
    videoPublishedAt: dto.video_published_at || 'Not available',
    highestSeverity: dto.highest_severity || 'Low',
    selectedComments: (dto.evidence || []).map(mapBackendEvidenceToReportComment),
    incidentSummary: dto.summary || '',
    userRemarks: dto.remarks || '',
    lastEditedAt: formatIsoTimestamp(dto.updated_at || dto.created_at),
    generatedAt: dto.generated_at ? formatIsoTimestamp(dto.generated_at) : undefined,
    ownerRole: dto.owner_role === 'creator' ? 'creator' : 'normal',
    backendReportId: dto.report_id,
    backendIncidentId: dto.incident_id,
    backendUserId: dto.user_id,
    missingFields: dto.missing_fields || [],
    pdfExportStatus: dto.pdf_export_status ?? undefined,
    isDemo: false,
  };
}
