import { apiRequest, isLiveBackendConfigured } from './apiClient';
import type { ConnectedYouTubeChannel, VideoCommentItem } from '../types/harmlock';

export interface YouTubeOAuthStartResponse {
  authorizationUrl: string;
  state: string;
}

export interface ModerationActionResult {
  success: boolean;
  mode: 'live' | 'demo';
  outcome: 'Removed' | 'Held for Review' | 'Flagged' | 'Unavailable' | 'Failed';
  message: string;
}

export const REQUIRED_YOUTUBE_SCOPES = [
  {
    scope: 'https://www.googleapis.com/auth/youtube.readonly',
    label: 'Read Channel & Video Metadata',
    reason: 'Allows HarmLock to list your channel profile, uploaded videos, and public/channel comments for analysis.',
    required: true,
  },
  {
    scope: 'https://www.googleapis.com/auth/youtube.force-ssl',
    label: 'Comment Moderation (Optional Write Scope)',
    reason: 'Required only if you trigger explicit moderation actions (hold for review or remove harmful comments) on your own videos.',
    required: false,
  },
];

/**
 * Initiates official Google OAuth 2.0 flow via the HarmLock backend.
 * The frontend never holds client_secret or raw Google OAuth access/refresh tokens.
 */
export async function startYouTubeOAuthFlow(): Promise<{
  mode: 'live' | 'demo';
  authorizationUrl?: string;
  error?: string;
}> {
  if (!isLiveBackendConfigured()) {
    return {
      mode: 'demo',
    };
  }

  const res = await apiRequest<YouTubeOAuthStartResponse>('/api/auth/youtube/authorize', {
    method: 'POST',
  });

  if (!res.ok || !res.data?.authorizationUrl) {
    return {
      mode: 'live',
      error: res.error || 'Could not initialize Google OAuth 2.0 session with backend.',
    };
  }

  return {
    mode: 'live',
    authorizationUrl: res.data.authorizationUrl,
  };
}

/**
 * Revokes channel authorization via backend token revocation endpoint.
 */
export async function revokeYouTubeConnection(): Promise<{ ok: boolean; mode: 'live' | 'demo'; error?: string }> {
  if (!isLiveBackendConfigured()) {
    return { ok: true, mode: 'demo' };
  }
  const res = await apiRequest('/api/auth/youtube/disconnect', { method: 'POST' });
  return { ok: res.ok, mode: 'live', error: res.error };
}

/**
 * Executes a safeguarded creator moderation action only when channel connection
 * is healthy and the required write scope is authorized.
 */
export async function executeCommentModerationAction(
  channel: ConnectedYouTubeChannel,
  comment: VideoCommentItem,
  action: 'remove' | 'hold' | 'flag'
): Promise<ModerationActionResult> {
  if (channel.connectionState === 'disconnected') {
    return {
      success: false,
      mode: isLiveBackendConfigured() ? 'live' : 'demo',
      outcome: 'Unavailable',
      message: 'Action unavailable: No YouTube channel is currently connected.',
    };
  }

  if (channel.connectionState === 'token_expired') {
    return {
      success: false,
      mode: isLiveBackendConfigured() ? 'live' : 'demo',
      outcome: 'Failed',
      message: 'OAuth token expired. Please re-authorize your YouTube channel before moderating comments.',
    };
  }

  if (channel.connectionState === 'permission_revoked') {
    return {
      success: false,
      mode: isLiveBackendConfigured() ? 'live' : 'demo',
      outcome: 'Unavailable',
      message: 'Channel permissions were revoked in Google Account settings. Re-authorization is required.',
    };
  }

  if (channel.connectionState === 'api_error') {
    return {
      success: false,
      mode: isLiveBackendConfigured() ? 'live' : 'demo',
      outcome: 'Failed',
      message: 'YouTube Data API returned an error. Moderation action was not applied.',
    };
  }

  if (channel.connectionState === 'quota_exceeded') {
    return {
      success: false,
      mode: isLiveBackendConfigured() ? 'live' : 'demo',
      outcome: 'Unavailable',
      message: 'Simulated daily YouTube Data API quota exceeded. Moderation requests are paused until quota resets.',
    };
  }

  if (channel.connectionState === 'comment_access_failure') {
    return {
      success: false,
      mode: isLiveBackendConfigured() ? 'live' : 'demo',
      outcome: 'Failed',
      message: 'Unable to access target comment thread (comment permissions or thread visibility restricted).',
    };
  }

  if ((action === 'remove' || action === 'hold') && !channel.hasModerationWriteScope) {
    return {
      success: false,
      mode: isLiveBackendConfigured() ? 'live' : 'demo',
      outcome: 'Unavailable',
      message:
        'Action unavailable: Current OAuth session only has read-only scope (youtube.readonly). Grant youtube.force-ssl in Channel Settings to enable moderation.',
    };
  }

  if (isLiveBackendConfigured()) {
    const res = await apiRequest<{ message: string }>('/api/youtube/comments/moderate', {
      method: 'POST',
      body: JSON.stringify({
        channelId: channel.channelId,
        commentId: comment.id,
        action,
      }),
    });
    if (!res.ok) {
      return {
        success: false,
        mode: 'live',
        outcome: 'Failed',
        message: res.error || 'Moderation request failed on backend.',
      };
    }
    return {
      success: true,
      mode: 'live',
      outcome: action === 'remove' ? 'Removed' : action === 'hold' ? 'Held for Review' : 'Flagged',
      message: res.data?.message || 'Moderation action completed via YouTube Data API.',
    };
  }

  // Transparent Demo Simulation response
  if (action === 'remove') {
    return {
      success: true,
      mode: 'demo',
      outcome: 'Removed',
      message: `Demo simulation: Comment by ${comment.authorHandle} marked as removed (no live YouTube API call made).`,
    };
  }
  if (action === 'hold') {
    return {
      success: true,
      mode: 'demo',
      outcome: 'Held for Review',
      message: `Demo simulation: Comment by ${comment.authorHandle} moved to Held for Review.`,
    };
  }
  return {
    success: true,
    mode: 'demo',
    outcome: 'Flagged',
    message: `Demo simulation: Comment by ${comment.authorHandle} flagged for internal audit.`,
  };
}
