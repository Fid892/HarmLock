import React, { useMemo, useState } from 'react';
import {
  AlertCircle,
  ExternalLink,
  FileCheck2,
  Loader2,
  MessageSquare,
  MoreVertical,
} from 'lucide-react';
import { SeverityBadge } from '../../components/ui/Badges';
import { EmptyState, PageHeader } from '../../components/ui/Primitives';
import { VideoThumbnail } from '../../components/VideoThumbnail';
import { useHarmLock } from '../../context/HarmLockContext';
import { isLiveBackendConfigured } from '../../services/apiClient';
import type { SeverityLevel } from '../../types/harmlock';

type RankedSeverity = Exclude<SeverityLevel, 'Neither'>;
type SortOrder = 'rank-desc' | 'newest' | 'harmful-desc';

function formatOrdinalRank(n: number): string {
  const s = ['th', 'st', 'nd', 'rd'];
  const v = n % 100;
  return n + (s[(v - 20) % 10] || s[v] || s[0]);
}

const tabStyleFor = (sev: RankedSeverity, selected: boolean): React.CSSProperties | undefined => {
  if (!selected) return undefined;
  if (sev === 'Severe') {
    return {
      color: 'var(--hl-severe-fg)',
      backgroundColor: 'var(--hl-severe-bg)',
      borderColor: 'var(--hl-severe-border)',
    };
  }
  if (sev === 'Moderate') {
    return {
      color: 'var(--hl-moderate-fg)',
      backgroundColor: 'var(--hl-moderate-bg)',
      borderColor: 'var(--hl-moderate-border)',
    };
  }
  return {
    color: 'var(--hl-low-fg)',
    backgroundColor: 'var(--hl-low-bg)',
    borderColor: 'var(--hl-low-border)',
  };
};

const rankStyleFor = (sev: RankedSeverity): React.CSSProperties => ({
  color:
    sev === 'Severe'
      ? 'var(--hl-severe-fg)'
      : sev === 'Moderate'
      ? 'var(--hl-moderate-fg)'
      : 'var(--hl-low-fg)',
  backgroundColor:
    sev === 'Severe'
      ? 'var(--hl-severe-bg)'
      : sev === 'Moderate'
      ? 'var(--hl-moderate-bg)'
      : 'var(--hl-low-bg)',
  borderColor:
    sev === 'Severe'
      ? 'var(--hl-severe-border)'
      : sev === 'Moderate'
      ? 'var(--hl-moderate-border)'
      : 'var(--hl-low-border)',
});

const LiveLatestDetectedView: React.FC = () => {
  const {
    liveDetectedVideos,
    latestSeverityTab,
    setLatestSeverityTab,
    navigate,
    collectEvidenceForYouTubeVideo,
  } = useHarmLock();

  const [sortOrder, setSortOrder] = useState<SortOrder>('harmful-desc');
  const [collectingId, setCollectingId] = useState<string | null>(null);

  const counts = useMemo(
    () => ({
      Severe: liveDetectedVideos.filter((v) => v.highestSeverity === 'Severe').length,
      Moderate: liveDetectedVideos.filter((v) => v.highestSeverity === 'Moderate').length,
      Low: liveDetectedVideos.filter((v) => v.highestSeverity === 'Low').length,
    }),
    [liveDetectedVideos]
  );

  const rankedVideos = useMemo(() => {
    const subset = liveDetectedVideos.filter((v) => v.highestSeverity === latestSeverityTab);
    return [...subset].sort((a, b) => {
      if (sortOrder === 'newest') {
        return (b.publishedAt || '').localeCompare(a.publishedAt || '');
      }
      return (b.harmfulCommentCount || 0) - (a.harmfulCommentCount || 0);
    });
  }, [latestSeverityTab, liveDetectedVideos, sortOrder]);

  const handleCollect = async (videoId: string) => {
    const vid = liveDetectedVideos.find((v) => v.videoId === videoId);
    if (!vid) return;
    setCollectingId(videoId);
    try {
      await collectEvidenceForYouTubeVideo(vid);
    } finally {
      setCollectingId(null);
    }
  };

  return (
    <div className="space-y-5 hl-animate-in">
      <PageHeader
        title="Latest Detected Content (View All)"
        description="Real YouTube videos ranked by ML-detected harmful comment severity."
        backAction={{ label: 'Back to Dashboard', onClick: () => navigate('dashboard') }}
      />

      <section className="hl-card p-4 flex flex-col sm:flex-row sm:items-center justify-between gap-4">
        <div className="flex flex-wrap items-center gap-3">
          <span className="text-xs font-semibold text-[var(--hl-text-secondary)]">Severity:</span>
          <div
            role="tablist"
            aria-label="Filter detected videos by severity"
            className="inline-flex rounded-xl border border-[var(--hl-border)] bg-[var(--hl-surface-muted)] p-1 gap-1"
          >
            {(['Severe', 'Moderate', 'Low'] as RankedSeverity[]).map((sev) => {
              const selected = latestSeverityTab === sev;
              return (
                <button
                  key={sev}
                  type="button"
                  role="tab"
                  aria-selected={selected}
                  onClick={() => setLatestSeverityTab(sev)}
                  style={tabStyleFor(sev, selected)}
                  className={`rounded-lg px-3.5 py-1.5 text-xs font-semibold cursor-pointer transition-colors inline-flex items-center gap-2 border ${
                    selected
                      ? ''
                      : 'border-transparent text-[var(--hl-text-secondary)] hover:text-[var(--hl-text)]'
                  }`}
                >
                  <span>{sev}</span>
                  <span className="rounded-full bg-[var(--hl-surface)]/80 border border-[var(--hl-border)] px-1.5 py-0.5 text-[10px] tabular-nums">
                    {counts[sev]}
                  </span>
                </button>
              );
            })}
          </div>
        </div>

        <div className="flex items-center gap-2.5">
          <label
            htmlFor="ranked-sort"
            className="text-xs font-semibold text-[var(--hl-text-secondary)] whitespace-nowrap"
          >
            Sort by:
          </label>
          <select
            id="ranked-sort"
            value={sortOrder}
            onChange={(e) => setSortOrder(e.target.value as SortOrder)}
            className="hl-select text-xs w-auto"
          >
            <option value="harmful-desc">Harmful Comments (High to Low)</option>
            <option value="newest">Published Date (Newest)</option>
          </select>
        </div>
      </section>

      {rankedVideos.length === 0 ? (
        <EmptyState
          title={`No ${latestSeverityTab} videos detected yet`}
          description="Run YouTube monitoring on the Dashboard or in Search & Detect to inspect real severity-ranked detections."
          action={
            <button
              type="button"
              onClick={() => navigate('search')}
              className="hl-btn-primary rounded-lg px-3.5 py-2 text-xs font-semibold cursor-pointer"
            >
              Open Search &amp; Detect
            </button>
          }
        />
      ) : (
        <div className="space-y-3">
          {rankedVideos.map((vid, idx) => {
            const rankNumber = idx + 1;
            const isCollecting = collectingId === vid.videoId;
            return (
              <article
                key={vid.videoId}
                className="hl-card-interactive p-4 sm:p-5 flex flex-col lg:flex-row lg:items-center justify-between gap-4"
              >
                <div className="flex items-start gap-3.5 min-w-0 flex-1">
                  <div
                    style={rankStyleFor(latestSeverityTab)}
                    className="w-12 h-14 rounded-xl border flex flex-col items-center justify-center shrink-0"
                  >
                    <span className="text-sm font-extrabold tabular-nums">
                      {formatOrdinalRank(rankNumber)}
                    </span>
                    <span className="text-[9px] uppercase tracking-wider opacity-80">Rank</span>
                  </div>

                  {vid.thumbnailUrl ? (
                    <img
                      src={vid.thumbnailUrl}
                      alt={vid.title}
                      className="w-28 h-16 rounded-lg object-cover shrink-0 border border-[var(--hl-border)]"
                    />
                  ) : (
                    <VideoThumbnail
                      title={vid.title}
                      channelName={vid.channelName}
                      duration=""
                      theme="cobalt"
                      size="sm"
                    />
                  )}

                  <div className="min-w-0 flex-1 space-y-1">
                    <h2 className="text-sm sm:text-base font-bold text-[var(--hl-text)] leading-snug">
                      {vid.title}
                    </h2>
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
                        YouTube Link
                        <ExternalLink className="w-3 h-3" />
                      </a>
                      <span>•</span>
                      <span>{vid.publishedAt}</span>
                    </div>
                  </div>
                </div>

                <div className="flex flex-wrap items-center justify-between lg:justify-end gap-4 shrink-0">
                  <div className="space-y-1 text-xs tabular-nums border-l border-[var(--hl-border)] pl-3.5 min-w-[170px]">
                    <div className="flex items-center gap-1.5 text-[var(--hl-text-secondary)]">
                      <MessageSquare className="w-3.5 h-3.5 text-[var(--hl-text-muted)]" />
                      Fetched:{' '}
                      <strong className="text-[var(--hl-text)]">
                        {vid.fetchedCommentCount.toLocaleString()}
                        {typeof vid.totalVideoComments === 'number'
                          ? ` / ${vid.totalVideoComments.toLocaleString()}`
                          : ''}
                      </strong>
                    </div>
                    <div className="flex items-center gap-1.5 text-[var(--hl-text-secondary)]">
                      <AlertCircle className="w-3.5 h-3.5 text-[var(--hl-severe-fg)]" />
                      Harmful Comments:{' '}
                      <strong className="text-[var(--hl-severe-fg)]">
                        {vid.harmfulCommentCount.toLocaleString()}
                      </strong>
                    </div>
                    <div className="flex items-center gap-1.5 text-[var(--hl-text-secondary)] pt-0.5">
                      <span>Severity:</span>
                      <SeverityBadge severity={latestSeverityTab} size="sm" />
                    </div>
                  </div>

                  <button
                    type="button"
                    disabled={isCollecting}
                    onClick={() => void handleCollect(vid.videoId)}
                    className="hl-btn-primary rounded-lg px-4 py-2 text-xs font-semibold cursor-pointer inline-flex items-center gap-1.5 disabled:opacity-65"
                  >
                    {isCollecting ? (
                      <Loader2 className="w-3.5 h-3.5 animate-spin" />
                    ) : (
                      <FileCheck2 className="w-3.5 h-3.5" />
                    )}
                    {isCollecting ? 'Collecting…' : 'Collect Evidence'}
                  </button>
                </div>
              </article>
            );
          })}
        </div>
      )}
    </div>
  );
};

const DemoLatestDetectedView: React.FC = () => {
  const {
    videos,
    latestSeverityTab,
    setLatestSeverityTab,
    navigate,
    openEvidenceModalForVideo,
  } = useHarmLock();

  const [sortOrder, setSortOrder] = useState<SortOrder>('rank-desc');
  const [menuId, setMenuId] = useState<string | null>(null);

  const publicVideos = useMemo(() => videos.filter((v) => !v.isOwnChannel), [videos]);

  const counts = useMemo(
    () => ({
      Severe: publicVideos.filter((v) => v.severity === 'Severe').length,
      Moderate: publicVideos.filter((v) => v.severity === 'Moderate').length,
      Low: publicVideos.filter((v) => v.severity === 'Low').length,
    }),
    [publicVideos]
  );

  const rankedVideos = useMemo(() => {
    const subset = publicVideos.filter((v) => v.severity === latestSeverityTab);
    return [...subset].sort((a, b) => {
      if (sortOrder === 'newest') return b.publishedIso.localeCompare(a.publishedIso);
      if (sortOrder === 'harmful-desc') return b.harmfulComments - a.harmfulComments;
      if (a.priorityRankOrder !== b.priorityRankOrder) {
        return a.priorityRankOrder - b.priorityRankOrder;
      }
      return b.harmfulComments - a.harmfulComments;
    });
  }, [latestSeverityTab, publicVideos, sortOrder]);

  return (
    <div className="space-y-5 hl-animate-in">
      <PageHeader
        title="Latest Detected Content (View All)"
        description="Severity-ranked public videos ordered by priority within each severity category."
        backAction={{ label: 'Back to Dashboard', onClick: () => navigate('dashboard') }}
      />

      <section className="hl-card p-4 flex flex-col sm:flex-row sm:items-center justify-between gap-4">
        <div className="flex flex-wrap items-center gap-3">
          <span className="text-xs font-semibold text-[var(--hl-text-secondary)]">Severity:</span>
          <div
            role="tablist"
            aria-label="Filter detected videos by severity"
            className="inline-flex rounded-xl border border-[var(--hl-border)] bg-[var(--hl-surface-muted)] p-1 gap-1"
          >
            {(['Severe', 'Moderate', 'Low'] as RankedSeverity[]).map((sev) => {
              const selected = latestSeverityTab === sev;
              return (
                <button
                  key={sev}
                  type="button"
                  role="tab"
                  aria-selected={selected}
                  onClick={() => setLatestSeverityTab(sev)}
                  style={tabStyleFor(sev, selected)}
                  className={`rounded-lg px-3.5 py-1.5 text-xs font-semibold cursor-pointer transition-colors inline-flex items-center gap-2 border ${
                    selected
                      ? ''
                      : 'border-transparent text-[var(--hl-text-secondary)] hover:text-[var(--hl-text)]'
                  }`}
                >
                  <span>{sev}</span>
                  <span className="rounded-full bg-[var(--hl-surface)]/80 border border-[var(--hl-border)] px-1.5 py-0.5 text-[10px] tabular-nums">
                    {counts[sev]}
                  </span>
                </button>
              );
            })}
          </div>
        </div>

        <select
          value={sortOrder}
          onChange={(e) => setSortOrder(e.target.value as SortOrder)}
          className="hl-select text-xs w-auto"
        >
          <option value="rank-desc">Rank (High to Low)</option>
          <option value="harmful-desc">Harmful Comments (High to Low)</option>
          <option value="newest">Published Date (Newest)</option>
        </select>
      </section>

      {rankedVideos.length === 0 ? (
        <EmptyState
          title={`No ${latestSeverityTab} videos currently listed`}
          description="Try switching severity tabs or adding a new monitored incident on the Dashboard."
        />
      ) : (
        <div className="space-y-3">
          {rankedVideos.map((vid, idx) => (
            <article
              key={vid.id}
              className="hl-card-interactive p-4 sm:p-5 flex flex-col lg:flex-row lg:items-center justify-between gap-4"
            >
              <div className="flex items-start gap-3.5 min-w-0 flex-1">
                <div
                  style={rankStyleFor(latestSeverityTab)}
                  className="w-12 h-14 rounded-xl border flex flex-col items-center justify-center shrink-0"
                >
                  <span className="text-sm font-extrabold tabular-nums">
                    {formatOrdinalRank(idx + 1)}
                  </span>
                  <span className="text-[9px] uppercase tracking-wider opacity-80">Rank</span>
                </div>
                <VideoThumbnail
                  title={vid.title}
                  channelName={vid.channelName}
                  duration={vid.duration}
                  theme={vid.thumbnailTheme}
                  size="sm"
                />
                <div className="min-w-0 flex-1 space-y-1">
                  <h2 className="text-sm sm:text-base font-bold text-[var(--hl-text)] leading-snug">
                    {vid.title}
                  </h2>
                  <div className="text-xs text-[var(--hl-text-secondary)]">
                    Channel: <span className="text-[var(--hl-text)] font-medium">{vid.channelName}</span>
                  </div>
                </div>
              </div>
              <div className="flex items-center gap-2 shrink-0">
                <button
                  type="button"
                  onClick={() => openEvidenceModalForVideo(vid)}
                  className="hl-btn-primary rounded-lg px-4 py-2 text-xs font-semibold cursor-pointer inline-flex items-center gap-1.5"
                >
                  <FileCheck2 className="w-3.5 h-3.5" />
                  Generate Report
                </button>
                <div className="relative">
                  <button
                    type="button"
                    aria-label={`More actions for ${vid.title}`}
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
                    </div>
                  )}
                </div>
              </div>
            </article>
          ))}
        </div>
      )}
    </div>
  );
};

export const LatestDetectedPage: React.FC = () => {
  return isLiveBackendConfigured() ? <LiveLatestDetectedView /> : <DemoLatestDetectedView />;
};
