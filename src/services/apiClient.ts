/**
 * Backend API client configuration for HarmLock.
 *
 * Security notes:
 * - Never embed OAuth client secrets, API private keys, or refresh tokens in frontend code.
 * - Live backend requests authenticate via secure HTTP-only cookies and/or a short-lived
 *   JWT bearer token supplied by the F1 authentication module.
 */

export const API_CONFIG = {
  baseUrl: (import.meta.env.VITE_API_BASE_URL as string | undefined)?.trim() || '',
  enableLiveBackend: import.meta.env.VITE_ENABLE_LIVE_BACKEND === 'true',
};

export const isLiveBackendConfigured = (): boolean =>
  Boolean(API_CONFIG.enableLiveBackend && API_CONFIG.baseUrl);

type AuthTokenProvider = () => string | null | undefined;
let authTokenProvider: AuthTokenProvider | null = null;

/**
 * Allows the F1 authentication module to register a short-lived in-memory JWT token
 * provider without changing any downstream API service signatures.
 */
export function setAuthTokenProvider(provider: AuthTokenProvider | null): void {
  authTokenProvider = provider;
}

export function getAuthHeaders(): Record<string, string> {
  const token = authTokenProvider?.()?.trim();
  return token ? { Authorization: `Bearer ${token}` } : {};
}

export interface ApiResult<T> {
  ok: boolean;
  mode: 'live' | 'demo';
  status?: number;
  data?: T;
  error?: string;
}

function parseErrorBody(rawText: string, status: number): string {
  if (!rawText) {
    return `Request failed with HTTP ${status}`;
  }
  try {
    const parsed = JSON.parse(rawText) as { detail?: unknown; message?: string };
    if (typeof parsed.detail === 'string') {
      return parsed.detail;
    }
    if (Array.isArray(parsed.detail)) {
      const messages = parsed.detail
        .map((item) => {
          if (typeof item === 'string') return item;
          if (item && typeof item === 'object' && 'msg' in item) {
            return String((item as { msg: unknown }).msg);
          }
          return '';
        })
        .filter(Boolean);
      if (messages.length > 0) return messages.join('; ');
    }
    if (typeof parsed.message === 'string') {
      return parsed.message;
    }
  } catch {
    // non-JSON error body
  }
  return rawText;
}

function parseFilenameFromDisposition(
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
      ...options,
      headers: {
        'Content-Type': 'application/json',
        ...getAuthHeaders(),
        ...(options?.headers || {}),
      },
    });

    if (!response.ok) {
      const text = await response.text();
      return {
        ok: false,
        mode: 'live',
        status: response.status,
        error: parseErrorBody(text, response.status),
      };
    }

    const data = (await response.json()) as T;
    return { ok: true, mode: 'live', status: response.status, data };
  } catch (err) {
    return {
      ok: false,
      mode: 'live',
      error:
        err instanceof Error
          ? err.message
          : 'Network error communicating with HarmLock backend.',
    };
  }
}

export async function downloadReportPdf(
  reportId: number,
  userId?: number,
  fallbackReportNumber?: string
): Promise<{ ok: boolean; filename?: string; error?: string }> {
  if (!isLiveBackendConfigured()) {
    return {
      ok: false,
      error: 'Live backend is not configured.',
    };
  }

  const query = userId !== undefined ? `?user_id=${encodeURIComponent(String(userId))}` : '';

  try {
    const response = await fetch(
      `${API_CONFIG.baseUrl}/reports/${reportId}/pdf${query}`,
      {
        method: 'GET',
        credentials: 'include',
        headers: {
          ...getAuthHeaders(),
        },
      }
    );

    if (!response.ok) {
      const rawText = await response.text();
      return {
        ok: false,
        error: parseErrorBody(rawText, response.status),
      };
    }

    const blob = await response.blob();
    const defaultFilename = fallbackReportNumber
      ? `HarmLock_Report_${fallbackReportNumber}.pdf`
      : `HarmLock_Report_${reportId}.pdf`;
    const filename = parseFilenameFromDisposition(
      response.headers.get('Content-Disposition'),
      defaultFilename
    );

    const objectUrl = URL.createObjectURL(blob);
    const link = document.createElement('a');
    link.href = objectUrl;
    link.download = filename;

    document.body.appendChild(link);
    link.click();
    link.remove();

    URL.revokeObjectURL(objectUrl);

    return { ok: true, filename };
  } catch (error) {
    return {
      ok: false,
      error: error instanceof Error ? error.message : 'PDF download failed.',
    };
  }
}
