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
import { SeverityBadge, StatusBadge } from '../../components/ui/Badges';
import { ErrorState, PageHeader } from '../../components/ui/Primitives';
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
  const neitherCount = ownComments.filter((c) => c.severity === 'Neither').length;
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
    <div className="space-y-6 hl-animate-in">
      <PageHeader
        title="Creator Dashboard"
        description="Monitor comments across your connected YouTube channel, inspect AI severity classifications, and review moderation actions."
        actions={
          <div className="flex flex-wrap items-center gap-2">
            <button
              type="button"
              onClick={syncYouTubeChannel}
              className="inline-flex items-center gap-1.5 rounded-lg border border-[var(--hl-border-strong)] bg-[var(--hl-surface)] hover:bg-[var(--hl-surface-hover)] px-3.5 py-2 text-xs font-semibold text-[var(--hl-text)] cursor-pointer transition-colors"
            >
              <RefreshCw className="w-3.5 h-3.5 text-[var(--hl-accent-fg)]" />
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
        }
      />

      {/* Connected YouTube Channel Profile Strip */}
      <section className="hl-card p-4 sm:p-5 flex flex-col lg:flex-row lg:items-center justify-between gap-4">
        <div className="flex items-center gap-3.5">
          <div className="w-12 h-12 rounded-2xl bg-gradient-to-br from-blue-500 to-indigo-600 text-white font-bold text-base flex items-center justify-center shrink-0 shadow-sm">
            {channelHealthy ? youtubeChannel.avatarInitials : <Youtube className="w-5 h-5" />}
          </div>
          <div>
            <div className="flex flex-wrap items-center gap-2">
              <h2 className="text-base sm:text-lg font-bold text-[var(--hl-text)]">
                {youtubeChannel.connectionState === 'disconnected'
                  ? 'No YouTube Channel Connected'
                  : youtubeChannel.channelName}
              </h2>
              <StatusBadge status={statusText} />
            </div>
            <p className="text-xs text-[var(--hl-text-secondary)] mt-0.5">
              {youtubeChannel.connectionState === 'disconnected'
                ? 'Authorize your YouTube channel via Google to analyse comments and use moderation controls.'
                : `${youtubeChannel.handle} • ${youtubeChannel.subscribers} subscribers • ${youtubeChannel.ownerEmail} • Last synced: ${youtubeChannel.lastSyncedAt}`}
            </p>
          </div>
        </div>

        <button
          type="button"
          onClick={() => navigate('channel-monitoring')}
          className="text-xs font-semibold text-[var(--hl-accent-fg)] hover:underline cursor-pointer shrink-0 self-start lg:self-center"
        >
          Manage Channel Connection →
        </button>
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

      {/* Balanced 4-Column Creator KPIs */}
      <div className="grid grid-cols-2 lg:grid-cols-4 gap-3.5">
        <div className="hl-card p-4">
          <div className="flex items-center justify-between text-xs font-medium text-[var(--hl-text-secondary)]">
            <span>Comments Analysed</span>
            <MessageSquare className="w-4 h-4 text-[var(--hl-accent-fg)]" />
          </div>
          <div className="text-2xl font-bold text-[var(--hl-text)] mt-1.5 tabular-nums">
            {totalAnalysed.toLocaleString()}
          </div>
          <div className="text-[11px] text-[var(--hl-text-muted)] mt-0.5">
            Across {ownVideos.length} channel videos
          </div>
        </div>

        <div className="hl-card p-4">
          <div className="flex items-center justify-between text-xs font-medium text-[var(--hl-text-secondary)]">
            <span>Harmful Detected</span>
            <ShieldAlert className="w-4 h-4 text-[var(--hl-severe-fg)]" />
          </div>
          <div className="text-2xl font-bold text-[var(--hl-severe-fg)] mt-1.5 tabular-nums">
            {harmfulDetected}
          </div>
          <div className="text-[11px] text-[var(--hl-text-muted)] mt-0.5">
            Flagged across Severe/Moderate/Low
          </div>
        </div>

        <div className="hl-card p-4">
          <div className="flex items-center justify-between text-xs font-medium text-[var(--hl-text-secondary)]">
            <span>Pending Review</span>
            <AlertTriangle className="w-4 h-4 text-[var(--hl-moderate-fg)]" />
          </div>
          <div className="text-2xl font-bold text-[var(--hl-moderate-fg)] mt-1.5 tabular-nums">
            {pendingModeration.length}
          </div>
          <div className="text-[11px] text-[var(--hl-text-muted)] mt-0.5">
            Awaiting creator decision
          </div>
        </div>

        <button
          type="button"
          onClick={() => navigate('channel-settings')}
          className="text-left hl-card-interactive p-4 cursor-pointer"
        >
          <div className="flex items-center justify-between text-xs font-medium text-[var(--hl-text-secondary)]">
            <span>Moderation Scope</span>
            <Settings className="w-4 h-4 text-[var(--hl-violet-fg)]" />
          </div>
          <div className="text-sm font-bold text-[var(--hl-text)] mt-2">
            {youtubeChannel.hasModerationWriteScope ? 'Read + Moderation' : 'Read-Only Mode'}
          </div>
          <div className="text-[11px] text-[var(--hl-accent-fg)] mt-1 font-medium">
            Configure thresholds →
          </div>
        </button>
      </div>

      {/* Severity Filter Shortcuts (Soft Red / Warm Orange / Soft Yellow / Soft Green) */}
      <section className="hl-card p-4 flex flex-col sm:flex-row sm:items-center justify-between gap-3">
        <div className="flex items-center gap-2 text-xs font-semibold text-[var(--hl-text)]">
          <Filter className="w-4 h-4 text-[var(--hl-accent-fg)]" />
          Filter Channel Comments by Severity:
        </div>
        <div className="flex flex-wrap items-center gap-2">
          <button
            type="button"
            onClick={() => {
              setCreatorSeverityPreset('Severe');
              navigate('videos-comments');
            }}
            style={{
              color: 'var(--hl-severe-fg)',
              backgroundColor: 'var(--hl-severe-bg)',
              borderColor: 'var(--hl-severe-border)',
            }}
            className="rounded-full border px-3.5 py-1 text-xs font-semibold cursor-pointer hover:opacity-85 transition-opacity"
          >
            Severe ({severeCount})
          </button>
          <button
            type="button"
            onClick={() => {
              setCreatorSeverityPreset('Moderate');
              navigate('videos-comments');
            }}
            style={{
              color: 'var(--hl-moderate-fg)',
              backgroundColor: 'var(--hl-moderate-bg)',
              borderColor: 'var(--hl-moderate-border)',
            }}
            className="rounded-full border px-3.5 py-1 text-xs font-semibold cursor-pointer hover:opacity-85 transition-opacity"
          >
            Moderate ({moderateCount})
          </button>
          <button
            type="button"
            onClick={() => {
              setCreatorSeverityPreset('Low');
              navigate('videos-comments');
            }}
            style={{
              color: 'var(--hl-low-fg)',
              backgroundColor: 'var(--hl-low-bg)',
              borderColor: 'var(--hl-low-border)',
            }}
            className="rounded-full border px-3.5 py-1 text-xs font-semibold cursor-pointer hover:opacity-85 transition-opacity"
          >
            Low ({lowCount})
          </button>
          <button
            type="button"
            onClick={() => {
              setCreatorSeverityPreset('Neither');
              navigate('videos-comments');
            }}
            style={{
              color: 'var(--hl-neither-fg)',
              backgroundColor: 'var(--hl-neither-bg)',
              borderColor: 'var(--hl-neither-border)',
            }}
            className="rounded-full border px-3.5 py-1 text-xs font-semibold cursor-pointer hover:opacity-85 transition-opacity"
          >
            Neither ({neitherCount})
          </button>
        </div>
      </section>

      {/* Main Grid: Latest Analysed Comments + Alerts & Moderation Queue */}
      <div className="grid grid-cols-1 xl:grid-cols-12 gap-5 items-start">
        <section className="xl:col-span-7 hl-card p-5 space-y-3">
          <div className="flex items-center justify-between gap-2">
            <h2 className="text-base font-bold text-[var(--hl-text)]">
              Latest Analysed Comments
            </h2>
            <button
              type="button"
              onClick={() => navigate('videos-comments')}
              className="inline-flex items-center gap-1 text-xs font-semibold text-[var(--hl-accent-fg)] hover:underline cursor-pointer"
            >
              Videos &amp; Comments
              <ArrowRight className="w-3.5 h-3.5" />
            </button>
          </div>

          <div className="divide-y divide-[var(--hl-border)]">
            {ownComments.slice(0, 4).map((cmt) => {
              const parentVideo = ownVideos.find((v) => v.id === cmt.videoId);
              return (
                <div key={cmt.id} className="py-3.5 first:pt-1 last:pb-1 space-y-2">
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
                  <p className="text-xs sm:text-[13px] text-[var(--hl-text)] leading-relaxed">
                    &ldquo;{cmt.commentText}&rdquo;
                  </p>
                  <div className="flex flex-wrap items-center justify-between gap-2 text-[11px]">
                    <span className="text-[var(--hl-accent-fg)] font-medium">
                      {cmt.classification} • {cmt.videoTitle}
                    </span>
                    <div className="flex items-center gap-2.5">
                      {parentVideo && cmt.severity !== 'Neither' && (
                        <button
                          type="button"
                          onClick={() => openEvidenceModalForVideo(parentVideo)}
                          className="text-[var(--hl-accent-fg)] hover:underline font-medium cursor-pointer"
                        >
                          Collect Evidence
                        </button>
                      )}
                      <button
                        type="button"
                        onClick={() => navigate('videos-comments')}
                        className="rounded-md border border-[var(--hl-border-strong)] bg-[var(--hl-surface-muted)] px-2.5 py-1 text-[11px] font-semibold text-[var(--hl-text)] hover:bg-[var(--hl-surface-hover)] cursor-pointer"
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

        <div className="xl:col-span-5 space-y-5">
          {/* Recent Channel Alerts */}
          <section className="hl-card p-5 space-y-3">
            <div className="flex items-center justify-between">
              <h2 className="text-base font-bold text-[var(--hl-text)]">Recent Channel Alerts</h2>
              <button
                type="button"
                onClick={() => navigate('notifications')}
                className="text-xs font-semibold text-[var(--hl-accent-fg)] hover:underline cursor-pointer"
              >
                View All →
              </button>
            </div>

            <div className="divide-y divide-[var(--hl-border)]">
              {creatorAlerts.map((a) => (
                <button
                  key={a.id}
                  type="button"
                  onClick={() => navigate(a.targetRoute)}
                  className="w-full text-left py-3 first:pt-1 last:pb-1 hover:bg-[var(--hl-surface-hover)]/60 rounded-lg px-2 -mx-2 flex items-start justify-between gap-3 cursor-pointer transition-colors"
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

          {/* Moderation Queue */}
          <section className="hl-card p-5 space-y-3">
            <h2 className="text-base font-bold text-[var(--hl-text)]">
              Comment Review &amp; Moderation
            </h2>
            {pendingModeration.length === 0 ? (
              <div className="rounded-xl hl-pill-success p-4 flex items-center gap-2.5 text-xs">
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
                      <span className="text-[11px] text-[var(--hl-warning-fg)] font-medium">
                        Suggested: {item.recommendedAction}
                      </span>
                      <div className="flex items-center gap-1.5">
                        <button
                          type="button"
                          onClick={() => moderateComment(item.id, 'hold')}
                          className="rounded-md border border-[var(--hl-border-strong)] bg-[var(--hl-surface)] px-2.5 py-1 text-[11px] font-medium text-[var(--hl-text)] hover:bg-[var(--hl-surface-hover)] cursor-pointer"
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
