import React, { useState } from 'react';
import {
  AlertTriangle,
  CheckCircle2,
  KeyRound,
  LogOut,
  ShieldCheck,
  Sliders,
  Sparkles,
  Unlink,
  Youtube,
} from 'lucide-react';
import { StatusBadge } from '../../components/ui/Badges';
import { ConfirmDialog } from '../../components/ui/ModalDialog';
import { PageHeader } from '../../components/ui/Primitives';
import { useMockYouTubeOAuthFlow } from '../../components/youtube-oauth/YouTubeOAuthWorkspace';
import { useHarmLock } from '../../context/HarmLockContext';
import { clearDemoOAuthMeta } from '../../services/youtubeOAuthMockService';

export const ChannelSettingsPage: React.FC = () => {
  const {
    youtubeChannel,
    toggleWriteScope,
    disconnectYouTubeChannel,
    settings,
    updateSettings,
    runAutoModerationSweep,
    setUserRole,
    navigate,
    logout,
  } = useHarmLock();

  const { openMockOAuthWizard, wizardModal } = useMockYouTubeOAuthFlow();
  const [disconnectOpen, setDisconnectOpen] = useState(false);

  const applyAndRescan = () => {
    runAutoModerationSweep({ overrideSettings: settings });
  };

  const isDisconnected =
    youtubeChannel.connectionState === 'disconnected' ||
    youtubeChannel.connectionState === 'connecting';

  const statusLabel =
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
    <div className="space-y-6 hl-animate-in max-w-4xl">
      <PageHeader
        title="Channel Settings"
        description="Manage your connected Google account, YouTube channel authorization, severity thresholds, and monitoring safeguards."
      />

      {/* Connected Channel Account Management */}
      <section className="hl-card p-5 space-y-4">
        <div className="flex flex-wrap items-center justify-between gap-2">
          <div className="flex items-center gap-2 text-sm font-bold text-[var(--hl-text)]">
            <Youtube className="w-4 h-4 text-red-400" />
            YouTube Account &amp; Connection Management
          </div>
          <div className="flex items-center gap-2">
            <span className="rounded-full hl-pill-violet px-2.5 py-0.5 text-[10px] font-bold uppercase tracking-wider">
              Demo Mode
            </span>
            <StatusBadge status={statusLabel} />
          </div>
        </div>

        {isDisconnected ? (
          <div className="rounded-xl border border-[var(--hl-border)] bg-[var(--hl-surface-muted)] p-4 flex flex-col sm:flex-row sm:items-center justify-between gap-3 text-xs">
            <div>
              <div className="font-semibold text-[var(--hl-text)]">No YouTube Channel Connected</div>
              <div className="text-[var(--hl-text-secondary)] mt-0.5">
                Authorize your Google account to link your YouTube channel.
              </div>
            </div>
            <button
              type="button"
              onClick={openMockOAuthWizard}
              className="hl-btn-primary rounded-lg px-4 py-2 font-semibold cursor-pointer shrink-0"
            >
              Connect with Google
            </button>
          </div>
        ) : (
          <div className="rounded-xl border border-[var(--hl-border)] bg-[var(--hl-surface-muted)] p-4 space-y-4 text-xs">
            <div className="grid grid-cols-1 sm:grid-cols-3 gap-3">
              <div>
                <span className="text-[var(--hl-text-secondary)] block">Connected Google Account</span>
                <strong className="text-[var(--hl-text)] break-all">
                  {youtubeChannel.ownerEmail || 'Not linked'}
                </strong>
              </div>
              <div>
                <span className="text-[var(--hl-text-secondary)] block">YouTube Channel &amp; Handle</span>
                <strong className="text-[var(--hl-text)]">
                  {youtubeChannel.channelName} ({youtubeChannel.handle})
                </strong>
              </div>
              <div>
                <span className="text-[var(--hl-text-secondary)] block">Connection Status</span>
                <strong className="text-[var(--hl-text)]">{statusLabel} (Demo Mode)</strong>
              </div>
            </div>

            <div className="border-t border-[var(--hl-border)] pt-3 flex flex-wrap items-center justify-between gap-3">
              <div className="text-[11px] text-[var(--hl-text-secondary)]">
                <strong>Permission Information:</strong> Channel profile &amp; comment reading enabled •{' '}
                {youtubeChannel.hasModerationWriteScope
                  ? 'Comment moderation actions enabled'
                  : 'Read-only monitoring mode'}
              </div>

              <div className="flex flex-wrap items-center gap-2">
                <button
                  type="button"
                  onClick={openMockOAuthWizard}
                  className="inline-flex items-center gap-1.5 rounded-lg border border-[var(--hl-border-strong)] bg-[var(--hl-surface)] hover:bg-[var(--hl-surface-hover)] px-3 py-1.5 font-medium text-[var(--hl-text)] cursor-pointer"
                >
                  <KeyRound className="w-3.5 h-3.5 text-blue-400" />
                  Re-authorize
                </button>
                <button
                  type="button"
                  onClick={() => setDisconnectOpen(true)}
                  className="inline-flex items-center gap-1.5 rounded-lg hl-pill-danger hover:opacity-90 px-3 py-1.5 font-medium cursor-pointer"
                >
                  <Unlink className="w-3.5 h-3.5" />
                  Disconnect Channel
                </button>
              </div>
            </div>
          </div>
        )}

        <label className="flex items-center justify-between gap-4 rounded-xl border border-[var(--hl-border)] bg-[var(--hl-surface-muted)] p-3.5 text-xs cursor-pointer">
          <div>
            <div className="font-semibold text-[var(--hl-text)]">
              Allow Comment Moderation Actions
            </div>
            <div className="text-[var(--hl-text-secondary)]">
              When disabled, HarmLock operates in read-only mode and automatic or manual comment rejections report as Action Failed / unavailable.
            </div>
          </div>
          <input
            type="checkbox"
            checked={youtubeChannel.hasModerationWriteScope}
            onChange={(e) => toggleWriteScope(e.target.checked)}
            className="accent-blue-500 w-4 h-4"
          />
        </label>
      </section>

      {/* Severity Threshold Configuration (Demo) */}
      <section className="hl-card p-5 space-y-4 text-xs">
        <div className="flex flex-wrap items-center justify-between gap-2">
          <div className="flex items-center gap-2 text-sm font-bold text-[var(--hl-text)]">
            <Sparkles className="w-4 h-4 text-violet-400" />
            Severity Threshold Configuration
          </div>
          <span className="inline-flex items-center rounded-full hl-pill-violet px-2.5 py-0.5 text-[10px] font-bold uppercase tracking-wider">
            Demo Thresholds Only
          </span>
        </div>

        <div className="rounded-xl hl-pill-warning p-3.5 flex items-start gap-2.5 text-[11px] leading-relaxed">
          <AlertTriangle className="w-4 h-4 shrink-0 mt-0.5" />
          <div>
            <strong>Illustrative Prototype Thresholds:</strong> These confidence cutoffs are sample demo values for frontend simulation—not final production ML thresholds. Actual deployment thresholds must be established through validation, precision, recall, F1-score, and probability calibration on the trained model.
          </div>
        </div>

        <label className="flex items-center justify-between gap-4 rounded-xl border border-[var(--hl-border)] bg-[var(--hl-surface-muted)] p-3.5 cursor-pointer">
          <div>
            <div className="font-semibold text-[var(--hl-text)]">
              Enable Automatic Moderation for Severe Comments (Demo)
            </div>
            <div className="text-[var(--hl-text-secondary)] mt-0.5">
              When enabled, Severe predictions meeting the validated Severe confidence threshold are automatically rejected in the demo workflow.
            </div>
          </div>
          <input
            type="checkbox"
            checked={settings.autoModerationEnabled}
            onChange={(e) => updateSettings({ autoModerationEnabled: e.target.checked })}
            className="accent-blue-500 w-4 h-4 shrink-0"
          />
        </label>

        <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
          <div className="rounded-xl border border-[var(--hl-border)] bg-[var(--hl-surface-muted)] p-4 space-y-2">
            <div className="flex items-center justify-between">
              <label htmlFor="severe-threshold" className="font-semibold text-[var(--hl-text)]">
                Severe Confidence Threshold (Demo)
              </label>
              <span
                style={{
                  color: 'var(--hl-severe-fg)',
                  backgroundColor: 'var(--hl-severe-bg)',
                  borderColor: 'var(--hl-severe-border)',
                }}
                className="rounded border px-2 py-0.5 font-bold tabular-nums"
              >
                ≥ {settings.severeConfidenceThreshold}%
              </span>
            </div>
            <input
              id="severe-threshold"
              type="range"
              min={60}
              max={99}
              value={settings.severeConfidenceThreshold}
              onChange={(e) =>
                updateSettings({ severeConfidenceThreshold: Number(e.target.value) })
              }
              className="w-full accent-red-500 cursor-pointer"
            />
            <p className="text-[11px] text-[var(--hl-text-secondary)]">
              Severe comments at or above this sample confidence are auto-rejected when automatic moderation is enabled.
            </p>
          </div>

          <div className="rounded-xl border border-[var(--hl-border)] bg-[var(--hl-surface-muted)] p-4 space-y-2">
            <div className="flex items-center justify-between">
              <label htmlFor="moderate-threshold" className="font-semibold text-[var(--hl-text)]">
                Moderate Confidence Threshold (Demo)
              </label>
              <span
                style={{
                  color: 'var(--hl-moderate-fg)',
                  backgroundColor: 'var(--hl-moderate-bg)',
                  borderColor: 'var(--hl-moderate-border)',
                }}
                className="rounded border px-2 py-0.5 font-bold tabular-nums"
              >
                ≥ {settings.moderateConfidenceThreshold}%
              </span>
            </div>
            <input
              id="moderate-threshold"
              type="range"
              min={40}
              max={95}
              value={settings.moderateConfidenceThreshold}
              onChange={(e) =>
                updateSettings({ moderateConfidenceThreshold: Number(e.target.value) })
              }
              className="w-full accent-amber-500 cursor-pointer"
            />
            <p className="text-[11px] text-[var(--hl-text-secondary)]">
              Moderate comments are never auto-removed; those meeting this cutoff are prioritized for creator review.
            </p>
          </div>
        </div>

        <div className="rounded-xl border border-[var(--hl-border)] bg-[var(--hl-surface-muted)] p-4 flex flex-col sm:flex-row sm:items-center justify-between gap-3">
          <div>
            <label htmlFor="low-handling" className="font-semibold text-[var(--hl-text)] block">
              Low Classification Handling
            </label>
            <p className="text-[11px] text-[var(--hl-text-secondary)] mt-0.5">
              Low severity comments remain visible regardless of confidence score.
            </p>
          </div>
          <select
            id="low-handling"
            value={settings.lowHandlingMode}
            onChange={(e) =>
              updateSettings({ lowHandlingMode: e.target.value as 'no-action' | 'log-only' })
            }
            className="hl-select sm:w-64 shrink-0"
          >
            <option value="no-action">Keep Visible — No Action Required</option>
            <option value="log-only">Keep Visible — Log Trend Metrics Only</option>
          </select>
        </div>

        <div className="flex flex-wrap items-center justify-between gap-3 pt-1">
          <button
            type="button"
            onClick={() => navigate('videos-comments')}
            className="text-xs font-semibold text-[var(--hl-accent-fg)] hover:underline cursor-pointer"
          >
            View Effect in Videos &amp; Comments →
          </button>
          <button
            type="button"
            onClick={applyAndRescan}
            className="hl-btn-primary rounded-lg px-4 py-2 text-xs font-semibold cursor-pointer inline-flex items-center gap-1.5"
          >
            <CheckCircle2 className="w-3.5 h-3.5" />
            Apply Thresholds to Channel Comments (Demo)
          </button>
        </div>
      </section>

      {/* Monitoring & Safeguards */}
      <section className="hl-card p-5 space-y-3 text-xs">
        <div className="flex items-center gap-2 text-sm font-bold text-[var(--hl-text)] mb-1">
          <Sliders className="w-4 h-4 text-blue-400" />
          Monitoring &amp; Safeguards
        </div>

        <label className="flex items-center justify-between gap-4 rounded-xl border border-[var(--hl-border)] bg-[var(--hl-surface-muted)] p-3.5 cursor-pointer">
          <div>
            <div className="font-semibold text-[var(--hl-text)]">
              Auto-Scan Comments on New Video Uploads
            </div>
            <div className="text-[var(--hl-text-secondary)]">
              Automatically queue newly published channel videos for cyberbullying comment screening.
            </div>
          </div>
          <input
            type="checkbox"
            checked={settings.autoScanNewUploads}
            onChange={(e) => updateSettings({ autoScanNewUploads: e.target.checked })}
            className="accent-blue-500 w-4 h-4"
          />
        </label>

        <label className="flex items-center justify-between gap-4 rounded-xl border border-[var(--hl-border)] bg-[var(--hl-surface-muted)] p-3.5 cursor-pointer">
          <div>
            <div className="font-semibold text-[var(--hl-text)]">Include Nested Comment Replies</div>
            <div className="text-[var(--hl-text-secondary)]">
              Scan threaded replies in addition to top-level video comments.
            </div>
          </div>
          <input
            type="checkbox"
            checked={settings.includeCommentReplies}
            onChange={(e) => updateSettings({ includeCommentReplies: e.target.checked })}
            className="accent-blue-500 w-4 h-4"
          />
        </label>

        <label className="flex items-center justify-between gap-4 rounded-xl border border-[var(--hl-border)] bg-[var(--hl-surface-muted)] p-3.5 cursor-pointer">
          <div>
            <div className="font-semibold text-[var(--hl-text)]">
              Require Confirmation Before Manual Rejection
            </div>
            <div className="text-[var(--hl-text-secondary)]">
              Prompt with a confirmation modal before manually rejecting a Moderate comment after review.
            </div>
          </div>
          <input
            type="checkbox"
            checked={settings.requireConfirmBeforeModeration}
            onChange={(e) =>
              updateSettings({ requireConfirmBeforeModeration: e.target.checked })
            }
            className="accent-blue-500 w-4 h-4"
          />
        </label>
      </section>

      <div className="flex flex-wrap items-center justify-between gap-3">
        <button
          type="button"
          onClick={() => setUserRole('normal')}
          className="inline-flex items-center gap-2 rounded-lg border border-[var(--hl-border-strong)] bg-[var(--hl-surface)] hover:bg-[var(--hl-surface-hover)] px-4 py-2 text-xs font-medium text-[var(--hl-text)] cursor-pointer"
        >
          <ShieldCheck className="w-4 h-4 text-blue-400" />
          Switch to Normal User Dashboard
        </button>

        <button
          type="button"
          onClick={logout}
          className="inline-flex items-center gap-2 rounded-lg hl-pill-danger hover:opacity-90 px-4 py-2 text-xs font-semibold cursor-pointer"
        >
          <LogOut className="w-4 h-4" />
          Logout
        </button>
      </div>

      {wizardModal}

      <ConfirmDialog
        open={disconnectOpen}
        onCancel={() => setDisconnectOpen(false)}
        onConfirm={async () => {
          await disconnectYouTubeChannel();
          clearDemoOAuthMeta();
          setDisconnectOpen(false);
          navigate('channel-monitoring');
        }}
        title="Disconnect YouTube Channel?"
        description="HarmLock will clear your demo channel authorization and return you to the Connect Your Google Account screen."
        confirmLabel="Disconnect Channel"
        destructive
      />
    </div>
  );
};
