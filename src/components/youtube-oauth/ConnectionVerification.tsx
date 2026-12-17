import React, { useEffect, useState } from 'react';
import { CheckCircle2, CircleDashed, Loader2, ShieldCheck } from 'lucide-react';
import {
  VERIFICATION_SEQUENCE_STEPS,
  type MockGoogleAccount,
  type MockPermissionConfig,
  type MockYouTubeChannelOption,
} from '../../data/youtubeOAuthMock';
import { simulateVerificationDelay } from '../../services/youtubeOAuthMockService';

interface ConnectionVerificationProps {
  account: MockGoogleAccount;
  channel: MockYouTubeChannelOption;
  permissions: MockPermissionConfig;
  onComplete: () => void;
  onCancel: () => void;
}

type StepStatus = 'pending' | 'running' | 'verified';

export const ConnectionVerification: React.FC<ConnectionVerificationProps> = ({
  account,
  channel,
  permissions,
  onComplete,
  onCancel,
}) => {
  const [statuses, setStatuses] = useState<Record<string, StepStatus>>(() =>
    Object.fromEntries(VERIFICATION_SEQUENCE_STEPS.map((s) => [s.id, 'pending']))
  );
  const [allDone, setAllDone] = useState(false);

  useEffect(() => {
    let cancelled = false;

    const runSequence = async () => {
      setAllDone(false);
      setStatuses(Object.fromEntries(VERIFICATION_SEQUENCE_STEPS.map((s) => [s.id, 'pending'])));

      for (const step of VERIFICATION_SEQUENCE_STEPS) {
        if (cancelled) return;
        setStatuses((prev) => ({ ...prev, [step.id]: 'running' }));
        await simulateVerificationDelay(430);
        if (cancelled) return;
        setStatuses((prev) => ({ ...prev, [step.id]: 'verified' }));
      }
      if (!cancelled) {
        setAllDone(true);
      }
    };

    runSequence();
    return () => {
      cancelled = true;
    };
  }, [account.id, channel.id, permissions.optionalModeration]);

  useEffect(() => {
    if (!allDone) return;
    const timer = window.setTimeout(() => {
      onComplete();
    }, 850);
    return () => window.clearTimeout(timer);
  }, [allDone, onComplete]);

  const completedCount = Object.values(statuses).filter((s) => s === 'verified').length;
  const pct = Math.round((completedCount / VERIFICATION_SEQUENCE_STEPS.length) * 100);

  return (
    <div className="space-y-5">
      <div className="flex flex-wrap items-center justify-between gap-2 rounded-xl border border-blue-500/35 bg-blue-500/10 px-3.5 py-2.5 text-xs">
        <span className="inline-flex items-center gap-2 font-semibold text-blue-200">
          <span className="rounded bg-blue-500/25 border border-blue-400/40 px-1.5 py-0.5 text-[10px] font-bold uppercase tracking-wider text-blue-100">
            Demo Simulation
          </span>
          Simulated Connection Verification Sequence
        </span>
        <span className="font-mono-code text-[11px] text-blue-200 tabular-nums">
          {completedCount}/{VERIFICATION_SEQUENCE_STEPS.length} Steps Verified (Simulated)
        </span>
      </div>

      {/* Progress Bar */}
      <div className="space-y-1.5">
        <div className="flex items-center justify-between text-xs">
          <span className="font-semibold text-[var(--hl-text)]">
            {allDone
              ? `Verification Complete — ${channel.channelName} (${channel.handle})`
              : `Verifying ${channel.channelName} under ${account.email}...`}
          </span>
          <span className="text-[var(--hl-text-secondary)] tabular-nums">{pct}%</span>
        </div>
        <div className="h-2 w-full rounded-full bg-[var(--hl-surface-muted)] border border-[var(--hl-border)] overflow-hidden">
          <div
            className="h-full rounded-full bg-gradient-to-r from-blue-500 via-indigo-500 to-violet-500 transition-all duration-300"
            style={{ width: `${pct}%` }}
          />
        </div>
      </div>

      {/* Verification Steps */}
      <div className="space-y-2">
        {VERIFICATION_SEQUENCE_STEPS.map((step, index) => {
          const st = statuses[step.id] || 'pending';
          return (
            <div
              key={step.id}
              className={`rounded-xl border p-3.5 flex items-start justify-between gap-3 transition-colors ${
                st === 'verified'
                  ? 'border-emerald-500/35 bg-emerald-500/8'
                  : st === 'running'
                  ? 'border-blue-500/50 bg-blue-500/10'
                  : 'border-[var(--hl-border)] bg-[var(--hl-surface-muted)] opacity-70'
              }`}
            >
              <div className="flex items-start gap-3">
                <div className="mt-0.5 shrink-0">
                  {st === 'verified' ? (
                    <CheckCircle2 className="w-4 h-4 text-emerald-400" />
                  ) : st === 'running' ? (
                    <Loader2 className="w-4 h-4 text-blue-400 animate-spin" />
                  ) : (
                    <CircleDashed className="w-4 h-4 text-[var(--hl-text-muted)]" />
                  )}
                </div>
                <div className="text-xs">
                  <div className="font-semibold text-[var(--hl-text)]">
                    {index + 1}. {step.label}
                  </div>
                  <div className="text-[var(--hl-text-secondary)] mt-0.5">
                    {st === 'verified'
                      ? step.successDetail(channel, permissions)
                      : st === 'running'
                      ? step.runningDetail
                      : 'Queued in simulated check pipeline'}
                  </div>
                </div>
              </div>

              <span
                className={`rounded-full px-2 py-0.5 text-[10px] font-semibold uppercase tracking-wide shrink-0 ${
                  st === 'verified'
                    ? 'bg-emerald-500/15 text-emerald-300 border border-emerald-500/30'
                    : st === 'running'
                    ? 'bg-blue-500/15 text-blue-300 border border-blue-500/30'
                    : 'bg-slate-500/15 text-slate-400 border border-slate-500/25'
                }`}
              >
                {st === 'verified' ? 'Simulated OK' : st === 'running' ? 'Checking' : 'Pending'}
              </span>
            </div>
          );
        })}
      </div>

      {allDone && (
        <div className="rounded-xl border border-emerald-500/35 bg-emerald-500/10 p-3.5 flex items-center gap-2.5 text-xs text-emerald-200">
          <ShieldCheck className="w-4 h-4 text-emerald-400 shrink-0" />
          <span>
            Authorization Success (Demo Mode)! Redirecting directly to your Creator Dashboard...
          </span>
        </div>
      )}

      <div className="flex items-center justify-between pt-1">
        <button
          type="button"
          onClick={onCancel}
          className="rounded-lg border border-[var(--hl-border-strong)] px-3.5 py-2 text-xs font-medium text-[var(--hl-text)] hover:bg-[var(--hl-surface-hover)] cursor-pointer"
        >
          Cancel
        </button>
        <button
          type="button"
          disabled={!allDone}
          onClick={onComplete}
          className="hl-btn-primary rounded-lg px-5 py-2 text-xs font-semibold cursor-pointer"
        >
          {allDone ? 'Open Creator Dashboard Now' : 'Verifying Sequence...'}
        </button>
      </div>
    </div>
  );
};
