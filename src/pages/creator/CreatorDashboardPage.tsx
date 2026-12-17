import React from 'react';
import {
  AlertTriangle,
  ArrowRight,
  CheckCircle2,
  Filter,
  MessageSquare,
  RefreshCw,
  Settings,
  ShieldAlert,
  Youtube,
} from 'lucide-react';
import { CyberBackground } from '../../components/graphics/CyberBackground';
import { SeverityBadge, StatusBadge } from '../../components/ui/Badges';
import { DemoNoticeBanner, ErrorState } from '../../components/ui/Primitives';
import { useHarmLock } from '../../context/HarmLockContext';

export const CreatorDashboardPage: React.FC = () => {
  const {
    youtubeChannel,
    videos,
    comments,
    notifications,
    navigate,
    setCreatorSeverityPreset,
    syncYouTubeChannel,
    moderateComment,
    openEvidenceModalForVideo,
  } = useHarmLock();

  const ownVideos = videos.filter((v) => v.isOwnChannel);
  const ownComments = comments.filter((c) => c.isOwnChannel);

  const totalAnalysed = ownVideos.reduce((acc, v) => acc + v.totalComments, 0);
  const harmfulDetected = ownComments.filter((c) => c.severity !== 'Neither').length;
  const severeCount = ownComments.filter((c) => c.severity === 'Severe').length;
  const moderateCount = ownComments.filter((c) => c.severity === 'Moderate').length;
  const lowCount = ownComments.filter((c) => c.severity === 'Low').length;
  const pendingModeration = ownComments.filter(
    (c) => c.severity !== 'Neither' && c.moderationState === 'Pending'
  );

  const creatorAlerts = notifications
    .filter((n) => n.roleScope === 'both' || n.roleScope === 'creator')
    .slice(0, 3);

  const channelHealthy = youtubeChannel.connectionState === 'connected';

  const statusText =
    youtubeChannel.connectionState === 'connected'
      ? 'Connected'
      : youtubeChannel.connectionState === 'token_expired'
      ? 'Token Expired'
      : youtubeChannel.connectionState === 'permission_revoked'
      ? 'Permission Revoked'
      : youtubeChannel.connectionState === 'api_error'
      ? 'API Error'
      : youtubeChannel.connectionState === 'quota_exceeded'
      ? 'Quota Exceeded'
      : youtubeChannel.connectionState === 'comment_access_failure'
      ? 'Comment Access Failed'
      : 'Disconnected';

  return (
    <div className="space-y-5 hl-animate-in">
      <DemoNoticeBanner compact />

      {/* Compact Connected YouTube Channel Profile & Status */}
      <section className="relative overflow-hidden hl-card p-5 sm:p-6">
        <CyberBackground variant="panel" className="absolute inset-0 w-full h-full opacity-55" />
        <div className="relative z-10 flex flex-col lg:flex-row lg:items-center justify-between gap-4">
          <div className="flex items-center gap-4">
            <div className="w-14 h-14 rounded-2xl bg-gradient-to-br from-blue-500 to-violet-600 text-white font-bold text-lg flex items-center justify-center shrink-0 border border-white/20 shadow-lg">
              {channelHealthy ? youtubeChannel.avatarInitials : <Youtube className="w-6 h-6" />}
            </div>
            <div>
              <div className="flex flex-wrap items-center gap-2.5">
                <h1 className="text-xl sm:text-2xl font-bold text-[var(--hl-text)]">
                  {youtubeChannel.connectionState === 'disconnected'
                    ? 'No YouTube Channel Connected'
                    : youtubeChannel.channelName}
                </h1>
                <StatusBadge status={statusText} />
                <span className="rounded-full border border-violet-500/35 bg-violet-500/15 px-2.5 py-0.5 text-[10px] font-bold uppercase tracking-wider text-violet-200">
                  Demo Mode
                </span>
              </div>
              <p className="text-xs sm:text-sm text-[var(--hl-text-secondary)] mt-0.5">
                {youtubeChannel.connectionState === 'disconnected'
                  ? 'Authorize your YouTube channel via Google to analyse comments and use moderation controls.'
                  : `${youtubeChannel.handle} • ${youtubeChannel.subscribers} subscribers • Google Account: ${youtubeChannel.ownerEmail} • Last synced: ${youtubeChannel.lastSyncedAt}`}
              </p>
            </div>
          </div>

          <div className="flex flex-wrap items-center gap-2.5 shrink-0">
            <button
              type="button"
              onClick={syncYouTubeChannel}
              className="inline-flex items-center gap-1.5 rounded-lg border border-[var(--hl-border-strong)] bg-[var(--hl-surface-muted)] hover:bg-[var(--hl-surface-hover)] px-3.5 py-2 text-xs font-semibold text-[var(--hl-text)] cursor-pointer"
            >
              <RefreshCw className="w-3.5 h-3.5 text-blue-400" />
              Sync Comments
            </button>
            <button
              type="button"
              onClick={() => navigate(channelHealthy ? 'channel-settings' : 'channel-monitoring')}
              className="hl-btn-primary rounded-lg px-3.5 py-2 text-xs font-semibold cursor-pointer"
            >
              {channelHealthy ? 'Channel Settings' : 'Connect with Google'}
            </button>
          </div>
        </div>
      </section>

      {!channelHealthy && (
        <ErrorState
          title="YouTube Channel Authorization Required"
          description={
            youtubeChannel.errorMessage ||
            'Channel comment synchronization and moderation are unavailable until your YouTube channel is connected and authorized.'
          }
          action={
            <button
              type="button"
              onClick={() => navigate('channel-monitoring')}
              className="rounded-lg bg-red-600 hover:bg-red-700 px-3.5 py-2 text-xs font-semibold text-white cursor-pointer"
            >
              Go to Channel Monitoring
            </button>
          }
        />
      )}

      {/* Creator KPI Summary Cards */}
      <div className="grid grid-cols-1 sm:grid-cols-2 xl:grid-cols-4 gap-4">
        <div className="hl-card p-4">
          <div className="flex items-center justify-between text-xs font-semibold text-[var(--hl-text-secondary)]">
            <span>Total Comments Analysed</span>
            <MessageSquare className="w-4 h-4 text-blue-400" />
          </div>
          <div className="text-2xl font-bold text-[var(--hl-text)] mt-2 tabular-nums">
            {totalAnalysed.toLocaleString()}
          </div>
          <div className="text-[11px] text-[var(--hl-text-muted)] mt-1">
            Across {ownVideos.length} channel videos (Sample)
          </div>
        </div>

        <div className="hl-card p-4">
          <div className="flex items-center justify-between text-xs font-semibold text-[var(--hl-text-secondary)]">
            <span>Harmful Comments Detected</span>
            <ShieldAlert className="w-4 h-4 text-red-400" />
          </div>
          <div className="text-2xl font-bold text-red-300 mt-2 tabular-nums">
            {harmfulDetected}
          </div>
          <div className="text-[11px] text-[var(--hl-text-muted)] mt-1">
            Flagged for creator review
          </div>
        </div>

        <div className="hl-card p-4">
          <div className="flex items-center justify-between text-xs font-semibold text-[var(--hl-text-secondary)]">
            <span>Pending Moderation</span>
            <AlertTriangle className="w-4 h-4 text-amber-400" />
          </div>
          <div className="text-2xl font-bold text-amber-300 mt-2 tabular-nums">
            {pendingModeration.length}
          </div>
          <div className="text-[11px] text-[var(--hl-text-muted)] mt-1">
            Awaiting creator confirmation
          </div>
        </div>

        <button
          type="button"
          onClick={() => navigate('channel-settings')}
          className="text-left hl-card-interactive p-4 cursor-pointer"
        >
          <div className="flex items-center justify-between text-xs font-semibold text-[var(--hl-text-secondary)]">
            <span>Channel Settings</span>
            <Settings className="w-4 h-4 text-violet-400" />
          </div>
          <div className="text-sm font-bold text-[var(--hl-text)] mt-2.5 flex items-center gap-1.5">
            {youtubeChannel.hasModerationWriteScope ? 'Read + Moderation Scope' : 'Read-Only Scope'}
          </div>
          <div className="text-[11px] text-blue-400 mt-1.5 font-medium">
            Configure OAuth &amp; auto-scan →
          </div>
        </button>
      </div>

      {/* Severe / Moderate / Low Filter Shortcuts */}
      <section className="hl-card p-4 flex flex-col sm:flex-row sm:items-center justify-between gap-3">
        <div className="flex items-center gap-2 text-xs font-semibold text-[var(--hl-text)]">
          <Filter className="w-4 h-4 text-blue-400" />
          Filter Channel Comments by Severity:
        </div>
        <div className="flex flex-wrap items-center gap-2">
          <button
            type="button"
            onClick={() => {
              setCreatorSeverityPreset('Severe');
              navigate('videos-comments');
            }}
            className="rounded-full border border-red-500/40 bg-red-500/15 hover:bg-red-500/25 px-3.5 py-1.5 text-xs font-semibold text-red-200 cursor-pointer"
          >
            Severe ({severeCount})
          </button>
          <button
            type="button"
            onClick={() => {
              setCreatorSeverityPreset('Moderate');
              navigate('videos-comments');
            }}
            className="rounded-full border border-amber-500/40 bg-amber-500/15 hover:bg-amber-500/25 px-3.5 py-1.5 text-xs font-semibold text-amber-200 cursor-pointer"
          >
            Moderate ({moderateCount})
          </button>
          <button
            type="button"
            onClick={() => {
              setCreatorSeverityPreset('Low');
              navigate('videos-comments');
            }}
            className="rounded-full border border-emerald-500/40 bg-emerald-500/15 hover:bg-emerald-500/25 px-3.5 py-1.5 text-xs font-semibold text-emerald-200 cursor-pointer"
          >
            Low ({lowCount})
          </button>
        </div>
      </section>

      {/* Main Lower Grid: Latest Analysed Comments + Recent Alerts & Moderation Queue */}
      <div className="grid grid-cols-1 xl:grid-cols-12 gap-5 items-start">
        {/* Latest Analysed Comments */}
        <section className="xl:col-span-7 hl-card p-5 space-y-4">
          <div className="flex items-center justify-between gap-2">
            <h2 className="text-base font-bold text-[var(--hl-text)]">
              Latest Analysed Comments
            </h2>
            <button
              type="button"
              onClick={() => navigate('videos-comments')}
              className="inline-flex items-center gap-1 text-xs font-semibold text-blue-400 hover:text-blue-300 cursor-pointer"
            >
              Videos &amp; Comments
              <ArrowRight className="w-3.5 h-3.5" />
            </button>
          </div>

          <div className="space-y-3">
            {ownComments.slice(0, 4).map((cmt) => {
              const parentVideo = ownVideos.find((v) => v.id === cmt.videoId);
              return (
                <div
                  key={cmt.id}
                  className="rounded-xl border border-[var(--hl-border)] bg-[var(--hl-surface-muted)] p-3.5 space-y-2"
                >
                  <div className="flex flex-wrap items-center justify-between gap-2">
                    <div className="text-xs">
                      <span className="font-semibold text-[var(--hl-text)]">{cmt.authorName}</span>{' '}
                      <span className="text-[var(--hl-text-muted)]">{cmt.authorHandle}</span>{' '}
                      <span className="text-[var(--hl-text-muted)]">• {cmt.publishedAt}</span>
                    </div>
                    <div className="flex items-center gap-2">
                      <SeverityBadge severity={cmt.severity} size="sm" />
                      <StatusBadge status={cmt.moderationState} />
                    </div>
                  </div>
                  <p className="text-xs text-[var(--hl-text)] leading-relaxed">
                    &ldquo;{cmt.commentText}&rdquo;
                  </p>
                  <div className="flex flex-wrap items-center justify-between gap-2 pt-1 text-[11px]">
                    <span className="text-blue-300 font-medium">
                      {cmt.classification} • On: {cmt.videoTitle}
                    </span>
                    <div className="flex items-center gap-2">
                      {parentVideo && cmt.severity !== 'Neither' && (
                        <button
                          type="button"
                          onClick={() => openEvidenceModalForVideo(parentVideo)}
                          className="text-blue-400 hover:text-blue-300 font-medium cursor-pointer"
                        >
                          Collect Evidence
                        </button>
                      )}
                      <button
                        type="button"
                        onClick={() => navigate('videos-comments')}
                        className="rounded-md border border-[var(--hl-border-strong)] px-2.5 py-1 text-[11px] font-semibold text-[var(--hl-text)] hover:bg-[var(--hl-surface-hover)] cursor-pointer"
                      >
                        Review
                      </button>
                    </div>
                  </div>
                </div>
              );
            })}
          </div>
        </section>

        {/* Right Column: Recent Alerts + Recommended Moderation Queue */}
        <div className="xl:col-span-5 space-y-5">
          <section className="hl-card p-5 space-y-3.5">
            <div className="flex items-center justify-between">
              <h2 className="text-base font-bold text-[var(--hl-text)]">Recent Channel Alerts</h2>
              <button
                type="button"
                onClick={() => navigate('notifications')}
                className="text-xs font-semibold text-blue-400 hover:text-blue-300 cursor-pointer"
              >
                View All →
              </button>
            </div>

            <div className="space-y-2.5">
              {creatorAlerts.map((a) => (
                <button
                  key={a.id}
                  type="button"
                  onClick={() => navigate(a.targetRoute)}
                  className="w-full text-left rounded-xl border border-[var(--hl-border)] bg-[var(--hl-surface-muted)] hover:border-[var(--hl-border-strong)] p-3 flex items-start justify-between gap-3 cursor-pointer"
                >
                  <div className="min-w-0">
                    <div className="text-xs font-semibold text-[var(--hl-text)]">{a.title}</div>
                    <div className="text-[11px] text-[var(--hl-text-secondary)] mt-0.5 line-clamp-2">
                      {a.description}
                    </div>
                  </div>
                  <SeverityBadge severity={a.severity} size="sm" showIcon={false} />
                </button>
              ))}
            </div>
          </section>

          <section className="hl-card p-5 space-y-3.5">
            <h2 className="text-base font-bold text-[var(--hl-text)]">
              Comment Review &amp; Moderation
            </h2>
            {pendingModeration.length === 0 ? (
              <div className="rounded-xl border border-emerald-500/25 bg-emerald-500/10 p-4 flex items-center gap-2.5 text-xs text-emerald-200">
                <CheckCircle2 className="w-4 h-4 shrink-0" />
                All flagged channel comments have been reviewed.
              </div>
            ) : (
              <div className="space-y-2.5">
                {pendingModeration.slice(0, 3).map((item) => (
                  <div
                    key={item.id}
                    className="rounded-xl border border-[var(--hl-border)] bg-[var(--hl-surface-muted)] p-3 space-y-2"
                  >
                    <div className="flex items-center justify-between gap-2">
                      <span className="text-xs font-semibold text-[var(--hl-text)]">
                        {item.authorHandle}
                      </span>
                      <SeverityBadge severity={item.severity} size="sm" />
                    </div>
                    <p className="text-[11px] text-[var(--hl-text-secondary)] line-clamp-2">
                      &ldquo;{item.commentText}&rdquo;
                    </p>
                    <div className="flex items-center justify-between gap-2 pt-1">
                      <span className="text-[11px] text-amber-300 font-medium">
                        Suggested: {item.recommendedAction}
                      </span>
                      <div className="flex items-center gap-1.5">
                        <button
                          type="button"
                          onClick={() => moderateComment(item.id, 'hold')}
                          className="rounded-md border border-[var(--hl-border-strong)] px-2.5 py-1 text-[11px] font-medium text-[var(--hl-text)] hover:bg-[var(--hl-surface-hover)] cursor-pointer"
                        >
                          Hold
                        </button>
                        <button
                          type="button"
                          onClick={() => navigate('videos-comments')}
                          className="hl-btn-primary rounded-md px-2.5 py-1 text-[11px] font-semibold cursor-pointer"
                        >
                          Moderate
                        </button>
                      </div>
                    </div>
                  </div>
                ))}
              </div>
            )}
          </section>
        </div>
      </div>
    </div>
  );
};
