import {
  MOCK_GOOGLE_ACCOUNTS,
  MOCK_YOUTUBE_CHANNELS,
  type MockGoogleAccount,
  type MockPermissionConfig,
  type MockYouTubeChannelOption,
} from '../data/youtubeOAuthMock';

export interface DemoOAuthSessionMeta {
  selectedAccountId: string;
  selectedAccountName: string;
  selectedAccountEmail: string;
  permissions: MockPermissionConfig;
  mockQuotaUsed: number;
}

const DEMO_META_STORAGE_KEY = 'harmlock-youtube-oauth-demo-meta-v1';

export const DEFAULT_DEMO_OAUTH_META: DemoOAuthSessionMeta = {
  selectedAccountId: MOCK_GOOGLE_ACCOUNTS[0].id,
  selectedAccountName: MOCK_GOOGLE_ACCOUNTS[0].name,
  selectedAccountEmail: MOCK_GOOGLE_ACCOUNTS[0].email,
  permissions: {
    readChannelInfo: true,
    retrieveComments: true,
    optionalModeration: true,
  },
  mockQuotaUsed: 42,
};

export function loadDemoOAuthMeta(): DemoOAuthSessionMeta {
  try {
    const raw = localStorage.getItem(DEMO_META_STORAGE_KEY);
    if (!raw) return DEFAULT_DEMO_OAUTH_META;
    const parsed = JSON.parse(raw) as Partial<DemoOAuthSessionMeta>;
    return {
      ...DEFAULT_DEMO_OAUTH_META,
      ...parsed,
      permissions: {
        ...DEFAULT_DEMO_OAUTH_META.permissions,
        ...(parsed.permissions || {}),
        readChannelInfo: true,
        retrieveComments: true,
      },
    };
  } catch {
    return DEFAULT_DEMO_OAUTH_META;
  }
}

export function saveDemoOAuthMeta(meta: DemoOAuthSessionMeta): void {
  try {
    localStorage.setItem(DEMO_META_STORAGE_KEY, JSON.stringify(meta));
  } catch {
    // ignore storage limits
  }
}

export function clearDemoOAuthMeta(): void {
  try {
    localStorage.removeItem(DEMO_META_STORAGE_KEY);
  } catch {
    // ignore
  }
}

/**
 * Isolated mock provider functions designed to be replaced with backend API calls later.
 */
export async function fetchMockGoogleAccounts(): Promise<MockGoogleAccount[]> {
  await new Promise((r) => window.setTimeout(r, 150));
  return MOCK_GOOGLE_ACCOUNTS;
}

export async function fetchMockChannelsForSession(): Promise<MockYouTubeChannelOption[]> {
  await new Promise((r) => window.setTimeout(r, 180));
  return MOCK_YOUTUBE_CHANNELS;
}

export async function simulateVerificationDelay(ms = 420): Promise<void> {
  await new Promise((r) => window.setTimeout(r, ms));
}
