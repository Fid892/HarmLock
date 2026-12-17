import React, { useState } from 'react';
import {
  ArrowRight,
  Clock,
  ExternalLink,
  MessageSquare,
  RefreshCw,
  Settings,
} from 'lucide-react';
import { SeverityBadge, StatusBadge } from '../../components/ui/Badges';
import { ConfirmDialog } from '../../components/ui/ModalDialog';
import { DemoNoticeBanner, PageHeader } from '../../components/ui/Primitives';
import { VideoThumbnail } from '../../components/VideoThumbnail';
import { ConnectionErrorHandler } from '../../components/youtube-oauth/ConnectionErrorHandler';
import {
  YouTubeOAuthWorkspace,
  useMockYouTubeOAuthFlow,
} from '../../components/youtube-oauth/YouTubeOAuthWorkspace';
import { useHarmLock } from '../../context/HarmLockContext';
import { clearDemoOAuthMeta } from '../../services/youtubeOAuthMockService';

export const ChannelMonitoringPage: React.FC = () => {
  const {
    youtubeChannel,
    videos,
    comments,
    syncYouTubeChannel,
    simulateYouTubeState,
    disconnectYouTubeChannel,
    updateSettings,
    navigate,
    pushToast,
  } = useHarmLock();

  const { openMockOAuthWizard, wizardModal } = useMockYouTubeOAuthFlow();
  const [disconnectOpen, setDisconnectOpen] = useState(false);

  const isDisconnected =
    youtubeChannel.connectionState === 'disconnected' ||
    youtubeChannel.connectionState === 'connecting';

  if (isDisconnected) {
    return <YouTubeOAuthWorkspace />;
  }

  const ownVideos = videos.filter((v) => v.isOwnChannel);
  const ownComments = comments.filter((c) => c.isOwnChannel);

  const stateBadge =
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
      : 'Comment Access Failed';

  return (
    <div className="space-y-6 hl-animate-in">
      <PageHeader
        title="Channel Monitoring"
        description="Monitor video comment synchronization across your authorized YouTube channel and test connection recovery states."
        actions={
          <div className="flex flex-wrap items-center gap-2">
            <StatusBadge status={stateBadge} />
            <button
              type="button"
              onClick={syncYouTubeChannel}
              className="hl-btn-primary rounded-lg px-3.5 py-2 text-xs font-semibold cursor-pointer inline-flex items-center gap-1.5"
            >
              <RefreshCw className="w-3.5 h-3.5" />
              Sync Comments Now
            </button>
            <button
              type="button"
              onClick={() => navigate('channel-settings')}
              className="rounded-lg border border-[var(--hl-border-strong)] bg-[var(--hl-surface)] hover:bg-[var(--hl-surface-hover)] px-3 py-2 text-xs font-medium text-[var(--hl-text)] cursor-pointer inline-flex items-center gap-1.5"
            >
              <Settings className="w-3.5 h-3.5 text-blue-400" />
              Channel Settings
            </button>
          </div>
        }
      />

      <DemoNoticeBanner
        compact
        customText={`Monitoring active for ${youtubeChannel.channelName} (${youtubeChannel.handle}) in Demo Mode. Manage account connection in Channel Settings.`}
      />

      {/* Sync Summary Strip */}
      <section className="grid grid-cols-1 sm:grid-cols-3 gap-3">
        <div className="hl-card p-4">
          <div className="flex items-center justify-between text-xs text-[var(--hl-text-secondary)]">
            <span>Last Synchronization</span>
            <Clock className="w-4 h-4 text-violet-400" />
          </div>
          <div className="mt-1.5 text-sm font-bold text-[var(--hl-text)] tabular-nums">
            {youtubeChannel.lastSyncedAt}
          </div>
        </div>
        <div className="hl-card p-4">
          <div className="flex items-center justify-between text-xs text-[var(--hl-text-secondary)]">
            <span>Videos Monitored</span>
            <RefreshCw className="w-4 h-4 text-blue-400" />
          </div>
          <div className="mt-1.5 text-sm font-bold text-[var(--hl-text)] tabular-nums">
            {ownVideos.length} channel videos
          </div>
        </div>
        <div className="hl-card p-4">
          <div className="flex items-center justify-between text-xs text-[var(--hl-text-secondary)]">
            <span>Comments Analyzed</span>
            <MessageSquare className="w-4 h-4 text-blue-400" />
          </div>
          <div className="mt-1.5 text-sm font-bold text-[var(--hl-text)] tabular-nums">
            {ownComments.length} comments (Sample)
          </div>
        </div>
      </section>

      {/* Monitored Channel Videos List */}
      <section className="hl-card p-5 space-y-4">
        <div className="flex items-center justify-between gap-2">
          <h2 className="text-base font-bold text-[var(--hl-text)]">
            Monitored Channel Videos ({ownVideos.length})
          </h2>
          <button
            type="button"
            onClick={() => navigate('videos-comments')}
            className="inline-flex items-center gap-1 text-xs font-semibold text-blue-400 hover:text-blue-300 cursor-pointer"
          >
            Inspect Videos &amp; Comments
            <ArrowRight className="w-3.5 h-3.5" />
          </button>
        </div>

        <div className="space-y-3">
          {ownVideos.map((vid) => (
            <div
              key={vid.id}
              className="rounded-xl border border-[var(--hl-border)] bg-[var(--hl-surface-muted)] p-4 flex flex-col sm:flex-row sm:items-center justify-between gap-4"
            >
              <div className="flex items-start gap-3.5 min-w-0">
                <VideoThumbnail
                  title={vid.title}
                  channelName={vid.channelName}
                  duration={vid.duration}
                  theme={vid.thumbnailTheme}
                  size="sm"
                />
                <div className="min-w-0">
                  <div className="flex flex-wrap items-center gap-2">
                    <SeverityBadge severity={vid.severity} size="sm" />
                    <span className="text-[11px] text-[var(--hl-text-muted)]">
                      Published {vid.publishedAt}
                    </span>
                  </div>
                  <h3 className="text-sm font-semibold text-[var(--hl-text)] mt-1 leading-snug">
                    {vid.title}
                  </h3>
                  <div className="text-xs text-[var(--hl-text-secondary)] mt-1 tabular-nums">
                    {vid.totalComments} total comments • {vid.harmfulComments} flagged
                  </div>
                </div>
              </div>

              <div className="flex items-center gap-2 shrink-0">
                <a
                  href={vid.youtubeUrl}
                  target="_blank"
                  rel="noopener noreferrer"
                  className="inline-flex items-center gap-1 rounded-lg border border-[var(--hl-border-strong)] px-3 py-1.5 text-xs font-medium text-[var(--hl-text)] hover:bg-[var(--hl-surface-hover)]"
                >
                  YouTube <ExternalLink className="w-3 h-3" />
                </a>
                <button
                  type="button"
                  onClick={() => navigate('videos-comments')}
                  className="rounded-lg bg-blue-500/15 border border-blue-400/35 px-3 py-1.5 text-xs font-semibold text-blue-200 hover:bg-blue-500/25 cursor-pointer"
                >
                  Review Comments
                </button>
              </div>
            </div>
          ))}
        </div>
      </section>

      {/* Error Simulation & Recovery */}
      <ConnectionErrorHandler
        connectionState={youtubeChannel.connectionState}
        errorMessage={youtubeChannel.errorMessage}
        onSimulateState={simulateYouTubeState}
        onTriggerReauthorize={openMockOAuthWizard}
        onRecoverHealthy={() => {
          simulateYouTubeState('connected');
          pushToast({ variant: 'success', title: 'Demo connection restored' });
        }}
        onRecoverManualSync={() => {
          updateSettings({ monitoringFrequency: 'manual' });
          simulateYouTubeState('connected');
          pushToast({ variant: 'info', title: 'Switched to Manual Sync (Demo)' });
        }}
        onDisconnect={() => setDisconnectOpen(true)}
      />

      {wizardModal}

      <ConfirmDialog
        open={disconnectOpen}
        onCancel={() => setDisconnectOpen(false)}
        onConfirm={async () => {
          await disconnectYouTubeChannel();
          clearDemoOAuthMeta();
          setDisconnectOpen(false);
        }}
        title="Disconnect YouTube Channel?"
        description="HarmLock will clear the local demo OAuth session and return to the Connect Your Google Account screen."
        confirmLabel="Disconnect Channel"
        destructive
      />
    </div>
  );
};
