import React from 'react';
import { ArrowLeft, ArrowRight, Eye, Lock, MessageSquare, ShieldAlert } from 'lucide-react';
import type { MockPermissionConfig, MockYouTubeChannelOption } from '../../data/youtubeOAuthMock';

interface PermissionReviewProps {
  channel: MockYouTubeChannelOption;
  permissions: MockPermissionConfig;
  onChangePermissions: (next: MockPermissionConfig) => void;
  onStartVerification: () => void;
  onBack: () => void;
}

export const PermissionReview: React.FC<PermissionReviewProps> = ({
  channel,
  permissions,
  onChangePermissions,
  onStartVerification,
  onBack,
}) => {
  return (
    <div className="space-y-5">
      <div className="flex flex-wrap items-center justify-between gap-2 rounded-xl border border-violet-500/35 bg-violet-500/10 px-3.5 py-2.5 text-xs">
        <span className="inline-flex items-center gap-2 font-semibold text-violet-200">
          <span className="rounded bg-violet-500/30 border border-violet-400/40 px-1.5 py-0.5 text-[10px] font-bold uppercase tracking-wider text-violet-100">
            Demo Simulation
          </span>
          Permission Configuration — {channel.channelName} ({channel.handle})
        </span>
        <span className="text-[11px] text-violet-200/80">Prototype permission toggles</span>
      </div>

      <div className="space-y-3 text-xs">
        {/* Core Permission 1 */}
        <div className="rounded-xl border border-[var(--hl-border)] bg-[var(--hl-surface-muted)] p-4 flex items-start justify-between gap-4">
          <div className="flex items-start gap-3">
            <div className="w-9 h-9 rounded-lg bg-blue-500/15 border border-blue-500/30 flex items-center justify-center text-blue-400 shrink-0">
              <Eye className="w-4 h-4" />
            </div>
            <div>
              <div className="flex flex-wrap items-center gap-2">
                <span className="text-sm font-semibold text-[var(--hl-text)]">
                  Read channel information
                </span>
                <span className="rounded-full bg-blue-500/15 border border-blue-400/30 px-2 py-0.5 text-[10px] font-semibold text-blue-300">
                  Required Core Scope
                </span>
              </div>
              <p className="text-[var(--hl-text-secondary)] mt-1 leading-relaxed">
                Retrieves channel name, handle, subscriber metadata, and uploaded video identifiers via simulated <code className="font-mono-code">youtube.readonly</code>.
              </p>
            </div>
          </div>
          <input
            type="checkbox"
            checked={permissions.readChannelInfo}
            disabled
            aria-label="Read channel information (required)"
            className="mt-1 w-4 h-4 accent-blue-500 opacity-75 cursor-not-allowed"
          />
        </div>

        {/* Core Permission 2 */}
        <div className="rounded-xl border border-[var(--hl-border)] bg-[var(--hl-surface-muted)] p-4 flex items-start justify-between gap-4">
          <div className="flex items-start gap-3">
            <div className="w-9 h-9 rounded-lg bg-blue-500/15 border border-blue-500/30 flex items-center justify-center text-blue-400 shrink-0">
              <MessageSquare className="w-4 h-4" />
            </div>
            <div>
              <div className="flex flex-wrap items-center gap-2">
                <span className="text-sm font-semibold text-[var(--hl-text)]">
                  Retrieve available comments
                </span>
                <span className="rounded-full bg-blue-500/15 border border-blue-400/30 px-2 py-0.5 text-[10px] font-semibold text-blue-300">
                  Required Core Scope
                </span>
              </div>
              <p className="text-[var(--hl-text-secondary)] mt-1 leading-relaxed">
                Allows HarmLock to inspect top-level comments and replies on your channel videos for cyberbullying classification.
              </p>
            </div>
          </div>
          <input
            type="checkbox"
            checked={permissions.retrieveComments}
            disabled
            aria-label="Retrieve available comments (required)"
            className="mt-1 w-4 h-4 accent-blue-500 opacity-75 cursor-not-allowed"
          />
        </div>

        {/* Optional Toggleable Permission 3 */}
        <label
          className={`rounded-xl border p-4 flex items-start justify-between gap-4 cursor-pointer transition-colors ${
            permissions.optionalModeration
              ? 'border-violet-500/50 bg-violet-500/10'
              : 'border-[var(--hl-border)] bg-[var(--hl-surface-muted)]'
          }`}
        >
          <div className="flex items-start gap-3">
            <div className="w-9 h-9 rounded-lg bg-violet-500/15 border border-violet-500/30 flex items-center justify-center text-violet-300 shrink-0">
              <ShieldAlert className="w-4 h-4" />
            </div>
            <div>
              <div className="flex flex-wrap items-center gap-2">
                <span className="text-sm font-semibold text-[var(--hl-text)]">
                  Optional moderation permission
                </span>
                <span className="rounded-full bg-violet-500/20 border border-violet-400/35 px-2 py-0.5 text-[10px] font-semibold text-violet-200">
                  Optional • {permissions.optionalModeration ? 'Enabled' : 'Disabled (Read-Only)'}
                </span>
              </div>
              <p className="text-[var(--hl-text-secondary)] mt-1 leading-relaxed">
                Enables simulated comment hold/removal actions via <code className="font-mono-code">youtube.force-ssl</code>. Disable this to test HarmLock in strict read-only monitoring mode.
              </p>
            </div>
          </div>
          <input
            type="checkbox"
            checked={permissions.optionalModeration}
            onChange={(e) =>
              onChangePermissions({
                ...permissions,
                optionalModeration: e.target.checked,
              })
            }
            className="mt-1 w-4 h-4 accent-violet-500 cursor-pointer"
          />
        </label>
      </div>

      <div className="rounded-lg border border-emerald-500/25 bg-emerald-500/8 px-3.5 py-2.5 text-[11px] text-[var(--hl-text-secondary)] flex items-center gap-2">
        <Lock className="w-3.5 h-3.5 text-emerald-400 shrink-0" />
        <span>
          Simulated scope selection is stored locally in your browser prototype state and can be changed anytime.
        </span>
      </div>

      <div className="flex items-center justify-between pt-1">
        <button
          type="button"
          onClick={onBack}
          className="inline-flex items-center gap-1.5 rounded-lg border border-[var(--hl-border-strong)] px-3.5 py-2 text-xs font-medium text-[var(--hl-text)] hover:bg-[var(--hl-surface-hover)] cursor-pointer"
        >
          <ArrowLeft className="w-3.5 h-3.5" />
          Change Channel
        </button>
        <button
          type="button"
          onClick={onStartVerification}
          className="hl-btn-primary rounded-lg px-5 py-2 text-xs font-semibold cursor-pointer inline-flex items-center gap-1.5"
        >
          Run Connection Verification
          <ArrowRight className="w-3.5 h-3.5" />
        </button>
      </div>
    </div>
  );
};
