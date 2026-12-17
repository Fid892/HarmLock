import React from 'react';
import { AlertTriangle, Info, Search, ShieldCheck } from 'lucide-react';
import { isLiveBackendConfigured } from '../../services/apiClient';
import { CyberBackground } from '../graphics/CyberBackground';

export const DemoNoticeBanner: React.FC<{ compact?: boolean; customText?: string }> = ({
  compact = false,
  customText,
}) => {
  const isLive = isLiveBackendConfigured();
  if (isLive && !customText) return null;

  return (
    <div
      className={`flex items-start gap-2.5 rounded-xl border border-blue-500/25 bg-blue-500/8 ${
        compact ? 'px-3 py-2 text-xs' : 'px-4 py-2.5 text-xs'
      } text-[var(--hl-text-secondary)]`}
    >
      <Info className="w-4 h-4 text-blue-400 shrink-0 mt-0.5" />
      <span className="leading-relaxed">
        {customText || (
          <>
            <strong className="text-[var(--hl-text)] font-semibold">Demo Mode:</strong>{' '}
            Displaying illustrative sample data and simulated AI/OAuth workflows. Live YouTube API monitoring and OAuth require configuring a backend via{' '}
            <code className="font-mono-code text-[11px] text-blue-300">VITE_API_BASE_URL</code>.
          </>
        )}
      </span>
    </div>
  );
};

interface PageHeaderProps {
  title: string;
  description: string;
  backAction?: { label: string; onClick: () => void };
  actions?: React.ReactNode;
}

export const PageHeader: React.FC<PageHeaderProps> = ({
  title,
  description,
  backAction,
  actions,
}) => (
  <div className="flex flex-col gap-3 sm:flex-row sm:items-start sm:justify-between pb-4 border-b border-[var(--hl-border)]">
    <div>
      {backAction && (
        <button
          type="button"
          onClick={backAction.onClick}
          className="inline-flex items-center gap-1.5 text-xs font-medium text-blue-400 hover:text-blue-300 mb-1.5 cursor-pointer"
        >
          ← {backAction.label}
        </button>
      )}
      <h1 className="text-xl sm:text-2xl font-bold tracking-tight text-[var(--hl-text)]">
        {title}
      </h1>
      <p className="text-sm text-[var(--hl-text-secondary)] mt-1 max-w-3xl">{description}</p>
    </div>
    {actions && <div className="flex flex-wrap items-center gap-2 shrink-0">{actions}</div>}
  </div>
);

interface TabItem {
  id: string;
  label: string;
  count?: number;
}

export const Tabs: React.FC<{
  ariaLabel: string;
  tabs: TabItem[];
  activeTab: string;
  onChange: (id: string) => void;
}> = ({ ariaLabel, tabs, activeTab, onChange }) => (
  <div role="tablist" aria-label={ariaLabel} className="hl-tablist">
    {tabs.map((tab) => {
      const selected = tab.id === activeTab;
      return (
        <button
          key={tab.id}
          type="button"
          role="tab"
          aria-selected={selected}
          onClick={() => onChange(tab.id)}
          className="hl-tab inline-flex items-center gap-2"
        >
          <span>{tab.label}</span>
          {tab.count !== undefined && (
            <span
              className={`rounded-full px-2 py-0.5 text-[11px] font-semibold tabular-nums ${
                selected
                  ? 'bg-blue-500/20 text-blue-300'
                  : 'bg-[var(--hl-surface-muted)] text-[var(--hl-text-secondary)]'
              }`}
            >
              {tab.count}
            </span>
          )}
        </button>
      );
    })}
  </div>
);

export const EmptyState: React.FC<{
  title: string;
  description: string;
  action?: React.ReactNode;
}> = ({ title, description, action }) => (
  <div className="relative overflow-hidden rounded-xl border border-dashed border-[var(--hl-border-strong)] bg-[var(--hl-surface)] px-6 py-10 text-center">
    <div className="mx-auto max-w-[280px] mb-2">
      <CyberBackground variant="empty" className="w-full h-32" />
    </div>
    <h3 className="text-sm font-semibold text-[var(--hl-text)]">{title}</h3>
    <p className="mt-1 text-xs text-[var(--hl-text-secondary)] max-w-md mx-auto leading-relaxed">
      {description}
    </p>
    {action && <div className="mt-4">{action}</div>}
  </div>
);

export const ErrorState: React.FC<{
  title: string;
  description: string;
  action?: React.ReactNode;
}> = ({ title, description, action }) => (
  <div className="rounded-xl border border-red-500/35 bg-red-500/10 p-5">
    <div className="flex items-start gap-3">
      <AlertTriangle className="w-5 h-5 text-red-400 shrink-0 mt-0.5" />
      <div className="flex-1 min-w-0">
        <h3 className="text-sm font-semibold text-[var(--hl-text)]">{title}</h3>
        <p className="mt-1 text-xs text-[var(--hl-text-secondary)] leading-relaxed">{description}</p>
        {action && <div className="mt-3">{action}</div>}
      </div>
    </div>
  </div>
);

export const LoadingSkeleton: React.FC<{ rows?: number }> = ({ rows = 3 }) => (
  <div className="space-y-3" aria-busy="true" aria-label="Loading content">
    {Array.from({ length: rows }).map((_, i) => (
      <div
        key={i}
        className="h-20 rounded-xl border border-[var(--hl-border)] bg-[var(--hl-surface)] p-4 flex items-center gap-4 animate-pulse"
      >
        <div className="w-28 h-14 rounded-lg bg-[var(--hl-surface-muted)] shrink-0" />
        <div className="flex-1 space-y-2.5">
          <div className="h-3.5 w-2/5 rounded bg-[var(--hl-surface-muted)]" />
          <div className="h-3 w-3/5 rounded bg-[var(--hl-surface-muted)]" />
        </div>
      </div>
    ))}
  </div>
);

export const SearchInput: React.FC<{
  value: string;
  onChange: (value: string) => void;
  placeholder?: string;
  ariaLabel?: string;
}> = ({ value, onChange, placeholder = 'Search...', ariaLabel = 'Search' }) => (
  <div className="relative flex-1 min-w-[180px]">
    <Search
      aria-hidden="true"
      className="w-4 h-4 text-[var(--hl-text-muted)] absolute left-3 top-1/2 -translate-y-1/2 pointer-events-none"
    />
    <input
      type="search"
      value={value}
      onChange={(e) => onChange(e.target.value)}
      placeholder={placeholder}
      aria-label={ariaLabel}
      className="hl-input pl-9"
    />
  </div>
);

export const SecurityAssurancePill: React.FC<{ text: string }> = ({ text }) => (
  <div className="inline-flex items-center gap-1.5 rounded-full border border-violet-500/30 bg-violet-500/10 px-3 py-1 text-[11px] font-medium text-violet-200">
    <ShieldCheck className="w-3.5 h-3.5 text-violet-400 shrink-0" />
    <span>{text}</span>
  </div>
);
