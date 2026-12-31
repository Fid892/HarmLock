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

/**
 * Resolves the API base URL for browser requests.
 *
 * In Vite dev mode, if the page is served from `localhost` while the backend
 * URL uses `127.0.0.1` (or vice versa), browsers treat those as cross-site for
 * `SameSite=Lax` HTTP-only cookies. Routing through the Vite dev proxy keeps
 * cookie auth same-origin while leaving VITE_API_BASE_URL intact.
 */
export function getEffectiveApiBaseUrl(): string {
  const configured = API_CONFIG.baseUrl.replace(/\/+$/, '');
  if (!configured) return '';

  if (import.meta.env.DEV && typeof window !== 'undefined') {
    try {
      const apiUrl = new URL(configured);
      const pageHost = window.location.hostname;
      const isLoopbackPair =
        (pageHost === 'localhost' && apiUrl.hostname === '127.0.0.1') ||
        (pageHost === '127.0.0.1' && apiUrl.hostname === 'localhost');
      if (isLoopbackPair) {
        return '';
      }
    } catch {
      // Keep configured baseUrl if it is not a full URL.
    }
  }

  return configured;
}

export function parseFilenameFromDisposition(
  disposition: string | null,
  fallbackName: string
): string {
  if (!disposition) return fallbackName;
  const utf8Match = /filename\*=UTF-8''([^;]+)/i.exec(disposition);
  if (utf8Match?.[1]) {
    try {
      return decodeURIComponent(utf8Match[1].trim().replace(/^["']|["']$/g, ''));
    } catch {
      // fall through
    }
  }
  const basicMatch = /filename="?([^";]+)"?/i.exec(disposition);
  if (basicMatch?.[1]) {
    return basicMatch[1].trim();
  }
  return fallbackName;
}

export interface ApiResult<T> {
  ok: boolean;
  mode: 'live' | 'demo';
  status?: number;
  data?: T;
  error?: string;
}

function extractErrorMessage(rawText: string, status: number): string {
  const fallback = `Request failed with HTTP ${status}.`;
  if (!rawText) return fallback;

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
        .map((item) => item?.msg?.replace(/^Value error,\s*/i, '').trim())
        .filter((msg): msg is string => Boolean(msg));
      if (messages.length > 0) return messages.join(' ');
    }
    if (typeof parsed.message === 'string' && parsed.message.trim()) {
      return parsed.message.trim();
    }
  } catch {
    // Plain-text response; return as-is below.
  }

  return rawText.trim() || fallback;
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
    const response = await fetch(`${getEffectiveApiBaseUrl()}${path}`, {
      ...options,
      credentials: 'include',
      headers: {
        'Content-Type': 'application/json',
        ...(options?.headers || {}),
      },
    });

    if (!response.ok) {
      const text = await response.text();
      let parsedData: T | undefined;
      try {
        parsedData = text ? (JSON.parse(text) as T) : undefined;
      } catch {
        parsedData = undefined;
      }
      return {
        ok: false,
        mode: 'live',
        status: response.status,
        data: parsedData,
        error: extractErrorMessage(text, response.status),
      };
    }

    const text = await response.text();
    const data = text ? (JSON.parse(text) as T) : (undefined as T);
    return { ok: true, mode: 'live', status: response.status, data };
  } catch (err) {
    const message =
      err instanceof TypeError
        ? 'Unable to reach the HarmLock backend server. Please verify the backend is running and accessible.'
        : err instanceof Error
        ? err.message
        : 'Network error communicating with HarmLock backend.';
    return {
      ok: false,
      mode: 'live',
      error: message,
    };
  }
}
