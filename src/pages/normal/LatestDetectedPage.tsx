import React, { useMemo, useState } from 'react';
import {
  AlertCircle,
  ExternalLink,
  FileCheck2,
  MessageSquare,
  MoreVertical,
} from 'lucide-react';
import { SeverityBadge } from '../../components/ui/Badges';
import { DemoNoticeBanner, EmptyState, PageHeader } from '../../components/ui/Primitives';
import { VideoThumbnail } from '../../components/VideoThumbnail';
import { useHarmLock } from '../../context/HarmLockContext';
import type { SeverityLevel } from '../../types/harmlock';

type RankedSeverity = Exclude<SeverityLevel, 'Neither'>;
type SortOrder = 'rank-desc' | 'newest' | 'harmful-desc';

function formatOrdinalRank(n: number): string {
  const s = ['th', 'st', 'nd', 'rd'];
  const v = n % 100;
  return n + (s[(v - 20) % 10] || s[v] || s[0]);
}

export const LatestDetectedPage: React.FC = () => {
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
      if (sortOrder === 'newest') {
        return b.publishedIso.localeCompare(a.publishedIso);
      }
      if (sortOrder === 'harmful-desc') {
        return b.harmfulComments - a.harmfulComments;
      }
      // Default: Rank (High to Low priority)
      if (a.priorityRankOrder !== b.priorityRankOrder) {
        return a.priorityRankOrder - b.priorityRankOrder;
      }
      return b.harmfulComments - a.harmfulComments;
    });
  }, [latestSeverityTab, publicVideos, sortOrder]);

  const severityTabs: Array<{ id: RankedSeverity; label: string; activeStyle: string }> = [
    {
      id: 'Severe',
      label: 'Severe',
      activeStyle: 'border-red-500/60 bg-red-500/20 text-red-200',
    },
    {
      id: 'Moderate',
      label: 'Moderate',
      activeStyle: 'border-amber-500/60 bg-amber-500/20 text-amber-200',
    },
    {
      id: 'Low',
      label: 'Low',
      activeStyle: 'border-emerald-500/60 bg-emerald-500/20 text-emerald-200',
    },
  ];

  return (
    <div className="space-y-5 hl-animate-in">
      <PageHeader
        title="Latest Detected Content (View All)"
        description="Severity-ranked public videos ordered by priority within each severity category."
        backAction={{ label: 'Back to Dashboard', onClick: () => navigate('dashboard') }}
      />

      <DemoNoticeBanner
        compact
        customText="Priority rankings and severity categories shown below represent illustrative sample data in Demo Mode—not live AI model confidence scores or legal conclusions."
      />

      {/* Severity Filter Tabs & Sort Bar (Matches Sketch 5) */}
      <section className="hl-card p-4 flex flex-col sm:flex-row sm:items-center justify-between gap-4">
        <div className="flex flex-wrap items-center gap-3">
          <span className="text-xs font-semibold text-[var(--hl-text-secondary)]">Severity:</span>
          <div role="tablist" aria-label="Filter detected videos by severity" className="inline-flex rounded-xl border border-[var(--hl-border-strong)] bg-[var(--hl-surface-muted)] p-1 gap-1">
            {severityTabs.map((tab) => {
              const selected = latestSeverityTab === tab.id;
              return (
                <button
                  key={tab.id}
                  type="button"
                  role="tab"
                  aria-selected={selected}
                  onClick={() => setLatestSeverityTab(tab.id)}
                  className={`rounded-lg px-3.5 py-1.5 text-xs font-semibold cursor-pointer transition-colors inline-flex items-center gap-2 border ${
                    selected
                      ? tab.activeStyle
                      : 'border-transparent text-[var(--hl-text-secondary)] hover:text-[var(--hl-text)]'
                  }`}
                >
                  <span>{tab.label}</span>
                  <span className="rounded-full bg-black/25 px-1.5 py-0.5 text-[10px] tabular-nums">
                    {counts[tab.id]}
                  </span>
                </button>
              );
            })}
          </div>
        </div>

        <div className="flex items-center gap-2.5">
          <label htmlFor="ranked-sort" className="text-xs font-semibold text-[var(--hl-text-secondary)] whitespace-nowrap">
            Sort by:
          </label>
          <select
            id="ranked-sort"
            value={sortOrder}
            onChange={(e) => setSortOrder(e.target.value as SortOrder)}
            className="hl-select text-xs w-auto"
          >
            <option value="rank-desc">Rank (High to Low)</option>
            <option value="harmful-desc">Harmful Comments (High to Low)</option>
            <option value="newest">Published Date (Newest)</option>
          </select>
        </div>
      </section>

      {/* Ranked Video Cards */}
      {rankedVideos.length === 0 ? (
        <EmptyState
          title={`No ${latestSeverityTab} videos currently listed`}
          description="Try switching severity tabs or adding a new monitored incident on the Dashboard."
        />
      ) : (
        <div className="space-y-3.5">
          {rankedVideos.map((vid, idx) => {
            const rankNumber = idx + 1;
            const rankBadgeColor =
              latestSeverityTab === 'Severe'
                ? 'from-red-600/35 to-red-900/35 border-red-500/45 text-red-200'
                : latestSeverityTab === 'Moderate'
                ? 'from-amber-600/30 to-amber-900/30 border-amber-500/45 text-amber-200'
                : 'from-emerald-600/30 to-emerald-900/30 border-emerald-500/45 text-emerald-200';

            return (
              <article
                key={vid.id}
                className="hl-card-interactive p-4 sm:p-5 flex flex-col lg:flex-row lg:items-center justify-between gap-4"
              >
                <div className="flex items-start gap-3.5 min-w-0 flex-1">
                  {/* Rank Indicator Ribbon */}
                  <div
                    className={`w-12 h-14 rounded-xl bg-gradient-to-b border flex flex-col items-center justify-center shrink-0 ${rankBadgeColor}`}
                    title={`Priority Rank #${rankNumber} in ${latestSeverityTab}`}
                  >
                    <span className="text-sm font-extrabold tabular-nums">
                      {formatOrdinalRank(rankNumber)}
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
                    <div className="flex flex-wrap items-center gap-2 text-xs text-[var(--hl-text-secondary)]">
                      <a
                        href={vid.youtubeUrl}
                        target="_blank"
                        rel="noopener noreferrer"
                        className="inline-flex items-center gap-1 text-red-300 hover:text-red-200 font-medium"
                      >
                        YouTube Link
                        <ExternalLink className="w-3 h-3" />
                      </a>
                      <span>•</span>
                      <span>
                        {vid.publishedAt} ({vid.publishedRelative})
                      </span>
                    </div>
                  </div>
                </div>

                {/* Metrics & Generate Report CTA */}
                <div className="flex flex-wrap items-center justify-between lg:justify-end gap-4 shrink-0">
                  <div className="space-y-1 text-xs tabular-nums border-l border-[var(--hl-border)] pl-3.5 min-w-[170px]">
                    <div className="flex items-center gap-1.5 text-[var(--hl-text-secondary)]">
                      <MessageSquare className="w-3.5 h-3.5 text-slate-400" />
                      Total Comments:{' '}
                      <strong className="text-[var(--hl-text)]">
                        {vid.totalComments.toLocaleString()}
                      </strong>
                    </div>
                    <div className="flex items-center gap-1.5 text-[var(--hl-text-secondary)]">
                      <AlertCircle className="w-3.5 h-3.5 text-red-400" />
                      Harmful Comments:{' '}
                      <strong className="text-red-300">
                        {vid.harmfulComments.toLocaleString()}
                      </strong>
                    </div>
                    <div className="flex items-center gap-1.5 text-[var(--hl-text-secondary)] pt-0.5">
                      <span>Severity:</span>
                      <SeverityBadge severity={vid.severity} size="sm" />
                    </div>
                  </div>

                  <div className="flex items-center gap-2">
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
                          <a
                            href={vid.youtubeUrl}
                            target="_blank"
                            rel="noopener noreferrer"
                            onClick={() => setMenuId(null)}
                            className="block w-full text-left rounded-lg px-3 py-1.5 text-xs text-[var(--hl-text)] hover:bg-[var(--hl-surface-hover)]"
                          >
                            View Original Video
                          </a>
                        </div>
                      )}
                    </div>
                  </div>
                </div>
              </article>
            );
          })}
        </div>
      )}
    </div>
  );
};
