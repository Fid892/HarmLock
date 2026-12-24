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
  let variantClass =
    'bg-[var(--hl-surface-muted)] text-[var(--hl-text-secondary)] border-[var(--hl-border-strong)]';
  let dotColor = '';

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
    variantClass = 'hl-pill-success';
    if (status === 'Active' || status === 'Monitoring Active' || status === 'Connected') {
      dotColor = 'bg-emerald-500';
    }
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
    variantClass = 'hl-pill-danger';
  } else if (
    status === 'Draft' ||
    status === 'Pending' ||
    status === 'Pending Review' ||
    status === 'Held for Review' ||
    status === 'Flagged' ||
    status === 'Paused'
  ) {
    variantClass = 'hl-pill-warning';
  } else if (status === 'Connecting') {
    variantClass = 'hl-pill-accent';
  }

  return (
    <span
      className={`inline-flex items-center gap-1.5 rounded-full px-2.5 py-0.5 text-xs font-medium whitespace-nowrap ${variantClass}`}
    >
      {dotColor && <span className={`w-1.5 h-1.5 rounded-full ${dotColor}`} aria-hidden="true" />}
      {status}
    </span>
  );
};
