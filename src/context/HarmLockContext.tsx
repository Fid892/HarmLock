import React, { createContext, useCallback, useContext, useEffect, useState } from 'react';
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
  getCurrentUserWithApi,
  loginWithApi,
  logoutWithApi,
  mapBackendRole,
  mapBackendUserToProfile,
  registerWithApi,
  type AuthActionResult,
  type AuthUserResponse,
  type LoginPayload,
  type RegisterPayload,
} from '../services/authService';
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

interface SessionNotice {
  kind: 'expired' | 'offline';
  title: string;
  message: string;
}

interface HarmLockContextValue {
  isAuthenticated: boolean;
  authChecking: boolean;
  authSessionSource: 'backend' | 'demo' | null;
  sessionNotice: SessionNotice | null;
  clearSessionNotice: () => void;
  userRole: UserRole;
  setUserRole: (role: UserRole) => void;
  authScreen: AuthScreen;
  setAuthScreen: (screen: AuthScreen) => void;

  login: (
    payload: LoginPayload,
    options?: { silent?: boolean }
  ) => Promise<AuthActionResult<AuthUserResponse>>;
  register: (
    payload: RegisterPayload,
    options?: { deferNavigation?: boolean; silent?: boolean }
  ) => Promise<AuthActionResult<AuthUserResponse>>;
  completePendingRegistration: (user: AuthUserResponse) => void;
  enterDemoMode: (role: UserRole, email?: string) => void;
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

const EMPTY_USER_PROFILE: UserProfile = {
  name: '',
  email: '',
  roleTitle: '',
  organization: 'HarmLock Account',
  avatarInitials: 'HL',
};

const ROUTE_TO_PATH: Record<NavRoute, string> = {
  dashboard: '/dashboard',
  search: '/search',
  'latest-detected': '/latest-detected',
  'creator-dashboard': '/creator-dashboard',
  'channel-monitoring': '/channel-monitoring',
  'videos-comments': '/videos-comments',
  reports: '/reports',
  notifications: '/notifications',
  settings: '/settings',
  'channel-settings': '/channel-settings',
};

const PATH_TO_ROUTE: Record<string, NavRoute> = Object.fromEntries(
  Object.entries(ROUTE_TO_PATH).map(([route, path]) => [path, route as NavRoute])
) as Record<string, NavRoute>;

function normalizePath(pathname: string): string {
  const cleaned = pathname.replace(/\/+$/, '');
  return cleaned || '/';
}

function getAuthScreenFromPath(pathname: string): AuthScreen {
  const path = normalizePath(pathname).toLowerCase();
  if (path === '/register' || path === '/signup') return 'register';
  if (path === '/forgot-password') return 'forgot-password';
  return 'login';
}

function getPathForAuthScreen(screen: AuthScreen): string {
  if (screen === 'register') return '/register';
  if (screen === 'forgot-password') return '/forgot-password';
  return '/login';
}

function replaceBrowserPath(path: string): void {
  try {
    if (normalizePath(window.location.pathname) !== path) {
      window.history.replaceState(null, '', path);
    }
  } catch {
    // ignore history errors in restricted environments
  }
}

function pushBrowserPath(path: string): void {
  try {
    if (normalizePath(window.location.pathname) !== path) {
      window.history.pushState(null, '', path);
    }
  } catch {
    // ignore history errors in restricted environments
  }
}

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
  const [authChecking, setAuthChecking] = useState(() => isLiveBackendConfigured());
  const [authSessionSource, setAuthSessionSource] = useState<'backend' | 'demo' | null>(null);
  const [sessionNotice, setSessionNotice] = useState<SessionNotice | null>(null);
  const [userRole, setUserRoleState] = useState<UserRole>('normal');
  const [authScreen, setAuthScreenState] = useState<AuthScreen>(() =>
    getAuthScreenFromPath(window.location.pathname)
  );
  const [currentRoute, setCurrentRoute] = useState<NavRoute>(() => {
    const matched = PATH_TO_ROUTE[normalizePath(window.location.pathname).toLowerCase()];
    return matched || 'dashboard';
  });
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
  const [comments, setComments] = useState<VideoCommentItem[]>(INITIAL_COMMENTS);
  const [moderationHistory, setModerationHistory] = useState<ModerationHistoryEntry[]>(
    INITIAL_MODERATION_HISTORY
  );
  const [reports, setReports] = useState<CybercrimeReport[]>(() =>
    loadStoredJson(STORAGE_KEYS.reports, INITIAL_REPORTS)
  );

  const [evidenceModal, setEvidenceModal] = useState<EvidenceModalState>({ open: false });

  const [youtubeChannel, setYoutubeChannel] = useState<ConnectedYouTubeChannel>(() =>
    loadStoredJson(STORAGE_KEYS.youtubeDemoChannel, INITIAL_CONNECTED_CHANNEL)
  );
  const [notifications, setNotifications] = useState<NotificationItem[]>(INITIAL_NOTIFICATIONS);
  const [profile, setProfile] = useState<UserProfile>(EMPTY_USER_PROFILE);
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
    saveStoredJson(STORAGE_KEYS.reports, reports);
  }, [reports]);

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

  const setAuthScreen = useCallback((screen: AuthScreen) => {
    setAuthScreenState(screen);
    if (screen === 'login' || screen === 'register' || screen === 'forgot-password') {
      pushBrowserPath(getPathForAuthScreen(screen));
    }
  }, []);

  const clearSessionNotice = useCallback(() => {
    setSessionNotice(null);
  }, []);

  const setUserRole = useCallback((role: UserRole) => {
    setUserRoleState(role);
    const nextRoute: NavRoute = role === 'creator' ? 'creator-dashboard' : 'dashboard';
    setCurrentRoute(nextRoute);
    pushBrowserPath(ROUTE_TO_PATH[nextRoute]);
    setMobileNavOpen(false);
  }, []);

  const applyAuthenticatedProfile = useCallback((user: AuthUserResponse) => {
    setProfile(mapBackendUserToProfile(user));
  }, []);

  const resolveRouteForRole = useCallback(
    (requestedRoute: NavRoute | undefined, role: UserRole): { route: NavRoute; activeRole: UserRole } => {
      const defaultRoute: NavRoute = role === 'creator' ? 'creator-dashboard' : 'dashboard';
      const route = requestedRoute || defaultRoute;
      const activeRole: UserRole =
        route === 'creator-dashboard' ||
        route === 'channel-monitoring' ||
        route === 'videos-comments' ||
        route === 'channel-settings'
          ? 'creator'
          : route === 'dashboard' ||
              route === 'search' ||
              route === 'latest-detected'
            ? 'normal'
            : role;
      return { route, activeRole };
    },
    []
  );

  // Restore an active HTTP-only backend session on initial page load / refresh.
  // Any unauthorized attempt to open a private route is redirected to /login.
  useEffect(() => {
    const initialPath = normalizePath(window.location.pathname).toLowerCase();
    const requestedRoute = PATH_TO_ROUTE[initialPath];

    if (!isLiveBackendConfigured()) {
      setIsAuthenticated(false);
      setAuthSessionSource(null);
      setSessionNotice(null);
      setProfile(EMPTY_USER_PROFILE);
      const nextScreen = getAuthScreenFromPath(initialPath);
      setAuthScreenState(nextScreen);
      if (requestedRoute || initialPath !== getPathForAuthScreen(nextScreen)) {
        replaceBrowserPath(getPathForAuthScreen(nextScreen));
      }
      setAuthChecking(false);
      return;
    }

    let cancelled = false;
    (async () => {
      try {
        const res = await getCurrentUserWithApi();
        if (cancelled) return;
        if (res.ok && res.data) {
          const user = res.data;
          const mappedRole = mapBackendRole(user.role);
          const { route, activeRole } = resolveRouteForRole(requestedRoute, mappedRole);
          applyAuthenticatedProfile(user);
          setUserRoleState(activeRole);
          setAuthSessionSource('backend');
          setSessionNotice(null);
          setIsAuthenticated(true);
          setCurrentRoute(route);
          replaceBrowserPath(ROUTE_TO_PATH[route]);
        } else {
          setIsAuthenticated(false);
          setAuthSessionSource(null);
          setProfile(EMPTY_USER_PROFILE);

          if (res.networkError) {
            setSessionNotice({
              kind: 'offline',
              title: 'Backend Server Unreachable',
              message:
                res.error ||
                'Could not verify your session because the HarmLock backend server is offline.',
            });
          } else if (
            res.status === 401 &&
            res.error &&
            /(expired|invalid|signed out|no longer active)/i.test(res.error)
          ) {
            setSessionNotice({
              kind: 'expired',
              title: 'Session Expired',
              message: res.error,
            });
          } else {
            setSessionNotice(null);
          }

          const nextScreen = getAuthScreenFromPath(initialPath);
          setAuthScreenState(nextScreen);
          replaceBrowserPath(getPathForAuthScreen(nextScreen));
        }
      } finally {
        if (!cancelled) {
          setAuthChecking(false);
        }
      }
    })();

    return () => {
      cancelled = true;
    };
  }, [applyAuthenticatedProfile, resolveRouteForRole]);

  // Guard browser Back / Forward navigation against unauthorized access to private routes.
  useEffect(() => {
    if (authChecking) return;

    const handlePopState = () => {
      const path = normalizePath(window.location.pathname).toLowerCase();
      const matchedRoute = PATH_TO_ROUTE[path];

      if (!isAuthenticated) {
        const nextScreen = getAuthScreenFromPath(path);
        setAuthScreenState(nextScreen);
        if (matchedRoute || path !== getPathForAuthScreen(nextScreen)) {
          replaceBrowserPath(getPathForAuthScreen(nextScreen));
        }
        return;
      }

      if (matchedRoute) {
        setCurrentRoute(matchedRoute);
      } else {
        const fallbackRoute: NavRoute =
          userRole === 'creator' ? 'creator-dashboard' : 'dashboard';
        setCurrentRoute(fallbackRoute);
        replaceBrowserPath(ROUTE_TO_PATH[fallbackRoute]);
      }
    };

    window.addEventListener('popstate', handlePopState);
    return () => window.removeEventListener('popstate', handlePopState);
  }, [authChecking, isAuthenticated, userRole]);

  const login = useCallback(
    async (
      payload: LoginPayload,
      options?: { silent?: boolean }
    ): Promise<AuthActionResult<AuthUserResponse>> => {
      const res = await loginWithApi(payload);
      if (!res.ok || !res.data) {
        return res;
      }

      const role = mapBackendRole(res.data.role);
      const nextRoute: NavRoute = role === 'creator' ? 'creator-dashboard' : 'dashboard';
      applyAuthenticatedProfile(res.data);
      setUserRoleState(role);
      setAuthSessionSource('backend');
      setSessionNotice(null);
      setIsAuthenticated(true);
      setCurrentRoute(nextRoute);
      replaceBrowserPath(ROUTE_TO_PATH[nextRoute]);

      if (!options?.silent) {
        pushToast({
          variant: 'success',
          title: `Signed in as ${role === 'creator' ? 'YouTube Content Creator' : 'Normal User'}`,
          description: 'Your session is active and protected by an HTTP-only cookie.',
        });
      }

      return res;
    },
    [applyAuthenticatedProfile, pushToast]
  );

  const register = useCallback(
    async (
      payload: RegisterPayload,
      options?: { deferNavigation?: boolean; silent?: boolean }
    ): Promise<AuthActionResult<AuthUserResponse>> => {
      const res = await registerWithApi(payload);
      if (!res.ok || !res.data) {
        return res;
      }

      applyAuthenticatedProfile(res.data);
      const role = mapBackendRole(res.data.role);
      setUserRoleState(role);
      setAuthSessionSource('backend');
      setSessionNotice(null);

      if (!options?.deferNavigation) {
        const nextRoute: NavRoute = role === 'creator' ? 'creator-dashboard' : 'dashboard';
        setIsAuthenticated(true);
        setCurrentRoute(nextRoute);
        replaceBrowserPath(ROUTE_TO_PATH[nextRoute]);
        if (!options?.silent) {
          pushToast({
            variant: 'success',
            title: 'Account created',
            description: `Welcome to HarmLock, ${res.data.name.trim() || res.data.email}. Your account is saved.`,
          });
        }
      }

      return res;
    },
    [applyAuthenticatedProfile, pushToast]
  );

  const completePendingRegistration = useCallback(
    (user: AuthUserResponse) => {
      const role = mapBackendRole(user.role);
      const nextRoute: NavRoute = role === 'creator' ? 'creator-dashboard' : 'dashboard';
      applyAuthenticatedProfile(user);
      setUserRoleState(role);
      setAuthSessionSource('backend');
      setSessionNotice(null);
      setIsAuthenticated(true);
      setCurrentRoute(nextRoute);
      replaceBrowserPath(ROUTE_TO_PATH[nextRoute]);
      pushToast({
        variant: 'success',
        title: 'Account created',
        description: `Welcome to HarmLock, ${user.name.trim() || user.email}. Your account is saved.`,
      });
    },
    [applyAuthenticatedProfile, pushToast]
  );

  // Demo mode is strictly disabled whenever the live backend is configured.
  const enterDemoMode = useCallback(
    (role: UserRole, email?: string) => {
      if (isLiveBackendConfigured()) {
        return;
      }
      const demoEmail = email?.trim() || INITIAL_USER_PROFILE.email;
      const demoName =
        demoEmail === INITIAL_USER_PROFILE.email
          ? INITIAL_USER_PROFILE.name
          : demoEmail
              .split('@')[0]
              .replace(/[._]/g, ' ')
              .replace(/\b\w/g, (c) => c.toUpperCase());
      const demoInitials =
        demoName
          .split(/\s+/)
          .filter(Boolean)
          .slice(0, 2)
          .map((part) => part[0].toUpperCase())
          .join('') || 'HL';

      setProfile({
        name: demoName,
        email: demoEmail,
        roleTitle: role === 'creator' ? 'YouTube Content Creator' : 'Normal User',
        organization: 'HarmLock Demo Preview',
        avatarInitials: demoInitials,
      });
      const nextRoute: NavRoute = role === 'creator' ? 'creator-dashboard' : 'dashboard';
      setUserRoleState(role);
      setAuthSessionSource('demo');
      setSessionNotice(null);
      setIsAuthenticated(true);
      setCurrentRoute(nextRoute);
      replaceBrowserPath(ROUTE_TO_PATH[nextRoute]);
      pushToast({
        variant: 'info',
        title: `Demo mode: ${role === 'creator' ? 'YouTube Content Creator' : 'Normal User'}`,
        description: 'Live backend is disabled. Exploring with sample preview data.',
      });
    },
    [pushToast]
  );

  const logout = useCallback(async () => {
    const wasBackendSession = authSessionSource === 'backend' || isLiveBackendConfigured();
    const res = wasBackendSession ? await logoutWithApi() : null;

    setIsAuthenticated(false);
    setAuthSessionSource(null);
    setSessionNotice(null);
    setProfile(EMPTY_USER_PROFILE);
    setUserRoleState('normal');
    setCurrentRoute('dashboard');
    setAuthScreenState('login');
    setMobileNavOpen(false);
    replaceBrowserPath('/login');

    if (res && !res.ok && res.mode === 'live') {
      pushToast({
        variant: 'warning',
        title: 'Signed out locally',
        description:
          res.error || 'Could not reach the backend to confirm server-side logout.',
      });
      return;
    }

    pushToast({
      variant: 'info',
      title: 'Signed out safely',
      description: wasBackendSession
        ? 'Your server session has been revoked.'
        : 'Demo preview closed.',
    });
  }, [authSessionSource, pushToast]);

  const navigate = useCallback(
    (
      route: NavRoute,
      options?: { reportsFilter?: ReportsTabFilter; severityTab?: Exclude<SeverityLevel, 'Neither'> }
    ) => {
      if (!isAuthenticated) {
        setAuthScreenState('login');
        replaceBrowserPath('/login');
        return;
      }
      setCurrentRoute(route);
      pushBrowserPath(ROUTE_TO_PATH[route]);
      if (options?.reportsFilter) setReportsFilter(options.reportsFilter);
      if (options?.severityTab) setLatestSeverityTab(options.severityTab);
      setMobileNavOpen(false);
    },
    [isAuthenticated]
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
        authChecking,
        authSessionSource,
        sessionNotice,
        clearSessionNotice,
        userRole,
        setUserRole,
        authScreen,
        setAuthScreen,
        login,
        register,
        completePendingRegistration,
        enterDemoMode,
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
