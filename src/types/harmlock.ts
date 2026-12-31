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
  fromDate: string; // YYYY-MM-DD when monitoringMode === 'from-date'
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
  confidenceScore: number; // Illustrative sample AI confidence percentage (0-100)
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
  publishedAt: string; // e.g., "05 Oct 2026"
  publishedRelative: string; // e.g., "2 hours ago"
  publishedIso: string; // e.g., "2026-10-05"
  duration: string;
  totalComments: number;
  harmfulComments: number;
  severity: Exclude<SeverityLevel, 'Neither'>;
  priorityRankOrder: number; // relative sample priority index within severity
  keywords: string[];
  persons: string[];
  incidentId?: string;
  thumbnailTheme: 'navy' | 'slate' | 'cobalt' | 'crimson' | 'amber' | 'teal';
  isOwnChannel: boolean;
}

export interface ReportEvidenceComment {
  backendEvidenceId?: number;
  videoId?: string;
  videoTitle?: string;
  channelId?: string;
  channelName?: string;
  commentId: string;
  authorName: string;
  authorHandle: string;
  commentText: string;
  publishedAt: string;
  commentPublishedAt?: string;
  capturedAt?: string;
  commentUrl?: string;
  classification: string;
  severity: SeverityLevel;
  mlSeverity?: SeverityLevel;
  mlConfidence?: number;
  confidenceScore?: number;
  explanation?: string;
  sha256Hash?: string;
  screenshotUrl?: string;
  missingFields?: string[];
  isDemo?: boolean;
  moderationState?: string;
  actionTimestamp?: string;
  moderationHistoryNotes?: string[];
}

export interface CybercrimeReport {
  id: string;
  backendReportId?: number;
  backendIncidentId?: number;
  backendVideoId?: string;
  backendChannelName?: string;
  severityCounts?: Record<string, number>;
  hasMlSeverity?: boolean;
  isLive?: boolean;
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
  missingFields?: string[];
  pdfExportStatus?: string;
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
  id?: number;
  name: string;
  email: string;
  roleTitle: string;
  organization: string;
  avatarInitials: string;
  createdAt?: string;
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
