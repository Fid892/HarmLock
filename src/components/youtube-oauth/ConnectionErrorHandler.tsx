import React from 'react';
import {
  AlertTriangle,
  CheckCircle2,
  KeyRound,
  RefreshCw,
  ShieldAlert,
  Unlink,
  Wrench,
} from 'lucide-react';
import {
  ERROR_SIMULATION_SCENARIOS,
  type ErrorSimulationScenario,
} from '../../data/youtubeOAuthMock';
import type { YouTubeConnectionState } from '../../types/harmlock';

interface ConnectionErrorHandlerProps {
  connectionState: YouTubeConnectionState;
  errorMessage?: string;
  onSimulateState: (state: YouTubeConnectionState, message?: string) => void;
  onTriggerReauthorize: () => void;
  onRecoverHealthy: () => void;
  onRecoverManualSync: () => void;
  onDisconnect: () => void;
}

export const ConnectionErrorHandler: React.FC<ConnectionErrorHandlerProps> = ({
  connectionState,
  errorMessage,
  onSimulateState,
  onTriggerReauthorize,
  onRecoverHealthy,
  onRecoverManualSync,
  onDisconnect,
}) => {
  const activeScenario: ErrorSimulationScenario | undefined = ERROR_SIMULATION_SCENARIOS.find(
    (s) => s.state === connectionState
  );

  const handleRecoveryClick = (scenario: ErrorSimulationScenario) => {
    if (scenario.state === 'token_expired' || scenario.state === 'permission_revoked') {
      onTriggerReauthorize();
      return;
    }
    if (scenario.state === 'quota_exceeded') {
      onRecoverManualSync();
      return;
    }
    onRecoverHealthy();
  };

  return (
    <div className="space-y-4">
      {/* Contextual Error Recovery Banner when an error state is active */}
      {activeScenario && (
        <section
          role="alert"
          className={`rounded-xl border p-5 space-y-3.5 ${
            activeScenario.tone === 'amber'
              ? 'border-amber-500/40 bg-amber-500/10'
              : 'border-red-500/40 bg-red-500/10'
          }`}
        >
          <div className="flex flex-col sm:flex-row sm:items-start justify-between gap-3">
            <div className="flex items-start gap-3">
              <div
                className={`w-9 h-9 rounded-lg flex items-center justify-center shrink-0 ${
                  activeScenario.tone === 'amber'
                    ? 'bg-amber-500/20 text-amber-300'
                    : 'bg-red-500/20 text-red-300'
                }`}
              >
                <AlertTriangle className="w-5 h-5" />
              </div>
              <div>
                <div className="flex flex-wrap items-center gap-2">
                  <h3 className="text-sm font-bold text-[var(--hl-text)]">
                    {activeScenario.errorTitle}
                  </h3>
                  <span className="font-mono-code rounded border border-[var(--hl-border-strong)] bg-[var(--hl-surface)] px-2 py-0.5 text-[10px] font-semibold text-[var(--hl-text-secondary)]">
                    {activeScenario.httpCode}
                  </span>
                </div>
                <p className="text-xs text-[var(--hl-text-secondary)] mt-1 leading-relaxed">
                  {errorMessage || activeScenario.errorMessage}
                </p>
                <div className="mt-2 text-[11px] text-[var(--hl-text)]">
                  <strong>Impact:</strong> {activeScenario.impactSummary}
                </div>
                <div className="mt-1 text-[11px] text-[var(--hl-text-secondary)]">
                  <strong>Recommended Recovery:</strong> {activeScenario.recoveryHint}
                </div>
              </div>
            </div>
          </div>

          <div className="flex flex-wrap items-center gap-2.5 pt-1">
            <button
              type="button"
              onClick={() => handleRecoveryClick(activeScenario)}
              className="hl-btn-primary rounded-lg px-4 py-2 text-xs font-semibold cursor-pointer inline-flex items-center gap-1.5"
            >
              {activeScenario.state === 'token_expired' ||
              activeScenario.state === 'permission_revoked' ? (
                <KeyRound className="w-3.5 h-3.5" />
              ) : (
                <RefreshCw className="w-3.5 h-3.5" />
              )}
              {activeScenario.recoveryLabel}
            </button>

            <button
              type="button"
              onClick={onRecoverHealthy}
              className="rounded-lg border border-emerald-500/35 bg-emerald-500/10 hover:bg-emerald-500/20 px-3.5 py-2 text-xs font-medium text-emerald-200 cursor-pointer inline-flex items-center gap-1.5"
            >
              <CheckCircle2 className="w-3.5 h-3.5" />
              Reset to Healthy Demo State
            </button>

            <button
              type="button"
              onClick={onDisconnect}
              className="rounded-lg border border-[var(--hl-border-strong)] px-3 py-2 text-xs font-medium text-[var(--hl-text)] hover:bg-[var(--hl-surface-hover)] cursor-pointer inline-flex items-center gap-1.5"
            >
              <Unlink className="w-3.5 h-3.5" />
              Disconnect
            </button>
          </div>
        </section>
      )}

      {/* Error Simulation Test Harness */}
      <section className="hl-card p-5 space-y-3">
        <div className="flex flex-wrap items-center justify-between gap-2">
          <div className="flex items-center gap-2">
            <Wrench className="w-4 h-4 text-violet-400" />
            <h3 className="text-xs font-semibold uppercase tracking-wider text-[var(--hl-text-secondary)]">
              Error Simulation &amp; Recovery Testing (Demo Mode Only)
            </h3>
          </div>
          <span className="text-[11px] text-[var(--hl-text-muted)]">
            Test UI degradation &amp; recovery flows without a live backend
          </span>
        </div>

        <div className="flex flex-wrap gap-2">
          <button
            type="button"
            onClick={onRecoverHealthy}
            disabled={connectionState === 'disconnected'}
            className={`inline-flex items-center gap-1.5 rounded-lg border px-3 py-1.5 text-xs font-medium cursor-pointer disabled:opacity-45 disabled:cursor-not-allowed ${
              connectionState === 'connected'
                ? 'border-emerald-500 bg-emerald-500/20 text-emerald-200'
                : 'border-emerald-500/35 bg-emerald-500/10 text-emerald-300 hover:bg-emerald-500/20'
            }`}
          >
            <CheckCircle2 className="w-3.5 h-3.5" />
            Healthy Connected
          </button>

          {ERROR_SIMULATION_SCENARIOS.map((sc) => {
            const active = connectionState === sc.state;
            return (
              <button
                key={sc.state}
                type="button"
                disabled={connectionState === 'disconnected'}
                onClick={() => onSimulateState(sc.state, sc.errorMessage)}
                className={`inline-flex items-center gap-1.5 rounded-lg border px-3 py-1.5 text-xs font-medium cursor-pointer disabled:opacity-45 disabled:cursor-not-allowed transition-colors ${
                  active
                    ? sc.tone === 'amber'
                      ? 'border-amber-400 bg-amber-500/25 text-amber-100'
                      : 'border-red-400 bg-red-500/25 text-red-100'
                    : sc.tone === 'amber'
                    ? 'border-amber-500/35 bg-amber-500/10 text-amber-300 hover:bg-amber-500/20'
                    : 'border-red-500/35 bg-red-500/10 text-red-300 hover:bg-red-500/20'
                }`}
              >
                <ShieldAlert className="w-3.5 h-3.5" />
                {sc.buttonLabel}
              </button>
            );
          })}
        </div>

        {connectionState === 'disconnected' && (
          <p className="text-[11px] text-[var(--hl-text-muted)]">
            Connect a simulated YouTube channel first to trigger and test OAuth &amp; API error states.
          </p>
        )}
      </section>
    </div>
  );
};
