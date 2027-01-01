import { apiRequest } from './apiClient';
import type { ApiResult } from './apiClient';
import type { MonitoringMode } from '../types/harmlock';

export interface LiveSearchRequest {
  person_name: string;
  channel_name: string;
  keyword: string;
  monitoring_mode: MonitoringMode;
  from_date: string;
  search_order?: 'relevance' | 'date';
  comment_order?: 'relevance' | 'time';
  max_videos?: number;
  max_comments_per_video?: number;
  max_pages_per_video?: number;
  max_total_comment_pages?: number;
  max_estimated_quota_units?: number;
  include_video_comment_counts?: boolean;
  include_replies?: boolean;
}

export type LiveSeverity =
  | 'Neither'
  | 'Low'
  | 'Moderate'
  | 'Severe'
  | 'Unclassified';

export type LiveClassificationStatus =
  | 'pending'
  | 'completed'
  | 'partial'
  | 'unavailable'
  | 'no_comments';

export interface LiveClassificationSummary {
  totalItems: number;
  classifiedItems: number;
  unclassifiedItems: number;
  modelUnavailable: boolean;
}

export interface LiveYouTubeComment {
  videoId: string;
  commentId: string;
  authorName: string | null;
  authorChannelId?: string | null;
  commentText: string;
  publishedAt: string | null;
  updatedAt?: string | null;
  likeCount?: number | null;
  replyCount?: number | null;
  parentCommentId?: string | null;
  youtubeCommentUrl: string;
  severity?: LiveSeverity;
  confidence?: number | null;
  probabilities?: Record<Exclude<LiveSeverity, 'Unclassified'>, number> | null;
  classificationStatus?: 'classified' | 'unclassified';
}

export interface LiveMetadataMatch {
  matchLevel: 'strong' | 'weak' | 'uncertain' | 'not_applicable';
  personMatchedIn?: string[];
  matchedPersonTerms?: string[];
  missingPersonTerms?: string[];
  matchedKeywordTerms?: string[];
  disclaimer?: string;
}

export interface LiveYouTubeVideo {
  videoId: string;
  title: string;
  description?: string;
  channelId: string;
  channelName: string;
  publishedAt: string | null;
  youtubeUrl: string;
  thumbnailUrl?: string | null;
  commentStatus: string;
  fetchedCommentCount: number;
  totalVideoComments: number | null;
  hasMoreComments?: boolean;
  allTopLevelCommentsRetrieved?: boolean;
  partial?: boolean;
  isComplete?: boolean;
  mlClassificationStatus?: string;
  severityCounts?: Record<LiveSeverity, number>;
  classifiedCommentCount?: number;
  harmfulCommentCount?: number;
  comments: LiveYouTubeComment[];
  replies?: LiveYouTubeComment[];
  metadataMatch?: LiveMetadataMatch;
}

export interface LiveSearchSummary {
  videosFound: number;
  videosProcessed: number;
  totalCommentsFetched: number;
  totalRepliesFetched?: number;
  estimatedQuotaUsed: number;
  quotaExhausted: boolean;
  rateLimited: boolean;
}

export interface LiveChannelOption {
  channelId: string;
  channelName?: string;
  title?: string;
  handle?: string | null;
  description?: string | null;
  thumbnailUrl?: string | null;
  url?: string | null;
}

export interface LiveSearchResult {
  status: string;
  summary: LiveSearchSummary;
  videos: LiveYouTubeVideo[];
  channelOptions?: LiveChannelOption[];
  executionCompleted: boolean;
  allCommentsRetrieved?: boolean;
  allTopLevelCommentsRetrieved?: boolean;
  retrievalScope?: 'top_level_comments' | 'top_level_comments_and_replies';
  repliesRetrieved?: boolean;
  allRepliesRetrieved?: boolean | null;
  partial: boolean;
  truncated: boolean;
  isComplete: boolean;
  mlClassificationStatus?: string;
  classificationSummary?: LiveClassificationSummary;
  message?: string;
  error?: unknown;
}

export interface LiveSearchResponse {
  notificationStatus?: 'ok' | 'failed' | 'skipped';
  notificationsCreated?: number;
  searchId: number;
  cacheHit: boolean;
  result: LiveSearchResult;
}

export async function searchYouTube(
  request: LiveSearchRequest,
  signal?: AbortSignal,
): Promise<ApiResult<LiveSearchResponse>> {
  return apiRequest<LiveSearchResponse>(
    '/api/search/youtube',
    {
      method: 'POST',
      body: JSON.stringify(request),
      signal,
    },
  );
}
