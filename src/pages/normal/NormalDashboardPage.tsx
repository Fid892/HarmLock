import React, { useState } from 'react';
import {
  AlertTriangle,
  ArrowRight,
  Bookmark,
  Calendar,
  ExternalLink,
  FileEdit,
  FilePlus2,
  FileText,
  Info,
  Loader2,
  MoreVertical,
  PauseCircle,
  PlayCircle,
  PlusSquare,
  RefreshCw,
  Search,
  ShieldAlert,
  Tag,
  Trash2,
  User,
  Video,
} from 'lucide-react';
import { SeverityBadge, StatusBadge } from '../../components/ui/Badges';
import { EmptyState, ErrorState, PageHeader } from '../../components/ui/Primitives';
import { VideoThumbnail } from '../../components/VideoThumbnail';
import { useHarmLock } from '../../context/HarmLockContext';
import { isLiveBackendConfigured } from '../../services/apiClient';
import { runYouTubeDetection } from '../../services/youtubeDetectionService';
import type { MonitoringMode } from '../../types/harmlock';

function formatDisplayDate(iso: string): string {
  if (!iso) return '';
  const dt = new Date(`${iso}T00:00:00`);
  if (Number.isNaN(dt.getTime())) return iso;
  return dt.toLocaleDateString('en-GB', {
    day: '2-digit',
    month: 'short',
    year: 'numeric',
  });
}

function formatBackendDate(iso: string): string {
  const dt = new Date(iso);
  if (Number.isNaN(dt.getTime())) return iso;
  return dt.toLocaleString('en-GB', {
    day: '2-digit',
    month: 'short',
    year: 'numeric',
    hour: '2-digit',
    minute: '2-digit',
    hour12: true,
  });
}

const LiveDashboardView: React.FC = () => {
  const {
    profile,
    backendIncidents,
    liveDetectedVideos,
    activeLiveQuery,
    lastLiveCheckAt,
    dashboardLoading,
    dashboardError,
    refreshDashboardData,
    recordLiveDetectionResults,
    collectEvidenceForYouTubeVideo,
    reports,
    notifications,
    navigate,
    openEvidenceModalForIncident,
    pushToast,
  } = useHarmLock();

  const [selectedIncidentId, setSelectedIncidentId] = useState<number | null>(null);
  const [personOrChannel, setPersonOrChannel] = useState('');
  const [issueOrKeyword, setIssueOrKeyword] = useState('');
  const [monitoringMode, setMonitoringMode] = useState<MonitoringMode>('from-date');
  const [fromDate, setFromDate] = useState(() => new Date().toISOString().slice(0, 10));
  const [formError, setFormError] = useState('');
  const [monitorLoading, setMonitorLoading] = useState(false);
  const [collectingVideoId, setCollectingVideoId] = useState<string | null>(null);

  const activeIncident =
    backendIncidents.find((inc) => inc.id === selectedIncidentId) || backendIncidents[0] || null;

  const severeVideosCount = liveDetectedVideos.filter(
    (v) => v.highestSeverity === 'Severe'
  ).length;
  const savedDraftsCount = reports.filter((r) => r.status === 'Draft').length;

  const latestVideos = liveDetectedVideos.slice(0, 4);
  const recentAlerts = notifications.slice(0, 3);

  const handleRefresh = async () => {
    setFormError('');
    await refreshDashboardData();
    if (activeLiveQuery) {
      setMonitorLoading(true);
      try {
        const res = await runYouTubeDetection(activeLiveQuery);
        if (!res.ok || !res.data) {
          pushToast({
            variant: 'error',
            title: 'YouTube refresh failed',
            description: res.error || 'Could not retrieve updated YouTube results.',
          });
          return;
        }
        recordLiveDetectionResults(res.data.videos || [], activeLiveQuery);
        pushToast({
          variant: 'success',
          title: 'Monitoring results updated',
          description: `Retrieved ${res.data.videos?.length || 0} real YouTube video(s).`,
        });
      } finally {
        setMonitorLoading(false);
      }
    }
  };

  const handleAddMonitor = async (e: React.FormEvent) => {
    e.preventDefault();
    setFormError('');
    if (!personOrChannel.trim() && !issueOrKeyword.trim()) {
      setFormError('Enter at least a Person / Channel Name or an Issue / Keyword to monitor.');
      return;
    }
    if (monitoringMode === 'from-date' && !fromDate) {
      setFormError('Please select a monitoring start date.');
      return;
    }

    const query = {
      person_name: personOrChannel.trim(),
      keyword: issueOrKeyword.trim(),
      monitoring_mode: monitoringMode,
      from_date: monitoringMode === 'from-date' ? fromDate : '',
      classify_comments: true,
    };

    setMonitorLoading(true);
    try {
      const res = await runYouTubeDetection(query);
      if (!res.ok || !res.data) {
        setFormError(
          res.error ||
            'YouTube detection failed. Verify the backend and YOUTUBE_API_KEY configuration.'
        );
        return;
      }

      const videosReturned = res.data.videos || [];
      recordLiveDetectionResults(videosReturned, query);
      if (res.data.mlError) {
        pushToast({
          variant: 'warning',
          title: 'ML classification unavailable',
          description: res.data.mlError,
        });
      } else {
        const harmfulTotal = videosReturned.reduce(
          (sum, v) => sum + (v.harmfulCommentCount || 0),
          0
        );
        pushToast({
          variant: 'success',
          title: `Scanned ${videosReturned.length} YouTube video${videosReturned.length === 1 ? '' : 's'}`,
          description:
            harmfulTotal > 0
              ? `Detected ${harmfulTotal} harmful comment(s). Click Collect Evidence on any video to preserve it.`
              : 'No harmful comments detected in the fetched comments.',
        });
      }
      setPersonOrChannel('');
      setIssueOrKeyword('');
    } finally {
      setMonitorLoading(false);
    }
  };

  const handleCollect = async (videoId: string) => {
    const vid = liveDetectedVideos.find((v) => v.videoId === videoId);
    if (!vid) return;
    setCollectingVideoId(videoId);
    try {
      await collectEvidenceForYouTubeVideo(vid);
    } finally {
      setCollectingVideoId(null);
    }
  };

  return (
    <div className="space-y-6 hl-animate-in">
      <PageHeader
        title={`Welcome back, ${profile.name.split(' ')[0]}`}
        description="Monitor public YouTube content, review real ML detections, and collect verified evidence."
        actions={
          <button
            type="button"
            disabled={dashboardLoading || monitorLoading}
            onClick={() => void handleRefresh()}
            className="inline-flex items-center gap-2 rounded-lg border border-[var(--hl-border-strong)] bg-[var(--hl-surface)] hover:bg-[var(--hl-surface-hover)] px-3.5 py-2 text-xs font-semibold text-[var(--hl-text)] cursor-pointer transition-colors disabled:opacity-60 disabled:cursor-not-allowed"
          >
            <RefreshCw
              className={`w-3.5 h-3.5 text-[var(--hl-accent-fg)] ${
                dashboardLoading || monitorLoading ? 'animate-spin' : ''
              }`}
            />
            Check for Updates
          </button>
        }
      />

      {dashboardError && (
        <ErrorState
          title="Could Not Load Live Dashboard Data"
          description={dashboardError}
          action={
            <button
              type="button"
              onClick={() => void refreshDashboardData()}
              className="rounded-lg bg-red-600 hover:bg-red-700 px-3.5 py-1.5 text-xs font-semibold text-white cursor-pointer"
            >
              Retry
            </button>
          }
        />
      )}

      {/* Balanced Compact Summary Strip */}
      <section className="grid grid-cols-2 lg:grid-cols-4 gap-3.5">
        <div className="hl-card px-4 py-3.5 flex items-center justify-between gap-3">
          <div>
            <div className="text-[11px] font-medium text-[var(--hl-text-secondary)]">
              Saved Incidents
            </div>
            <div className="text-xl font-bold text-[var(--hl-text)] mt-0.5 tabular-nums">
              {backendIncidents.length}
            </div>
          </div>
          <div className="w-9 h-9 rounded-xl hl-pill-accent flex items-center justify-center shrink-0">
            <Bookmark className="w-4 h-4" />
          </div>
        </div>

        <button
          type="button"
          onClick={() => navigate('latest-detected')}
          className="text-left hl-card-interactive px-4 py-3.5 flex items-center justify-between gap-3 cursor-pointer"
        >
          <div>
            <div className="text-[11px] font-medium text-[var(--hl-text-secondary)]">
              Detected Videos
            </div>
            <div className="text-xl font-bold text-[var(--hl-text)] mt-0.5 tabular-nums">
              {liveDetectedVideos.length}
            </div>
          </div>
          <div className="w-9 h-9 rounded-xl hl-pill-violet flex items-center justify-center shrink-0">
            <Video className="w-4 h-4" />
          </div>
        </button>

        <button
          type="button"
          onClick={() => navigate('latest-detected', { severityTab: 'Severe' })}
          className="text-left hl-card-interactive px-4 py-3.5 flex items-center justify-between gap-3 cursor-pointer"
        >
          <div>
            <div className="text-[11px] font-medium text-[var(--hl-text-secondary)]">
              Severe Detections
            </div>
            <div className="text-xl font-bold text-[var(--hl-severe-fg)] mt-0.5 tabular-nums">
              {severeVideosCount}
            </div>
          </div>
          <div
            className="w-9 h-9 rounded-xl border flex items-center justify-center shrink-0"
            style={{
              color: 'var(--hl-severe-fg)',
              backgroundColor: 'var(--hl-severe-bg)',
              borderColor: 'var(--hl-severe-border)',
            }}
          >
            <ShieldAlert className="w-4 h-4" />
          </div>
        </button>

        <button
          type="button"
          onClick={() => navigate('reports', { reportsFilter: 'drafts' })}
          className="text-left hl-card-interactive px-4 py-3.5 flex items-center justify-between gap-3 cursor-pointer"
        >
          <div>
            <div className="text-[11px] font-medium text-[var(--hl-text-secondary)]">
              Saved Drafts
            </div>
            <div className="text-xl font-bold text-[var(--hl-text)] mt-0.5 tabular-nums">
              {savedDraftsCount}
            </div>
          </div>
          <div className="w-9 h-9 rounded-xl hl-pill-warning flex items-center justify-center shrink-0">
            <FileEdit className="w-4 h-4" />
          </div>
        </button>
      </section>

      {/* Active Backend Incident */}
      {activeIncident ? (
        <section className="hl-card p-4 sm:p-5 space-y-3">
          <div className="flex flex-col lg:flex-row lg:items-center justify-between gap-4">
            <div className="flex items-start gap-3.5 min-w-0">
              <div className="w-10 h-10 rounded-xl hl-pill-accent flex items-center justify-center shrink-0 mt-0.5">
                <Bookmark className="w-4 h-4" />
              </div>
              <div className="min-w-0">
                <div className="text-[11px] font-semibold uppercase tracking-wider text-[var(--hl-text-muted)]">
                  Active Saved Incident
                </div>
                <h2 className="text-base font-bold text-[var(--hl-text)] truncate">
                  {activeIncident.title}
                </h2>
                <div className="text-xs text-[var(--hl-text-secondary)] mt-0.5">
                  Evidence preserved:{' '}
                  <strong className="text-[var(--hl-text)]">
                    {activeIncident.evidence_count}
                  </strong>
                  <span className="mx-2 text-[var(--hl-text-muted)]">•</span>
                  Created: {formatBackendDate(activeIncident.created_at)}
                  {lastLiveCheckAt && (
                    <>
                      <span className="mx-2 text-[var(--hl-text-muted)]">•</span>
                      Last checked: {lastLiveCheckAt}
                    </>
                  )}
                </div>
              </div>
            </div>

            <div className="flex flex-wrap items-center gap-3">
              <StatusBadge status={activeIncident.status || 'Open'} />
              <button
                type="button"
                onClick={() =>
                  openEvidenceModalForIncident({
                    incidentId: activeIncident.id,
                    title: activeIncident.title,
                  })
                }
                className="inline-flex items-center gap-1.5 rounded-lg border border-[var(--hl-border-strong)] bg-[var(--hl-surface-muted)] hover:bg-[var(--hl-surface-hover)] px-3 py-1.5 text-xs font-semibold text-[var(--hl-text)] cursor-pointer"
              >
                <FileText className="w-3.5 h-3.5 text-[var(--hl-accent-fg)]" />
                View Timeline
              </button>
            </div>
          </div>

          {backendIncidents.length > 1 && (
            <div className="pt-2.5 border-t border-[var(--hl-border)] flex flex-wrap items-center gap-2">
              <span className="text-[11px] font-medium text-[var(--hl-text-muted)] mr-1">
                Saved Incidents ({backendIncidents.length}):
              </span>
              {backendIncidents.map((inc) => {
                const selected = inc.id === activeIncident.id;
                return (
                  <button
                    key={inc.id}
                    type="button"
                    onClick={() => setSelectedIncidentId(inc.id)}
                    className={`rounded-full px-3 py-1 text-xs font-medium cursor-pointer transition-colors ${
                      selected
                        ? 'hl-pill-accent font-semibold'
                        : 'bg-[var(--hl-surface-muted)] text-[var(--hl-text-secondary)] border border-[var(--hl-border)] hover:text-[var(--hl-text)]'
                    }`}
                  >
                    {inc.title}
                  </button>
                );
              })}
            </div>
          )}
        </section>
      ) : (
        <EmptyState
          title="No Saved Incidents Yet"
          description="Run a live YouTube scan below or in Search & Detect, then click Collect Evidence on a flagged video to create your first verified incident."
        />
      )}

      {/* Monitor a New Person / Issue Form (Real POST /api/youtube/detect) */}
      <section className="hl-card p-4 sm:p-5">
        <form onSubmit={(e) => void handleAddMonitor(e)} className="space-y-3.5">
          <div className="grid grid-cols-1 lg:grid-cols-12 gap-3 items-center">
            <div className="lg:col-span-4 flex items-center gap-2">
              <PlusSquare className="w-4 h-4 text-[var(--hl-violet-fg)] shrink-0" />
              <h2 className="text-sm font-bold text-[var(--hl-text)]">
                Scan YouTube for Person / Issue
              </h2>
            </div>

            <div className="lg:col-span-4 relative">
              <User className="w-4 h-4 text-[var(--hl-text-muted)] absolute left-3 top-1/2 -translate-y-1/2 pointer-events-none" />
              <input
                type="text"
                value={personOrChannel}
                onChange={(e) => {
                  setPersonOrChannel(e.target.value);
                  setFormError('');
                }}
                aria-label="Person Name"
                placeholder="Person Name"
                className="hl-input pl-9"
              />
            </div>

            <div className="lg:col-span-4 relative">
              <Tag className="w-4 h-4 text-[var(--hl-text-muted)] absolute left-3 top-1/2 -translate-y-1/2 pointer-events-none" />
              <input
                type="text"
                value={issueOrKeyword}
                onChange={(e) => {
                  setIssueOrKeyword(e.target.value);
                  setFormError('');
                }}
                aria-label="Issue or Keyword"
                placeholder="Issue / Keyword"
                className="hl-input pl-9"
              />
            </div>
          </div>

          <div className="flex flex-col lg:flex-row lg:items-center justify-between gap-3 pt-1">
            <div className="flex flex-wrap items-center gap-4 text-xs">
              <span className="font-semibold text-[var(--hl-text)]">Monitoring Period:</span>

              <label className="inline-flex items-center gap-2 cursor-pointer text-[var(--hl-text)]">
                <input
                  type="radio"
                  name="dash-monitoring-mode"
                  checked={monitoringMode === 'from-date'}
                  onChange={() => setMonitoringMode('from-date')}
                  className="accent-indigo-600"
                />
                From a specific date
              </label>

              <label className="inline-flex items-center gap-2 cursor-pointer text-[var(--hl-text)]">
                <input
                  type="radio"
                  name="dash-monitoring-mode"
                  checked={monitoringMode === 'daily'}
                  onChange={() => setMonitoringMode('daily')}
                  className="accent-indigo-600"
                />
                <span>Daily (New content only)</span>
                <span title="Scans newly published videos matching this person or keyword.">
                  <Info className="w-3.5 h-3.5 text-[var(--hl-text-muted)]" />
                </span>
              </label>
            </div>

            <div className="flex flex-wrap items-center gap-3">
              {monitoringMode === 'from-date' && (
                <div className="flex items-center gap-2">
                  <label htmlFor="dash-from-date" className="text-xs text-[var(--hl-text-secondary)]">
                    From:
                  </label>
                  <input
                    id="dash-from-date"
                    type="date"
                    value={fromDate}
                    onChange={(e) => setFromDate(e.target.value)}
                    className="hl-input w-auto py-1.5 text-xs"
                  />
                </div>
              )}

              <button
                type="submit"
                disabled={monitorLoading}
                className="hl-btn-primary rounded-lg px-4 py-2 text-xs font-semibold cursor-pointer inline-flex items-center gap-1.5 disabled:opacity-65 disabled:cursor-not-allowed"
              >
                {monitorLoading && <Loader2 className="w-3.5 h-3.5 animate-spin" />}
                {monitorLoading ? 'Scanning YouTube…' : 'Scan & Detect'}
              </button>
            </div>
          </div>

          {formError && (
            <p className="text-xs text-[var(--hl-danger-fg)] flex items-center gap-1.5" role="alert">
              <AlertTriangle className="w-3.5 h-3.5 shrink-0" />
              {formError}
            </p>
          )}
        </form>
      </section>

      {/* Main Content Grid */}
      <div className="grid grid-cols-1 xl:grid-cols-12 gap-5 items-start">
        <section className="xl:col-span-7 hl-card p-5 space-y-3">
          <div className="flex items-center justify-between gap-2">
            <h2 className="text-base font-bold text-[var(--hl-text)]">
              Latest Detected Content
            </h2>
            <button
              type="button"
              onClick={() => navigate('latest-detected')}
              className="inline-flex items-center gap-1 text-xs font-semibold text-[var(--hl-accent-fg)] hover:underline cursor-pointer"
            >
              View All
              <ArrowRight className="w-3.5 h-3.5" />
            </button>
          </div>

          {latestVideos.length === 0 ? (
            <EmptyState
              title="No Live Detections Yet"
              description="Scan a person, channel, or keyword above (or in Search & Detect) to fetch real YouTube videos and ML severity results."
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
            <div className="divide-y divide-[var(--hl-border)]">
              {latestVideos.map((vid) => {
                const isCollecting = collectingVideoId === vid.videoId;
                return (
                  <div
                    key={vid.videoId}
                    className="py-3.5 first:pt-1 last:pb-1 flex flex-col sm:flex-row sm:items-center justify-between gap-3"
                  >
                    <div className="flex items-start gap-3 min-w-0 flex-1">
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
                      <div className="min-w-0 flex-1">
                        <h3 className="text-sm font-semibold text-[var(--hl-text)] leading-snug line-clamp-2">
                          {vid.title}
                        </h3>
                        <div className="mt-1 flex flex-wrap items-center gap-2 text-xs text-[var(--hl-text-secondary)]">
                          <a
                            href={vid.youtubeUrl}
                            target="_blank"
                            rel="noopener noreferrer"
                            className="inline-flex items-center gap-1 text-[var(--hl-danger-fg)] hover:underline font-medium"
                          >
                            YouTube
                            <ExternalLink className="w-3 h-3" />
                          </a>
                          <span>•</span>
                          <span>{vid.channelName}</span>
                          <span>•</span>
                          <span>{vid.publishedAt}</span>
                        </div>
                        <div className="mt-0.5 text-[11px] text-[var(--hl-text-muted)] tabular-nums">
                          Fetched: {vid.fetchedCommentCount} • Harmful: {vid.harmfulCommentCount}
                        </div>
                      </div>
                    </div>

                    <div className="flex items-center gap-2 shrink-0">
                      {vid.highestSeverity ? (
                        <SeverityBadge severity={vid.highestSeverity} size="sm" />
                      ) : (
                        <span className="rounded-full border border-[var(--hl-border-strong)] px-2 py-0.5 text-[10px] font-medium text-[var(--hl-text-muted)]">
                          Unclassified
                        </span>
                      )}
                      <button
                        type="button"
                        disabled={isCollecting}
                        onClick={() => void handleCollect(vid.videoId)}
                        className="inline-flex items-center gap-1.5 rounded-lg border border-[var(--hl-border-strong)] bg-[var(--hl-surface-muted)] hover:bg-[var(--hl-surface-hover)] px-3 py-1.5 text-xs font-semibold text-[var(--hl-text)] cursor-pointer transition-colors disabled:opacity-60"
                      >
                        {isCollecting ? (
                          <Loader2 className="w-3.5 h-3.5 animate-spin text-[var(--hl-accent-fg)]" />
                        ) : (
                          <FileText className="w-3.5 h-3.5 text-[var(--hl-accent-fg)]" />
                        )}
                        {isCollecting ? 'Collecting…' : 'Collect Evidence'}
                      </button>
                    </div>
                  </div>
                );
              })}
            </div>
          )}
        </section>

        <div className="xl:col-span-5 space-y-5">
          {/* Recent Alerts */}
          <section className="hl-card p-5 space-y-3">
            <div className="flex items-center justify-between gap-2">
              <h2 className="text-base font-bold text-[var(--hl-text)]">Recent Alerts</h2>
              <button
                type="button"
                onClick={() => navigate('notifications')}
                className="inline-flex items-center gap-1 text-xs font-semibold text-[var(--hl-accent-fg)] hover:underline cursor-pointer"
              >
                View All
                <ArrowRight className="w-3.5 h-3.5" />
              </button>
            </div>

            {recentAlerts.length === 0 ? (
              <EmptyState
                title="No Alerts Yet"
                description="Real alerts appear automatically when harmful comments are detected, evidence is collected, or reports are generated."
              />
            ) : (
              <div className="divide-y divide-[var(--hl-border)]">
                {recentAlerts.map((alert) => (
                  <button
                    key={alert.id}
                    type="button"
                    onClick={() => navigate(alert.targetRoute)}
                    className="w-full text-left py-3 first:pt-1 last:pb-1 hover:bg-[var(--hl-surface-hover)]/60 rounded-lg px-2 -mx-2 flex items-start justify-between gap-3 cursor-pointer transition-colors"
                  >
                    <div className="flex items-start gap-2.5 min-w-0">
                      <AlertTriangle
                        className={`w-4 h-4 shrink-0 mt-0.5 ${
                          alert.severity === 'Severe'
                            ? 'text-[var(--hl-severe-fg)]'
                            : 'text-[var(--hl-moderate-fg)]'
                        }`}
                      />
                      <div className="min-w-0">
                        <div className="text-xs font-semibold text-[var(--hl-text)] truncate">
                          {alert.title}
                        </div>
                        <div className="text-[11px] text-[var(--hl-text-secondary)] mt-0.5 line-clamp-1">
                          {alert.description}
                        </div>
                      </div>
                    </div>
                    <span className="text-[11px] text-[var(--hl-text-muted)] shrink-0">
                      {alert.timestamp}
                    </span>
                  </button>
                ))}
              </div>
            )}
          </section>

          {/* Quick Actions */}
          <section className="hl-card p-5 space-y-3">
            <h2 className="text-base font-bold text-[var(--hl-text)]">Quick Actions</h2>
            <div className="grid grid-cols-1 sm:grid-cols-3 xl:grid-cols-1 gap-2.5">
              <button
                type="button"
                onClick={() => navigate('search')}
                className="text-left rounded-xl border border-[var(--hl-border)] bg-[var(--hl-surface-muted)] hover:border-[var(--hl-accent-border)] hover:bg-[var(--hl-accent-bg)]/50 p-3 flex items-start gap-3 cursor-pointer transition-colors"
              >
                <div className="w-8 h-8 rounded-lg hl-pill-accent flex items-center justify-center shrink-0">
                  <Search className="w-4 h-4" />
                </div>
                <div>
                  <div className="text-xs font-bold text-[var(--hl-text)]">Search &amp; Detect</div>
                  <div className="text-[11px] text-[var(--hl-text-secondary)] mt-0.5">
                    Scan public YouTube content by person, channel, or keyword
                  </div>
                </div>
              </button>

              <button
                type="button"
                onClick={() => navigate('reports', { reportsFilter: 'drafts' })}
                className="text-left rounded-xl border border-[var(--hl-border)] bg-[var(--hl-surface-muted)] hover:border-[var(--hl-violet-border)] hover:bg-[var(--hl-violet-bg)]/50 p-3 flex items-start gap-3 cursor-pointer transition-colors"
              >
                <div className="w-8 h-8 rounded-lg hl-pill-violet flex items-center justify-center shrink-0">
                  <FileEdit className="w-4 h-4" />
                </div>
                <div>
                  <div className="text-xs font-bold text-[var(--hl-text)]">Review Drafts</div>
                  <div className="text-[11px] text-[var(--hl-text-secondary)] mt-0.5">
                    Continue and edit saved report drafts
                  </div>
                </div>
              </button>

              <button
                type="button"
                onClick={() =>
                  activeIncident
                    ? openEvidenceModalForIncident({
                        incidentId: activeIncident.id,
                        title: activeIncident.title,
                      })
                    : navigate('search')
                }
                className="text-left rounded-xl border border-[var(--hl-border)] bg-[var(--hl-surface-muted)] hover:border-[var(--hl-accent-border)] hover:bg-[var(--hl-accent-bg)]/50 p-3 flex items-start gap-3 cursor-pointer transition-colors"
              >
                <div className="w-8 h-8 rounded-lg hl-pill-accent flex items-center justify-center shrink-0">
                  <FilePlus2 className="w-4 h-4" />
                </div>
                <div>
                  <div className="text-xs font-bold text-[var(--hl-text)]">Generate Report</div>
                  <div className="text-[11px] text-[var(--hl-text-secondary)] mt-0.5">
                    {activeIncident
                      ? 'Review collected evidence and create a cyberbullying report'
                      : 'Scan YouTube and collect evidence first'}
                  </div>
                </div>
              </button>
            </div>
          </section>
        </div>
      </div>
    </div>
  );
};

const DemoDashboardView: React.FC = () => {
  const {
    profile,
    monitoredIncidents,
    activeIncidentId,
    setActiveIncidentId,
    addMonitoredIncident,
    toggleIncidentStatus,
    deleteMonitoredIncident,
    refreshMonitoringMatches,
    videos,
    reports,
    notifications,
    navigate,
    openEvidenceModalForVideo,
    pushToast,
  } = useHarmLock();

  const [personOrChannel, setPersonOrChannel] = useState('');
  const [issueOrKeyword, setIssueOrKeyword] = useState('');
  const [monitoringMode, setMonitoringMode] = useState<MonitoringMode>('from-date');
  const [fromDate, setFromDate] = useState('2026-10-02');
  const [formError, setFormError] = useState('');
  const [incidentMenuOpen, setIncidentMenuOpen] = useState(false);
  const [videoMenuId, setVideoMenuId] = useState<string | null>(null);

  const activeIncident =
    monitoredIncidents.find((i) => i.id === activeIncidentId) || monitoredIncidents[0];

  const publicVideos = videos.filter((v) => !v.isOwnChannel);
  const matchedVideos = activeIncident
    ? publicVideos.filter((v) => {
        if (v.incidentId === activeIncident.id) return true;
        const terms = [
          activeIncident.personOrChannel,
          ...activeIncident.issueOrKeyword.split(','),
        ]
          .map((t) => t.trim().toLowerCase())
          .filter(Boolean);
        return terms.some(
          (term) =>
            v.title.toLowerCase().includes(term) ||
            v.keywords.some((k) => k.toLowerCase().includes(term)) ||
            v.persons.some((p) => p.toLowerCase().includes(term))
        );
      })
    : publicVideos;

  const latestVideos = (matchedVideos.length > 0 ? matchedVideos : publicVideos).slice(0, 4);

  const recentAlerts = notifications
    .filter((n) => n.roleScope === 'both' || n.roleScope === 'normal')
    .slice(0, 3);

  const severeVideosCount = publicVideos.filter((v) => v.severity === 'Severe').length;
  const savedDraftsCount = reports.filter((r) => r.status === 'Draft').length;

  const handleAddMonitor = (e: React.FormEvent) => {
    e.preventDefault();
    setFormError('');
    if (!personOrChannel.trim() && !issueOrKeyword.trim()) {
      setFormError('Enter at least a Person / Channel Name or an Issue / Keyword to monitor.');
      return;
    }
    if (monitoringMode === 'from-date' && !fromDate) {
      setFormError('Please select a monitoring start date.');
      return;
    }
    addMonitoredIncident({
      personOrChannel,
      issueOrKeyword,
      monitoringMode,
      fromDate,
    });
    setPersonOrChannel('');
    setIssueOrKeyword('');
  };

  return (
    <div className="space-y-6 hl-animate-in">
      <PageHeader
        title={`Welcome back, ${profile.name.split(' ')[0]}`}
        description="Monitor a specific person or issue and review newly detected public YouTube content."
        actions={
          <button
            type="button"
            onClick={refreshMonitoringMatches}
            className="inline-flex items-center gap-2 rounded-lg border border-[var(--hl-border-strong)] bg-[var(--hl-surface)] hover:bg-[var(--hl-surface-hover)] px-3.5 py-2 text-xs font-semibold text-[var(--hl-text)] cursor-pointer transition-colors"
          >
            <RefreshCw className="w-3.5 h-3.5 text-[var(--hl-accent-fg)]" />
            Check for Updates
          </button>
        }
      />

      <section className="grid grid-cols-2 lg:grid-cols-4 gap-3.5">
        <div className="hl-card px-4 py-3.5 flex items-center justify-between gap-3">
          <div>
            <div className="text-[11px] font-medium text-[var(--hl-text-secondary)]">
              Monitored Incidents
            </div>
            <div className="text-xl font-bold text-[var(--hl-text)] mt-0.5 tabular-nums">
              {monitoredIncidents.length}
            </div>
          </div>
          <div className="w-9 h-9 rounded-xl hl-pill-accent flex items-center justify-center shrink-0">
            <Bookmark className="w-4 h-4" />
          </div>
        </div>

        <button
          type="button"
          onClick={() => navigate('latest-detected')}
          className="text-left hl-card-interactive px-4 py-3.5 flex items-center justify-between gap-3 cursor-pointer"
        >
          <div>
            <div className="text-[11px] font-medium text-[var(--hl-text-secondary)]">
              Detected Videos
            </div>
            <div className="text-xl font-bold text-[var(--hl-text)] mt-0.5 tabular-nums">
              {publicVideos.length}
            </div>
          </div>
          <div className="w-9 h-9 rounded-xl hl-pill-violet flex items-center justify-center shrink-0">
            <Video className="w-4 h-4" />
          </div>
        </button>

        <button
          type="button"
          onClick={() => navigate('latest-detected', { severityTab: 'Severe' })}
          className="text-left hl-card-interactive px-4 py-3.5 flex items-center justify-between gap-3 cursor-pointer"
        >
          <div>
            <div className="text-[11px] font-medium text-[var(--hl-text-secondary)]">
              Severe Detections
            </div>
            <div className="text-xl font-bold text-[var(--hl-severe-fg)] mt-0.5 tabular-nums">
              {severeVideosCount}
            </div>
          </div>
          <div
            className="w-9 h-9 rounded-xl border flex items-center justify-center shrink-0"
            style={{
              color: 'var(--hl-severe-fg)',
              backgroundColor: 'var(--hl-severe-bg)',
              borderColor: 'var(--hl-severe-border)',
            }}
          >
            <ShieldAlert className="w-4 h-4" />
          </div>
        </button>

        <button
          type="button"
          onClick={() => navigate('reports', { reportsFilter: 'drafts' })}
          className="text-left hl-card-interactive px-4 py-3.5 flex items-center justify-between gap-3 cursor-pointer"
        >
          <div>
            <div className="text-[11px] font-medium text-[var(--hl-text-secondary)]">
              Saved Drafts
            </div>
            <div className="text-xl font-bold text-[var(--hl-text)] mt-0.5 tabular-nums">
              {savedDraftsCount}
            </div>
          </div>
          <div className="w-9 h-9 rounded-xl hl-pill-warning flex items-center justify-center shrink-0">
            <FileEdit className="w-4 h-4" />
          </div>
        </button>
      </section>

      {activeIncident ? (
        <section className="hl-card p-4 sm:p-5 space-y-3">
          <div className="flex flex-col lg:flex-row lg:items-center justify-between gap-4">
            <div className="flex items-start gap-3.5 min-w-0">
              <div className="w-10 h-10 rounded-xl hl-pill-accent flex items-center justify-center shrink-0 mt-0.5">
                <Bookmark className="w-4 h-4" />
              </div>
              <div className="min-w-0">
                <div className="text-[11px] font-semibold uppercase tracking-wider text-[var(--hl-text-muted)]">
                  Active Monitored Incident
                </div>
                <h2 className="text-base font-bold text-[var(--hl-text)] truncate">
                  {[activeIncident.personOrChannel, activeIncident.issueOrKeyword]
                    .filter(Boolean)
                    .join(' – ')}
                </h2>
                <div className="text-xs text-[var(--hl-text-secondary)] mt-0.5">
                  Keyword:{' '}
                  <span className="text-[var(--hl-text)] font-medium">
                    {activeIncident.issueOrKeyword || activeIncident.personOrChannel}
                  </span>
                  <span className="mx-2 text-[var(--hl-text-muted)]">•</span>
                  Last checked: {activeIncident.lastCheckedAt}
                </div>
              </div>
            </div>

            <div className="flex flex-wrap items-center gap-4 lg:gap-5">
              <div className="flex items-center gap-2 text-xs">
                <Calendar className="w-4 h-4 text-[var(--hl-accent-fg)] shrink-0" />
                <div>
                  <div className="font-semibold text-[var(--hl-text)]">Monitoring Period</div>
                  <div className="text-[var(--hl-text-secondary)]">
                    {activeIncident.monitoringMode === 'daily'
                      ? 'Daily (New content only)'
                      : `From: ${formatDisplayDate(activeIncident.fromDate)}`}
                  </div>
                </div>
              </div>

              <StatusBadge
                status={activeIncident.status === 'Active' ? 'Monitoring Active' : 'Paused'}
              />

              <div className="relative">
                <button
                  type="button"
                  aria-label="Monitored incident options"
                  onClick={() => setIncidentMenuOpen((o) => !o)}
                  className="rounded-lg p-1.5 text-[var(--hl-text-secondary)] hover:text-[var(--hl-text)] hover:bg-[var(--hl-surface-hover)] cursor-pointer"
                >
                  <MoreVertical className="w-4 h-4" />
                </button>
                {incidentMenuOpen && (
                  <div className="absolute right-0 mt-1 w-48 rounded-xl border border-[var(--hl-border-strong)] bg-[var(--hl-surface-elevated)] shadow-[var(--hl-shadow-md)] z-20 p-1">
                    <button
                      type="button"
                      onClick={() => {
                        toggleIncidentStatus(activeIncident.id);
                        setIncidentMenuOpen(false);
                      }}
                      className="w-full text-left rounded-lg px-3 py-2 text-xs text-[var(--hl-text)] hover:bg-[var(--hl-surface-hover)] cursor-pointer flex items-center gap-2"
                    >
                      {activeIncident.status === 'Active' ? (
                        <>
                          <PauseCircle className="w-3.5 h-3.5 text-[var(--hl-warning-fg)]" />
                          Pause Monitoring
                        </>
                      ) : (
                        <>
                          <PlayCircle className="w-3.5 h-3.5 text-[var(--hl-success-fg)]" />
                          Resume Monitoring
                        </>
                      )}
                    </button>
                    <button
                      type="button"
                      onClick={() => {
                        deleteMonitoredIncident(activeIncident.id);
                        setIncidentMenuOpen(false);
                      }}
                      className="w-full text-left rounded-lg px-3 py-2 text-xs text-[var(--hl-danger-fg)] hover:bg-[var(--hl-danger-bg)] cursor-pointer flex items-center gap-2"
                    >
                      <Trash2 className="w-3.5 h-3.5" />
                      Remove Incident
                    </button>
                  </div>
                )}
              </div>
            </div>
          </div>

          {monitoredIncidents.length > 1 && (
            <div className="pt-2.5 border-t border-[var(--hl-border)] flex flex-wrap items-center gap-2">
              <span className="text-[11px] font-medium text-[var(--hl-text-muted)] mr-1">
                Saved Incidents ({monitoredIncidents.length}):
              </span>
              {monitoredIncidents.map((inc) => {
                const selected = inc.id === activeIncident.id;
                const label = inc.personOrChannel || inc.issueOrKeyword;
                return (
                  <button
                    key={inc.id}
                    type="button"
                    onClick={() => setActiveIncidentId(inc.id)}
                    className={`rounded-full px-3 py-1 text-xs font-medium cursor-pointer transition-colors ${
                      selected
                        ? 'hl-pill-accent font-semibold'
                        : 'bg-[var(--hl-surface-muted)] text-[var(--hl-text-secondary)] border border-[var(--hl-border)] hover:text-[var(--hl-text)]'
                    }`}
                  >
                    {label}
                  </button>
                );
              })}
            </div>
          )}
        </section>
      ) : (
        <EmptyState
          title="No Monitored Incidents Saved"
          description="Add a person, channel, or keyword below to start tracking public YouTube content."
        />
      )}

      <section className="hl-card p-4 sm:p-5">
        <form onSubmit={handleAddMonitor} className="space-y-3.5">
          <div className="grid grid-cols-1 lg:grid-cols-12 gap-3 items-center">
            <div className="lg:col-span-4 flex items-center gap-2">
              <PlusSquare className="w-4 h-4 text-[var(--hl-violet-fg)] shrink-0" />
              <h2 className="text-sm font-bold text-[var(--hl-text)]">
                Monitor a New Person / Issue
              </h2>
            </div>
            <div className="lg:col-span-4 relative">
              <User className="w-4 h-4 text-[var(--hl-text-muted)] absolute left-3 top-1/2 -translate-y-1/2 pointer-events-none" />
              <input
                type="text"
                value={personOrChannel}
                onChange={(e) => {
                  setPersonOrChannel(e.target.value);
                  setFormError('');
                }}
                aria-label="Person or Channel Name"
                placeholder="Person / Channel Name"
                className="hl-input pl-9"
              />
            </div>
            <div className="lg:col-span-4 relative">
              <Tag className="w-4 h-4 text-[var(--hl-text-muted)] absolute left-3 top-1/2 -translate-y-1/2 pointer-events-none" />
              <input
                type="text"
                value={issueOrKeyword}
                onChange={(e) => {
                  setIssueOrKeyword(e.target.value);
                  setFormError('');
                }}
                aria-label="Issue or Keyword"
                placeholder="Issue / Keyword"
                className="hl-input pl-9"
              />
            </div>
          </div>

          <div className="flex flex-col lg:flex-row lg:items-center justify-between gap-3 pt-1">
            <div className="flex flex-wrap items-center gap-4 text-xs">
              <span className="font-semibold text-[var(--hl-text)]">Monitoring Period:</span>
              <label className="inline-flex items-center gap-2 cursor-pointer text-[var(--hl-text)]">
                <input
                  type="radio"
                  name="dash-monitoring-mode"
                  checked={monitoringMode === 'from-date'}
                  onChange={() => setMonitoringMode('from-date')}
                  className="accent-indigo-600"
                />
                From a specific date
              </label>
              <label className="inline-flex items-center gap-2 cursor-pointer text-[var(--hl-text)]">
                <input
                  type="radio"
                  name="dash-monitoring-mode"
                  checked={monitoringMode === 'daily'}
                  onChange={() => setMonitoringMode('daily')}
                  className="accent-indigo-600"
                />
                <span>Daily (New content only)</span>
              </label>
            </div>
            <div className="flex flex-wrap items-center gap-3">
              {monitoringMode === 'from-date' && (
                <input
                  type="date"
                  value={fromDate}
                  onChange={(e) => setFromDate(e.target.value)}
                  className="hl-input w-auto py-1.5 text-xs"
                />
              )}
              <button
                type="submit"
                className="hl-btn-primary rounded-lg px-4 py-2 text-xs font-semibold cursor-pointer"
              >
                Add &amp; Monitor
              </button>
            </div>
          </div>
          {formError && (
            <p className="text-xs text-[var(--hl-danger-fg)] flex items-center gap-1.5" role="alert">
              <AlertTriangle className="w-3.5 h-3.5 shrink-0" />
              {formError}
            </p>
          )}
        </form>
      </section>

      <div className="grid grid-cols-1 xl:grid-cols-12 gap-5 items-start">
        <section className="xl:col-span-7 hl-card p-5 space-y-3">
          <div className="flex items-center justify-between gap-2">
            <h2 className="text-base font-bold text-[var(--hl-text)]">
              Latest Detected Content
            </h2>
            <button
              type="button"
              onClick={() => navigate('latest-detected')}
              className="inline-flex items-center gap-1 text-xs font-semibold text-[var(--hl-accent-fg)] hover:underline cursor-pointer"
            >
              View All
              <ArrowRight className="w-3.5 h-3.5" />
            </button>
          </div>
          <div className="divide-y divide-[var(--hl-border)]">
            {latestVideos.map((vid) => (
              <div
                key={vid.id}
                className="py-3.5 first:pt-1 last:pb-1 flex flex-col sm:flex-row sm:items-center justify-between gap-3"
              >
                <div className="flex items-start gap-3 min-w-0 flex-1">
                  <VideoThumbnail
                    title={vid.title}
                    channelName={vid.channelName}
                    duration={vid.duration}
                    theme={vid.thumbnailTheme}
                    size="sm"
                  />
                  <div className="min-w-0 flex-1">
                    <h3 className="text-sm font-semibold text-[var(--hl-text)] leading-snug line-clamp-2">
                      {vid.title}
                    </h3>
                    <div className="mt-1 flex flex-wrap items-center gap-2 text-xs text-[var(--hl-text-secondary)]">
                      <a
                        href={vid.youtubeUrl}
                        target="_blank"
                        rel="noopener noreferrer"
                        className="inline-flex items-center gap-1 text-[var(--hl-danger-fg)] hover:underline font-medium"
                      >
                        YouTube
                        <ExternalLink className="w-3 h-3" />
                      </a>
                      <span>•</span>
                      <span>{vid.publishedRelative}</span>
                    </div>
                  </div>
                </div>
                <div className="flex items-center gap-2 shrink-0">
                  <SeverityBadge severity={vid.severity} size="sm" />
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
                      aria-label={`Actions for ${vid.title}`}
                      onClick={() =>
                        setVideoMenuId((cur) => (cur === vid.id ? null : vid.id))
                      }
                      className="rounded-lg p-1.5 text-[var(--hl-text-secondary)] hover:text-[var(--hl-text)] hover:bg-[var(--hl-surface-hover)] cursor-pointer"
                    >
                      <MoreVertical className="w-4 h-4" />
                    </button>
                    {videoMenuId === vid.id && (
                      <div className="absolute right-0 mt-1 w-44 rounded-xl border border-[var(--hl-border-strong)] bg-[var(--hl-surface-elevated)] shadow-[var(--hl-shadow-md)] z-20 p-1">
                        <button
                          type="button"
                          onClick={() => {
                            setVideoMenuId(null);
                            openEvidenceModalForVideo(vid);
                          }}
                          className="w-full text-left rounded-lg px-3 py-1.5 text-xs text-[var(--hl-text)] hover:bg-[var(--hl-surface-hover)] cursor-pointer"
                        >
                          Collect Evidence
                        </button>
                        <button
                          type="button"
                          onClick={() => {
                            setVideoMenuId(null);
                            pushToast({
                              variant: 'info',
                              title: 'Link copied',
                              description: vid.youtubeUrl,
                            });
                          }}
                          className="w-full text-left rounded-lg px-3 py-1.5 text-xs text-[var(--hl-text)] hover:bg-[var(--hl-surface-hover)] cursor-pointer"
                        >
                          Copy Video URL
                        </button>
                      </div>
                    )}
                  </div>
                </div>
              </div>
            ))}
          </div>
        </section>

        <div className="xl:col-span-5 space-y-5">
          <section className="hl-card p-5 space-y-3">
            <div className="flex items-center justify-between gap-2">
              <h2 className="text-base font-bold text-[var(--hl-text)]">Recent Alerts</h2>
              <button
                type="button"
                onClick={() => navigate('notifications')}
                className="inline-flex items-center gap-1 text-xs font-semibold text-[var(--hl-accent-fg)] hover:underline cursor-pointer"
              >
                View All
                <ArrowRight className="w-3.5 h-3.5" />
              </button>
            </div>
            <div className="divide-y divide-[var(--hl-border)]">
              {recentAlerts.map((alert) => (
                <button
                  key={alert.id}
                  type="button"
                  onClick={() => navigate(alert.targetRoute)}
                  className="w-full text-left py-3 first:pt-1 last:pb-1 hover:bg-[var(--hl-surface-hover)]/60 rounded-lg px-2 -mx-2 flex items-start justify-between gap-3 cursor-pointer transition-colors"
                >
                  <div className="flex items-start gap-2.5 min-w-0">
                    <AlertTriangle
                      className={`w-4 h-4 shrink-0 mt-0.5 ${
                        alert.severity === 'Severe'
                          ? 'text-[var(--hl-severe-fg)]'
                          : 'text-[var(--hl-moderate-fg)]'
                      }`}
                    />
                    <div className="min-w-0">
                      <div className="text-xs font-semibold text-[var(--hl-text)] truncate">
                        {alert.title}
                      </div>
                      <div className="text-[11px] text-[var(--hl-text-secondary)] mt-0.5 line-clamp-1">
                        {alert.description}
                      </div>
                    </div>
                  </div>
                  <span className="text-[11px] text-[var(--hl-text-muted)] shrink-0">
                    {alert.timestamp}
                  </span>
                </button>
              ))}
            </div>
          </section>
        </div>
      </div>
    </div>
  );
};

export const NormalDashboardPage: React.FC = () => {
  return isLiveBackendConfigured() ? <LiveDashboardView /> : <DemoDashboardView />;
};
