import React from 'react';
import { ArrowRight, CheckCircle2, Lock, ShieldCheck } from 'lucide-react';
import type { MockGoogleAccount } from '../../data/youtubeOAuthMock';

interface GoogleAccountSelectionProps {
  accounts: MockGoogleAccount[];
  selectedAccountId: string;
  onSelectAccount: (account: MockGoogleAccount) => void;
  onCancel: () => void;
}

export const GoogleAccountSelection: React.FC<GoogleAccountSelectionProps> = ({
  accounts,
  selectedAccountId,
  onSelectAccount,
  onCancel,
}) => {
  return (
    <div className="space-y-5">
      {/* Demo Simulation Banner */}
      <div className="flex flex-wrap items-center justify-between gap-2 rounded-xl border border-blue-500/35 bg-blue-500/10 px-3.5 py-2.5 text-xs">
        <span className="inline-flex items-center gap-2 font-semibold text-blue-200">
          <span className="rounded bg-blue-500/25 border border-blue-400/40 px-1.5 py-0.5 text-[10px] font-bold uppercase tracking-wider text-blue-100">
            Demo Simulation
          </span>
          Mock Google Sign-In Account Picker
        </span>
        <span className="text-[11px] text-blue-200/80">No real Google credentials requested</span>
      </div>

      {/* Google-Inspired Card Header */}
      <div className="rounded-xl border border-[var(--hl-border-strong)] bg-[var(--hl-surface-muted)] p-5 space-y-4">
        <div className="flex items-center justify-between gap-3 border-b border-[var(--hl-border)] pb-3.5">
          <div className="flex items-center gap-2.5">
            {/* Multi-color G emblem */}
            <div className="w-8 h-8 rounded-full bg-white flex items-center justify-center shadow-xs shrink-0">
              <svg viewBox="0 0 24 24" className="w-4 h-4" aria-hidden="true">
                <path
                  fill="#4285F4"
                  d="M22.56 12.25c0-.78-.07-1.53-.2-2.25H12v4.26h5.92c-.26 1.37-1.04 2.53-2.21 3.31v2.77h3.57c2.08-1.92 3.28-4.74 3.28-8.09z"
                />
                <path
                  fill="#34A853"
                  d="M12 23c2.97 0 5.46-.98 7.28-2.66l-3.57-2.77c-.98.66-2.23 1.06-3.71 1.06-2.86 0-5.29-1.93-6.16-4.53H2.18v2.84C3.99 20.53 7.7 23 12 23z"
                />
                <path
                  fill="#FBBC05"
                  d="M5.84 14.09c-.22-.66-.35-1.36-.35-2.09s.13-1.43.35-2.09V7.07H2.18C1.43 8.55 1 10.22 1 12s.43 3.45 1.18 4.93l2.85-2.22.81-.62z"
                />
                <path
                  fill="#EA4335"
                  d="M12 5.38c1.62 0 3.06.56 4.21 1.64l3.15-3.15C17.45 2.09 14.97 1 12 1 7.7 1 3.99 3.47 2.18 7.07l3.66 2.84c.87-2.6 3.3-4.53 6.16-4.53z"
                />
              </svg>
            </div>
            <div>
              <h2 className="text-sm font-bold text-[var(--hl-text)]">
                Choose a Demo Account
              </h2>
              <p className="text-[11px] text-[var(--hl-text-secondary)]">
                to continue to <strong className="text-[var(--hl-text)]">HarmLock</strong> (Simulated OAuth 2.0)
              </p>
            </div>
          </div>
          <span className="inline-flex items-center gap-1 text-[11px] text-emerald-300">
            <ShieldCheck className="w-3.5 h-3.5" />
            Sandbox Safe
          </span>
        </div>

        {/* Account List */}
        <div className="space-y-2.5" role="radiogroup" aria-label="Fictional Demo Google Accounts">
          {accounts.map((acc) => {
            const isSelected = acc.id === selectedAccountId;
            return (
              <button
                key={acc.id}
                type="button"
                role="radio"
                aria-checked={isSelected}
                onClick={() => onSelectAccount(acc)}
                className={`w-full text-left rounded-xl border p-3.5 transition-all cursor-pointer flex items-center justify-between gap-3 ${
                  isSelected
                    ? 'border-blue-500 bg-blue-500/12 shadow-[var(--hl-glow-accent)]'
                    : 'border-[var(--hl-border)] bg-[var(--hl-surface)] hover:border-[var(--hl-border-strong)] hover:bg-[var(--hl-surface-hover)]'
                }`}
              >
                <div className="flex items-center gap-3 min-w-0">
                  <div
                    className={`w-10 h-10 rounded-full bg-gradient-to-br ${acc.avatarGradient} text-white text-xs font-bold flex items-center justify-center shrink-0`}
                  >
                    {acc.avatarInitials}
                  </div>
                  <div className="min-w-0">
                    <div className="flex items-center gap-2">
                      <span className="text-sm font-semibold text-[var(--hl-text)] truncate">
                        {acc.name}
                      </span>
                      {isSelected && <CheckCircle2 className="w-4 h-4 text-blue-400 shrink-0" />}
                    </div>
                    <div className="text-xs text-[var(--hl-text-secondary)] truncate">
                      {acc.email}
                    </div>
                    <div className="text-[11px] text-[var(--hl-text-muted)] mt-0.5">
                      {acc.workspaceLabel}
                    </div>
                  </div>
                </div>
                <ArrowRight className="w-4 h-4 text-[var(--hl-text-muted)] shrink-0" />
              </button>
            );
          })}
        </div>

        <div className="rounded-lg border border-emerald-500/25 bg-emerald-500/8 px-3 py-2 text-[11px] text-[var(--hl-text-secondary)] flex items-center gap-2">
          <Lock className="w-3.5 h-3.5 text-emerald-400 shrink-0" />
          <span>
            Fictional sample accounts only. HarmLock never prompts for or collects real Google passwords.
          </span>
        </div>
      </div>

      <div className="flex items-center justify-between pt-1">
        <button
          type="button"
          onClick={onCancel}
          className="rounded-lg border border-[var(--hl-border-strong)] px-4 py-2 text-xs font-medium text-[var(--hl-text)] hover:bg-[var(--hl-surface-hover)] cursor-pointer"
        >
          Cancel Authorization
        </button>
        <span className="text-[11px] text-[var(--hl-text-muted)]">
          Click any demo account above to proceed to consent
        </span>
      </div>
    </div>
  );
};
