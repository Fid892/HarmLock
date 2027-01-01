/**
 * Backend API client configuration for HarmLock.
 *
 * Security notes:
 * - Never embed OAuth client secrets, API private keys, or refresh tokens in frontend code.
 * - Live backend requests must authenticate via secure HTTP-only cookies or short-lived backend sessions.
 */

export const API_CONFIG = {
  baseUrl: (import.meta.env.VITE_API_BASE_URL as string | undefined)?.trim() || '',
  enableLiveBackend: import.meta.env.VITE_ENABLE_LIVE_BACKEND === 'true',
};

export const isLiveBackendConfigured = (): boolean =>
  Boolean(API_CONFIG.enableLiveBackend && API_CONFIG.baseUrl);

export interface ApiResult<T> {
  ok: boolean;
  mode: 'live' | 'demo';
  data?: T;
  error?: string;
  aborted?: boolean;
}

export async function apiRequest<T>(
  path: string,
  options?: RequestInit
): Promise<ApiResult<T>> {
  if (!isLiveBackendConfigured()) {
    return {
      ok: false,
      mode: 'demo',
      error: 'Live backend API is not configured. Running in transparent Demo Mode.',
    };
  }

  try {
    const response = await fetch(`${API_CONFIG.baseUrl}${path}`, {
      credentials: 'include',
      headers: {
        'Content-Type': 'application/json',
        ...(options?.headers || {}),
      },
      ...options,
    });

    if (!response.ok) {
      const text = await response.text();
      return {
        ok: false,
        mode: 'live',
        error: text || `Request failed with HTTP ${response.status}`,
      };
    }

    const data = (await response.json()) as T;
    return { ok: true, mode: 'live', data };
  } catch (err) {
    if (err instanceof Error && err.name === 'AbortError') {
      return {
        ok: false,
        mode: 'live',
        aborted: true,
        error: 'Request cancelled.',
      };
    }
    return {
      ok: false,
      mode: 'live',
      error: err instanceof Error ? err.message : 'Network error communicating with HarmLock backend.',
    };
  }
}
