import React, { useEffect, useState } from 'react';
import {
  AlertTriangle,
  Bell,
  CheckCheck,
  FileCheck2,
  KeyRound,
  MessageSquareWarning,
  Radio,
  Trash2,
  Video,
} from 'lucide-react';
import { SeverityBadge } from '../../components/ui/Badges';
import { EmptyState, PageHeader, Tabs } from '../../components/ui/Primitives';
import { useHarmLock } from '../../context/HarmLockContext';
import { isLiveBackendConfigured } from '../../services/apiClient';
import type { NotificationItem } from '../../types/harmlock';

const CATEGORY_ICON: Record<NotificationItem['category'], React.ComponentType<{ className?: string }>> = {
  'new-video': Video,
  'severe-detection': AlertTriangle,
  'channel-comment': MessageSquareWarning,
  'monitoring-update': Radio,
  'report-status': FileCheck2,
  'channel-auth': KeyRound,
};

const CATEGORY_LABEL: Record<NotificationItem['category'], string> = {
  'new-video': 'Newly Detected Video',
  'severe-detection': 'Severe Detection',
  'channel-comment': 'Channel Comment Alert',
  'monitoring-update': 'Monitoring Update',
  'report-status': 'Report Status',
  'channel-auth': 'Channel Authorization',
};

export const NotificationsPage: React.FC = () => {
  const {
    userRole,
    notifications,
    notificationUnreadCount,
    notificationsLoading,
    notificationsError,
    refreshNotifications,
    markNotificationRead,
    markAllNotificationsRead,
    clearNotifications,
    navigate,
  } = useHarmLock();

  const [tab, setTab] = useState<'all' | 'unread' | 'severe' | 'channel'>('all');

  const isLive = isLiveBackendConfigured();

  useEffect(() => {
    if (isLive) {
      refreshNotifications();
    }
  }, [isLive, refreshNotifications]);

  const scoped = notifications.filter(
    (n) => n.roleScope === 'both' || n.roleScope === userRole
  );

  const filtered = scoped.filter((n) => {
    if (tab === 'unread') return !n.read;
    if (tab === 'severe') return n.severity === 'Severe';
    if (tab === 'channel') return n.category === 'channel-comment' || n.category === 'channel-auth';
    return true;
  });

  return (
    <div className="space-y-6 hl-animate-in">
      <PageHeader
        title="Alerts & Notifications"
        description={isLive
          ? "Review severe cyberbullying predictions from completed searches and manual monitoring scans."
          : "Stay informed about newly detected videos, severe cyberbullying flags, channel comment alerts, report status, and OAuth issues."}
        actions={
          <div className="flex flex-wrap items-center gap-2">
            {isLive && (
              <button
                type="button"
                onClick={refreshNotifications}
                disabled={notificationsLoading}
                className="rounded-lg border border-[var(--hl-border-strong)] px-3 py-2 text-xs font-medium disabled:opacity-50"
              >
                Refresh
              </button>
            )}
            <button
              type="button"
              onClick={markAllNotificationsRead}
              disabled={notificationsLoading || notificationUnreadCount === 0}
              className="inline-flex items-center gap-1.5 rounded-lg border border-[var(--hl-border-strong)] bg-[var(--hl-surface)] hover:bg-[var(--hl-surface-hover)] px-3 py-2 text-xs font-medium text-[var(--hl-text)] cursor-pointer disabled:opacity-50 disabled:cursor-not-allowed"
            >
              <CheckCheck className="w-3.5 h-3.5 text-[var(--hl-accent-fg)]" />
              Mark All Read
            </button>
            <button
              type="button"
              onClick={clearNotifications}
              disabled={isLive}
              title={isLive ? 'Notification deletion is not available in live mode' : undefined}
              className="inline-flex items-center gap-1.5 rounded-lg border border-[var(--hl-border-strong)] bg-[var(--hl-surface)] hover:bg-[var(--hl-danger-bg)] px-3 py-2 text-xs font-medium text-[var(--hl-text-secondary)] hover:text-[var(--hl-danger-fg)] cursor-pointer disabled:opacity-50 disabled:cursor-not-allowed"
            >
              <Trash2 className="w-3.5 h-3.5" />
              Clear All
            </button>
          </div>
        }
      />

      <Tabs
        ariaLabel="Notification categories"
        activeTab={tab}
        onChange={(id) => setTab(id as typeof tab)}
        tabs={[
          { id: 'all', label: 'All Alerts', count: scoped.length },
          { id: 'unread', label: 'Unread', count: notificationUnreadCount },
          {
            id: 'severe',
            label: 'Severe Flags',
            count: scoped.filter((n) => n.severity === 'Severe').length,
          },
          {
            id: 'channel',
            label: 'Channel & Auth',
            count: scoped.filter(
              (n) => n.category === 'channel-comment' || n.category === 'channel-auth'
            ).length,
          },
        ]}
      />

      {isLive && (
        <p className="text-xs text-[var(--hl-text-secondary)]">
          Showing up to the latest 100 alerts. The unread count includes all saved unread alerts.
          Alerts are generated during searches and manual monitoring scans.
          Automatic background monitoring is not enabled.
        </p>
      )}

      {isLive && notificationsError && (
        <div role="alert" className="hl-card p-4 space-y-2">
          <p className="text-sm text-[var(--hl-danger-fg)]">
            {notificationsError}
          </p>
          <button
            type="button"
            onClick={refreshNotifications}
            className="text-xs font-semibold text-[var(--hl-accent-fg)]"
          >
            Retry
          </button>
        </div>
      )}

      {isLive && notificationsLoading && (
        <p role="status" className="text-sm text-[var(--hl-text-secondary)]">
          Loading notifications...
        </p>
      )}

      {filtered.length === 0 ? (
        notificationsLoading || notificationsError ? null : (
        <EmptyState
          title="No alerts in this view"
          description={isLive
            ? "No matching alerts among the latest retrieved notifications."
            : "New detections, monitoring updates, report generation notices, and YouTube authorization alerts will appear here."}
        />
        )
      ) : (
        <div className="space-y-3">
          {filtered.map((item) => {
            const Icon = CATEGORY_ICON[item.category] || Bell;
            return (
              <div
                key={item.id}
                className={`hl-card p-4 flex flex-col sm:flex-row sm:items-center justify-between gap-3 transition-colors ${
                  !item.read ? 'border-[var(--hl-accent-border)] bg-[var(--hl-accent-bg)]/45' : ''
                }`}
              >
                <div className="flex items-start gap-3.5 min-w-0">
                  <div className="w-9 h-9 rounded-lg hl-pill-accent flex items-center justify-center shrink-0">
                    <Icon className="w-4 h-4" />
                  </div>
                  <div className="min-w-0 space-y-1">
                    <div className="flex flex-wrap items-center gap-2">
                      {!item.read && (
                        <span className="w-2 h-2 rounded-full bg-blue-400" aria-label="Unread" />
                      )}
                      <h2 className="text-sm font-semibold text-[var(--hl-text)]">{item.title}</h2>
                      <SeverityBadge severity={item.severity} size="sm" />
                      <span className="text-[11px] rounded bg-[var(--hl-surface-muted)] px-2 py-0.5 text-[var(--hl-text-secondary)]">
                        {CATEGORY_LABEL[item.category]}
                      </span>
                    </div>
                    <p className="text-xs text-[var(--hl-text-secondary)] leading-relaxed">
                      {item.description}
                    </p>
                    <span className="text-[11px] text-[var(--hl-text-muted)] block">
                      {isLive && !Number.isNaN(Date.parse(item.timestamp))
                        ? new Date(item.timestamp).toLocaleString()
                        : item.timestamp}
                    </span>
                  </div>
                </div>

                <div className="flex items-center gap-2 shrink-0">
                  <button
                    type="button"
                    onClick={() => markNotificationRead(item.id, !item.read)}
                    disabled={isLive && (item.read || notificationsLoading)}
                    title={isLive && item.read ? 'Already read' : undefined}
                    className="rounded-lg border border-[var(--hl-border-strong)] px-3 py-1.5 text-xs font-medium text-[var(--hl-text-secondary)] hover:text-[var(--hl-text)] cursor-pointer disabled:opacity-50 disabled:cursor-not-allowed"
                  >
                    {item.read ? (isLive ? 'Read' : 'Mark Unread') : 'Mark Read'}
                  </button>
                  <button
                    type="button"
                    onClick={() => {
                      markNotificationRead(item.id, true);
                      navigate(
                        isLive && userRole === 'creator' && item.targetRoute === 'search'
                          ? 'notifications'
                          : item.targetRoute
                      );
                    }}
                    className="hl-btn-primary rounded-lg px-3 py-1.5 text-xs font-semibold cursor-pointer disabled:opacity-50 disabled:cursor-not-allowed"
                  >
                    Open
                  </button>
                </div>
              </div>
            );
          })}
        </div>
      )}
    </div>
  );
};
