import React from 'react';
import {
  ArrowLeft,
  CheckCircle2,
  Eye,
  MessageSquare,
  ShieldAlert,
  ShieldCheck,
  XCircle,
} from 'lucide-react';
import type { MockGoogleAccount } from '../../data/youtubeOAuthMock';

interface OAuthConsentSimulationProps {
  account: MockGoogleAccount;
  onAllow: () => void;
  onDeny: () => void;
  onBackToAccounts: () => void;
}

export const OAuthConsentSimulation: React.FC<OAuthConsentSimulationProps> = ({
  account,
  onAllow,
  onDeny,
  onBackToAccounts,
}) => {
  return (
    <div className="space-y-5">
      {/* Demo Simulation Banner */}
      <div className="flex flex-wrap items-center justify-between gap-2 rounded-xl border border-violet-500/35 bg-violet-500/10 px-3.5 py-2.5 text-xs">
        <span className="inline-flex items-center gap-2 font-semibold text-violet-200">
          <span className="rounded bg-violet-500/30 border border-violet-400/40 px-1.5 py-0.5 text-[10px] font-bold uppercase tracking-wider text-violet-100">
            DEMO MODE
          </span>
          Simulated Google OAuth 2.0 Consent Screen
        </span>
        <span className="text-[11px] text-violet-200/80">No real Google authorization</span>
      </div>

      <div className="rounded-xl border border-[var(--hl-border-strong)] bg-[var(--hl-surface-muted)] p-5 space-y-4">
        {/* Selected Account Header */}
        <div className="flex flex-wrap items-center justify-between gap-3 border-b border-[var(--hl-border)] pb-3.5">
          <div>
            <h2 className="text-base font-bold text-[var(--hl-text)]">
              HarmLock wants to access your Google Account
            </h2>
            <p className="text-xs text-[var(--hl-text-secondary)] mt-0.5">
              Make sure you trust HarmLock before granting simulated access to your YouTube channel.
            </p>
          </div>
          <button
            type="button"
            onClick={onBackToAccounts}
            className="inline-flex items-center gap-2 rounded-full border border-[var(--hl-border-strong)] bg-[var(--hl-surface)] px-3 py-1 text-xs text-[var(--hl-text)] hover:bg-[var(--hl-surface-hover)] cursor-pointer"
          >
            <span
              className={`w-5 h-5 rounded-full bg-gradient-to-br ${account.avatarGradient} text-[10px] font-bold text-white flex items-center justify-center`}
            >
              {account.avatarInitials}
            </span>
            <span className="truncate max-w-[190px]">{account.email}</span>
          </button>
        </div>

        {/* Requested Scopes List */}
        <div className="space-y-2.5">
          <div className="text-[11px] font-semibold uppercase tracking-wider text-[var(--hl-text-muted)]">
            This will allow HarmLock to (Simulated):
          </div>

          <div className="rounded-lg border border-[var(--hl-border)] bg-[var(--hl-surface)] p-3.5 flex items-start gap-3">
            <Eye className="w-4 h-4 text-blue-400 shrink-0 mt-0.5" />
            <div className="text-xs">
              <div className="font-semibold text-[var(--hl-text)]">
                View your YouTube account &amp; retrieve your owned channel profile
              </div>
              <p className="text-[var(--hl-text-secondary)] mt-0.5">
                Reads your channel profile, handle, subscriber count, and uploaded video list.
              </p>
            </div>
          </div>

          <div className="rounded-lg border border-[var(--hl-border)] bg-[var(--hl-surface)] p-3.5 flex items-start gap-3">
            <MessageSquare className="w-4 h-4 text-blue-400 shrink-0 mt-0.5" />
            <div className="text-xs">
              <div className="font-semibold text-[var(--hl-text)]">
                Retrieve comment threads on your YouTube videos
              </div>
              <p className="text-[var(--hl-text-secondary)] mt-0.5">
                Screens incoming comments for Severe, Moderate, Low, and Neither cyberbullying indicators.
              </p>
            </div>
          </div>

          <div className="rounded-lg border border-[var(--hl-border)] bg-[var(--hl-surface)] p-3.5 flex items-start gap-3">
            <ShieldAlert className="w-4 h-4 text-violet-400 shrink-0 mt-0.5" />
            <div className="text-xs">
              <div className="font-semibold text-[var(--hl-text)] flex items-center gap-2">
                Optional comment moderation permission
                <span className="rounded bg-violet-500/15 border border-violet-400/30 px-1.5 py-0.5 text-[10px] text-violet-200">
                  Configurable Next
                </span>
              </div>
              <p className="text-[var(--hl-text-secondary)] mt-0.5">
                You can enable or disable optional moderation permissions on the next step after consent.
              </p>
            </div>
          </div>
        </div>

        {/* Security & Denial Note */}
        <div className="rounded-lg border border-[var(--hl-border)] bg-[var(--hl-surface)] p-3 text-[11px] text-[var(--hl-text-secondary)] flex items-start gap-2">
          <ShieldCheck className="w-4 h-4 text-emerald-400 shrink-0 mt-0.5" />
          <span>
            <strong className="text-[var(--hl-text)]">Security Policy (DEMO):</strong> If you select{' '}
            <em>Deny</em>, authorization is aborted and your YouTube channel remains disconnected.
          </span>
        </div>
      </div>

      {/* Consent Actions */}
      <div className="flex flex-wrap items-center justify-between gap-3 pt-1">
        <button
          type="button"
          onClick={onBackToAccounts}
          className="inline-flex items-center gap-1.5 text-xs font-medium text-[var(--hl-text-secondary)] hover:text-[var(--hl-text)] cursor-pointer"
        >
          <ArrowLeft className="w-3.5 h-3.5" />
          Use Another Demo Account
        </button>

        <div className="flex items-center gap-2.5">
          <button
            type="button"
            onClick={onDeny}
            className="inline-flex items-center gap-1.5 rounded-lg border border-red-500/40 bg-red-500/10 hover:bg-red-500/20 px-4 py-2 text-xs font-semibold text-red-200 cursor-pointer"
          >
            <XCircle className="w-3.5 h-3.5" />
            Deny
          </button>
          <button
            type="button"
            onClick={onAllow}
            className="hl-btn-primary rounded-lg px-5 py-2 text-xs font-semibold cursor-pointer inline-flex items-center gap-1.5"
          >
            <CheckCircle2 className="w-3.5 h-3.5" />
            Allow
          </button>
        </div>
      </div>
    </div>
  );
};
