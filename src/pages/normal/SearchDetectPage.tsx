import React, { useMemo, useState } from 'react';
import {
  AlertTriangle,
  BookmarkPlus,
  ExternalLink,
  FileText,
  Loader2,
  MoreVertical,
  Search,
  Sparkles,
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
import { isLiveBackendConfigured } from '../../services/apiClient';
import { predictCommentSeverity, type MLPredictionResponse } from '../../services/mlService';
import type { MonitoringMode, SeverityLevel } from '../../types/harmlock';

const SEVERITY_ORDER: Record<SeverityLevel, number> = {
  Severe: 4,
  Moderate: 3,
  Low: 2,
  Neither: 1,
};

const PROBABILITY_DISPLAY_ORDER: SeverityLevel[] = ['Severe', 'Moderate', 'Low', 'Neither'];

const PROBABILITY_BAR_COLOR: Record<SeverityLevel, string> = {
  Severe: 'var(--hl-severe-fg)',
  Moderate: 'var(--hl-moderate-fg)',
  Low: 'var(--hl-low-fg)',
  Neither: 'var(--hl-neither-fg)',
};

export const SearchDetectPage: React.FC = () => {
  const { videos, openEvidenceModalForVideo, addMonitoredIncident } = useHarmLock();
  const isLive = isLiveBackendConfigured();

  // Single Comment ML Analysis state (POST /api/ml/predict)
  const [commentText, setCommentText] = useState('');
  const [mlValidationError, setMlValidationError] = useState('');
  const [mlLoading, setMlLoading] = useState(false);
  const [mlError, setMlError] = useState<string | null>(null);
  const [mlResult, setMlResult] = useState<MLPredictionResponse | null>(null);

  const [personName, setPersonName] = useState('');
  const [channelName, setChannelName] = useState('');
  const [keyword, setKeyword] = useState('Early Money');
  const [monitoringMode, setMonitoringMode] = useState<MonitoringMode>('from-date');
  const [fromDate, setFromDate] = useState('2026-10-01');

  const [validationError, setValidationError] = useState('');
  const [loading, setLoading] = useState(false);
  const [simulatedError, setSimulatedError] = useState<string | null>(null);
  const [hasSearched, setHasSearched] = useState(true);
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
    if (!hasSearched) return [];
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
  }, [appliedFilter, hasSearched, publicVideos]);

  const handleSearch = (e: React.FormEvent) => {
    e.preventDefault();
    setValidationError('');
    setSimulatedError(null);

    if (!personName.trim() && !channelName.trim() && !keyword.trim()) {
      setValidationError(
        'Please enter at least a person name, channel name, or issue/keyword to search.'
      );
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

  const handleAnalyzeComment = async (e: React.FormEvent) => {
    e.preventDefault();
    setMlValidationError('');
    setMlError(null);

    const trimmed = commentText.trim();
    if (!trimmed) {
      setMlResult(null);
      setMlValidationError('Please enter a comment to analyze.');
      return;
    }

    setMlLoading(true);
    setMlResult(null);
    try {
      const res = await predictCommentSeverity(commentText);
      if (!res.ok || !res.data || !res.data.success) {
        if (res.mode === 'demo') {
          setMlError(
            'Live ML backend is not configured. Set VITE_API_BASE_URL and VITE_ENABLE_LIVE_BACKEND=true to run real predictions.'
          );
        } else {
          setMlError(
            res.error || 'Unable to analyze comment because the ML backend returned an error.'
          );
        }
        return;
      }
      setMlResult(res.data);
    } finally {
      setMlLoading(false);
    }
  };

  const handleClearAnalysis = () => {
    setCommentText('');
    setMlValidationError('');
    setMlError(null);
    setMlResult(null);
  };

  return (
    <div className="space-y-6 hl-animate-in">
      <PageHeader
        title="Search & Detect"
        description="Search public YouTube videos by person, channel, or keyword — sorted with the most serious detections first."
      />

      {/* Single Comment ML Analysis (POST /api/ml/predict) */}
      <section className="hl-card p-5 space-y-4">
        <div className="flex flex-wrap items-center justify-between gap-2">
          <div className="space-y-0.5">
            <h2 className="text-sm font-bold text-[var(--hl-text)] flex items-center gap-2">
              <Sparkles className="w-4 h-4 text-[var(--hl-accent-fg)]" />
              Single Comment ML Analysis
            </h2>
            <p className="text-xs text-[var(--hl-text-secondary)]">
              Classify an individual comment using the XLM-RoBERTa + BiLSTM severity model (advisory only).
            </p>
          </div>
          <span
            className={`text-[11px] font-semibold rounded-full px-2.5 py-0.5 ${
              isLive ? 'hl-pill-success' : 'hl-pill-warning'
            }`}
          >
            {isLive ? 'Live ML API' : 'Backend Not Configured'}
          </span>
        </div>

        <form onSubmit={handleAnalyzeComment} className="space-y-3">
          <div>
            <label
              htmlFor="ml-comment-input"
              className="block text-xs font-semibold text-[var(--hl-text-secondary)] mb-1"
            >
              Comment Text
            </label>
            <textarea
              id="ml-comment-input"
              rows={3}
              maxLength={5000}
              value={commentText}
              onChange={(e) => {
                setCommentText(e.target.value);
                setMlValidationError('');
                if (mlError) setMlError(null);
              }}
              placeholder="Paste a comment in English, Malayalam, or Manglish to classify its severity…"
              className="hl-input resize-y min-h-[84px]"
            />
          </div>

          <div className="flex flex-wrap items-center justify-between gap-3">
            <span className="text-[11px] text-[var(--hl-text-muted)] tabular-nums">
              {commentText.length.toLocaleString()} / 5,000 characters
            </span>
            <div className="flex items-center gap-2">
              {(commentText || mlResult || mlError) && (
                <button
                  type="button"
                  onClick={handleClearAnalysis}
                  disabled={mlLoading}
                  className="rounded-lg border border-[var(--hl-border-strong)] px-3.5 py-2 text-xs font-medium text-[var(--hl-text)] hover:bg-[var(--hl-surface-hover)] cursor-pointer disabled:opacity-60 disabled:cursor-not-allowed"
                >
                  Clear
                </button>
              )}
              <button
                type="submit"
                disabled={mlLoading}
                className="hl-btn-primary rounded-lg px-5 py-2 text-xs font-semibold cursor-pointer inline-flex items-center gap-2 disabled:opacity-65 disabled:cursor-not-allowed"
              >
                {mlLoading ? (
                  <>
                    <Loader2 className="w-3.5 h-3.5 animate-spin" />
                    Analyzing…
                  </>
                ) : (
                  <>
                    <Sparkles className="w-3.5 h-3.5" />
                    Analyze Comment
                  </>
                )}
              </button>
            </div>
          </div>

          {mlValidationError && (
            <p className="text-xs text-[var(--hl-danger-fg)] flex items-center gap-1.5" role="alert">
              <AlertTriangle className="w-3.5 h-3.5 shrink-0" />
              {mlValidationError}
            </p>
          )}
        </form>

        {mlLoading && (
          <div className="rounded-xl border border-[var(--hl-border)] bg-[var(--hl-surface-muted)] p-4 flex items-center gap-3 text-xs text-[var(--hl-text-secondary)]">
            <Loader2 className="w-4 h-4 animate-spin text-[var(--hl-accent-fg)] shrink-0" />
            Sending comment to POST /api/ml/predict and awaiting model prediction…
          </div>
        )}

        {mlError && !mlLoading && (
          <ErrorState
            title="ML Prediction Unavailable"
            description={mlError}
            action={
              <button
                type="button"
                onClick={() => setMlError(null)}
                className="rounded-lg border border-[var(--hl-border-strong)] bg-[var(--hl-surface)] hover:bg-[var(--hl-surface-hover)] px-3.5 py-1.5 text-xs font-semibold text-[var(--hl-text)] cursor-pointer"
              >
                Dismiss
              </button>
            }
          />
        )}

        {mlResult && !mlLoading && (
          <div className="rounded-xl border border-[var(--hl-border)] bg-[var(--hl-surface-muted)] p-4 space-y-4">
            <div className="flex flex-wrap items-center justify-between gap-3">
              <div className="flex items-center gap-2.5">
                <span className="text-xs font-semibold text-[var(--hl-text-secondary)]">
                  Predicted Severity:
                </span>
                <SeverityBadge severity={mlResult.severity} />
              </div>
              <div className="text-xs text-[var(--hl-text-secondary)] tabular-nums">
                Confidence:{' '}
                <strong className="text-sm text-[var(--hl-text)]">
                  {(mlResult.confidence * 100).toFixed(1)}%
                </strong>
              </div>
            </div>

            <div className="space-y-2.5">
              <div className="text-[11px] font-semibold uppercase tracking-wider text-[var(--hl-text-secondary)]">
                Class Probabilities
              </div>
              <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
                {PROBABILITY_DISPLAY_ORDER.map((label) => {
                  const rawProb = mlResult.probabilities[label] ?? 0;
                  const clamped = Math.max(0, Math.min(1, rawProb));
                  const pct = (clamped * 100).toFixed(1);
                  const isPredicted = mlResult.severity === label;
                  return (
                    <div
                      key={label}
                      className={`rounded-lg border px-3 py-2.5 space-y-1.5 ${
                        isPredicted
                          ? 'border-[var(--hl-border-strong)] bg-[var(--hl-surface)]'
                          : 'border-[var(--hl-border)] bg-[var(--hl-surface)]/70'
                      }`}
                    >
                      <div className="flex items-center justify-between text-xs">
                        <span className="font-semibold text-[var(--hl-text)]">{label}</span>
                        <span className="tabular-nums font-medium text-[var(--hl-text-secondary)]">
                          {pct}%
                        </span>
                      </div>
                      <div className="h-2 w-full rounded-full bg-[var(--hl-surface-hover)] overflow-hidden">
                        <div
                          className="h-full rounded-full transition-all duration-300"
                          style={{
                            width: `${pct}%`,
                            backgroundColor: PROBABILITY_BAR_COLOR[label],
                          }}
                        />
                      </div>
                    </div>
                  );
                })}
              </div>
            </div>

            <p className="text-[11px] text-[var(--hl-text-muted)]">
              Advisory classification only. No automatic moderation, removal, or reporting action is triggered.
            </p>
          </div>
        )}
      </section>

      {/* Search Form */}
      <section className="hl-card p-5 space-y-4">
        <div className="flex flex-wrap items-center justify-between gap-2">
          <h2 className="text-sm font-bold text-[var(--hl-text)]">
            Search for a Person / Issue / Keyword
          </h2>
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
                  onClick={() =>
                    addMonitoredIncident({
                      personOrChannel: personName || channelName,
                      issueOrKeyword: keyword,
                      monitoringMode,
                      fromDate,
                    })
                  }
                  className="inline-flex items-center gap-1.5 rounded-lg hl-pill-violet hover:opacity-90 px-3.5 py-2 text-xs font-semibold cursor-pointer"
                >
                  <BookmarkPlus className="w-3.5 h-3.5" />
                  Save &amp; Monitor
                </button>
              )}
              <button
                type="submit"
                className="hl-btn-primary rounded-lg px-5 py-2 text-xs font-semibold cursor-pointer inline-flex items-center gap-2"
              >
                <Search className="w-3.5 h-3.5" />
                Search
              </button>
            </div>
          </div>

          {validationError && (
            <p className="text-xs text-[var(--hl-danger-fg)] flex items-center gap-1.5" role="alert">
              <AlertTriangle className="w-3.5 h-3.5 shrink-0" />
              {validationError}
            </p>
          )}
        </form>
      </section>

      {/* Search Results */}
      <section className="hl-card p-5 space-y-4">
        <div className="flex items-center justify-between gap-2">
          <h2 className="text-base font-bold text-[var(--hl-text)]">Search Results</h2>
          <span className="text-xs font-semibold text-[var(--hl-text-secondary)] tabular-nums">
            Total Videos : {loading || simulatedError ? '—' : filteredResults.length}
          </span>
        </div>

        {simulatedError ? (
          <ErrorState
            title="Search Request Failed"
            description={simulatedError}
            action={
              <button
                type="button"
                onClick={() => setSimulatedError(null)}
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
