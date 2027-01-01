import React, { useEffect, useMemo, useRef, useState } from 'react';
import {
  AlertTriangle,
  BookmarkPlus,
  ExternalLink,
  FileText,
  MoreVertical,
  Search,
  Tag,
  Tv,
  User,
} from 'lucide-react';
import { SeverityBadge } from '../../components/ui/Badges';
import {
  EmptyState,
  ErrorState,
  LoadingSkeleton,
  PageHeader,
} from '../../components/ui/Primitives';
import { VideoThumbnail } from '../../components/VideoThumbnail';
import { useHarmLock } from '../../context/HarmLockContext';
import type { MonitoringMode, SeverityLevel } from '../../types/harmlock';

import { isLiveBackendConfigured } from '../../services/apiClient';
import { searchYouTube } from '../../services/searchService';
import { saveMonitoring } from '../../services/monitoringService';
import type { LiveSearchResponse } from '../../services/searchService';


function getFriendlySearchError(error?: string): string {
  const message = (error ?? '').toLowerCase();

  if (
    message.includes('not authenticated') ||
    message.includes('session expired') ||
    message.includes('invalid session') ||
    message.includes('http 401')
  ) {
    return 'Your session is missing or has expired. Please sign in again.';
  }

  if (message.includes('quota')) {
    return 'YouTube API quota has been reached. Please try again after the quota resets.';
  }

  if (
    message.includes('rate limit') ||
    message.includes('ratelimit') ||
    message.includes('http 429')
  ) {
    return 'Too many requests. Please wait before searching again.';
  }

  if (
    message.includes('failed to fetch') ||
    message.includes('network') ||
    message.includes('load failed')
  ) {
    return 'Unable to connect to HarmLock. Check your connection and try again.';
  }

  if (
    message.includes('not configured') ||
    message.includes('http 503')
  ) {
    return 'The search service is currently unavailable. Please contact the administrator.';
  }

  if (
    message.includes('invalid') ||
    message.includes('http 422')
  ) {
    return 'Please check your search inputs and selected date.';
  }

  if (
    message.includes('forbidden') ||
    message.includes('http 403')
  ) {
    return 'You do not have permission to complete this request.';
  }

  return 'Unable to complete the YouTube search. Please try again later.';
}


function getCommentStatusMessage(status?: string): string {
  const normalized = (status ?? '')
    .toLowerCase()
    .replace(/[^a-z0-9]/g, '');

  switch (normalized) {
    case 'ok':
    case 'success':
    case 'completed':
      return 'Retrieval completed within the requested scope.';
    case 'commentsdisabled':
    case 'disabled':
      return 'Comments are disabled for this video.';
    case 'nocomments':
    case 'empty':
      return 'No comments were returned.';
    case 'quotaexceeded':
      return 'YouTube API quota was reached.';
    case 'ratelimited':
      return 'YouTube temporarily limited requests.';
    case 'partial':
      return 'Only some requested comments were retrieved.';
    case 'failed':
    case 'error':
      return 'Comment retrieval failed.';
    default:
      return status
        ? status.replace(/_/g, ' ')
        : 'Retrieval status unavailable.';
  }
}

function getSearchStatusMessage(status?: string): string {
  switch (status) {
    case 'ok':
      return 'Search completed successfully';
    case 'partial':
      return 'Search completed with partial results';
    case 'ambiguous_channel':
      return 'Please select a matching channel';
    case 'channel_confirmation_required':
      return 'Please confirm the channel';
    case 'channel_not_found':
      return 'No matching channel found';
    case 'quota_exceeded':
      return 'YouTube API quota reached';
    case 'rate_limited':
      return 'Too many requests. Please wait.';
    case 'search_failed':
      return 'Unable to complete search';
    default:
      return 'Search status unavailable';
  }
}

const SEVERITY_ORDER: Record<SeverityLevel, number> = {
  Severe: 4,
  Moderate: 3,
  Low: 2,
  Neither: 1,
};

function getMetadataMatchBadge(level?: string): { label: string; className: string } | null {
  switch (level) {
    case 'strong':
      return {
        label: 'Strong Metadata Match',
        className: 'bg-emerald-500/15 text-emerald-700 dark:text-emerald-300 border-emerald-500/30',
      };
    case 'weak':
      return {
        label: 'Weak / Partial Metadata Match',
        className: 'bg-amber-500/15 text-amber-700 dark:text-amber-300 border-amber-500/30',
      };
    case 'uncertain':
      return {
        label: 'Uncertain Metadata Match',
        className: 'bg-slate-500/15 text-slate-700 dark:text-slate-300 border-slate-500/30',
      };
    default:
      return null;
  }
}

export const SearchDetectPage: React.FC = () => {
  const { videos, profile, openEvidenceModalForVideo, addMonitoredIncident } = useHarmLock();

  const liveMode = isLiveBackendConfigured();
  const [liveResponse, setLiveResponse] =
    useState<LiveSearchResponse | null>(null);

  const [personName, setPersonName] = useState('');
  const [channelName, setChannelName] = useState('');
  const [keyword, setKeyword] = useState(liveMode ? '' : 'Early Money');
  const [monitoringMode, setMonitoringMode] = useState<MonitoringMode>('from-date');
  const [fromDate, setFromDate] = useState('2026-10-01');
  const [searchOrder, setSearchOrder] = useState<'relevance' | 'date'>('relevance');
  const [commentOrder, setCommentOrder] = useState<'relevance' | 'time'>('relevance');

  const [includeReplies, setIncludeReplies] = useState(false);

  const [validationError, setValidationError] = useState('');
  const [loading, setLoading] = useState(false);
  const [cancelNotice, setCancelNotice] = useState('');
  const [savingMonitoring, setSavingMonitoring] = useState(false);
  const abortControllerRef = useRef<AbortController | null>(null);
  const searchEpochRef = useRef(0);
  const monitoringEpochRef = useRef(0);
  const monitoringBusyRef = useRef(false);
  const userId = profile.id ?? null;

  useEffect(() => {
    if (liveMode) {
      setLiveResponse(null);
      setHasSearched(false);
      setLoading(false);
      setSavingMonitoring(false);
      setMonitoringFeedback(null);
      setSimulatedError(null);
      setValidationError('');
      setCancelNotice('');
      setPersonName('');
      setChannelName('');
      setKeyword('');
      setIncludeReplies(false);
      monitoringBusyRef.current = false;
    }

    return () => {
      searchEpochRef.current += 1;
      monitoringEpochRef.current += 1;
      monitoringBusyRef.current = false;
      abortControllerRef.current?.abort();
      abortControllerRef.current = null;
    };
  }, [userId, liveMode]);

  const handleCancelSearch = () => {
    if (!loading) return;
    searchEpochRef.current += 1;
    abortControllerRef.current?.abort();
    abortControllerRef.current = null;
    setLoading(false);
    setSimulatedError(null);
    setCancelNotice(
      'Search cancelled in your browser. Any request already running on the backend may still finish and consume YouTube API quota.'
    );
  };
  const [monitoringFeedback, setMonitoringFeedback] = useState<{
    searchId: number;
    message: string;
    error: boolean;
  } | null>(null);

  const canSaveMonitoring =
    liveResponse !== null &&
    (
      liveResponse.result.status === 'ok' ||
      (
        liveResponse.result.status === 'partial' &&
        liveResponse.result.videos.length > 0
      )
    );

  const handleSaveMonitoring = async () => {
    if (
      !liveResponse || !canSaveMonitoring ||
      savingMonitoring || loading || monitoringBusyRef.current
    ) {
      return;
    }

    const searchId = liveResponse.searchId;
    const monitoringEpoch = monitoringEpochRef.current;
    monitoringBusyRef.current = true;
    setSavingMonitoring(true);
    setMonitoringFeedback(null);

    try {
      const response = await saveMonitoring(searchId);

      if (monitoringEpochRef.current !== monitoringEpoch) return;

      if (!response.ok || !response.data) {
        setMonitoringFeedback({
          searchId,
          message: getFriendlySearchError(response.error),
          error: true,
        });
        return;
      }

      setMonitoringFeedback({
        searchId,
        message:
          (response.data.alreadySaved
            ? 'This search is already saved.'
            : 'Search saved successfully.') +
          ' Automatic monitoring is not enabled yet.',
        error: false,
      });
    } catch {
      if (monitoringEpochRef.current !== monitoringEpoch) return;

      setMonitoringFeedback({
        searchId,
        message: 'Unable to save monitoring. Please try again.',
        error: true,
      });
    } finally {
      if (monitoringEpochRef.current === monitoringEpoch) {
        monitoringBusyRef.current = false;
        setSavingMonitoring(false);
      }
    }
  };
  const [simulatedError, setSimulatedError] = useState<string | null>(null);
  const [hasSearched, setHasSearched] = useState(!liveMode);
  const [appliedFilter, setAppliedFilter] = useState({
    personName: '',
    channelName: '',
    keyword: 'Early Money',
    monitoringMode: 'from-date' as MonitoringMode,
    fromDate: '2026-10-01',
  });
  const [menuId, setMenuId] = useState<string | null>(null);

  const publicVideos = useMemo(() => videos.filter((v) => !v.isOwnChannel), [videos]);

  // Display most serious & relevant cyberbullying videos first
  const filteredResults = useMemo(() => {
    if (liveMode || !hasSearched) return [];
    const p = appliedFilter.personName.trim().toLowerCase();
    const ch = appliedFilter.channelName.trim().toLowerCase();
    const kw = appliedFilter.keyword.trim().toLowerCase();

    return publicVideos
      .filter((v) => {
        const personMatch =
          !p ||
          v.persons.some((x) => x.toLowerCase().includes(p)) ||
          v.title.toLowerCase().includes(p);
        const channelMatch =
          !ch ||
          v.channelName.toLowerCase().includes(ch) ||
          v.channelHandle.toLowerCase().includes(ch);
        const kwMatch =
          !kw ||
          v.title.toLowerCase().includes(kw) ||
          v.keywords.some((k) => k.toLowerCase().includes(kw));

        const dateMatch =
          appliedFilter.monitoringMode === 'daily' ||
          !appliedFilter.fromDate ||
          v.publishedIso >= appliedFilter.fromDate;

        return personMatch && channelMatch && kwMatch && dateMatch;
      })
      .sort((a, b) => {
        const sevDiff = SEVERITY_ORDER[b.severity] - SEVERITY_ORDER[a.severity];
        if (sevDiff !== 0) return sevDiff;
        if (a.priorityRankOrder !== b.priorityRankOrder) {
          return a.priorityRankOrder - b.priorityRankOrder;
        }
        return b.harmfulComments - a.harmfulComments;
      });
  }, [appliedFilter, hasSearched, publicVideos, liveMode]);

  const handleSearch = async (e?: React.FormEvent) => {
    e?.preventDefault();
    if (loading) return;
    setValidationError('');
    setSimulatedError(null);

    if (!personName.trim() && !channelName.trim() && !keyword.trim()) {
      setValidationError(
        'Please enter at least a person name, channel name, or issue/keyword to search.'
      );
      return;
    }

    if (liveMode) {
      if (monitoringMode === 'from-date' && !fromDate) {
        setValidationError('Please select a starting date.');
        return;
      }

      abortControllerRef.current?.abort();
      const controller = new AbortController();
      abortControllerRef.current = controller;
      const epoch = searchEpochRef.current + 1;
      searchEpochRef.current = epoch;

      setLoading(true);
      setCancelNotice('');
      setMonitoringFeedback(null);

      try {
        const response = await searchYouTube(
          {
            person_name: personName.trim(),
            channel_name: channelName.trim(),
            keyword: keyword.trim(),
            monitoring_mode: monitoringMode,
            from_date: monitoringMode === 'from-date' ? fromDate : '',
            search_order: searchOrder,
            comment_order: commentOrder,
            max_videos: 3,
            max_comments_per_video: 10,
            max_pages_per_video: 1,
            max_total_comment_pages: 5,
            max_estimated_quota_units: 250,
            include_video_comment_counts: true,
            include_replies: includeReplies,
          },
          controller.signal,
        );

        if (searchEpochRef.current !== epoch) {
          return;
        }

        if (response.aborted) {
          setCancelNotice(
            'Search cancelled in your browser. Any request already running on the backend may still finish and consume YouTube API quota.'
          );
          return;
        }

        if (!response.ok || !response.data) {
          setSimulatedError(
            getFriendlySearchError(response.error)
          );
          return;
        }

        setLiveResponse(response.data);
        setHasSearched(true);
      } catch {
        if (searchEpochRef.current === epoch && !controller.signal.aborted) {
          setSimulatedError('Unable to complete live YouTube search.');
        }
      } finally {
        if (searchEpochRef.current === epoch) {
          abortControllerRef.current = null;
          setLoading(false);
        }
      }

      return;
    }

    setLoading(true);
    window.setTimeout(() => {
      setAppliedFilter({
        personName,
        channelName,
        keyword,
        monitoringMode,
        fromDate,
      });
      setHasSearched(true);
      setLoading(false);
    }, 280);
  };

  const handleReset = () => {
    if (loading || savingMonitoring) return;
    setCancelNotice('');
    setMonitoringFeedback(null);
    setLiveResponse(null);
    setIncludeReplies(false);
    setPersonName('');
    setChannelName('');
    setKeyword('');
    setValidationError('');
    setSimulatedError(null);
    setAppliedFilter({
      personName: '',
      channelName: '',
      keyword: '',
      monitoringMode,
      fromDate,
    });
    setHasSearched(false);
  };

  return (
    <div className="space-y-6 hl-animate-in">
      <PageHeader
        title="Search & Detect"
        description="Search public YouTube videos by person, channel, or keyword — sorted with the most serious detections first."
      />

      {/* Search Form */}
      <section className="hl-card p-5 space-y-4">
        <div className="flex flex-wrap items-center justify-between gap-2">
          <h2 className="text-sm font-bold text-[var(--hl-text)]">
            Search for a Person / Issue / Keyword
          </h2>
          {!liveMode && (
            <button
              type="button"
              onClick={() =>
                setSimulatedError((prev) =>
                  prev
                    ? null
                    : 'YouTube Data API search quota temporarily unavailable (Demo error state test).'
                )
              }
              className="text-[11px] font-medium text-[var(--hl-text-secondary)] hover:text-[var(--hl-text)] cursor-pointer"
            >
              {simulatedError ? 'Clear Error State' : 'Test Error State'}
            </button>
          )}
        </div>

        <form onSubmit={handleSearch} className="space-y-4">
          <div className="grid grid-cols-1 md:grid-cols-3 gap-3">
            <div>
              <label
                htmlFor="sd-person"
                className="block text-xs font-semibold text-[var(--hl-text-secondary)] mb-1"
              >
                Person Name
              </label>
              <div className="relative">
                <User className="w-4 h-4 text-[var(--hl-text-muted)] absolute left-3 top-1/2 -translate-y-1/2 pointer-events-none" />
                <input
                  id="sd-person"
                  type="text"
                  value={personName}
                  onChange={(e) => {
                    setPersonName(e.target.value);
                    setValidationError('');
                  }}
                  placeholder="e.g., Maya Lin"
                  className="hl-input pl-9"
                />
              </div>
            </div>

            <div>
              <label
                htmlFor="sd-channel"
                className="block text-xs font-semibold text-[var(--hl-text-secondary)] mb-1"
              >
                Channel Name
              </label>
              <div className="relative">
                <Tv className="w-4 h-4 text-[var(--hl-text-muted)] absolute left-3 top-1/2 -translate-y-1/2 pointer-events-none" />
                <input
                  id="sd-channel"
                  type="text"
                  value={channelName}
                  onChange={(e) => {
                    setChannelName(e.target.value);
                    setValidationError('');
                  }}
                  placeholder="e.g., Civic Pulse Reports"
                  className="hl-input pl-9"
                />
              </div>
            </div>

            <div>
              <label
                htmlFor="sd-keyword"
                className="block text-xs font-semibold text-[var(--hl-text-secondary)] mb-1"
              >
                Issue or Keyword
              </label>
              <div className="relative">
                <Tag className="w-4 h-4 text-[var(--hl-text-muted)] absolute left-3 top-1/2 -translate-y-1/2 pointer-events-none" />
                <input
                  id="sd-keyword"
                  type="text"
                  value={keyword}
                  onChange={(e) => {
                    setKeyword(e.target.value);
                    setValidationError('');
                  }}
                  placeholder="e.g., Early Money, Czk Protest"
                  className="hl-input pl-9"
                />
              </div>
            </div>
          </div>

          <div className="flex flex-col lg:flex-row lg:items-center justify-between gap-4 pt-3 border-t border-[var(--hl-border)]">
            <div className="flex flex-wrap items-center gap-4 text-xs">
              <span className="font-semibold text-[var(--hl-text)]">Monitoring Period:</span>
              <label className="inline-flex items-center gap-2 cursor-pointer text-[var(--hl-text)]">
                <input
                  type="radio"
                  name="sd-monitoring-mode"
                  checked={monitoringMode === 'from-date'}
                  onChange={() => setMonitoringMode('from-date')}
                  className="accent-indigo-600"
                />
                From a specific date
              </label>
              <label className="inline-flex items-center gap-2 cursor-pointer text-[var(--hl-text)]">
                <input
                  type="radio"
                  name="sd-monitoring-mode"
                  checked={monitoringMode === 'daily'}
                  onChange={() => setMonitoringMode('daily')}
                  className="accent-indigo-600"
                />
                Daily (New content only)
              </label>
              {monitoringMode === 'from-date' && (
                <div className="flex items-center gap-2">
                  <label htmlFor="sd-date" className="text-[var(--hl-text-secondary)]">
                    From:
                  </label>
                  <input
                    id="sd-date"
                    type="date"
                    value={fromDate}
                    onChange={(e) => setFromDate(e.target.value)}
                    className="hl-input w-auto py-1.5 text-xs"
                  />
                </div>
              )}
            </div>

            <div className="flex flex-wrap items-center gap-2.5">
              {(personName || channelName || keyword) && (
                <button
                  type="button"
                  disabled={liveMode && (!canSaveMonitoring || savingMonitoring || loading)}
                  title={
                    liveMode
                      ? 'Save the current search result for monitoring'
                      : 'Save this search for monitoring'
                  }
                  onClick={() => {
                    if (liveMode) {
                      void handleSaveMonitoring();
                      return;
                    }

                    addMonitoredIncident({
                      personOrChannel: personName || channelName,
                      issueOrKeyword: keyword,
                      monitoringMode,
                      fromDate,
                    });
                  }}
                  className="inline-flex items-center gap-1.5 rounded-lg hl-pill-violet hover:opacity-90 px-3.5 py-2 text-xs font-semibold cursor-pointer disabled:opacity-50 disabled:cursor-not-allowed"
                >
                  <BookmarkPlus className="w-3.5 h-3.5" />
                  {savingMonitoring
                    ? 'Saving...'
                    : 'Save & Monitor'}
                </button>
              )}
              {liveMode && loading && (
                <button
                  type="button"
                  onClick={handleCancelSearch}
                  className="rounded-lg border border-[var(--hl-border-strong)] bg-[var(--hl-surface)] hover:bg-[var(--hl-surface-hover)] px-3.5 py-2 text-xs font-semibold text-[var(--hl-text)] cursor-pointer"
                >
                  Cancel Search
                </button>
              )}
              <button
                type="submit"
                disabled={loading}
                className="hl-btn-primary rounded-lg px-5 py-2 text-xs font-semibold cursor-pointer inline-flex items-center gap-2 disabled:opacity-50"
              >
                <Search className="w-3.5 h-3.5" />
                {loading ? 'Searching...' : 'Search'}
              </button>
            </div>
          </div>

          {liveMode && (
            <div className="flex flex-wrap items-center gap-4 text-xs pt-2 border-t border-[var(--hl-border)]">
              <div className="flex items-center gap-2">
                <label htmlFor="sd-search-order" className="font-semibold text-[var(--hl-text-secondary)]">
                  Video Sort Order:
                </label>
                <select
                  id="sd-search-order"
                  value={searchOrder}
                  disabled={loading}
                  onChange={(e) => setSearchOrder(e.target.value as 'relevance' | 'date')}
                  className="hl-select w-auto py-1.5 text-xs"
                >
                  <option value="relevance">Relevance</option>
                  <option value="date">Latest Date</option>
                </select>
              </div>

              <div className="flex items-center gap-2">
                <label htmlFor="sd-comment-order" className="font-semibold text-[var(--hl-text-secondary)]">
                  Comment Sort Order:
                </label>
                <select
                  id="sd-comment-order"
                  value={commentOrder}
                  disabled={loading}
                  onChange={(e) => setCommentOrder(e.target.value as 'relevance' | 'time')}
                  className="hl-select w-auto py-1.5 text-xs"
                >
                  <option value="relevance">Top / Relevance</option>
                  <option value="time">Newest First</option>
                </select>
              </div>

              <span className="text-[var(--hl-text-secondary)]">
                (Applied when you click Search)
              </span>
            </div>
          )}

          {cancelNotice && (
            <p role="status" className="text-xs text-amber-700 dark:text-amber-300 font-medium">
              {cancelNotice}
            </p>
          )}

          {liveMode && (
            <label className="flex items-center gap-2 text-xs text-[var(--hl-text)] cursor-pointer">
              <input
                type="checkbox"
                checked={includeReplies}
                disabled={loading}
                onChange={(e) => setIncludeReplies(e.target.checked)}
                className="accent-indigo-600"
              />
              Include Comment Replies
              <span className="text-[var(--hl-text-secondary)]">
                (Uses additional API quota)
              </span>
            </label>
          )}

          {validationError && (
            <p className="text-xs text-[var(--hl-danger-fg)] flex items-center gap-1.5" role="alert">
              <AlertTriangle className="w-3.5 h-3.5 shrink-0" />
              {validationError}
            </p>
          )}
        </form>
      </section>

      {liveMode &&
        monitoringFeedback &&
        monitoringFeedback.searchId === liveResponse?.searchId && (
          <p
            role={monitoringFeedback.error ? 'alert' : 'status'}
            className={
              monitoringFeedback.error
                ? 'text-sm font-semibold text-red-600'
                : 'text-sm font-semibold text-green-600'
            }
          >
            {monitoringFeedback.message}
          </p>
        )}

      {/* Search Results */}
      <section className="hl-card p-5 space-y-4">
        <div className="flex items-center justify-between gap-2">
          <h2 className="text-base font-bold text-[var(--hl-text)]">Search Results</h2>
          <span className="text-xs font-semibold text-[var(--hl-text-secondary)] tabular-nums">
            Total Videos : {loading || simulatedError ? '—' : (liveMode ? liveResponse?.result.videos.length ?? 0 : filteredResults.length)}
          </span>
        </div>

        {simulatedError ? (
          <ErrorState
            title="Search Request Failed"
            description={simulatedError}
            action={
              <button
                type="button"
                disabled={loading}
                onClick={() => {
                  if (liveMode) {
                    void handleSearch();
                  } else {
                    setSimulatedError(null);
                  }
                }}
                className="rounded-lg bg-red-600 hover:bg-red-700 px-3.5 py-1.5 text-xs font-semibold text-white cursor-pointer"
              >
                Retry Search
              </button>
            }
          />
        ) : loading ? (
          <LoadingSkeleton rows={3} />
        ) : !hasSearched ? (
          <EmptyState
            title="Ready to Search Public YouTube Content"
            description="Enter a person name, channel name, or keyword above and click Search."
          />
        ) : liveMode ? (
          <div className="space-y-2 text-sm">
            <p role="status" className="font-semibold">
              {getSearchStatusMessage(liveResponse?.result.status)}
            </p>
            <p>Videos returned: {liveResponse?.result.videos.length ?? 0}</p>
            <p>
                Classification: {liveResponse?.result.mlClassificationStatus ?? 'Pending'}
              </p>

              {liveResponse?.result.classificationSummary && (
                <section className="rounded-lg border border-[var(--hl-border)] p-3 space-y-1">
                  <h3 className="font-semibold">ML Classification Summary</h3>
                  <p>
                    Classified: {liveResponse.result.classificationSummary.classifiedItems}
                    {' / '}
                    {liveResponse.result.classificationSummary.totalItems}
                  </p>
                  <p>
                    Unclassified: {liveResponse.result.classificationSummary.unclassifiedItems}
                  </p>
                  {liveResponse.result.classificationSummary.modelUnavailable && (
                    <p className="text-amber-600">
                      ML model unavailable. Some comments could not be classified.
                    </p>
                  )}
                  <p className="text-xs opacity-75">
                    AI predictions are advisory and apply only to retrieved comments and replies.
                  </p>
                </section>
              )}

            {liveResponse && liveResponse.result.videos.length > 0 && (
              <section className="rounded-lg border border-[var(--hl-border)] p-3 space-y-2 text-xs">
                <h3 className="font-semibold">
                  Retrieval Summary
                </h3>

                <p>
                  Top-level comments retrieved:{' '}
                  <strong>
                    {liveResponse.result.videos.reduce(
                      (total, video) => total + video.comments.length,
                      0
                    )}
                  </strong>
                </p>

                <p>
                  {liveResponse.result.allTopLevelCommentsRetrieved === true
                    ? 'All top-level comments from the returned videos were retrieved.'
                    : liveResponse.result.allTopLevelCommentsRetrieved === false
                    ? 'Top-level comment retrieval is incomplete.'
                    : 'Comment retrieval completeness is unavailable.'}
                </p>

                {liveResponse.result.retrievalScope ===
                  'top_level_comments' && (
                    <p>Comment replies were not requested.</p>
                )}

                {liveResponse.result.retrievalScope ===
                  'top_level_comments_and_replies' && (
                    <>
                      <p>
                        Replies retrieved:{' '}
                        <strong>
                          {liveResponse.result.videos.reduce(
                            (total, video) =>
                              total + (video.replies?.length ?? 0),
                            0
                          )}
                        </strong>
                      </p>

                      <p>
                        {liveResponse.result.allRepliesRetrieved === true
                          ? 'All replies for the retrieved parent comments were retrieved.'
                          : liveResponse.result.allRepliesRetrieved === false
                          ? 'Reply retrieval is incomplete.'
                          : 'Reply retrieval completeness is unavailable.'}
                      </p>
                    </>
                )}

                {liveResponse.result.partial && (
                  <p className="font-semibold text-amber-600">
                    Some requested data could not be retrieved.
                  </p>
                )}

                {liveResponse.result.executionCompleted === false && (
                  <p className="font-semibold text-amber-600">
                    Search execution did not complete.
                  </p>
                )}

                <p className="text-[var(--hl-text-secondary)]">
                  {liveResponse.result.mlClassificationStatus === 'completed'
                    ? 'All retrieved comments and replies have been classified by the ML model.'
                    : liveResponse.result.mlClassificationStatus === 'partial'
                    ? 'Some retrieved comments or replies could not be classified.'
                    : liveResponse.result.mlClassificationStatus === 'unavailable'
                    ? 'ML classification is unavailable for the retrieved content.'
                    : liveResponse.result.mlClassificationStatus === 'no_comments'
                    ? 'No comments or replies were retrieved for classification.'
                    : 'ML classification results are not available yet.'}
                </p>
              </section>
            )}
            {liveResponse?.notificationStatus === 'failed' && (
              <div
                role="alert"
                className="rounded-lg border border-amber-500/30 bg-amber-500/10 p-3 text-amber-700 dark:text-amber-300"
              >
                <p className="font-semibold">
                  Notification creation failed.
                </p>
                <p>
                  Your detection results are saved, but alerts could not
                  be generated. Review the detected comments directly.
                </p>
              </div>
            )}

            {liveResponse?.result.message && (
              <p>{liveResponse.result.message}</p>
            )}
            {(liveResponse?.result.summary?.quotaExhausted ||
              liveResponse?.result.status === 'quota_exceeded') && (
              <p role="status" className="text-amber-600 font-medium">
                YouTube API quota was reached. Results may be incomplete.
                Please wait for the quota to reset before retrying.
              </p>
            )}

            {(liveResponse?.result.summary?.rateLimited ||
              liveResponse?.result.status === 'rate_limited') && (
              <p role="status" className="text-amber-600 font-medium">
                YouTube temporarily limited requests.
                Please wait before searching again.
              </p>
            )}

            {liveResponse?.result.truncated && (
              <p role="status" className="text-amber-600 font-medium">
                Retrieval stopped at a configured limit.
                Additional videos, comments, or replies may exist.
                These results do not represent all YouTube content.
              </p>
            )}

            {liveResponse?.result.status === 'partial' && (
              <p className="text-amber-600 font-medium">
                Partial results are available. Missing content must not
                be interpreted as an absence of cyberbullying.
              </p>
            )}
            {liveResponse?.cacheHit && (
              <p>Loaded from cached search results.</p>
            )}

            {(liveResponse?.result.status === 'ambiguous_channel' ||
              liveResponse?.result.status === 'channel_confirmation_required') && (
                <section className="rounded-xl border border-[var(--hl-border)] p-4 space-y-3">
                  <h3 className="font-bold text-sm">
                    Select a YouTube Channel
                  </h3>

                  <p className="text-xs text-[var(--hl-text-secondary)]">
                    Select the intended channel, then click Search again.
                    A channel match does not verify its owner's real-world identity.
                  </p>

                  {(liveResponse.result.channelOptions ?? []).map((channel) => (
                    <div
                      key={channel.channelId}
                      className="flex flex-wrap items-start gap-3 rounded-lg border border-[var(--hl-border)] p-3"
                    >
                      {channel.thumbnailUrl && (
                        <img
                          src={channel.thumbnailUrl}
                          alt={channel.title || 'YouTube channel'}
                          loading="lazy"
                          referrerPolicy="no-referrer"
                          className="w-12 h-12 rounded-full object-cover"
                        />
                      )}

                      <div className="flex-1 min-w-0 space-y-1">
                        <h4 className="font-semibold text-sm">
                          {channel.title || channel.channelName || 'Unknown channel'}
                        </h4>

                        <p className="text-xs break-all text-[var(--hl-text-secondary)]">
                          Channel ID: {channel.channelId}
                        </p>

                        {channel.handle && (
                          <p className="text-xs">{channel.handle}</p>
                        )}

                        {channel.description && (
                          <p className="text-xs break-words line-clamp-3">
                            {channel.description}
                          </p>
                        )}

                        <a
                          href={`https://www.youtube.com/channel/${encodeURIComponent(channel.channelId)}`}
                          target="_blank"
                          rel="noopener noreferrer"
                          className="inline-flex items-center gap-1 text-xs hover:underline"
                        >
                          Open YouTube Channel
                          <ExternalLink className="w-3 h-3" />
                        </a>
                      </div>

                      <button
                        type="button"
                        disabled={loading}
                        onClick={() => {
                          setChannelName(channel.channelId);
                          setValidationError('');
                        }}
                        className="hl-btn-primary rounded-lg px-3 py-2 text-xs font-semibold"
                      >
                        {channelName === channel.channelId
                          ? 'Selected - Click Search'
                          : 'Select Channel'}
                      </button>
                    </div>
                  ))}

                  {(liveResponse.result.channelOptions ?? []).length === 0 && (
                    <p className="text-xs">
                      No selectable channels returned.
                      Try a channel handle or explicit channel ID.
                    </p>
                  )}
                </section>
              )}

            {liveResponse?.result.status === 'channel_not_found' && (
              <EmptyState
                title="YouTube channel not found"
                description="Check the channel name, handle, or channel ID and search again."
              />
            )}

            <div className="divide-y divide-[var(--hl-border)]">
              {liveResponse?.result.videos.map((vid) => (
                <article
                  key={vid.videoId}
                  className="py-4 flex flex-col gap-4 min-w-0"
                >
                  <div className="flex flex-col sm:flex-row items-start gap-4 w-full min-w-0">
                    {vid.thumbnailUrl ? (
                      <img
                        src={vid.thumbnailUrl}
                        alt={vid.title}
                        loading="lazy"
                        referrerPolicy="no-referrer"
                        className="w-full sm:w-36 max-w-full aspect-video object-cover rounded-lg shrink-0"
                      />
                    ) : (
                      <div className="w-full sm:w-36 max-w-full aspect-video rounded-lg bg-[var(--hl-surface-muted)] flex items-center justify-center text-xs shrink-0">
                        Thumbnail unavailable
                      </div>
                    )}

                    <div className="space-y-2 min-w-0 w-full flex-1">
                      <h3 className="text-sm font-bold text-[var(--hl-text)] break-words">
                        {vid.title}
                      </h3>

                      <p className="text-xs text-[var(--hl-text-secondary)]">
                        Channel: {vid.channelName}
                      </p>

                      <p className="text-xs text-[var(--hl-text-secondary)]">
                        Published: {vid.publishedAt
                          ? new Date(vid.publishedAt).toLocaleDateString()
                          : 'Unavailable'}
                      </p>

                      <a
                        href={vid.youtubeUrl}
                        target="_blank"
                        rel="noopener noreferrer"
                        className="inline-flex items-center gap-1 text-xs text-[var(--hl-danger-fg)] hover:underline"
                      >
                        Original YouTube Link
                        <ExternalLink className="w-3 h-3" />
                      </a>

                      {(() => {
                        const match = vid.metadataMatch;
                        if (!match) {
                          return (
                            <p className="text-[11px] text-[var(--hl-text-muted)]">
                              Metadata match details unavailable (legacy cached result).
                            </p>
                          );
                        }
                        const badge = getMetadataMatchBadge(match.matchLevel);
                        return (
                          <div className="rounded-md border border-[var(--hl-border)] p-2 space-y-1 text-[11px]">
                            {badge && (
                              <span className={`inline-flex items-center rounded-full border px-2 py-0.5 font-semibold ${badge.className}`}>
                                {badge.label}
                              </span>
                            )}
                            {match.personMatchedIn && match.personMatchedIn.length > 0 && (
                              <p className="text-[var(--hl-text-secondary)]">
                                Person phrase matched in: <strong>{match.personMatchedIn.join(', ')}</strong>
                              </p>
                            )}
                            {match.matchedPersonTerms && match.matchedPersonTerms.length > 0 && (
                              <p className="text-[var(--hl-text-secondary)]">
                                Matched person terms: <strong>{match.matchedPersonTerms.join(', ')}</strong>
                              </p>
                            )}
                            {match.missingPersonTerms && match.missingPersonTerms.length > 0 && (
                              <p className="text-[var(--hl-text-secondary)]">
                                Missing person terms: {match.missingPersonTerms.join(', ')}
                              </p>
                            )}
                            {match.matchedKeywordTerms && match.matchedKeywordTerms.length > 0 && (
                              <p className="text-[var(--hl-text-secondary)]">
                                Matched keyword terms: <strong>{match.matchedKeywordTerms.join(', ')}</strong>
                              </p>
                            )}
                            <p className="text-[var(--hl-text-muted)]">
                              {match.disclaimer ||
                                'Metadata match reflects YouTube snippet text only and does not prove identity or cyberbullying.'}
                            </p>
                          </div>
                        );
                      })()}
                    </div>
                  </div>

                  <div className="text-xs space-y-2 w-full min-w-0 rounded-lg border border-[var(--hl-border)] p-3">
                    <p>
                      Total comments:{' '}
                      <strong>
                        {vid.totalVideoComments?.toLocaleString() ?? 'Unavailable'}
                      </strong>
                    </p>

                    <p>
                      Retrieved comments:{' '}
                      <strong>
                        {vid.comments.length.toLocaleString()}
                      </strong>
                    </p>

                    <p>
                      Comment retrieval: {getCommentStatusMessage(vid.commentStatus)}
                    </p>

                    <p>
                        Harmful predictions (retrieved comments and replies):{' '}
                        {vid.classifiedCommentCount
                          ? vid.harmfulCommentCount ?? 'Unavailable'
                          : 'Not classified'}
                      </p>

                      {vid.severityCounts && (
                        <div className="grid grid-cols-2 gap-2 text-xs">
                          <span className="text-emerald-600">
                            Neither: {vid.severityCounts.Neither}
                          </span>
                          <span className="text-amber-600">
                            Low: {vid.severityCounts.Low}
                          </span>
                          <span className="text-orange-600">
                            Moderate: {vid.severityCounts.Moderate}
                          </span>
                          <span className="text-red-600">
                            Severe: {vid.severityCounts.Severe}
                          </span>
                          <span>
                            Unclassified: {vid.severityCounts.Unclassified}
                          </span>
                        </div>
                      )}

                    <span className="inline-flex rounded-lg border border-[var(--hl-border)] px-3 py-1.5 font-semibold">
                      Classification: {vid.mlClassificationStatus ?? 'Pending'}
                    </span>
                  </div>
                  <details className="w-full min-w-0 rounded-lg border border-[var(--hl-border)] p-3">
                    <summary className="cursor-pointer text-xs font-semibold text-[var(--hl-text)]">
                      View Retrieved Comments ({vid.comments.length})
                    </summary>

                    <div className="mt-3 space-y-3 max-h-96 overflow-y-auto">
                      {vid.comments.length === 0 && (
                        <p className="text-xs text-[var(--hl-text-secondary)]">
                          No comments retrieved. {getCommentStatusMessage(vid.commentStatus)}
                        </p>
                      )}

                      {vid.comments.map((comment) => (
                        <div
                          key={comment.commentId}
                          className="rounded-lg border border-[var(--hl-border)] p-3 space-y-2"
                        >
                          <p className="text-xs font-bold text-[var(--hl-text)]">
                            {comment.authorName || 'Unknown author'}
                          </p>

                          <p className="text-[11px] text-[var(--hl-text-secondary)]">
                            {comment.publishedAt
                              ? new Date(comment.publishedAt).toLocaleString()
                              : 'Date unavailable'}
                          </p>

                          <p className="text-xs whitespace-pre-wrap break-words text-[var(--hl-text)]">
                            {comment.commentText}
                          </p>

                          <p className="text-[11px] text-[var(--hl-text-secondary)]">
                            Likes: {comment.likeCount ?? 'Unavailable'}
                            {' | '}
                            Replies: {comment.replyCount ?? 'Unavailable'}
                          </p>

                          <p className="text-[11px] font-semibold">
                            Severity: {comment.severity ?? 'Pending'}
                            {typeof comment.confidence === 'number' && (
                              <span>{' | '}Confidence: {(comment.confidence * 100).toFixed(2)}%</span>
                            )}
                          </p>

                          {comment.youtubeCommentUrl && (
                            <a
                              href={comment.youtubeCommentUrl}
                              target="_blank"
                              rel="noopener noreferrer"
                              className="inline-flex items-center gap-1 text-xs text-[var(--hl-danger-fg)] hover:underline"
                            >
                              Original Comment Link
                              <ExternalLink className="w-3 h-3" />
                            </a>
                          )}

                          {(vid.replies ?? []).some(
                            (reply) => reply.parentCommentId === comment.commentId
                          ) && (
                            <details className="mt-2 border-l-2 border-[var(--hl-border)] pl-3">
                              <summary className="cursor-pointer text-xs font-semibold">
                                View Retrieved Replies ({
                                  (vid.replies ?? []).filter(
                                    (reply) =>
                                      reply.parentCommentId === comment.commentId
                                  ).length
                                })
                              </summary>

                              <div className="mt-2 space-y-3">
                                {(vid.replies ?? [])
                                  .filter(
                                    (reply) =>
                                      reply.parentCommentId === comment.commentId
                                  )
                                  .map((reply) => (
                                    <div
                                      key={reply.commentId}
                                      className="rounded-lg border border-[var(--hl-border)] p-2 space-y-2"
                                    >
                                      <p className="text-xs font-bold">
                                        {reply.authorName || 'Unknown author'}
                                      </p>

                                      <p className="text-[11px] text-[var(--hl-text-secondary)]">
                                        {reply.publishedAt
                                          ? new Date(reply.publishedAt).toLocaleString()
                                          : 'Date unavailable'}
                                      </p>

                                      <p className="text-xs whitespace-pre-wrap break-words">
                                        {reply.commentText}
                                      </p>

                                      <p className="text-[11px]">
                                        Likes: {reply.likeCount ?? 'Unavailable'}
                                      </p>

                                      <p className="text-[11px] font-semibold">
                                        Severity: {reply.severity ?? 'Pending'}
                            {typeof reply.confidence === 'number' && (
                              <span>{' | '}Confidence: {(reply.confidence * 100).toFixed(2)}%</span>
                            )}
                                      </p>

                                      {reply.youtubeCommentUrl && (
                                        <a
                                          href={reply.youtubeCommentUrl}
                                          target="_blank"
                                          rel="noopener noreferrer"
                                          className="inline-flex items-center gap-1 text-xs text-[var(--hl-danger-fg)] hover:underline"
                                        >
                                          Original Reply Link
                                          <ExternalLink className="w-3 h-3" />
                                        </a>
                                      )}
                                    </div>
                                  ))}
                              </div>
                            </details>
                          )}
                        </div>
                      ))}
                    </div>
                  </details>
                </article>
              ))}
            </div>

            {liveResponse?.result.status === 'ok' &&
              liveResponse.result.videos.length === 0 && (
                <EmptyState
                  title="No matching YouTube videos found"
                  description="Try a different keyword or monitoring period."
                />
              )}
          </div>
        ) : filteredResults.length === 0 ? (
          <EmptyState
            title="No matching YouTube videos found"
            description="Try broadening your keyword, removing date constraints, or searching for 'Early Money' or 'Maya Lin' in this demo dataset."
            action={
              <button
                type="button"
                onClick={handleReset}
                className="rounded-lg border border-[var(--hl-border-strong)] px-3.5 py-1.5 text-xs font-medium text-[var(--hl-text)] hover:bg-[var(--hl-surface-hover)] cursor-pointer"
              >
                Reset Search Filters
              </button>
            }
          />
        ) : (
          <div className="divide-y divide-[var(--hl-border)]">
            {filteredResults.map((vid) => (
              <div
                key={vid.id}
                className="py-4 first:pt-1 last:pb-1 flex flex-col lg:flex-row lg:items-center justify-between gap-4"
              >
                <div className="flex items-start gap-3.5 min-w-0 flex-1">
                  <VideoThumbnail
                    title={vid.title}
                    channelName={vid.channelName}
                    duration={vid.duration}
                    theme={vid.thumbnailTheme}
                    size="sm"
                  />
                  <div className="min-w-0 flex-1 space-y-1">
                    <h3 className="text-sm font-bold text-[var(--hl-text)] leading-snug">
                      {vid.title}
                    </h3>
                    <div className="text-xs text-[var(--hl-text-secondary)]">
                      Channel:{' '}
                      <span className="text-[var(--hl-text)] font-medium">{vid.channelName}</span>
                    </div>
                    <div className="flex flex-wrap items-center gap-2 text-xs text-[var(--hl-text-secondary)]">
                      <a
                        href={vid.youtubeUrl}
                        target="_blank"
                        rel="noopener noreferrer"
                        className="inline-flex items-center gap-1 text-[var(--hl-danger-fg)] hover:underline font-medium"
                      >
                        Original YouTube Link
                        <ExternalLink className="w-3 h-3" />
                      </a>
                      <span>•</span>
                      <span>
                        Published: {vid.publishedAt} ({vid.publishedRelative})
                      </span>
                    </div>
                  </div>
                </div>

                <div className="flex flex-wrap items-center justify-between lg:justify-end gap-4 shrink-0">
                  <div className="text-xs space-y-0.5 tabular-nums min-w-[130px] border-l border-[var(--hl-border)] pl-3">
                    <div className="text-[var(--hl-text-secondary)]">
                      Comments:{' '}
                      <strong className="text-[var(--hl-text)]">
                        {vid.totalComments.toLocaleString()}
                      </strong>
                    </div>
                    <div className="text-[var(--hl-text-secondary)]">
                      Harmful:{' '}
                      <strong className="text-[var(--hl-severe-fg)]">
                        {vid.harmfulComments.toLocaleString()}
                      </strong>
                    </div>
                  </div>

                  <SeverityBadge severity={vid.severity} />

                  <button
                    type="button"
                    onClick={() => openEvidenceModalForVideo(vid)}
                    className="inline-flex items-center gap-1.5 rounded-lg border border-[var(--hl-border-strong)] bg-[var(--hl-surface-muted)] hover:bg-[var(--hl-surface-hover)] px-3 py-1.5 text-xs font-semibold text-[var(--hl-text)] cursor-pointer transition-colors"
                  >
                    <FileText className="w-3.5 h-3.5 text-[var(--hl-accent-fg)]" />
                    Collect Evidence
                  </button>

                  <div className="relative">
                    <button
                      type="button"
                      aria-label={`More options for ${vid.title}`}
                      onClick={() => setMenuId((c) => (c === vid.id ? null : vid.id))}
                      className="rounded-lg p-1.5 text-[var(--hl-text-secondary)] hover:text-[var(--hl-text)] hover:bg-[var(--hl-surface-hover)] cursor-pointer"
                    >
                      <MoreVertical className="w-4 h-4" />
                    </button>
                    {menuId === vid.id && (
                      <div className="absolute right-0 mt-1 w-44 rounded-xl border border-[var(--hl-border-strong)] bg-[var(--hl-surface-elevated)] shadow-[var(--hl-shadow-md)] z-20 p-1">
                        <button
                          type="button"
                          onClick={() => {
                            setMenuId(null);
                            openEvidenceModalForVideo(vid);
                          }}
                          className="w-full text-left rounded-lg px-3 py-1.5 text-xs text-[var(--hl-text)] hover:bg-[var(--hl-surface-hover)] cursor-pointer"
                        >
                          Collect Evidence
                        </button>
                        <a
                          href={vid.youtubeUrl}
                          target="_blank"
                          rel="noopener noreferrer"
                          onClick={() => setMenuId(null)}
                          className="block w-full text-left rounded-lg px-3 py-1.5 text-xs text-[var(--hl-text)] hover:bg-[var(--hl-surface-hover)]"
                        >
                          Open on YouTube
                        </a>
                      </div>
                    )}
                  </div>
                </div>
              </div>
            ))}
          </div>
        )}
      </section>
    </div>
  );
};
