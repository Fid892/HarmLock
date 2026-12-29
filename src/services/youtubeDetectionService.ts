import { apiRequest, type ApiResult } from './apiClient';
import type { MonitoringMode, SeverityLevel } from '../types/harmlock';

export interface YouTubeDetectRequest {
  person_name?: string;
  channel_name?: string;
  keyword?: string;
  monitoring_mode?: MonitoringMode;
  from_date?: string;
  max_videos?: number;
  max_comments_per_video?: number;
  max_pages_per_video?: number;
  comment_order?: 'relevance' | 'time';
  max_total_comment_pages?: number;
  max_estimated_quota_units?: number;
  search_order?: 'relevance' | 'date';
  include_video_comment_counts?: boolean;
  include_replies?: boolean;
  max_replies_per_parent?: number;
  max_reply_pages_per_parent?: number;
  max_total_reply_pages?: number;
  classify_comments?: boolean;
  exclude_irrelevant?: boolean;
}

export interface YouTubeChannelOption {
  channelId: string;
  title: string;
  handle?: string;
  description?: string;
  thumbnailUrl?: string;
  url: string;
}

export interface VideoMetadataMatch {
  matchLevel: 'strong' | 'weak' | 'uncertain' | 'not_applicable';
  personMatchedIn?: string[];
  matchedPersonTerms?: string[];
  missingPersonTerms?: string[];
  matchedKeywordTerms?: string[];
  missingKeywordTerms?: string[];
  keywordMatchedIn?: string[];
  isRelevant?: boolean;
  disclaimer?: string;
}

export interface YouTubeSearchErrorInfo {
  stage?: string;
  category?: string;
  statusCode?: number | null;
  reason?: string;
  message?: string;
}

export interface YouTubeSearchSummary {
  rawCandidatesCount?: number;
  excludedWrongChannelCount?: number;
  excludedBeforeDateCount?: number;
  excludedIrrelevantCount?: number;
  relevanceFilterEnabled?: boolean;
  videosFound?: number;
  uniqueVideos?: number;
  totalCommentsFetched?: number;
  estimatedQuotaUsed?: number;
  quotaExhausted?: boolean;
  rateLimited?: boolean;
  [key: string]: unknown;
}

export interface DetectedYouTubeComment {
  videoId: string;
  commentId: string;
  authorName?: string;
  authorChannelId?: string;
  commentText: string;
  publishedAt?: string;
  updatedAt?: string;
  likeCount?: number;
  replyCount?: number;
  parentId?: string;
  youtubeCommentUrl?: string;
  predictedSeverity?: SeverityLevel | null;
  confidence?: number | null;
  probabilities?: Record<SeverityLevel, number> | null;
  mlClassificationStatus?: string;
  mlError?: string | null;
}

export interface VideoSeveritySummary {
  totalCommentsEvaluated: number;
  topLevelCommentsEvaluated: number;
  repliesEvaluated: number;
  classifiedCount: number;
  skippedEmptyCount: number;
  failedCount: number;
  unavailableCount: number;
  pendingCount: number;
  counts: Record<SeverityLevel, number>;
  harmfulCount: number;
  highestSeverity: SeverityLevel | null;
}

export interface DetectedYouTubeVideo {
  videoId: string;
  title: string;
  description?: string;
  channelId?: string;
  channelName: string;
  publishedAt: string;
  youtubeUrl: string;
  thumbnailUrl?: string;
  commentStatus?: string;
  fetchedCommentCount: number;
  totalVideoComments?: number | null;
  partial?: boolean;
  hasMoreComments?: boolean;
  message?: string | null;
  error?: { message?: string } | string | null;
  comments: DetectedYouTubeComment[];
  replies?: DetectedYouTubeComment[];
  severitySummary?: VideoSeveritySummary;
  harmfulCommentCount: number;
  highestSeverity: SeverityLevel | null;
  mlClassificationStatus?: string;
  metadataMatch?: VideoMetadataMatch | string;
}

export interface YouTubeDetectResponse {
  status: string;
  failureStage?: string | null;
  message?: string | null;
  selectedChannel?: YouTubeChannelOption | null;
  channelOptions?: YouTubeChannelOption[];
  requiresChannelConfirmation?: boolean;
  relevanceFilterEnabled?: boolean;
  relevancePolicy?: string | null;
  error?: YouTubeSearchErrorInfo | null;
  videos: DetectedYouTubeVideo[];
  severitySummary?: VideoSeveritySummary;
  mlClassificationStatus?: string;
  mlError?: string | null;
  summary?: YouTubeSearchSummary;
}

const SEVERITY_PRIORITY: Record<SeverityLevel, number> = {
  Severe: 4,
  Moderate: 3,
  Low: 2,
  Neither: 1,
};

export function sortVideosBySeverity(videos: DetectedYouTubeVideo[]): DetectedYouTubeVideo[] {
  return [...videos].sort((a, b) => {
    const rankA = a.highestSeverity ? SEVERITY_PRIORITY[a.highestSeverity] : 0;
    const rankB = b.highestSeverity ? SEVERITY_PRIORITY[b.highestSeverity] : 0;
    if (rankB !== rankA) return rankB - rankA;
    if ((b.harmfulCommentCount || 0) !== (a.harmfulCommentCount || 0)) {
      return (b.harmfulCommentCount || 0) - (a.harmfulCommentCount || 0);
    }
    return (b.fetchedCommentCount || 0) - (a.fetchedCommentCount || 0);
  });
}

export function getFriendlyYouTubeError(
  payload?: YouTubeDetectResponse | null,
  fallbackError?: string
): { title: string; description: string } {
  const err = payload?.error;
  const category = (err?.category || '').toLowerCase();
  const reason = (err?.reason || '').toLowerCase();
  const status = payload?.status || '';
  const rawMessage = (err?.message || payload?.message || fallbackError || '').trim();
  const lower = rawMessage.toLowerCase();

  if (
    status === 'quota_exceeded' ||
    category === 'quota_exhausted' ||
    reason === 'quotaexceeded' ||
    reason === 'dailylimitexceeded' ||
    lower.includes('quota exceeded') ||
    lower.includes('daily limit exceeded')
  ) {
    return {
      title: 'YouTube API Quota Exhausted',
      description:
        rawMessage ||
        'YouTube Data API daily quota has been exhausted. Please wait for the quota reset and try again.',
    };
  }

  if (
    status === 'rate_limited' ||
    category === 'rate_limited' ||
    reason === 'ratelimitexceeded' ||
    reason === 'userratelimitexceeded' ||
    lower.includes('rate limit')
  ) {
    return {
      title: 'YouTube API Rate Limit Reached',
      description:
        rawMessage ||
        'Too many requests were sent to the YouTube API. Please wait a moment and try again.',
    };
  }

  if (
    category === 'auth_error' ||
    reason === 'keyinvalid' ||
    reason === 'keyexpired' ||
    reason === 'accessnotconfigured' ||
    reason === 'iprefererblocked' ||
    reason === 'autherror' ||
    lower.includes('api key not valid') ||
    lower.includes('youtube_api_key is not configured') ||
    lower.includes('authorization failed')
  ) {
    return {
      title: 'YouTube API Key or Authorization Error',
      description:
        rawMessage ||
        'The backend YouTube API key is missing, invalid, expired, or restricted. Check YOUTUBE_API_KEY configuration on the server.',
    };
  }

  if (
    category === 'network_error' ||
    category === 'timeout' ||
    lower.includes('timed out') ||
    lower.includes('network error') ||
    lower.includes('unable to reach the harmlock backend')
  ) {
    return {
      title: 'Network or Timeout Error',
      description:
        rawMessage ||
        'Unable to reach the YouTube API or HarmLock backend server. Check your connection and try again.',
    };
  }

  if (status === 'channel_not_found') {
    return {
      title: 'YouTube Channel Not Found',
      description:
        rawMessage ||
        'No accessible YouTube channel matched your input. Verify the channel name, @handle, or UC... channel ID.',
    };
  }

  return {
    title: 'YouTube Search Failed',
    description:
      rawMessage ||
      'Unable to complete the YouTube search due to an API or server error. Please try again later.',
  };
}

export async function runYouTubeDetection(
  payload: YouTubeDetectRequest
): Promise<ApiResult<YouTubeDetectResponse>> {
  return apiRequest<YouTubeDetectResponse>('/api/youtube/detect', {
    method: 'POST',
    body: JSON.stringify({
      classify_comments: true,
      include_video_comment_counts: true,
      exclude_irrelevant: true,
      ...payload,
    }),
  });
}
