
export type SeverityLevel = 'Severe' | 'Moderate' | 'Low' | 'Neither';

export type UserRole = 'normal' | 'creator';

export type NormalRoute =
  | 'dashboard'
  | 'search'
  | 'latest-detected'
  | 'reports'
  | 'notifications'
  | 'settings';

export type CreatorRoute =
  | 'creator-dashboard'
  | 'channel-monitoring'
  | 'videos-comments'
  | 'reports'
  | 'notifications'
  | 'channel-settings';

export type NavRoute = NormalRoute | CreatorRoute;

export type ReportsTabFilter = 'all' | 'drafts' | 'generated';

export type AuthScreen =
  | 'login'
  | 'register'
  | 'forgot-password'
  | 'role-select'
  | 'connect-youtube'
  | 'youtube-status';

export type ThemePreference = 'dark' | 'light';

export type MonitoringMode = 'from-date' | 'daily';

export interface MonitoredIncident {
  id: string;
  personOrChannel: string;
  issueOrKeyword: string;
  monitoringMode: MonitoringMode;
  fromDate: string;
  status: 'Active' | 'Paused';
  createdAt: string;
  lastCheckedAt: string;
  matchedVideosCount: number;
}

export type ModerationState =
  | 'Pending'
  | 'Auto-Rejected by HarmLock (Demo)'
  | 'Held for Review'
  | 'Flagged'
  | 'Removed'
  | 'Dismissed'
  | 'No Action Required'
  | 'Normal Comment'
  | 'Action Failed'
  | 'Unavailable';

export interface VideoCommentItem {
  id: string;
  videoId: string;
  videoTitle: string;
  channelName: string;
  videoUrl: string;
  authorName: string;
  authorHandle: string;
  publishedAt: string;
  commentText: string;
  classification: string;
  severity: SeverityLevel;
  confidenceScore: number;
  explanation?: string;
  importantPhrases?: string[];
  recommendedAction?:
    | 'Auto-Reject (Demo)'
    | 'Remove Comment'
    | 'Hide User & Flag'
    | 'Hold for Review'
    | 'No Action Required';
  moderationState: ModerationState;
  actionTimestamp?: string;
  moderationResultNote?: string;
  isOwnChannel: boolean;
  isDemo?: boolean;
}

export interface ModerationHistoryEntry {
  id: string;
  commentId: string;
  videoId: string;
  authorHandle: string;
  predictedSeverity: SeverityLevel;
  confidenceScore: number;
  actionTaken: string;
  actionTimestamp: string;
  actionResult: string;
  isDemo: true;
}

export interface DetectedVideo {
  id: string;
  title: string;
  channelName: string;
  channelHandle: string;
  youtubeUrl: string;
  publishedAt: string;
  publishedRelative: string;
  publishedIso: string;
  duration: string;
  totalComments: number;
  harmfulComments: number;
  severity: Exclude<SeverityLevel, 'Neither'>;
  priorityRankOrder: number;
  keywords: string[];
  persons: string[];
  incidentId?: string;
  thumbnailTheme: 'navy' | 'slate' | 'cobalt' | 'crimson' | 'amber' | 'teal';
  isOwnChannel: boolean;
}

export interface ReportEvidenceComment {
  commentId: string;
  authorName: string;
  authorHandle: string;
  commentText: string;
  publishedAt: string;
  classification: string;
  severity: SeverityLevel;
  confidenceScore?: number;
  explanation?: string;
  moderationState?: string;
  actionTimestamp?: string;
  moderationHistoryNotes?: string[];
  backendEvidenceId?: number;
  videoUrl?: string;
  capturedAt?: string;
  sha256Hash?: string;
  screenshotUrl?: string;
  missingFields?: string[];
  isDemo?: boolean;
}

export interface SavedEvidenceRecord {
  evidenceId: number;
  incidentId: number;
  userId: number;
  commentId: string | null;
  commentText: string;
  authorName: string | null;
  authorHandle: string | null;
  commentPublishedAt: string | null;
  videoId: string | null;
  videoTitle: string | null;
  channelName: string | null;
  videoPublishedAt: string | null;
  videoUrl: string;
  classification: string | null;
  severity: SeverityLevel | null;
  confidenceScore: number | null;
  explanation: string | null;
  moderationState: string | null;
  actionTimestamp: string | null;
  screenshotUrl: string | null;
  missingFields: string[];
  capturedAt: string;
  sha256Hash: string;
  isDemo: boolean;
}

export interface CybercrimeReport {
  id: string;
  reportNumber: string;
  title: string;
  status: 'Draft' | 'Generated';
  videoId: string;
  videoTitle: string;
  videoUrl: string;
  channelName: string;
  videoPublishedAt: string;
  highestSeverity: SeverityLevel;
  selectedComments: ReportEvidenceComment[];
  incidentSummary: string;
  userRemarks: string;
  lastEditedAt: string;
  generatedAt?: string;
  ownerRole: UserRole;
  backendReportId?: number;
  backendIncidentId?: number;
  backendUserId?: number;
  missingFields?: string[];
  pdfExportStatus?: string;
  isDemo?: boolean;
}

export type YouTubeConnectionState =
  | 'disconnected'
  | 'connecting'
  | 'connected'
  | 'token_expired'
  | 'permission_revoked'
  | 'api_error'
  | 'quota_exceeded'
  | 'comment_access_failure';

export interface ConnectedYouTubeChannel {
  connectionState: YouTubeConnectionState;
  channelId: string;
  channelName: string;
  handle: string;
  avatarInitials: string;
  subscribers: string;
  ownerEmail: string;
  lastSyncedAt: string;
  scopes: string[];
  hasModerationWriteScope: boolean;
  errorMessage?: string;
}

export interface NotificationItem {
  id: string;
  title: string;
  description: string;
  category:
    | 'new-video'
    | 'severe-detection'
    | 'channel-comment'
    | 'monitoring-update'
    | 'report-status'
    | 'channel-auth';
  severity: SeverityLevel;
  timestamp: string;
  read: boolean;
  roleScope: 'both' | UserRole;
  targetRoute: NavRoute;
}

export interface UserProfile {
  name: string;
  email: string;
  roleTitle: string;
  organization: string;
  avatarInitials: string;
}

export interface AppSettings {
  theme: ThemePreference;
  emailAlerts: boolean;
  severeInstantAlerts: boolean;
  channelCommentAlerts: boolean;
  reportStatusAlerts: boolean;
  monitoringFrequency: 'realtime' | 'daily' | 'manual';
  defaultMonitoringMode: MonitoringMode;
  autoScanNewUploads: boolean;
  includeCommentReplies: boolean;
  requireConfirmBeforeModeration: boolean;
  autoModerationEnabled: boolean;
  severeConfidenceThreshold: number;
  moderateConfidenceThreshold: number;
  lowHandlingMode: 'no-action' | 'log-only';
}

export interface ToastMessage {
  id: string;
  title: string;
  description?: string;
  variant: 'info' | 'success' | 'warning' | 'error';
}
