import React, { createContext, useCallback, useContext, useEffect, useRef, useState } from 'react';
import {
  INITIAL_COMMENTS,
  INITIAL_CONNECTED_CHANNEL,
  INITIAL_MODERATION_HISTORY,
  INITIAL_MONITORED_INCIDENTS,
  INITIAL_NOTIFICATIONS,
  INITIAL_REPORTS,
  INITIAL_SETTINGS,
  INITIAL_USER_PROFILE,
  SAMPLE_DETECTED_VIDEOS,
} from '../data/mockData';
import { isLiveBackendConfigured } from '../services/apiClient';
import {
  type BackendIncident,
  createBackendIncident,
  createBackendReport,
  deleteBackendDraftReport,
  downloadBackendReportPdf,
  finalizeBackendReport,
  getBackendReport,
  listBackendIncidents,
  listBackendReports,
  listGenuineEvidence,
  mapBackendEvidenceToSavedRecord,
  mapBackendReportToUi,
  resolveBackendUser,
  saveGenuineEvidence,
  updateBackendReport,
} from '../services/evidenceReportApi';
import { evaluateCommentPolicy } from '../services/moderationEngine';
import {
  executeCommentModerationAction,
  revokeYouTubeConnection,
  startYouTubeOAuthFlow,
} from '../services/youtubeService';
import type {
  AppSettings,
  AuthScreen,
  ConnectedYouTubeChannel,
  CybercrimeReport,
  DetectedVideo,
  ModerationHistoryEntry,
  MonitoredIncident,
  MonitoringMode,
  NavRoute,
  NotificationItem,
  ReportsTabFilter,
  SavedEvidenceRecord,
  SeverityLevel,
  ThemePreference,
  ToastMessage,
  UserProfile,
  UserRole,
  VideoCommentItem,
  YouTubeConnectionState,
} from '../types/harmlock';
import { downloadCybercrimeReportPdf } from '../utils/pdfExport';

export interface SaveGenuineEvidenceInput {
  incidentTitle: string;
  incidentDescription?: string;
  backendIncidentId?: number;
  commentId?: string;
  commentText: string;
  authorName?: string;
  authorHandle?: string;
  commentPublishedAt?: string;
  videoId?: string;
  videoTitle?: string;
  channelName?: string;
  videoPublishedAt?: string;
  videoUrl: string;
  classification?: string;
  severity?: SeverityLevel;
  confidenceScore?: number;
  explanation?: string;
  moderationState?: string;
  actionTimestamp?: string;
  screenshotUrl?: string;
  isDemo: boolean;
}

export type ReportDraftInput = Omit<
  CybercrimeReport,
  'id' | 'reportNumber' | 'lastEditedAt'
> & {
  id?: string;
  evidenceIds?: number[];
};

export type ReportGenerateInput = Omit<
  CybercrimeReport,
  'id' | 'reportNumber' | 'lastEditedAt' | 'generatedAt'
> & {
  id?: string;
  evidenceIds?: number[];
};

interface EvidenceModalState {
  open: boolean;
  video?: DetectedVideo;
  draftReport?: CybercrimeReport;
}

interface HarmLockContextValue {
  isAuthenticated: boolean;
  userRole: UserRole;
  setUserRole: (role: UserRole) => void;
  authScreen: AuthScreen;
  setAuthScreen: (screen: AuthScreen) => void;

  login: (email: string, role?: UserRole, options?: { backendUserId?: number }) => void;
  register: (name: string, email: string, role: UserRole, options?: { backendUserId?: number }) => void;
  logout: () => void;

  isLiveBackend: boolean;
  backendUserId: number | null;
  backendIncidents: BackendIncident[];
  savedEvidence: SavedEvidenceRecord[];
  reportsLoading: boolean;
  reportsError: string | null;
  refreshBackendEvidenceAndReports: () => Promise<void>;
  saveEvidenceItem: (input: SaveGenuineEvidenceInput) => Promise<SavedEvidenceRecord>;
  fetchReportDetails: (report: CybercrimeReport) => Promise<CybercrimeReport>;
  finalizeReportById: (report: CybercrimeReport) => Promise<CybercrimeReport>;
  downloadReportAsPdf: (report: CybercrimeReport) => Promise<boolean>;

  currentRoute: NavRoute;
  navigate: (route: NavRoute, options?: { reportsFilter?: ReportsTabFilter; severityTab?: Exclude<SeverityLevel, 'Neither'> }) => void;
  reportsFilter: ReportsTabFilter;
  setReportsFilter: (filter: ReportsTabFilter) => void;
  creatorSeverityPreset: 'All' | SeverityLevel;
  setCreatorSeverityPreset: (sev: 'All' | SeverityLevel) => void;
  latestSeverityTab: Exclude<SeverityLevel, 'Neither'>;
  setLatestSeverityTab: (sev: Exclude<SeverityLevel, 'Neither'>) => void;

  sidebarCollapsed: boolean;
  setSidebarCollapsed: React.Dispatch<React.SetStateAction<boolean>>;
  mobileNavOpen: boolean;
  setMobileNavOpen: React.Dispatch<React.SetStateAction<boolean>>;

  monitoredIncidents: MonitoredIncident[];
  activeIncidentId: string;
  setActiveIncidentId: (id: string) => void;
  addMonitoredIncident: (input: {
    personOrChannel: string;
    issueOrKeyword: string;
    monitoringMode: MonitoringMode;
    fromDate: string;
  }) => MonitoredIncident;
  toggleIncidentStatus: (id: string) => void;
  deleteMonitoredIncident: (id: string) => void;
  refreshMonitoringMatches: () => void;

  videos: DetectedVideo[];
  comments: VideoCommentItem[];
  reports: CybercrimeReport[];
  saveReportDraft: (report: ReportDraftInput) => Promise<CybercrimeReport>;
  generateFinalReport: (report: ReportGenerateInput) => Promise<CybercrimeReport>;
  deleteReport: (id: string) => Promise<void>;

  evidenceModal: EvidenceModalState;
  openEvidenceModalForVideo: (video?: DetectedVideo) => void;
  openEvidenceModalForDraft: (draft: CybercrimeReport) => void;
  closeEvidenceModal: () => void;

  youtubeChannel: ConnectedYouTubeChannel;
  beginYouTubeOAuth: () => Promise<{ mode: 'live' | 'demo'; authorizationUrl?: string; error?: string }>;
  completeDemoYouTubeOAuth: (
    channelName?: string,
    handle?: string,
    includeWriteScope?: boolean,
    meta?: { channelId?: string; subscribers?: string; ownerEmail?: string; avatarInitials?: string }
  ) => void;
  disconnectYouTubeChannel: () => Promise<void>;
  simulateYouTubeState: (state: YouTubeConnectionState, errorMessage?: string) => void;
  toggleWriteScope: (enabled: boolean) => void;
  syncYouTubeChannel: () => void;

  moderateComment: (commentId: string, action: 'remove' | 'hold' | 'flag') => Promise<void>;
  dismissComment: (commentId: string) => void;
  moderationHistory: ModerationHistoryEntry[];
  runAutoModerationSweep: (options?: { simulateFailure?: boolean; overrideSettings?: AppSettings }) => void;
  retryAutoModeration: (commentId: string) => void;

  notifications: NotificationItem[];
  markNotificationRead: (id: string, read?: boolean) => void;
  markAllNotificationsRead: () => void;
  clearNotifications: () => void;

  profile: UserProfile;
  updateProfile: (patch: Partial<UserProfile>) => void;
  settings: AppSettings;
  updateSettings: (patch: Partial<AppSettings>) => void;
  setTheme: (theme: ThemePreference) => void;

  toasts: ToastMessage[];
  pushToast: (toast: Omit<ToastMessage, 'id'>) => void;
  dismissToast: (id: string) => void;
}

const HarmLockContext = createContext<HarmLockContextValue | null>(null);

const STORAGE_KEYS = {
  theme: 'harmlock-color-scheme',
  incidents: 'harmlock-monitored-incidents-v2',
  reports: 'harmlock-reports-v2',
  youtubeDemoChannel: 'harmlock-youtube-demo-channel-v1',
};

function loadStoredJson<T>(key: string, fallback: T): T {
  try {
    const raw = localStorage.getItem(key);
    if (!raw) return fallback;
    return JSON.parse(raw) as T;
  } catch {
    return fallback;
  }
}

function saveStoredJson<T>(key: string, value: T): void {
  try {
    localStorage.setItem(key, JSON.stringify(value));
  } catch {
    // ignore storage quota or privacy restrictions
  }
}

function formatNowShort(): string {
  const now = new Date();
  return now.toLocaleString('en-GB', {
    day: '2-digit',
    month: 'short',
    year: 'numeric',
    hour: '2-digit',
    minute: '2-digit',
    hour12: true,
  });
}

function applyThemeDom(theme: ThemePreference) {
  document.documentElement.classList.toggle('dark', theme === 'dark');
  const meta = document.querySelector('meta[name="color-scheme"]');
  if (meta) meta.setAttribute('content', theme);
  try {
    localStorage.setItem(STORAGE_KEYS.theme, theme);
  } catch {
    // ignore
  }
}

export const HarmLockProvider: React.FC<{ children: React.ReactNode }> = ({ children }) => {
  const [isAuthenticated, setIsAuthenticated] = useState(false);
  const [userRole, setUserRoleState] = useState<UserRole>('normal');
  const [authScreen, setAuthScreen] = useState<AuthScreen>('login');
  const [currentRoute, setCurrentRoute] = useState<NavRoute>('dashboard');
  const [reportsFilter, setReportsFilter] = useState<ReportsTabFilter>('all');
  const [creatorSeverityPreset, setCreatorSeverityPreset] = useState<'All' | SeverityLevel>('All');
  const [latestSeverityTab, setLatestSeverityTab] = useState<Exclude<SeverityLevel, 'Neither'>>('Severe');

  const [sidebarCollapsed, setSidebarCollapsed] = useState(false);
  const [mobileNavOpen, setMobileNavOpen] = useState(false);

  const [monitoredIncidents, setMonitoredIncidents] = useState<MonitoredIncident[]>(() =>
    loadStoredJson(STORAGE_KEYS.incidents, INITIAL_MONITORED_INCIDENTS)
  );
  const [activeIncidentId, setActiveIncidentId] = useState<string>(
    () => loadStoredJson(STORAGE_KEYS.incidents, INITIAL_MONITORED_INCIDENTS)[0]?.id || 'inc-early-money'
  );

  const [videos, setVideos] = useState<DetectedVideo[]>(SAMPLE_DETECTED_VIDEOS);
  const [comments, setComments] = useState<VideoCommentItem[]>(
    INITIAL_COMMENTS.map((comment) => ({
      ...comment,
      isDemo: true,
    }))
  );
  const [moderationHistory, setModerationHistory] = useState<ModerationHistoryEntry[]>(
    INITIAL_MODERATION_HISTORY
  );
  const isLiveBackend = isLiveBackendConfigured();
  const [backendUserId, setBackendUserId] = useState<number | null>(null);
  const [backendIncidents, setBackendIncidents] = useState<BackendIncident[]>([]);
  const [savedEvidence, setSavedEvidence] = useState<SavedEvidenceRecord[]>([]);
  const [reportsLoading, setReportsLoading] = useState(false);
  const [reportsError, setReportsError] = useState<string | null>(null);

  const [reports, setReports] = useState<CybercrimeReport[]>(() =>
    isLiveBackend ? [] : loadStoredJson(STORAGE_KEYS.reports, INITIAL_REPORTS)
  );
  const reportsRef = useRef<CybercrimeReport[]>(reports);
  useEffect(() => {
    reportsRef.current = reports;
  }, [reports]);

  const [evidenceModal, setEvidenceModal] = useState<EvidenceModalState>({ open: false });

  const [youtubeChannel, setYoutubeChannel] = useState<ConnectedYouTubeChannel>(() =>
    loadStoredJson(STORAGE_KEYS.youtubeDemoChannel, INITIAL_CONNECTED_CHANNEL)
  );
  const [notifications, setNotifications] = useState<NotificationItem[]>(INITIAL_NOTIFICATIONS);
  const [profile, setProfile] = useState<UserProfile>(INITIAL_USER_PROFILE);
  const [settings, setSettings] = useState<AppSettings>(() => {
    let savedTheme: ThemePreference = 'light';
    try {
      const t = localStorage.getItem(STORAGE_KEYS.theme);
      if (t === 'light' || t === 'dark') savedTheme = t;
    } catch {
      // ignore
    }
    return { ...INITIAL_SETTINGS, theme: savedTheme };
  });
  const [toasts, setToasts] = useState<ToastMessage[]>([]);

  useEffect(() => {
    saveStoredJson(STORAGE_KEYS.incidents, monitoredIncidents);
  }, [monitoredIncidents]);

  useEffect(() => {
    if (!isLiveBackend) {
      saveStoredJson(STORAGE_KEYS.reports, reports);
    }
  }, [isLiveBackend, reports]);

  useEffect(() => {
    saveStoredJson(STORAGE_KEYS.youtubeDemoChannel, youtubeChannel);
  }, [youtubeChannel]);

  useEffect(() => {
    applyThemeDom(settings.theme);
  }, [settings.theme]);

  const dismissToast = useCallback((id: string) => {
    setToasts((prev) => prev.filter((t) => t.id !== id));
  }, []);

  const pushToast = useCallback((toast: Omit<ToastMessage, 'id'>) => {
    const id = `toast-${Date.now()}-${Math.random().toString(36).slice(2, 6)}`;
    setToasts((prev) => [...prev.slice(-3), { ...toast, id }]);
    window.setTimeout(() => {
      setToasts((prev) => prev.filter((t) => t.id !== id));
    }, 4500);
  }, []);

  const setUserRole = useCallback((role: UserRole) => {
    setUserRoleState(role);
    setCurrentRoute(role === 'creator' ? 'creator-dashboard' : 'dashboard');
    setMobileNavOpen(false);
  }, []);

  const ensureBackendUserId = useCallback(async (): Promise<number> => {
    if (backendUserId && backendUserId > 0) return backendUserId;
    const resolved = await resolveBackendUser({
      backendUserId: backendUserId ?? undefined,
      email: profile.email,
      role: userRole,
    });
    setBackendUserId(resolved.id);
    return resolved.id;
  }, [backendUserId, profile.email, userRole]);

  const ensureBackendIncidentId = useCallback(
    async (
      userId: number,
      title: string,
      description?: string,
      preferredIncidentId?: number
    ): Promise<number> => {
      if (preferredIncidentId && preferredIncidentId > 0) {
        return preferredIncidentId;
      }
      const cleanTitle = title.trim() || 'Cyberbullying Incident';
      const existing = backendIncidents.find(
        (inc) => inc.title.toLowerCase() === cleanTitle.toLowerCase()
      );
      if (existing) return existing.id;

      const latestIncidents = await listBackendIncidents(userId);
      setBackendIncidents(latestIncidents);
      const matched = latestIncidents.find(
        (inc) => inc.title.toLowerCase() === cleanTitle.toLowerCase()
      );
      if (matched) return matched.id;

      const created = await createBackendIncident({
        user_id: userId,
        title: cleanTitle,
        description: description?.trim() || `Evidence & report workspace for "${cleanTitle}".`,
      });
      setBackendIncidents((prev) => [created, ...prev]);
      return created.id;
    },
    [backendIncidents]
  );

  const refreshBackendEvidenceAndReports = useCallback(async () => {
    if (!isLiveBackend || !isAuthenticated || !profile.email.trim()) return;
    setReportsLoading(true);
    setReportsError(null);
    try {
      const uid = await ensureBackendUserId();
      const [incidentsData, evidenceDtos, reportDtos] = await Promise.all([
        listBackendIncidents(uid),
        listGenuineEvidence(uid),
        listBackendReports(uid),
      ]);
      setBackendIncidents(incidentsData);
      setSavedEvidence(evidenceDtos.map(mapBackendEvidenceToSavedRecord));
      setReports(reportDtos.map(mapBackendReportToUi));
    } catch (err) {
      const msg =
        err instanceof Error ? err.message : 'Unable to load saved evidence and reports.';
      setReportsError(msg);
      pushToast({
        variant: 'error',
        title: 'Backend sync failed',
        description: msg,
      });
    } finally {
      setReportsLoading(false);
    }
  }, [ensureBackendUserId, isAuthenticated, isLiveBackend, profile.email, pushToast]);

  useEffect(() => {
    if (isLiveBackend && isAuthenticated) {
      void refreshBackendEvidenceAndReports();
    }
  }, [isAuthenticated, isLiveBackend, refreshBackendEvidenceAndReports]);

  const login = useCallback(
    (email: string, role: UserRole = 'normal', options?: { backendUserId?: number }) => {
      const cleanName = email.split('@')[0].replace(/[._]/g, ' ').replace(/\b\w/g, (c) => c.toUpperCase());
      const initials = cleanName
        .split(' ')
        .filter(Boolean)
        .slice(0, 2)
        .map((s) => s[0].toUpperCase())
        .join('') || 'HL';
      setProfile((prev) => ({
        ...prev,
        email,
        name: email === INITIAL_USER_PROFILE.email ? INITIAL_USER_PROFILE.name : cleanName,
        avatarInitials: email === INITIAL_USER_PROFILE.email ? INITIAL_USER_PROFILE.avatarInitials : initials,
      }));
      setBackendUserId(options?.backendUserId ?? null);
      setUserRoleState(role);
      setIsAuthenticated(true);
      setCurrentRoute(role === 'creator' ? 'creator-dashboard' : 'dashboard');
      pushToast({
        variant: 'success',
        title: `Signed in as ${role === 'creator' ? 'YouTube Content Creator' : 'Normal User'}`,
        description: isLiveBackend
          ? 'Live backend mode active. Loading your saved evidence and reports.'
          : 'Demo session initialized. Switch roles anytime in Settings.',
      });
    },
    [isLiveBackend, pushToast]
  );

  const register = useCallback(
    (name: string, email: string, role: UserRole, options?: { backendUserId?: number }) => {
      const initials =
        name
          .trim()
          .split(/\s+/)
          .slice(0, 2)
          .map((p) => p[0]?.toUpperCase() || '')
          .join('') || 'HL';
      setProfile((prev) => ({
        ...prev,
        name: name.trim() || prev.name,
        email: email.trim() || prev.email,
        avatarInitials: initials,
      }));
      setBackendUserId(options?.backendUserId ?? null);
      setUserRoleState(role);
      setIsAuthenticated(true);
      setCurrentRoute(role === 'creator' ? 'creator-dashboard' : 'dashboard');
      pushToast({
        variant: 'success',
        title: 'Account created',
        description: `Welcome to HarmLock, ${name.trim() || email}.`,
      });
    },
    [pushToast]
  );

  const logout = useCallback(() => {
    setIsAuthenticated(false);
    setAuthScreen('login');
    setMobileNavOpen(false);
    setBackendUserId(null);
    setBackendIncidents([]);
    setSavedEvidence([]);
    setReportsError(null);
    if (isLiveBackend) {
      setReports([]);
    }
    pushToast({
      variant: 'info',
      title: 'Signed out safely',
      description: isLiveBackend
        ? 'Session cleared. Your saved evidence and reports remain in PostgreSQL.'
        : 'Your saved incidents and report drafts remain stored locally.',
    });
  }, [isLiveBackend, pushToast]);

  const navigate = useCallback(
    (
      route: NavRoute,
      options?: { reportsFilter?: ReportsTabFilter; severityTab?: Exclude<SeverityLevel, 'Neither'> }
    ) => {
      setCurrentRoute(route);
      if (options?.reportsFilter) setReportsFilter(options.reportsFilter);
      if (options?.severityTab) setLatestSeverityTab(options.severityTab);
      setMobileNavOpen(false);
    },
    []
  );

  const addMonitoredIncident = useCallback(
    (input: {
      personOrChannel: string;
      issueOrKeyword: string;
      monitoringMode: MonitoringMode;
      fromDate: string;
    }) => {
      const id = `inc-${Date.now()}`;
      const newIncident: MonitoredIncident = {
        id,
        personOrChannel: input.personOrChannel.trim(),
        issueOrKeyword: input.issueOrKeyword.trim(),
        monitoringMode: input.monitoringMode,
        fromDate: input.fromDate,
        status: 'Active',
        createdAt: formatNowShort().split(',')[0],
        lastCheckedAt: 'Just now (Demo)',
        matchedVideosCount: 2,
      };

      setMonitoredIncidents((prev) => [newIncident, ...prev]);
      setActiveIncidentId(id);

      // Add a realistic sample detected video for the newly monitored topic so user sees immediate feedback
      const label = [input.personOrChannel.trim(), input.issueOrKeyword.trim()].filter(Boolean).join(' – ');
      const newVidId = `vid-${Date.now()}`;
      const newVid: DetectedVideo = {
        id: newVidId,
        title: `Public discussion & reaction: ${label}`,
        channelName: input.personOrChannel.trim() || 'Public Media Watch',
        channelHandle: `@${(input.personOrChannel.trim() || 'PublicMediaWatch').replace(/[^a-zA-Z0-9]/g, '')}`,
        youtubeUrl: `https://www.youtube.com/watch?v=hlDemo${Date.now().toString().slice(-4)}`,
        publishedAt: 'Today',
        publishedRelative: 'Just detected (Sample)',
        publishedIso: new Date().toISOString().slice(0, 10),
        duration: '09:45',
        totalComments: 318,
        harmfulComments: 46,
        severity: 'Moderate',
        priorityRankOrder: 4,
        keywords: [input.issueOrKeyword.trim() || label],
        persons: [input.personOrChannel.trim()].filter(Boolean),
        incidentId: id,
        thumbnailTheme: 'cobalt',
        isOwnChannel: false,
      };
      setVideos((prev) => [newVid, ...prev]);

      setNotifications((prev) => [
        {
          id: `notif-${Date.now()}`,
          title: `Monitoring activated: ${label}`,
          description:
            input.monitoringMode === 'daily'
              ? 'Daily monitoring enabled for new content only (Demo).'
              : `Monitoring active from ${input.fromDate} (Demo).`,
          category: 'monitoring-update',
          severity: 'Low',
          timestamp: 'Just now',
          read: false,
          roleScope: 'normal',
          targetRoute: 'dashboard',
        },
        ...prev,
      ]);

      pushToast({
        variant: 'success',
        title: 'Person / Issue saved to dashboard',
        description: `Monitoring active for "${label}".`,
      });
      return newIncident;
    },
    [pushToast]
  );

  const toggleIncidentStatus = useCallback((id: string) => {
    setMonitoredIncidents((prev) =>
      prev.map((inc) =>
        inc.id === id ? { ...inc, status: inc.status === 'Active' ? 'Paused' : 'Active' } : inc
      )
    );
  }, []);

  const deleteMonitoredIncident = useCallback(
    (id: string) => {
      setMonitoredIncidents((prev) => {
        const next = prev.filter((inc) => inc.id !== id);
        if (activeIncidentId === id && next[0]) {
          setActiveIncidentId(next[0].id);
        }
        return next;
      });
      pushToast({
        variant: 'info',
        title: 'Monitored incident removed',
      });
    },
    [activeIncidentId, pushToast]
  );

  const refreshMonitoringMatches = useCallback(() => {
    setMonitoredIncidents((prev) =>
      prev.map((inc) =>
        inc.status === 'Active' ? { ...inc, lastCheckedAt: 'Just now (Demo check)' } : inc
      )
    );
    pushToast({
      variant: 'info',
      title: 'Monitoring check completed (Demo)',
      description: 'Connect a live YouTube Data API backend to retrieve real-time uploads.',
    });
  }, [pushToast]);

  const openEvidenceModalForVideo = useCallback((video?: DetectedVideo) => {
    setEvidenceModal({ open: true, video });
  }, []);

  const openEvidenceModalForDraft = useCallback((draft: CybercrimeReport) => {
    setEvidenceModal({ open: true, draftReport: draft });
  }, []);

  const closeEvidenceModal = useCallback(() => {
    setEvidenceModal({ open: false });
  }, []);

  const saveEvidenceItem = useCallback(
    async (input: SaveGenuineEvidenceInput): Promise<SavedEvidenceRecord> => {
      if (input.isDemo) {
        const msg = 'Demo evidence cannot be saved as genuine digital evidence.';
        pushToast({ variant: 'error', title: 'Demo evidence rejected', description: msg });
        throw new Error(msg);
      }

      if (!isLiveBackend) {
        const msg = 'Enable Live Backend mode to persist genuine evidence to PostgreSQL.';
        pushToast({ variant: 'warning', title: 'Demo Mode active', description: msg });
        throw new Error(msg);
      }

      const uid = await ensureBackendUserId();
      const incId = await ensureBackendIncidentId(
        uid,
        input.incidentTitle,
        input.incidentDescription,
        input.backendIncidentId
      );

      const savedDto = await saveGenuineEvidence({
        incident_id: incId,
        user_id: uid,
        comment_id: input.commentId?.trim() || null,
        comment_text: input.commentText.trim(),
        author_name: input.authorName?.trim() || null,
        author_handle: input.authorHandle?.trim() || null,
        comment_published_at: input.commentPublishedAt?.trim() || null,
        video_id: input.videoId?.trim() || null,
        video_title: input.videoTitle?.trim() || null,
        channel_name: input.channelName?.trim() || null,
        video_published_at: input.videoPublishedAt?.trim() || null,
        video_url: input.videoUrl.trim(),
        classification: input.classification?.trim() || null,
        severity: input.severity ?? null,
        confidence_score: input.confidenceScore ?? null,
        explanation: input.explanation?.trim() || null,
        moderation_state: input.moderationState?.trim() || null,
        action_timestamp: input.actionTimestamp?.trim() || null,
        screenshot_url: input.screenshotUrl?.trim() || null,
        is_demo: false,
      });

      const mapped = mapBackendEvidenceToSavedRecord(savedDto);
      setSavedEvidence((prev) => [mapped, ...prev.filter((e) => e.evidenceId !== mapped.evidenceId)]);
      pushToast({
        variant: 'success',
        title: `Evidence #${mapped.evidenceId} preserved`,
        description: `SHA-256: ${mapped.sha256Hash.slice(0, 16)}…`,
      });
      return mapped;
    },
    [ensureBackendIncidentId, ensureBackendUserId, isLiveBackend, pushToast]
  );

  const saveReportDraft = useCallback(
    async (input: ReportDraftInput): Promise<CybercrimeReport> => {
      const now = formatNowShort();

      if (isLiveBackend) {
        if (input.selectedComments.some((c) => c.isDemo === true)) {
          const msg = 'Demo comments cannot be saved in a backend report. Select or add genuine evidence.';
          pushToast({ variant: 'error', title: 'Demo evidence rejected', description: msg });
          throw new Error(msg);
        }

        const uid = await ensureBackendUserId();
        const existingReport = input.id
          ? reportsRef.current.find((r) => r.id === input.id)
          : undefined;
        const targetBackendReportId = input.backendReportId ?? existingReport?.backendReportId;

        if (targetBackendReportId) {
          const updatedDto = await updateBackendReport(targetBackendReportId, {
            user_id: uid,
            title: input.title,
            summary: input.incidentSummary,
            remarks: input.userRemarks,
            video_id: input.videoId || null,
            video_title: input.videoTitle || null,
            video_url: input.videoUrl || null,
            channel_name: input.channelName || null,
            video_published_at: input.videoPublishedAt || null,
          });
          const mapped = mapBackendReportToUi(updatedDto);
          setReports((prev) => prev.map((r) => (r.id === mapped.id || r.id === input.id ? mapped : r)));
          pushToast({
            variant: 'success',
            title: 'Draft updated in PostgreSQL',
            description: `"${mapped.title}" saved (linked evidence remains immutable).`,
          });
          return mapped;
        }

        const evidenceIds =
          input.evidenceIds ??
          input.selectedComments
            .map((c) => c.backendEvidenceId)
            .filter((id): id is number => typeof id === 'number' && id > 0);

        const incId = await ensureBackendIncidentId(
          uid,
          input.videoTitle || input.title,
          input.incidentSummary,
          input.backendIncidentId
        );

        const createdDto = await createBackendReport({
          user_id: uid,
          incident_id: incId,
          title: input.title,
          summary: input.incidentSummary,
          remarks: input.userRemarks,
          status: 'Draft',
          evidence_ids: evidenceIds,
          video_id: input.videoId || null,
          video_title: input.videoTitle || null,
          video_url: input.videoUrl || null,
          channel_name: input.channelName || null,
          video_published_at: input.videoPublishedAt || null,
          highest_severity: input.highestSeverity,
          owner_role: input.ownerRole,
        });
        const mapped = mapBackendReportToUi(createdDto);
        setReports((prev) => [mapped, ...prev]);
        pushToast({
          variant: 'success',
          title: 'Saved as Draft',
          description: `"${mapped.title}" (${mapped.reportNumber}) saved to PostgreSQL.`,
        });
        return mapped;
      }

      // Demo Mode fallback
      if (input.id) {
        const current = reportsRef.current.find((r) => r.id === input.id);
        if (current) {
          const updated: CybercrimeReport = {
            ...current,
            ...input,
            status: 'Draft',
            lastEditedAt: now,
          };
          setReports((prev) => prev.map((r) => (r.id === input.id ? updated : r)));
          pushToast({
            variant: 'success',
            title: 'Draft saved',
            description: `"${input.title}" updated in Reports → Drafts.`,
          });
          return updated;
        }
      }

      const created: CybercrimeReport = {
        ...input,
        id: `rep-draft-${Date.now()}`,
        reportNumber: `HL-DRF-2026-${String(reportsRef.current.length + 14).padStart(3, '0')}`,
        status: 'Draft',
        lastEditedAt: now,
        isDemo: true,
      };
      setReports((prev) => [created, ...prev]);
      pushToast({
        variant: 'success',
        title: 'Saved as Draft',
        description: `"${created.title}" added to Reports → Drafts.`,
      });
      return created;
    },
    [ensureBackendIncidentId, ensureBackendUserId, isLiveBackend, pushToast]
  );

  const generateFinalReport = useCallback(
    async (input: ReportGenerateInput): Promise<CybercrimeReport> => {
      const now = formatNowShort();

      if (isLiveBackend) {
        if (input.selectedComments.some((c) => c.isDemo === true)) {
          const msg = 'Demo comments cannot be included in a generated backend report. Save genuine evidence first.';
          pushToast({ variant: 'error', title: 'Demo evidence rejected', description: msg });
          throw new Error(msg);
        }

        const uid = await ensureBackendUserId();
        const existingReport = input.id
          ? reportsRef.current.find((r) => r.id === input.id)
          : undefined;
        const targetBackendReportId = input.backendReportId ?? existingReport?.backendReportId;

        let finalDto;
        if (targetBackendReportId) {
          await updateBackendReport(targetBackendReportId, {
            user_id: uid,
            title: input.title,
            summary: input.incidentSummary,
            remarks: input.userRemarks,
            video_id: input.videoId || null,
            video_title: input.videoTitle || null,
            video_url: input.videoUrl || null,
            channel_name: input.channelName || null,
            video_published_at: input.videoPublishedAt || null,
          });
          finalDto =
            existingReport?.status === 'Generated'
              ? await getBackendReport(targetBackendReportId, uid)
              : await finalizeBackendReport(targetBackendReportId, uid);
        } else {
          const evidenceIds =
            input.evidenceIds ??
            input.selectedComments
              .map((c) => c.backendEvidenceId)
              .filter((id): id is number => typeof id === 'number' && id > 0);

          if (evidenceIds.length === 0) {
            const msg = 'Save or select at least one genuine evidence record before generating a report.';
            pushToast({ variant: 'error', title: 'Evidence required', description: msg });
            throw new Error(msg);
          }

          const incId = await ensureBackendIncidentId(
            uid,
            input.videoTitle || input.title,
            input.incidentSummary,
            input.backendIncidentId
          );

          finalDto = await createBackendReport({
            user_id: uid,
            incident_id: incId,
            title: input.title,
            summary: input.incidentSummary,
            remarks: input.userRemarks,
            status: 'Generated',
            evidence_ids: evidenceIds,
            video_id: input.videoId || null,
            video_title: input.videoTitle || null,
            video_url: input.videoUrl || null,
            channel_name: input.channelName || null,
            video_published_at: input.videoPublishedAt || null,
            highest_severity: input.highestSeverity,
            owner_role: input.ownerRole,
          });
        }

        const mapped = mapBackendReportToUi(finalDto);
        setReports((prev) => {
          const exists = prev.some((r) => r.id === mapped.id || r.id === input.id);
          return exists
            ? prev.map((r) => (r.id === mapped.id || r.id === input.id ? mapped : r))
            : [mapped, ...prev];
        });
        setNotifications((prev) => [
          {
            id: `notif-${Date.now()}`,
            title: `Report ${mapped.reportNumber} generated`,
            description: `"${mapped.title}" is saved in PostgreSQL and ready to export as PDF.`,
            category: 'report-status',
            severity: mapped.highestSeverity,
            timestamp: 'Just now',
            read: false,
            roleScope: 'both',
            targetRoute: 'reports',
          },
          ...prev,
        ]);
        pushToast({
          variant: 'success',
          title: 'Report generated',
          description: `"${mapped.title}" (${mapped.reportNumber}) saved to Generated Reports.`,
        });
        return mapped;
      }

      // Demo Mode fallback
      const reportNumber = `HL-RPT-2026-${String(reportsRef.current.length + 105).padStart(3, '0')}`;
      if (input.id) {
        const current = reportsRef.current.find((r) => r.id === input.id);
        if (current) {
          const generated: CybercrimeReport = {
            ...current,
            ...input,
            reportNumber: current.status === 'Generated' ? current.reportNumber : reportNumber,
            status: 'Generated',
            lastEditedAt: now,
            generatedAt: now,
          };
          setReports((prev) => prev.map((r) => (r.id === input.id ? generated : r)));
          setNotifications((prev) => [
            {
              id: `notif-${Date.now()}`,
              title: `Report ${generated.reportNumber} generated`,
              description: `"${input.title}" is ready to view or export as PDF.`,
              category: 'report-status',
              severity: input.highestSeverity,
              timestamp: 'Just now',
              read: false,
              roleScope: 'both',
              targetRoute: 'reports',
            },
            ...prev,
          ]);
          pushToast({
            variant: 'success',
            title: 'Report generated',
            description: `"${input.title}" moved to Generated Reports.`,
          });
          return generated;
        }
      }

      const created: CybercrimeReport = {
        ...input,
        id: `rep-gen-${Date.now()}`,
        reportNumber,
        status: 'Generated',
        lastEditedAt: now,
        generatedAt: now,
        isDemo: true,
      };
      setReports((prev) => [created, ...prev]);
      setNotifications((prev) => [
        {
          id: `notif-${Date.now()}`,
          title: `Report ${created.reportNumber} generated`,
          description: `"${created.title}" is ready to view or export as PDF.`,
          category: 'report-status',
          severity: created.highestSeverity,
          timestamp: 'Just now',
          read: false,
          roleScope: 'both',
          targetRoute: 'reports',
        },
        ...prev,
      ]);
      pushToast({
        variant: 'success',
        title: 'Report generated',
        description: `"${created.title}" is ready in Generated Reports.`,
      });
      return created;
    },
    [ensureBackendIncidentId, ensureBackendUserId, isLiveBackend, pushToast]
  );

  const fetchReportDetails = useCallback(
    async (report: CybercrimeReport): Promise<CybercrimeReport> => {
      if (!isLiveBackend || !report.backendReportId) {
        return report;
      }
      const uid = await ensureBackendUserId();
      const dto = await getBackendReport(report.backendReportId, uid);
      const mapped = mapBackendReportToUi(dto);
      setReports((prev) => prev.map((r) => (r.id === mapped.id ? mapped : r)));
      return mapped;
    },
    [ensureBackendUserId, isLiveBackend]
  );

  const finalizeReportById = useCallback(
    async (report: CybercrimeReport): Promise<CybercrimeReport> => {
      if (isLiveBackend && report.backendReportId) {
        const uid = await ensureBackendUserId();
        const dto = await finalizeBackendReport(report.backendReportId, uid);
        const mapped = mapBackendReportToUi(dto);
        setReports((prev) => prev.map((r) => (r.id === mapped.id ? mapped : r)));
        pushToast({
          variant: 'success',
          title: 'Report finalized',
          description: `"${mapped.title}" (${mapped.reportNumber}) moved to Generated Reports.`,
        });
        return mapped;
      }
      return generateFinalReport({ ...report, status: 'Generated' });
    },
    [ensureBackendUserId, generateFinalReport, isLiveBackend, pushToast]
  );

  const deleteReport = useCallback(
    async (id: string) => {
      const target = reportsRef.current.find((r) => r.id === id);
      if (isLiveBackend && target?.backendReportId) {
        const uid = await ensureBackendUserId();
        await deleteBackendDraftReport(target.backendReportId, uid);
        setReports((prev) => prev.filter((r) => r.id !== id));
        pushToast({
          variant: 'info',
          title: 'Draft report deleted',
          description: 'Immutable saved evidence records remain preserved in the Evidence Vault.',
        });
        return;
      }

      setReports((prev) => prev.filter((r) => r.id !== id));
      pushToast({
        variant: 'info',
        title: 'Report deleted',
      });
    },
    [ensureBackendUserId, isLiveBackend, pushToast]
  );

  const downloadReportAsPdf = useCallback(
    async (report: CybercrimeReport): Promise<boolean> => {
      if (isLiveBackend && report.backendReportId) {
        try {
          const uid = await ensureBackendUserId();
          const result = await downloadBackendReportPdf(
            report.backendReportId,
            uid,
            report.reportNumber
          );
          if (!result.ok) {
            pushToast({
              variant: 'error',
              title: 'PDF export failed — report retained',
              description: result.error || 'Could not download PDF from backend.',
            });
            return false;
          }
          pushToast({
            variant: 'success',
            title: 'PDF downloaded',
            description: result.filename || `HarmLock_Report_${report.reportNumber}.pdf`,
          });
          return true;
        } catch (err) {
          pushToast({
            variant: 'error',
            title: 'PDF export failed — report retained',
            description: err instanceof Error ? err.message : 'PDF download failed.',
          });
          return false;
        }
      }

      downloadCybercrimeReportPdf(report);
      pushToast({
        variant: 'info',
        title: 'Demo PDF downloaded (jsPDF)',
        description: 'Client-side Demo Mode PDF generated.',
      });
      return true;
    },
    [ensureBackendUserId, isLiveBackend, pushToast]
  );

  const beginYouTubeOAuth = useCallback(async () => {
    setYoutubeChannel((prev) => ({ ...prev, connectionState: 'connecting', errorMessage: undefined }));
    const res = await startYouTubeOAuthFlow();
    if (res.mode === 'live' && res.error) {
      setYoutubeChannel((prev) => ({
        ...prev,
        connectionState: 'api_error',
        errorMessage: res.error,
      }));
    }
    return res;
  }, []);

  const completeDemoYouTubeOAuth = useCallback(
    (
      channelName = 'CivicTech Voices',
      handle = '@CivicTechVoices',
      includeWriteScope = true,
      meta?: { channelId?: string; subscribers?: string; ownerEmail?: string; avatarInitials?: string }
    ) => {
      const cleanName = channelName.trim() || 'CivicTech Voices';
      const cleanHandle = handle.trim().startsWith('@') ? handle.trim() : `@${handle.trim() || 'CivicTechVoices'}`;
      const initials =
        meta?.avatarInitials ||
        cleanName
          .split(/\s+/)
          .slice(0, 2)
          .map((w) => w[0]?.toUpperCase() || '')
          .join('') ||
        'YT';

      setYoutubeChannel({
        connectionState: 'connected',
        channelId: meta?.channelId || 'UC9xK4mN2pQ8rT1vW6zY0aBc',
        channelName: cleanName,
        handle: cleanHandle,
        avatarInitials: initials,
        subscribers: meta?.subscribers || '148K',
        ownerEmail: meta?.ownerEmail || profile.email,
        lastSyncedAt: formatNowShort(),
        scopes: includeWriteScope
          ? [
              'youtube.readonly (Read channel & video comments)',
              'youtube.force-ssl (Owner comment moderation)',
            ]
          : ['youtube.readonly (Read channel & video comments)'],
        hasModerationWriteScope: includeWriteScope,
        errorMessage: undefined,
      });

      pushToast({
        variant: 'success',
        title: 'YouTube channel connected (Demo OAuth)',
        description: `Simulated authorization completed for ${cleanName} (${cleanHandle}).`,
      });
    },
    [profile.email, pushToast]
  );

  const disconnectYouTubeChannel = useCallback(async () => {
    await revokeYouTubeConnection();
    setYoutubeChannel((prev) => ({
      ...prev,
      connectionState: 'disconnected',
      errorMessage: undefined,
      scopes: [],
      hasModerationWriteScope: false,
    }));
    pushToast({
      variant: 'info',
      title: 'YouTube channel disconnected',
      description: 'Demo OAuth session cleared. Channel monitoring is paused.',
    });
  }, [pushToast]);

  const simulateYouTubeState = useCallback(
    (state: YouTubeConnectionState, errorMessage?: string) => {
      const defaultMsg =
        state === 'token_expired'
          ? 'Simulated OAuth 2.0 access token expired (HTTP 401 invalid_token). Re-authorization is required to sync or moderate comments.'
          : state === 'permission_revoked'
          ? 'Simulated permission revocation: YouTube scopes were revoked in Google Account security settings (HTTP 403 access_denied).'
          : state === 'api_error'
          ? 'Simulated YouTube Data API v3 upstream error (HTTP 503 Service Unavailable).'
          : state === 'quota_exceeded'
          ? 'Simulated YouTube Data API v3 daily quota exceeded (HTTP 403 quotaExceeded). Scheduled comment sync is temporarily paused.'
          : state === 'comment_access_failure'
          ? 'Simulated comment thread access failure (HTTP 403 commentsDisabled / restricted thread access on one or more videos).'
          : undefined;

      setYoutubeChannel((prev) => ({
        ...prev,
        connectionState: state,
        errorMessage: errorMessage || defaultMsg,
      }));
      if (state !== 'connected' && state !== 'disconnected') {
        setNotifications((prev) => [
          {
            id: `notif-${Date.now()}`,
            title: 'Channel authorization / sync attention required (Demo)',
            description: defaultMsg || 'Simulated YouTube connection error encountered.',
            category: 'channel-auth',
            severity: 'Severe',
            timestamp: 'Just now',
            read: false,
            roleScope: 'creator',
            targetRoute: 'channel-monitoring',
          },
          ...prev,
        ]);
      }
    },
    []
  );

  const toggleWriteScope = useCallback((enabled: boolean) => {
    setYoutubeChannel((prev) => ({
      ...prev,
      hasModerationWriteScope: enabled,
      scopes: enabled
        ? [
            'youtube.readonly (Read channel & video comments)',
            'youtube.force-ssl (Owner comment moderation)',
          ]
        : ['youtube.readonly (Read channel & video comments)'],
    }));
  }, []);

  const syncYouTubeChannel = useCallback(() => {
    if (youtubeChannel.connectionState !== 'connected') {
      pushToast({
        variant: 'error',
        title: 'Cannot sync channel',
        description: youtubeChannel.errorMessage || 'Channel is not currently authorized.',
      });
      return;
    }
    setYoutubeChannel((prev) => ({
      ...prev,
      lastSyncedAt: formatNowShort(),
    }));
    pushToast({
      variant: 'success',
      title: 'Channel comments synced (Demo)',
      description: `Checked ${videos.filter((v) => v.isOwnChannel).length} channel videos.`,
    });
  }, [pushToast, videos, youtubeChannel.connectionState, youtubeChannel.errorMessage]);

  const moderateComment = useCallback(
    async (commentId: string, action: 'remove' | 'hold' | 'flag') => {
      const target = comments.find((c) => c.id === commentId);
      if (!target) return;

      const now = formatNowShort();
      const result = await executeCommentModerationAction(youtubeChannel, target, action);
      setComments((prev) =>
        prev.map((c) =>
          c.id === commentId
            ? {
                ...c,
                moderationState: result.success
                  ? result.outcome === 'Removed'
                    ? 'Removed'
                    : result.outcome === 'Held for Review'
                    ? 'Held for Review'
                    : 'Flagged'
                  : 'Action Failed',
                actionTimestamp: now,
                moderationResultNote: result.message,
              }
            : c
        )
      );

      setModerationHistory((prev) => [
        {
          id: `mhist-${Date.now()}-${commentId}`,
          commentId,
          videoId: target.videoId,
          authorHandle: target.authorHandle,
          predictedSeverity: target.severity,
          confidenceScore: target.confidenceScore,
          actionTaken:
            action === 'hold'
              ? 'Creator Hold for Review'
              : action === 'flag'
              ? 'Creator Flag for Audit'
              : 'Creator Manual Rejection',
          actionTimestamp: now,
          actionResult: result.success ? `${result.outcome} (Demo)` : 'Action Failed (Demo)',
          isDemo: true,
        },
        ...prev,
      ]);

      pushToast({
        variant: result.success ? 'success' : 'error',
        title: result.success ? `Action: ${result.outcome}` : 'Moderation Action Failed',
        description: result.message,
      });
    },
    [comments, pushToast, youtubeChannel]
  );

  const dismissComment = useCallback(
    (commentId: string) => {
      const target = comments.find((c) => c.id === commentId);
      const now = formatNowShort();
      setComments((prev) =>
        prev.map((c) =>
          c.id === commentId
            ? {
                ...c,
                moderationState: 'Dismissed',
                actionTimestamp: now,
                moderationResultNote: 'Approved / Kept Visible by creator review (Demo).',
              }
            : c
        )
      );
      if (target) {
        setModerationHistory((prev) => [
          {
            id: `mhist-${Date.now()}-${commentId}`,
            commentId,
            videoId: target.videoId,
            authorHandle: target.authorHandle,
            predictedSeverity: target.severity,
            confidenceScore: target.confidenceScore,
            actionTaken: 'Creator Review — Kept Visible',
            actionTimestamp: now,
            actionResult: 'Kept Visible (Demo)',
            isDemo: true,
          },
          ...prev,
        ]);
      }
      pushToast({ variant: 'info', title: 'Comment approved and kept visible (Demo)' });
    },
    [comments, pushToast]
  );

  const runAutoModerationSweep = useCallback(
    (options?: { simulateFailure?: boolean; overrideSettings?: AppSettings }) => {
      const activeSettings = options?.overrideSettings || settings;
      const now = formatNowShort();
      const newEntries: ModerationHistoryEntry[] = [];

      const nextComments = comments.map((cmt) => {
        if (!cmt.isOwnChannel) return cmt;
        const evaluated = evaluateCommentPolicy(cmt, activeSettings, youtubeChannel, now, {
          simulateFailure: options?.simulateFailure,
        });
        if (evaluated.historyEntry) {
          newEntries.push(evaluated.historyEntry);
        }
        return evaluated.updatedComment;
      });

      setComments(nextComments);

      if (newEntries.length > 0) {
        setModerationHistory((prev) => [...newEntries, ...prev]);
      }

      pushToast({
        variant: options?.simulateFailure ? 'error' : 'success',
        title: options?.simulateFailure
          ? 'Simulated Auto-Moderation Failure'
          : 'Severity Policy Sweep Applied (Demo)',
        description: options?.simulateFailure
          ? 'Severe auto-actions marked as Action Failed with retry and manual review controls.'
          : 'Channel comments updated according to current severity thresholds.',
      });
    },
    [comments, pushToast, settings, youtubeChannel]
  );

  const retryAutoModeration = useCallback(
    (commentId: string) => {
      const target = comments.find((c) => c.id === commentId);
      if (!target) return;
      const now = formatNowShort();
      const evaluated = evaluateCommentPolicy(target, settings, youtubeChannel, now, {
        simulateFailure: false,
      });

      setComments((prev) =>
        prev.map((c) => (c.id === commentId ? evaluated.updatedComment : c))
      );

      if (evaluated.historyEntry) {
        setModerationHistory((prev) => [evaluated.historyEntry!, ...prev]);
      }

      const failed = evaluated.updatedComment.moderationState === 'Action Failed';
      pushToast({
        variant: failed ? 'error' : 'success',
        title: failed ? 'Retry Failed — Action Failed' : 'Auto-Rejected by HarmLock (Demo)',
        description: evaluated.updatedComment.moderationResultNote,
      });
    },
    [comments, pushToast, settings, youtubeChannel]
  );

  const markNotificationRead = useCallback((id: string, read = true) => {
    setNotifications((prev) => prev.map((n) => (n.id === id ? { ...n, read } : n)));
  }, []);

  const markAllNotificationsRead = useCallback(() => {
    setNotifications((prev) => prev.map((n) => ({ ...n, read: true })));
    pushToast({ variant: 'info', title: 'All notifications marked as read' });
  }, [pushToast]);

  const clearNotifications = useCallback(() => {
    setNotifications([]);
    pushToast({ variant: 'info', title: 'Notification center cleared' });
  }, [pushToast]);

  const updateProfile = useCallback(
    (patch: Partial<UserProfile>) => {
      setProfile((prev) => ({ ...prev, ...patch }));
      pushToast({ variant: 'success', title: 'Profile updated' });
    },
    [pushToast]
  );

  const updateSettings = useCallback(
    (patch: Partial<AppSettings>) => {
      setSettings((prev) => ({ ...prev, ...patch }));
      pushToast({ variant: 'success', title: 'Preferences saved' });
    },
    [pushToast]
  );

  const setTheme = useCallback((theme: ThemePreference) => {
    setSettings((prev) => ({ ...prev, theme }));
  }, []);

  return (
    <HarmLockContext.Provider
      value={{
        isAuthenticated,
        userRole,
        setUserRole,
        authScreen,
        setAuthScreen,
        login,
        register,
        logout,
        currentRoute,
        navigate,
        reportsFilter,
        setReportsFilter,
        creatorSeverityPreset,
        setCreatorSeverityPreset,
        latestSeverityTab,
        setLatestSeverityTab,
        sidebarCollapsed,
        setSidebarCollapsed,
        mobileNavOpen,
        setMobileNavOpen,
        monitoredIncidents,
        activeIncidentId,
        setActiveIncidentId,
        addMonitoredIncident,
        toggleIncidentStatus,
        deleteMonitoredIncident,
        refreshMonitoringMatches,
        isLiveBackend,
        backendUserId,
        backendIncidents,
        savedEvidence,
        reportsLoading,
        reportsError,
        refreshBackendEvidenceAndReports,
        saveEvidenceItem,
        fetchReportDetails,
        finalizeReportById,
        downloadReportAsPdf,
        videos,
        comments,
        reports,
        saveReportDraft,
        generateFinalReport,
        deleteReport,
        evidenceModal,
        openEvidenceModalForVideo,
        openEvidenceModalForDraft,
        closeEvidenceModal,
        youtubeChannel,
        beginYouTubeOAuth,
        completeDemoYouTubeOAuth,
        disconnectYouTubeChannel,
        simulateYouTubeState,
        toggleWriteScope,
        syncYouTubeChannel,
        moderateComment,
        dismissComment,
        moderationHistory,
        runAutoModerationSweep,
        retryAutoModeration,
        notifications,
        markNotificationRead,
        markAllNotificationsRead,
        clearNotifications,
        profile,
        updateProfile,
        settings,
        updateSettings,
        setTheme,
        toasts,
        pushToast,
        dismissToast,
      }}
    >
      {children}
    </HarmLockContext.Provider>
  );
};

export function useHarmLock(): HarmLockContextValue {
  const ctx = useContext(HarmLockContext);
  if (!ctx) throw new Error('useHarmLock must be used inside HarmLockProvider');
  return ctx;
}
