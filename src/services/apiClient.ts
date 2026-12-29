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
    return {
      ok: false,
      mode: 'live',
      error: err instanceof Error ? err.message : 'Network error communicating with HarmLock backend.',
    };
  }
}

export async function downloadReportPdf(
  reportId: number
): Promise<{ ok: boolean; error?: string }> {
  if (!isLiveBackendConfigured()) {
    return {
      ok: false,
      error: 'Live backend is not configured.',
    };
  }

  try {
    const response = await fetch(
      `${API_CONFIG.baseUrl}/reports/${reportId}/pdf`,
      {
        method: 'GET',
        credentials: 'include',
      }
    );

    if (!response.ok) {
      return {
        ok: false,
        error: await response.text(),
      };
    }

    const blob = await response.blob();
    const objectUrl = URL.createObjectURL(blob);
    const link = document.createElement('a');

    link.href = objectUrl;
    link.download = `HarmLock_Report_${reportId}.pdf`;

    document.body.appendChild(link);
    link.click();
    link.remove();

    URL.revokeObjectURL(objectUrl);

    return { ok: true };
  } catch (error) {
    return {
      ok: false,
      error:
        error instanceof Error
          ? error.message
          : 'PDF download failed.',
    };
  }
}
