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
  fetchCurrentUser,
  loginUser,
  logoutUser,
  registerUser,
  type BackendUser,
} from '../services/authService';
import {
  getNotifications,
  getNotificationPreferences,
  updateNotificationPreferences,
  type UpdateNotificationPreferences,
  markNotificationAsRead,
  markAllNotificationsAsRead,
} from '../services/notificationService';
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
  SeverityLevel,
  ThemePreference,
  ToastMessage,
  UserProfile,
  UserRole,
  VideoCommentItem,
  YouTubeConnectionState,
} from '../types/harmlock';

interface EvidenceModalState {
  open: boolean;
  video?: DetectedVideo;
  draftReport?: CybercrimeReport;
}

interface AuthActionResult {
  ok: boolean;
  error?: string;
}

interface HarmLockContextValue {
  isAuthChecking: boolean;
  isAuthenticated: boolean;
  userRole: UserRole;
  setUserRole: (role: UserRole) => void;
  authScreen: AuthScreen;
  setAuthScreen: (screen: AuthScreen) => void;

  login: (
    email: string,
    password: string,
    rememberMe?: boolean,
    role?: UserRole
  ) => Promise<AuthActionResult>;
  register: (
    name: string,
    email: string,
    password: string,
    role: UserRole
  ) => Promise<AuthActionResult>;
  logout: () => Promise<void>;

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
  saveReportDraft: (report: Omit<CybercrimeReport, 'id' | 'reportNumber' | 'lastEditedAt'> & { id?: string }) => CybercrimeReport;
  generateFinalReport: (report: Omit<CybercrimeReport, 'id' | 'reportNumber' | 'lastEditedAt' | 'generatedAt'> & { id?: string }) => CybercrimeReport;
  deleteReport: (id: string) => void;

  evidenceModal: EvidenceModalState;
  openEvidenceModalForVideo: (video: DetectedVideo) => void;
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
  notificationUnreadCount: number;
  notificationsLoading: boolean;
  notificationPreferencesLoading: boolean;
  notificationPreferencesError: string | null;
  notificationsError: string | null;
  refreshNotifications: () => void;
  retryNotificationPreferences: () => void;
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

const EMPTY_LIVE_CHANNEL: ConnectedYouTubeChannel = {
  connectionState: 'disconnected',
  channelId: '',
  channelName: '',
  handle: '',
  avatarInitials: '',
  subscribers: '',
  ownerEmail: '',
  lastSyncedAt: '',
  scopes: [],
  hasModerationWriteScope: false,
};

function mapBackendUserToProfile(user: BackendUser): UserProfile {
  return {
    id: user.id,
    name: user.name,
    email: user.email,
    roleTitle: user.roleTitle,
    organization: user.organization,
    avatarInitials: user.avatarInitials,
    createdAt: user.created_at,
  };
}

export const HarmLockProvider: React.FC<{ children: React.ReactNode }> = ({ children }) => {
  const notificationSessionRef = useRef(0);
  const preferenceSaveBusyRef = useRef(false);
  const preferencesReadyRef = useRef(false);
  const [notificationSessionVersion, setNotificationSessionVersion] = useState(0);

  const [isAuthenticated, setIsAuthenticated] = useState(false);
  const [isAuthChecking, setIsAuthChecking] = useState(() => isLiveBackendConfigured());
  const [userRole, setUserRoleState] = useState<UserRole>('normal');
  const [authScreen, setAuthScreen] = useState<AuthScreen>('login');
  const [currentRoute, setCurrentRoute] = useState<NavRoute>('dashboard');
  const [reportsFilter, setReportsFilter] = useState<ReportsTabFilter>('all');
  const [creatorSeverityPreset, setCreatorSeverityPreset] = useState<'All' | SeverityLevel>('All');
  const [latestSeverityTab, setLatestSeverityTab] = useState<Exclude<SeverityLevel, 'Neither'>>('Severe');

  const [sidebarCollapsed, setSidebarCollapsed] = useState(false);
  const [mobileNavOpen, setMobileNavOpen] = useState(false);

  const [monitoredIncidents, setMonitoredIncidents] = useState<MonitoredIncident[]>(() =>
    isLiveBackendConfigured()
      ? []
      : loadStoredJson(STORAGE_KEYS.incidents, INITIAL_MONITORED_INCIDENTS)
  );
  const [activeIncidentId, setActiveIncidentId] = useState<string>(
    () => isLiveBackendConfigured()
      ? ''
      : loadStoredJson(STORAGE_KEYS.incidents, INITIAL_MONITORED_INCIDENTS)[0]?.id || 'inc-early-money'
  );

  const [videos, setVideos] = useState<DetectedVideo[]>(() => isLiveBackendConfigured() ? [] : SAMPLE_DETECTED_VIDEOS);
  const [comments, setComments] = useState<VideoCommentItem[]>(() => isLiveBackendConfigured() ? [] : INITIAL_COMMENTS);
  const [moderationHistory, setModerationHistory] = useState<ModerationHistoryEntry[]>(
    () => isLiveBackendConfigured() ? [] : INITIAL_MODERATION_HISTORY
  );
  const [reports, setReports] = useState<CybercrimeReport[]>(() =>
    isLiveBackendConfigured()
      ? []
      : loadStoredJson(STORAGE_KEYS.reports, INITIAL_REPORTS)
  );

  const [evidenceModal, setEvidenceModal] = useState<EvidenceModalState>({ open: false });

  const [youtubeChannel, setYoutubeChannel] = useState<ConnectedYouTubeChannel>(() =>
    isLiveBackendConfigured()
      ? { ...EMPTY_LIVE_CHANNEL }
      : loadStoredJson(STORAGE_KEYS.youtubeDemoChannel, INITIAL_CONNECTED_CHANNEL)
  );
  const [notifications, setNotifications] = useState<NotificationItem[]>(() => isLiveBackendConfigured() ? [] : INITIAL_NOTIFICATIONS);
  const [notificationPreferencesLoading, setNotificationPreferencesLoading] = useState(false);
  const [notificationPreferencesError, setNotificationPreferencesError] = useState<string | null>(null);

  const [liveUnreadCount, setLiveUnreadCount] = useState(0);
  const [notificationsLoading, setNotificationsLoading] = useState(false);
  const [notificationsError, setNotificationsError] = useState<string | null>(null);
  const notificationRefreshRef = useRef<(() => void) | null>(null);
  const [preferencesRetryVersion, setPreferencesRetryVersion] = useState(0);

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
    if (!isLiveBackendConfigured()) {
      saveStoredJson(STORAGE_KEYS.incidents, monitoredIncidents);
    }
  }, [monitoredIncidents]);

  useEffect(() => {
    if (!isLiveBackendConfigured()) {
      saveStoredJson(STORAGE_KEYS.reports, reports);
    }
  }, [reports]);

  useEffect(() => {
    if (!isLiveBackendConfigured()) {
      saveStoredJson(STORAGE_KEYS.youtubeDemoChannel, youtubeChannel);
    }
  }, [youtubeChannel]);

  useEffect(() => {
    applyThemeDom(settings.theme);
  }, [settings.theme]);

  useEffect(() => {
    if (!isLiveBackendConfigured()) {
      setIsAuthChecking(false);
      return;
    }

    let cancelled = false;
    (async () => {
      const res = await fetchCurrentUser();
      if (cancelled) return;

      if (res.ok && res.data?.user) {
        notificationSessionRef.current += 1;
        setNotificationSessionVersion(notificationSessionRef.current);
        preferenceSaveBusyRef.current = false;
        preferencesReadyRef.current = false;
        setNotifications([]);
        setLiveUnreadCount(0);
        setNotificationsError(null);
        setNotificationPreferencesError(null);
        setNotificationPreferencesLoading(true);

        const backendUser = res.data.user;
        setProfile(mapBackendUserToProfile(backendUser));
        setUserRoleState(backendUser.role);
        setIsAuthenticated(true);
        setCurrentRoute(backendUser.role === 'creator' ? 'creator-dashboard' : 'dashboard');
      } else {
        setIsAuthenticated(false);
      }
      setIsAuthChecking(false);
    })();

    return () => {
      cancelled = true;
    };
  }, []);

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

  const refreshNotifications = useCallback(() => {
    notificationRefreshRef.current?.();
  }, []);

  const retryNotificationPreferences = useCallback(() => {
    if (preferenceSaveBusyRef.current) return;
    preferencesReadyRef.current = false;
    setNotificationPreferencesLoading(true);
    setNotificationPreferencesError(null);
    setPreferencesRetryVersion((prev) => prev + 1);
  }, []);

  useEffect(() => {
    if (!isLiveBackendConfigured()) return;

    if (!isAuthenticated || profile.id == null) {
      notificationRefreshRef.current = null;
      setNotifications([]);
      setLiveUnreadCount(0);
      setNotificationsLoading(false);
      setNotificationsError(null);
      return;
    }

    let cancelled = false;
    let requestRunning = false;
    let refreshQueued = false;

    const controller = new AbortController();
    const session = notificationSessionRef.current;

    const isCurrent = () =>
      !cancelled &&
      !controller.signal.aborted &&
      notificationSessionRef.current === session;

    const loadNotifications = async (manual = false) => {
      if (!isCurrent()) return;

      if (!manual && document.visibilityState === 'hidden') {
        return;
      }

      if (requestRunning) {
        if (manual) refreshQueued = true;
        return;
      }

      requestRunning = true;
      setNotificationsLoading(true);

      try {
        const res = await getNotifications(controller.signal);

        if (!isCurrent() || res.aborted) return;

        if (res.ok && res.data) {
          setNotifications(res.data.items);
          setLiveUnreadCount(res.data.unreadCount);
          setNotificationsError(null);
        } else {
          setNotificationsError(
            'Unable to load notifications. Please retry.'
          );
        }
      } catch {
        if (isCurrent()) {
          setNotificationsError(
            'Unable to load notifications. Please retry.'
          );
        }
      } finally {
        requestRunning = false;

        if (isCurrent()) {
          if (refreshQueued) {
            refreshQueued = false;
            void loadNotifications(true);
          } else {
            setNotificationsLoading(false);
          }
        }
      }
    };

    const refresh = () => {
      void loadNotifications(true);
    };

    notificationRefreshRef.current = refresh;

    void loadNotifications();

    const interval = window.setInterval(() => {
      void loadNotifications();
    }, 30000);

    const handleVisibilityChange = () => {
      if (document.visibilityState === 'visible') {
        void loadNotifications();
      }
    };

    document.addEventListener(
      'visibilitychange',
      handleVisibilityChange
    );

    return () => {
      cancelled = true;
      refreshQueued = false;
      controller.abort();

      if (notificationRefreshRef.current === refresh) {
        notificationRefreshRef.current = null;
      }

      window.clearInterval(interval);

      document.removeEventListener(
        'visibilitychange',
        handleVisibilityChange
      );
    };
  }, [isAuthenticated, profile.id, notificationSessionVersion]);

  useEffect(() => {
    if (!isLiveBackendConfigured()) return;

    if (!isAuthenticated || profile.id == null) {
      setNotificationPreferencesLoading(false);
      setNotificationPreferencesError(null);
      return;
    }

    let cancelled = false;
    const controller = new AbortController();

    setNotificationPreferencesLoading(true);
    setNotificationPreferencesError(null);

    const session = notificationSessionRef.current;
    const isCurrent = () =>
      !cancelled &&
      !controller.signal.aborted &&
      notificationSessionRef.current === session;

    preferencesReadyRef.current = false;

    const loadPreferences = async () => {
      try {
        const res = await getNotificationPreferences(controller.signal);

        if (!isCurrent() || res.aborted) return;

        if (res.ok && res.data) {
          const preferences = res.data;
          preferencesReadyRef.current = true;

          setSettings((prev) => ({
            ...prev,
            severeInstantAlerts: preferences.severeInstantAlerts,
            emailAlerts: preferences.emailAlerts,
            channelCommentAlerts: preferences.channelCommentAlerts,
            reportStatusAlerts: preferences.reportStatusAlerts,
          }));
        } else {
          setNotificationPreferencesError(
            'Unable to load saved alert preferences.'
          );
        }
      } catch {
        if (isCurrent()) {
          setNotificationPreferencesError(
            'Unable to load saved alert preferences.'
          );
        }
      } finally {
        if (isCurrent()) {
          setNotificationPreferencesLoading(false);
        }
      }
    };

    void loadPreferences();

    return () => {
      cancelled = true;
      controller.abort();
    };
  }, [isAuthenticated, profile.id, notificationSessionVersion, preferencesRetryVersion]);

  const notificationUnreadCount = isLiveBackendConfigured()
    ? liveUnreadCount
    : notifications.filter(
        (n) => !n.read && (n.roleScope === 'both' || n.roleScope === userRole)
      ).length;

  const setUserRole = useCallback((role: UserRole) => {
    if (isLiveBackendConfigured()) return;
    setUserRoleState(role);
    setCurrentRoute(role === 'creator' ? 'creator-dashboard' : 'dashboard');
    setMobileNavOpen(false);
  }, []);

  const login = useCallback(
    async (
      email: string,
      password: string,
      rememberMe = false,
      role: UserRole = 'normal'
    ): Promise<AuthActionResult> => {
      if (isLiveBackendConfigured()) {
        const res = await loginUser({ email: email.trim(), password, remember_me: rememberMe });
        if (!res.ok || !res.data?.user) {
          return {
            ok: false,
            error: res.error || 'Unable to sign in. Please verify your email and password.',
          };
        }

        notificationSessionRef.current += 1;
        setNotificationSessionVersion(notificationSessionRef.current);
        preferenceSaveBusyRef.current = false;
        preferencesReadyRef.current = false;
        setNotifications([]);
        setLiveUnreadCount(0);
        setNotificationsError(null);
        setNotificationPreferencesError(null);
        setNotificationPreferencesLoading(true);

        const backendUser = res.data.user;
        setProfile(mapBackendUserToProfile(backendUser));
        setUserRoleState(backendUser.role);
        setIsAuthenticated(true);
        setCurrentRoute(backendUser.role === 'creator' ? 'creator-dashboard' : 'dashboard');
        pushToast({
          variant: 'success',
          title: `Signed in as ${backendUser.role === 'creator' ? 'YouTube Content Creator' : 'Normal User'}`,
          description: res.data.message || 'Authenticated session is active.',
        });
        return { ok: true };
      }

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
      setUserRoleState(role);
      setIsAuthenticated(true);
      setCurrentRoute(role === 'creator' ? 'creator-dashboard' : 'dashboard');
      pushToast({
        variant: 'success',
        title: `Signed in as ${role === 'creator' ? 'YouTube Content Creator' : 'Normal User'}`,
        description: 'Demo session initialized. Switch roles anytime in Settings.',
      });
      return { ok: true };
    },
    [pushToast]
  );

  const register = useCallback(
    async (
      name: string,
      email: string,
      password: string,
      role: UserRole
    ): Promise<AuthActionResult> => {
      if (isLiveBackendConfigured()) {
        const res = await registerUser({
          full_name: name.trim(),
          email: email.trim(),
          password,
          role,
        });
        if (!res.ok || !res.data?.user) {
          return {
            ok: false,
            error: res.error || 'Unable to create account. Please review your details.',
          };
        }

        notificationSessionRef.current += 1;
        setNotificationSessionVersion(notificationSessionRef.current);
        preferenceSaveBusyRef.current = false;
        preferencesReadyRef.current = false;
        setNotifications([]);
        setLiveUnreadCount(0);
        setNotificationsError(null);
        setNotificationPreferencesError(null);
        setNotificationPreferencesLoading(true);

        const backendUser = res.data.user;
        setProfile(mapBackendUserToProfile(backendUser));
        setUserRoleState(backendUser.role);
        setIsAuthenticated(true);
        setCurrentRoute(backendUser.role === 'creator' ? 'creator-dashboard' : 'dashboard');
        pushToast({
          variant: 'success',
          title: 'Account created',
          description:
            backendUser.role === 'creator'
              ? `Welcome to HarmLock, ${backendUser.name}. Connect your YouTube channel anytime from Channel Monitoring.`
              : `Welcome to HarmLock, ${backendUser.name}.`,
        });
        return { ok: true };
      }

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
      setUserRoleState(role);
      setIsAuthenticated(true);
      setCurrentRoute(role === 'creator' ? 'creator-dashboard' : 'dashboard');
      pushToast({
        variant: 'success',
        title: 'Account created',
        description: `Welcome to HarmLock, ${name.trim() || email}.`,
      });
      return { ok: true };
    },
    [pushToast]
  );

  const logout = useCallback(async () => {
    if (isLiveBackendConfigured()) {
      const res = await logoutUser();
      if (!res.ok) {
        pushToast({
          variant: 'error',
          title: 'Sign out failed',
          description: res.error || 'Please retry signing out.',
        });
        return;
      }
    }

    notificationSessionRef.current += 1;
    setNotificationSessionVersion(notificationSessionRef.current);
    preferenceSaveBusyRef.current = false;
    preferencesReadyRef.current = false;

    setIsAuthenticated(false);
    setProfile(INITIAL_USER_PROFILE);
    setUserRoleState('normal');
    setCurrentRoute('dashboard');
    setAuthScreen('login');
    setMobileNavOpen(false);
    setEvidenceModal({ open: false });

    if (isLiveBackendConfigured()) {
      setMonitoredIncidents([]);
      setActiveIncidentId('');
      setReports([]);
      setNotifications([]);
      setLiveUnreadCount(0);
      setNotificationsLoading(false);
      setNotificationsError(null);
      setNotificationPreferencesLoading(false);
      setNotificationPreferencesError(null);
      setVideos([]);
      setComments([]);
      setModerationHistory([]);
      setYoutubeChannel({ ...EMPTY_LIVE_CHANNEL });
      setSettings((prev) => ({ ...INITIAL_SETTINGS, theme: prev.theme }));
      setToasts([]);
      setReportsFilter('all');
      setCreatorSeverityPreset('All');
      setLatestSeverityTab('Severe');
    }

    pushToast({
      variant: 'info',
      title: 'Signed out safely',
      description: isLiveBackendConfigured()
        ? 'Your session has been revoked.'
        : 'Your saved demo data remains stored locally.',
    });
  }, [pushToast]);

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

      if (!isLiveBackendConfigured()) {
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
      }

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

  const openEvidenceModalForVideo = useCallback((video: DetectedVideo) => {
    setEvidenceModal({ open: true, video });
  }, []);

  const openEvidenceModalForDraft = useCallback((draft: CybercrimeReport) => {
    setEvidenceModal({ open: true, draftReport: draft });
  }, []);

  const closeEvidenceModal = useCallback(() => {
    setEvidenceModal({ open: false });
  }, []);

  const saveReportDraft = useCallback(
    (input: Omit<CybercrimeReport, 'id' | 'reportNumber' | 'lastEditedAt'> & { id?: string }) => {
      const now = formatNowShort();
      if (input.id) {
        let updated: CybercrimeReport | undefined;
        setReports((prev) =>
          prev.map((r) => {
            if (r.id === input.id) {
              updated = { ...r, ...input, status: 'Draft', lastEditedAt: now };
              return updated;
            }
            return r;
          })
        );
        pushToast({
          variant: 'success',
          title: 'Draft saved',
          description: `"${input.title}" updated in Reports → Drafts.`,
        });
        return updated!;
      }

      const created: CybercrimeReport = {
        ...input,
        id: `rep-draft-${Date.now()}`,
        reportNumber: `HL-DRF-2026-${String(reports.length + 14).padStart(3, '0')}`,
        status: 'Draft',
        lastEditedAt: now,
      };
      setReports((prev) => [created, ...prev]);
      pushToast({
        variant: 'success',
        title: 'Saved as Draft',
        description: `"${created.title}" added to Reports → Drafts.`,
      });
      return created;
    },
    [pushToast, reports.length]
  );

  const generateFinalReport = useCallback(
    (input: Omit<CybercrimeReport, 'id' | 'reportNumber' | 'lastEditedAt' | 'generatedAt'> & { id?: string }) => {
      const now = formatNowShort();
      const reportNumber = `HL-RPT-2026-${String(reports.length + 105).padStart(3, '0')}`;
      if (input.id) {
        let generated: CybercrimeReport | undefined;
        setReports((prev) =>
          prev.map((r) => {
            if (r.id === input.id) {
              generated = {
                ...r,
                ...input,
                reportNumber: r.status === 'Generated' ? r.reportNumber : reportNumber,
                status: 'Generated',
                lastEditedAt: now,
                generatedAt: now,
              };
              return generated;
            }
            return r;
          })
        );
        if (!isLiveBackendConfigured()) {
          setNotifications((prev) => [
            {
              id: `notif-${Date.now()}`,
              title: `Report ${generated?.reportNumber || reportNumber} generated`,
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
        }
        pushToast({
          variant: 'success',
          title: 'Report generated',
          description: `"${input.title}" moved to Generated Reports.`,
        });
        return generated!;
      }

      const created: CybercrimeReport = {
        ...input,
        id: `rep-gen-${Date.now()}`,
        reportNumber,
        status: 'Generated',
        lastEditedAt: now,
        generatedAt: now,
      };
      setReports((prev) => [created, ...prev]);
      if (!isLiveBackendConfigured()) {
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
      }
      pushToast({
        variant: 'success',
        title: 'Report generated',
        description: `"${created.title}" is ready in Generated Reports.`,
      });
      return created;
    },
    [pushToast, reports.length]
  );

  const deleteReport = useCallback(
    (id: string) => {
      setReports((prev) => prev.filter((r) => r.id !== id));
      pushToast({
        variant: 'info',
        title: 'Report deleted',
      });
    },
    [pushToast]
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
        if (!isLiveBackendConfigured()) {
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

  const markNotificationRead = useCallback(async (id: string, read = true) => {
    if (isLiveBackendConfigured()) {
      if (!isAuthenticated) return;

      if (!read) {
        pushToast({
          variant: 'info',
          title: 'Mark as unread is not available in live mode',
        });
        return;
      }

      const session = notificationSessionRef.current;
      const res = await markNotificationAsRead(id);

      if (notificationSessionRef.current !== session) return;

      if (!res.ok || !res.data?.success) {
        pushToast({
          variant: 'error',
          title: 'Unable to update notification',
          description: 'Please try again.',
        });
        return;
      }

      refreshNotifications();
      return;
    }

    setNotifications((prev) =>
      prev.map((n) => (n.id === id ? { ...n, read } : n))
    );
  }, [isAuthenticated, pushToast, refreshNotifications]);

  const markAllNotificationsRead = useCallback(async () => {
    if (isLiveBackendConfigured()) {
      if (!isAuthenticated) return;

      const session = notificationSessionRef.current;
      const res = await markAllNotificationsAsRead();

      if (notificationSessionRef.current !== session) return;

      if (!res.ok || !res.data?.success) {
        pushToast({
          variant: 'error',
          title: 'Unable to mark notifications as read',
          description: 'Please try again.',
        });
        return;
      }

      refreshNotifications();
    } else {
      setNotifications((prev) =>
        prev.map((n) => ({ ...n, read: true }))
      );
    }

    pushToast({
      variant: 'info',
      title: 'All notifications marked as read',
    });
  }, [isAuthenticated, pushToast, refreshNotifications]);

  const clearNotifications = useCallback(() => {
    if (isLiveBackendConfigured()) {
      pushToast({
        variant: 'info',
        title: 'Notification deletion is not available in live mode',
      });
      return;
    }

    setNotifications([]);
    pushToast({
      variant: 'info',
      title: 'Notification center cleared',
    });
  }, [pushToast]);

  const updateProfile = useCallback(
    (patch: Partial<UserProfile>) => {
      setProfile((prev) => ({ ...prev, ...patch }));
      pushToast({ variant: 'success', title: 'Profile updated' });
    },
    [pushToast]
  );

  const updateSettings = useCallback(
    async (patch: Partial<AppSettings>) => {
      if (!isLiveBackendConfigured()) {
        setSettings((prev) => ({ ...prev, ...patch }));
        pushToast({ variant: 'success', title: 'Preferences saved' });
        return;
      }

      const {
        severeInstantAlerts,
        emailAlerts,
        channelCommentAlerts,
        reportStatusAlerts,
        ...localPatch
      } = patch;

      const alertPatch: UpdateNotificationPreferences = {};

      if (severeInstantAlerts !== undefined) {
        alertPatch.severeInstantAlerts = severeInstantAlerts;
      }
      if (emailAlerts !== undefined) {
        alertPatch.emailAlerts = emailAlerts;
      }
      if (channelCommentAlerts !== undefined) {
        alertPatch.channelCommentAlerts = channelCommentAlerts;
      }
      if (reportStatusAlerts !== undefined) {
        alertPatch.reportStatusAlerts = reportStatusAlerts;
      }

      if (Object.keys(alertPatch).length === 0) {
        setSettings((prev) => ({ ...prev, ...localPatch }));
        pushToast({
          variant: 'info',
          title: 'Local settings updated',
        });
        return;
      }

      if (
        !isAuthenticated ||
        notificationPreferencesLoading ||
        preferenceSaveBusyRef.current ||
        !preferencesReadyRef.current
      ) {
        pushToast({
          variant: 'warning',
          title: 'Alert preferences are not ready',
          description: 'Please wait and try again.',
        });
        return;
      }

      if (notificationPreferencesError) {
        pushToast({
          variant: 'error',
          title: 'Saved preferences could not be loaded',
          description: 'Retry loading saved preferences before changing them.',
        });
        return;
      }

      const session = notificationSessionRef.current;
      preferenceSaveBusyRef.current = true;
      setNotificationPreferencesLoading(true);

      try {
        const res = await updateNotificationPreferences(alertPatch);

        if (notificationSessionRef.current !== session) return;

        if (!res.ok || !res.data) {
          pushToast({
            variant: 'error',
            title: 'Unable to save alert preferences',
            description: 'Please try again.',
          });
          return;
        }

        const saved = res.data;

        setSettings((prev) => ({
          ...prev,
          ...localPatch,
          severeInstantAlerts: saved.severeInstantAlerts,
          emailAlerts: saved.emailAlerts,
          channelCommentAlerts: saved.channelCommentAlerts,
          reportStatusAlerts: saved.reportStatusAlerts,
        }));

        pushToast({
          variant: 'success',
          title: 'Alert preferences saved',
        });
      } catch {
        if (notificationSessionRef.current === session) {
          pushToast({
            variant: 'error',
            title: 'Unable to save alert preferences',
          });
        }
      } finally {
        if (notificationSessionRef.current === session) {
          preferenceSaveBusyRef.current = false;
          setNotificationPreferencesLoading(false);
        }
      }
    },
    [
      isAuthenticated,
      notificationPreferencesLoading,
      notificationPreferencesError,
      pushToast,
    ]
  );

  const setTheme = useCallback((theme: ThemePreference) => {
    setSettings((prev) => ({ ...prev, theme }));
  }, []);

  return (
    <HarmLockContext.Provider
      value={{
        isAuthenticated,
        isAuthChecking,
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
        notificationUnreadCount,
        notificationsLoading,
        notificationPreferencesLoading,
        notificationPreferencesError,
        notificationsError,
        refreshNotifications,
        retryNotificationPreferences,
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
