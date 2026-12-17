import React from 'react';
import {
  ArrowLeft,
  ArrowRight,
  CheckCircle2,
  Film,
  Loader2,
  MessageSquare,
  Users,
  Youtube,
} from 'lucide-react';
import type { MockGoogleAccount, MockYouTubeChannelOption } from '../../data/youtubeOAuthMock';

interface ChannelSelectionProps {
  account: MockGoogleAccount;
  retrievedChannel: MockYouTubeChannelOption;
  loading: boolean;
  onContinue: () => void;
  onBack: () => void;
}

export const ChannelSelection: React.FC<ChannelSelectionProps> = ({
  account,
  retrievedChannel,
  loading,
  onContinue,
  onBack,
}) => {
  return (
    <div className="space-y-5">
      <div className="flex flex-wrap items-center justify-between gap-2 rounded-xl border border-blue-500/35 bg-blue-500/10 px-3.5 py-2.5 text-xs">
        <span className="inline-flex items-center gap-2 font-semibold text-blue-200">
          <span className="rounded bg-blue-500/25 border border-blue-400/40 px-1.5 py-0.5 text-[10px] font-bold uppercase tracking-wider text-blue-100">
            DEMO MODE
          </span>
          Authorized YouTube Channel Retrieved
        </span>
        <span className="text-[11px] text-blue-200/80">Automatic retrieval after consent</span>
      </div>

      {loading ? (
        <div className="rounded-xl border border-[var(--hl-border-strong)] bg-[var(--hl-surface-muted)] p-8 text-center space-y-3">
          <Loader2 className="w-7 h-7 text-blue-400 animate-spin mx-auto" />
          <div className="text-sm font-semibold text-[var(--hl-text)]">
            Retrieving Authorized YouTube Channel (Simulated)...
          </div>
          <p className="text-xs text-[var(--hl-text-secondary)]">
            Resolving channel profile owned by <strong>{account.email}</strong>.
          </p>
        </div>
      ) : (
        <>
          <div className="rounded-xl border border-emerald-500/35 bg-[var(--hl-surface-muted)] p-5 space-y-4">
            <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-4">
              <div className="flex items-center gap-4 min-w-0">
                <div
                  className={`relative w-14 h-14 rounded-2xl bg-gradient-to-br ${retrievedChannel.avatarGradient} text-white font-bold text-base flex items-center justify-center shrink-0 shadow-md`}
                >
                  {retrievedChannel.avatarInitials}
                  <span className="absolute -bottom-1 -right-1 w-5 h-5 rounded-full bg-[#0D1526] border border-[var(--hl-border-strong)] flex items-center justify-center">
                    <Youtube className="w-3 h-3 text-red-400" />
                  </span>
                </div>

                <div className="min-w-0">
                  <div className="flex flex-wrap items-center gap-2">
                    <h2 className="text-base font-bold text-[var(--hl-text)] truncate">
                      {retrievedChannel.channelName}
                    </h2>
                    <span className="inline-flex items-center gap-1 rounded-full bg-emerald-500/15 border border-emerald-400/35 px-2.5 py-0.5 text-[10px] font-semibold text-emerald-300">
                      <CheckCircle2 className="w-3 h-3" />
                      Channel Retrieved (Demo)
                    </span>
                  </div>
                  <div className="text-xs text-[var(--hl-text-secondary)] mt-0.5">
                    {retrievedChannel.handle} • {retrievedChannel.category}
                  </div>
                  <div className="flex flex-wrap items-center gap-3 mt-1.5 text-[11px] text-[var(--hl-text-muted)] tabular-nums">
                    <span className="inline-flex items-center gap-1">
                      <Users className="w-3 h-3" /> {retrievedChannel.subscribers} subscribers
                    </span>
                    <span className="inline-flex items-center gap-1">
                      <Film className="w-3 h-3" /> {retrievedChannel.videoCount} videos
                    </span>
                    <span className="inline-flex items-center gap-1">
                      <MessageSquare className="w-3 h-3" /> {retrievedChannel.commentsPerWeek}/wk comments
                    </span>
                  </div>
                </div>
              </div>
            </div>

            <div className="grid grid-cols-1 sm:grid-cols-3 gap-3 pt-3 border-t border-[var(--hl-border)] text-xs">
              <div>
                <span className="text-[var(--hl-text-secondary)] block">Authorized Account</span>
                <strong className="text-[var(--hl-text)] break-all">{account.email}</strong>
              </div>
              <div>
                <span className="text-[var(--hl-text-secondary)] block">Channel Handle</span>
                <strong className="text-[var(--hl-text)]">{retrievedChannel.handle}</strong>
              </div>
              <div>
                <span className="text-[var(--hl-text-secondary)] block">Channel ID (Read-Only)</span>
                <strong className="font-mono-code text-[var(--hl-text)]">{retrievedChannel.id}</strong>
              </div>
            </div>
          </div>

          <div className="flex items-center justify-between pt-1">
            <button
              type="button"
              onClick={onBack}
              className="inline-flex items-center gap-1.5 rounded-lg border border-[var(--hl-border-strong)] px-3.5 py-2 text-xs font-medium text-[var(--hl-text)] hover:bg-[var(--hl-surface-hover)] cursor-pointer"
            >
              <ArrowLeft className="w-3.5 h-3.5" />
              Back to Consent
            </button>
            <button
              type="button"
              onClick={onContinue}
              className="hl-btn-primary rounded-lg px-5 py-2 text-xs font-semibold cursor-pointer inline-flex items-center gap-1.5"
            >
              Configure Permissions
              <ArrowRight className="w-3.5 h-3.5" />
            </button>
          </div>
        </>
      )}
    </div>
  );
};
