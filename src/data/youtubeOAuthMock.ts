import type { YouTubeConnectionState } from '../types/harmlock';

export interface MockGoogleAccount {
  id: string;
  name: string;
  email: string;
  avatarInitials: string;
  avatarGradient: string;
  workspaceLabel: string;
}

export interface MockYouTubeChannelOption {
  id: string;
  accountId: string;
  channelName: string;
  handle: string;
  subscribers: string;
  videoCount: number;
  commentsPerWeek: string;
  category: string;
  avatarInitials: string;
  avatarGradient: string;
  verifiedDemoBadge: boolean;
}

export interface MockPermissionConfig {
  readChannelInfo: boolean; // Required
  retrieveComments: boolean; // Required
  optionalModeration: boolean; // Optional toggleable
}

export interface VerificationStepSpec {
  id:
    | 'google_auth'
    | 'channel_id'
    | 'channel_access'
    | 'video_retrieval'
    | 'comment_retrieval'
    | 'permission_verify';
  label: string;
  runningDetail: string;
  successDetail: (channel: MockYouTubeChannelOption, perms: MockPermissionConfig) => string;
}

export interface ErrorSimulationScenario {
  state: Exclude<YouTubeConnectionState, 'disconnected' | 'connecting' | 'connected'>;
  buttonLabel: string;
  badgeLabel: string;
  httpCode: string;
  errorTitle: string;
  errorMessage: string;
  impactSummary: string;
  recoveryLabel: string;
  recoveryHint: string;
  tone: 'amber' | 'red';
}

export const MOCK_GOOGLE_ACCOUNTS: MockGoogleAccount[] = [
  {
    id: 'gacc-1',
    name: 'Elena Vance (Demo)',
    email: 'elena.vance.demo@example-mail.test',
    avatarInitials: 'EV',
    avatarGradient: 'from-blue-500 to-indigo-600',
    workspaceLabel: 'Primary Creator & Research Account',
  },
  {
    id: 'gacc-2',
    name: 'CivicTech Media Desk (Demo)',
    email: 'media.desk.demo@example-mail.test',
    avatarInitials: 'CM',
    avatarGradient: 'from-violet-500 to-fuchsia-600',
    workspaceLabel: 'Brand Account Manager',
  },
  {
    id: 'gacc-3',
    name: 'Nadia Karim Studio (Demo)',
    email: 'nadia.studio.demo@example-mail.test',
    avatarInitials: 'NK',
    avatarGradient: 'from-cyan-500 to-blue-600',
    workspaceLabel: 'Independent Channel Owner',
  },
];

export const MOCK_YOUTUBE_CHANNELS: MockYouTubeChannelOption[] = [
  {
    id: 'UC9xK4mN2pQ8rT1vW6zY0aBc',
    accountId: 'gacc-1',
    channelName: 'CivicTech Voices',
    handle: '@CivicTechVoices',
    subscribers: '148K',
    videoCount: 42,
    commentsPerWeek: '~1,420',
    category: 'Digital Safety & Public Policy',
    avatarInitials: 'CV',
    avatarGradient: 'from-blue-500 via-indigo-500 to-violet-600',
    verifiedDemoBadge: true,
  },
  {
    id: 'UC4mP7wL9qS2xB5nD8kR1vZx',
    accountId: 'gacc-2',
    channelName: 'OpenCampus Dialogues',
    handle: '@OpenCampusDialogues',
    subscribers: '64.5K',
    videoCount: 28,
    commentsPerWeek: '~680',
    category: 'Education & Student Advocacy',
    avatarInitials: 'OC',
    avatarGradient: 'from-violet-500 to-purple-700',
    verifiedDemoBadge: true,
  },
  {
    id: 'UC7tR3yK6vN1pM8jQ4wH9cLs',
    accountId: 'gacc-3',
    channelName: 'Nadia Karim Lab',
    handle: '@NadiaKarimLab',
    subscribers: '29.2K',
    videoCount: 19,
    commentsPerWeek: '~310',
    category: 'Tech Journalism & Ethics',
    avatarInitials: 'NL',
    avatarGradient: 'from-sky-500 to-blue-700',
    verifiedDemoBadge: false,
  },
];

export const VERIFICATION_SEQUENCE_STEPS: VerificationStepSpec[] = [
  {
    id: 'google_auth',
    label: 'Google authorization',
    runningDetail: 'Validating simulated OAuth 2.0 consent grant...',
    successDetail: () => 'Simulated OAuth 2.0 authorization token verified (Demo Mode)',
  },
  {
    id: 'channel_id',
    label: 'Channel identification',
    runningDetail: 'Resolving YouTube Channel ID and owner handle...',
    successDetail: (ch) => `Identified ${ch.channelName} (${ch.handle}) • ID ${ch.id.slice(0, 10)}…`,
  },
  {
    id: 'channel_access',
    label: 'Channel access',
    runningDetail: 'Checking owner-level read access for selected channel...',
    successDetail: (ch) => `Simulated read access confirmed for ${ch.subscribers} subscriber profile`,
  },
  {
    id: 'video_retrieval',
    label: 'Video retrieval',
    runningDetail: 'Fetching sample uploaded video catalog...',
    successDetail: (ch) => `Simulated retrieval of ${ch.videoCount} channel video entries`,
  },
  {
    id: 'comment_retrieval',
    label: 'Comment retrieval',
    runningDetail: 'Sampling comment threads for cyberbullying screening...',
    successDetail: (ch) => `Simulated comment stream ready (${ch.commentsPerWeek} weekly volume)`,
  },
  {
    id: 'permission_verify',
    label: 'Permission verification',
    runningDetail: 'Confirming granted read and optional moderation scopes...',
    successDetail: (_ch, perms) =>
      perms.optionalModeration
        ? 'Verified Read + Optional Moderation scopes (Demo Simulation)'
        : 'Verified Read-Only monitoring scopes (Moderation disabled)',
  },
];

export const ERROR_SIMULATION_SCENARIOS: ErrorSimulationScenario[] = [
  {
    state: 'token_expired',
    buttonLabel: 'Simulate Expired Token',
    badgeLabel: 'Token Expired',
    httpCode: '401 • invalid_token (Simulated)',
    errorTitle: 'Demo OAuth Access Token Expired',
    errorMessage:
      'The simulated OAuth 2.0 session token has expired. Automatic comment synchronization and moderation actions are paused until you re-authorize.',
    impactSummary: 'Comment sync paused • Moderation actions blocked • Existing local reports preserved',
    recoveryLabel: 'Re-Authorize with Mock Google',
    recoveryHint: 'Run the mock Google Account & Consent flow to issue a fresh simulated session.',
    tone: 'amber',
  },
  {
    state: 'permission_revoked',
    buttonLabel: 'Simulate Revoked Permission',
    badgeLabel: 'Permission Revoked',
    httpCode: '403 • access_denied (Simulated)',
    errorTitle: 'YouTube Permissions Revoked by Account Owner',
    errorMessage:
      'Simulated Google Account security check indicates HarmLock scopes were revoked. Channel monitoring and moderation cannot continue without renewed consent.',
    impactSummary: 'All YouTube read/write scopes inactive • Channel profile frozen at last sync',
    recoveryLabel: 'Grant Consent Again',
    recoveryHint: 'Restart the simulated OAuth consent screen to restore channel permissions.',
    tone: 'red',
  },
  {
    state: 'api_error',
    buttonLabel: 'Simulate API Error',
    badgeLabel: 'API Error',
    httpCode: '503 • backendError (Simulated)',
    errorTitle: 'Simulated YouTube Data API Upstream Error',
    errorMessage:
      'The simulated YouTube Data API service returned a temporary 503 unavailability response during comment thread retrieval.',
    impactSummary: 'Current sync attempt aborted • OAuth consent remains valid',
    recoveryLabel: 'Retry Simulated Sync',
    recoveryHint: 'Test transient recovery by retrying connection verification or restoring healthy state.',
    tone: 'red',
  },
  {
    state: 'quota_exceeded',
    buttonLabel: 'Simulate Quota Exceeded',
    badgeLabel: 'Quota Exceeded',
    httpCode: '403 • quotaExceeded (Simulated)',
    errorTitle: 'Simulated Daily API Quota Exceeded',
    errorMessage:
      'Simulated YouTube Data API daily unit budget (10,000/10,000 demo units) has been reached. Comment polling is deferred until quota replenishment.',
    impactSummary: 'Polling throttled • Read cache remains visible • Moderation actions queued',
    recoveryLabel: 'Switch to Manual Sync & Restore',
    recoveryHint: 'Reduce polling cadence in Monitoring Configuration or reset simulated quota.',
    tone: 'amber',
  },
  {
    state: 'comment_access_failure',
    buttonLabel: 'Simulate Comment Access Failure',
    badgeLabel: 'Comment Access Failed',
    httpCode: '403 • commentsDisabled (Simulated)',
    errorTitle: 'Simulated Comment Thread Access Failure',
    errorMessage:
      'HarmLock could not retrieve comment threads on one or more channel videos (comments disabled, held by Studio settings, or restricted access).',
    impactSummary: 'Channel metadata accessible • Comment retrieval blocked on target threads',
    recoveryLabel: 'Verify Permissions & Retry',
    recoveryHint: 'Confirm Retrieve Comments permission and run a simulated reconnection check.',
    tone: 'red',
  },
];
