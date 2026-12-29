/**
 * Backend API client configuration for HarmLock.
 *
 * Security notes:
 * - Never embed OAuth client secrets, API private keys, or refresh tokens in frontend code.
 * - Live backend requests authenticate via secure HTTP-only cookies (credentials: 'include').
 */

export const API_CONFIG = {
  baseUrl: (import.meta.env.VITE_API_BASE_URL as string | undefined)?.trim().replace(/\/+$/, '') || '',
  enableLiveBackend: import.meta.env.VITE_ENABLE_LIVE_BACKEND === 'true',
};

export const isLiveBackendConfigured = (): boolean =>
  Boolean(API_CONFIG.enableLiveBackend && API_CONFIG.baseUrl);

export interface ApiResult<T> {
  ok: boolean;
  mode: 'live' | 'demo';
  status?: number;
  data?: T;
  error?: string;
  networkError?: boolean;
}

function extractApiErrorMessage(rawText: string, status: number): string {
  if (!rawText) {
    return `Request failed with HTTP ${status}.`;
  }

  try {
    const parsed = JSON.parse(rawText) as {
      detail?: string | Array<{ msg?: string; loc?: Array<string | number> }>;
      message?: string;
    };

    if (typeof parsed.detail === 'string' && parsed.detail.trim()) {
      return parsed.detail.trim();
    }

    if (Array.isArray(parsed.detail) && parsed.detail.length > 0) {
      const messages = parsed.detail
        .map((item) => item.msg?.replace(/^Value error,\s*/i, '') || '')
        .filter(Boolean);
      if (messages.length > 0) {
        return messages.join(' ');
      }
    }

    if (typeof parsed.message === 'string' && parsed.message.trim()) {
      return parsed.message.trim();
    }
  } catch {
    // Non-JSON response body
  }

  return rawText.trim() || `Request failed with HTTP ${status}.`;
}

export async function apiRequest<T>(
  path: string,
  options?: RequestInit
): Promise<ApiResult<T>> {
  if (!isLiveBackendConfigured()) {
    return {
      ok: false,
      mode: 'demo',
      error:
        'Live backend API is not configured. Set VITE_API_BASE_URL and VITE_ENABLE_LIVE_BACKEND=true in .env.local.',
    };
  }

  try {
    const response = await fetch(`${API_CONFIG.baseUrl}${path}`, {
      ...options,
      credentials: 'include',
      headers: {
        'Content-Type': 'application/json',
        ...(options?.headers || {}),
      },
    });

    const text = await response.text();

    if (!response.ok) {
      let data: T | undefined;
      try {
        data = text ? (JSON.parse(text) as T) : undefined;
      } catch {
        data = undefined;
      }
      return {
        ok: false,
        mode: 'live',
        status: response.status,
        data,
        error: extractApiErrorMessage(text, response.status),
      };
    }

    const data = text ? (JSON.parse(text) as T) : (undefined as T);
    return { ok: true, mode: 'live', status: response.status, data };
  } catch (err) {
    return {
      ok: false,
      mode: 'live',
      networkError: true,
      error:
        err instanceof Error && err.message && err.message !== 'Failed to fetch'
          ? err.message
          : 'Cannot reach the HarmLock backend server. Make sure the FastAPI server is running on ' +
            API_CONFIG.baseUrl +
            '.',
    };
  }
}
