import React from 'react';
import { AlertTriangle, CheckCircle2, Flag, Shield } from 'lucide-react';
import type { SeverityLevel } from '../../types/harmlock';

interface SeverityBadgeProps {
  severity: SeverityLevel;
  size?: 'sm' | 'md';
  showIcon?: boolean;
}

const SEVERITY_CONFIG: Record<
  SeverityLevel,
  { style: React.CSSProperties; Icon: React.ComponentType<{ className?: string }>; label: string }
> = {
  Severe: {
    style: {
      color: 'var(--hl-severe-fg)',
      backgroundColor: 'var(--hl-severe-bg)',
      borderColor: 'var(--hl-severe-border)',
    },
    Icon: AlertTriangle,
    label: 'Severe',
  },
  Moderate: {
    style: {
      color: 'var(--hl-moderate-fg)',
      backgroundColor: 'var(--hl-moderate-bg)',
      borderColor: 'var(--hl-moderate-border)',
    },
    Icon: Flag,
    label: 'Moderate',
  },
  Low: {
    style: {
      color: 'var(--hl-low-fg)',
      backgroundColor: 'var(--hl-low-bg)',
      borderColor: 'var(--hl-low-border)',
    },
    Icon: Shield,
    label: 'Low',
  },
  Neither: {
    style: {
      color: 'var(--hl-neither-fg)',
      backgroundColor: 'var(--hl-neither-bg)',
      borderColor: 'var(--hl-neither-border)',
    },
    Icon: CheckCircle2,
    label: 'Neither',
  },
};

export const SeverityBadge: React.FC<SeverityBadgeProps> = ({
  severity,
  size = 'md',
  showIcon = true,
}) => {
  const cfg = SEVERITY_CONFIG[severity];
  const Icon = cfg.Icon;
  return (
    <span
      style={cfg.style}
      className={`inline-flex items-center gap-1.5 rounded-full border font-semibold whitespace-nowrap ${
        size === 'sm' ? 'px-2 py-0.5 text-[11px]' : 'px-2.5 py-0.5 text-xs'
      }`}
    >
      {showIcon && <Icon className={size === 'sm' ? 'w-3 h-3 shrink-0' : 'w-3.5 h-3.5 shrink-0'} />}
      {cfg.label}
    </span>
  );
};

export const StatusBadge: React.FC<{ status: string }> = ({ status }) => {
  let classes =
    'bg-slate-500/15 text-slate-300 border-slate-500/30';

  if (
    status === 'Active' ||
    status === 'Monitoring Active' ||
    status === 'Connected' ||
    status === 'Generated' ||
    status === 'Removed' ||
    status === 'Dismissed' ||
    status === 'Auto-Rejected by HarmLock (Demo)' ||
    status === 'Auto-Rejected (Demo)' ||
    status === 'No Action Required' ||
    status === 'Normal Comment' ||
    status === 'Kept Visible (Demo)'
  ) {
    classes = 'bg-emerald-500/15 text-emerald-300 border-emerald-500/30';
  } else if (
    status === 'Token Expired' ||
    status === 'Permission Revoked' ||
    status === 'API Error' ||
    status === 'Quota Exceeded' ||
    status === 'Comment Access Failed' ||
    status === 'Disconnected' ||
    status === 'Unavailable' ||
    status === 'Failed' ||
    status === 'Action Failed' ||
    status === 'Action Failed (Demo)'
  ) {
    classes = 'bg-red-500/15 text-red-300 border-red-500/35';
  } else if (
    status === 'Draft' ||
    status === 'Pending' ||
    status === 'Pending Review' ||
    status === 'Held for Review' ||
    status === 'Flagged' ||
    status === 'Paused'
  ) {
    classes = 'bg-amber-500/15 text-amber-300 border-amber-500/35';
  } else if (status === 'Connecting') {
    classes = 'bg-blue-500/15 text-blue-300 border-blue-500/35';
  }

  return (
    <span
      className={`inline-flex items-center gap-1.5 rounded-full border px-2.5 py-0.5 text-xs font-medium whitespace-nowrap ${classes}`}
    >
      {(status === 'Active' || status === 'Monitoring Active' || status === 'Connected') && (
        <span className="w-1.5 h-1.5 rounded-full bg-emerald-400" aria-hidden="true" />
      )}
      {status}
    </span>
  );
};
