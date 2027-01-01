import React, { useState } from 'react';
import {
  Bell,
  LogOut,
  Moon,
  Radio,
  ShieldCheck,
  Sun,
  User,
  Youtube,
} from 'lucide-react';
import { StatusBadge } from '../../components/ui/Badges';
import { PageHeader } from '../../components/ui/Primitives';
import { useHarmLock } from '../../context/HarmLockContext';
import { isLiveBackendConfigured } from '../../services/apiClient';

export const SettingsPage: React.FC = () => {
  const {
    userRole,
    setUserRole,
    profile,
    updateProfile,
    settings,
    updateSettings,
    notificationPreferencesLoading,
    notificationPreferencesError,
    retryNotificationPreferences,
    setTheme,
    youtubeChannel,
    disconnectYouTubeChannel,
    navigate,
    logout,
  } = useHarmLock();

  const isLive = isLiveBackendConfigured();

  const alertPreferencesDisabled =
    isLive && (
      notificationPreferencesLoading ||
      Boolean(notificationPreferencesError)
    );

  const [name, setName] = useState(profile.name);
  const [roleTitle, setRoleTitle] = useState(profile.roleTitle);
  const [organization, setOrganization] = useState(profile.organization);

  const handleProfileSave = (e: React.FormEvent) => {
    e.preventDefault();
    const initials =
      name
        .trim()
        .split(/\s+/)
        .slice(0, 2)
        .map((w) => w[0]?.toUpperCase() || '')
        .join('') || profile.avatarInitials;
    updateProfile({ name, roleTitle, organization, avatarInitials: initials });
  };

  return (
    <div className="space-y-6 hl-animate-in max-w-4xl">
      <PageHeader
        title="Settings"
        description="Manage your HarmLock profile, experience mode, notification preferences, monitoring cadence, and YouTube channel link."
      />

      {/* User Profile */}
      <form onSubmit={handleProfileSave} className="hl-card p-5 space-y-4">
        <div className="flex items-center gap-2 text-sm font-bold text-[var(--hl-text)]">
          <User className="w-4 h-4 text-blue-400" />
          User Profile & Account
        </div>
        <div className="grid grid-cols-1 sm:grid-cols-2 gap-4">
          <div>
            <label htmlFor="set-name" className="block text-xs font-semibold text-[var(--hl-text-secondary)] mb-1">
              Full Name
            </label>
            <input
              id="set-name"
              type="text"
              value={name}
              onChange={(e) => setName(e.target.value)}
              className="hl-input"
            />
          </div>
          <div>
            <label htmlFor="set-email" className="block text-xs font-semibold text-[var(--hl-text-secondary)] mb-1">
              Account Email
            </label>
            <input
              id="set-email"
              type="email"
              value={profile.email}
              disabled
              className="hl-input opacity-70"
            />
          </div>
          <div>
            <label htmlFor="set-role" className="block text-xs font-semibold text-[var(--hl-text-secondary)] mb-1">
              Role / Title
            </label>
            <input
              id="set-role"
              type="text"
              value={roleTitle}
              onChange={(e) => setRoleTitle(e.target.value)}
              className="hl-input"
            />
          </div>
          <div>
            <label htmlFor="set-org" className="block text-xs font-semibold text-[var(--hl-text-secondary)] mb-1">
              Organization
            </label>
            <input
              id="set-org"
              type="text"
              value={organization}
              onChange={(e) => setOrganization(e.target.value)}
              className="hl-input"
            />
          </div>
        </div>
        <div className="flex justify-end">
          <button
            type="submit"
            className="hl-btn-primary rounded-lg px-4 py-2 text-xs font-semibold cursor-pointer"
          >
            Save Profile
          </button>
        </div>
      </form>

      {/* Experience & Appearance */}
      <section className="hl-card p-5 space-y-4">
        <div className="flex items-center gap-2 text-sm font-bold text-[var(--hl-text)]">
          <ShieldCheck className="w-4 h-4 text-violet-400" />
          Workspace Experience & Appearance
        </div>

        <div className="grid grid-cols-1 sm:grid-cols-2 gap-4">
          <div className="rounded-xl border border-[var(--hl-border)] bg-[var(--hl-surface-muted)] p-4 space-y-2">
            <div className="text-xs font-semibold text-[var(--hl-text)]">Active Dashboard Mode</div>
            <div className="flex gap-2">
              <button
                type="button"
                onClick={() => setUserRole('normal')}
                className={`flex-1 rounded-lg border py-2 text-xs font-semibold cursor-pointer ${
                  userRole === 'normal'
                    ? 'hl-pill-accent'
                    : 'border-[var(--hl-border-strong)] text-[var(--hl-text-secondary)]'
                }`}
              >
                Normal User
              </button>
              <button
                type="button"
                onClick={() => setUserRole('creator')}
                className={`flex-1 rounded-lg border py-2 text-xs font-semibold cursor-pointer ${
                  userRole === 'creator'
                    ? 'hl-pill-violet'
                    : 'border-[var(--hl-border-strong)] text-[var(--hl-text-secondary)]'
                }`}
              >
                YouTube Creator
              </button>
            </div>
          </div>

          <div className="rounded-xl border border-[var(--hl-border)] bg-[var(--hl-surface-muted)] p-4 space-y-2">
            <div className="text-xs font-semibold text-[var(--hl-text)]">Color Theme</div>
            <div className="flex gap-2">
              <button
                type="button"
                onClick={() => setTheme('dark')}
                className={`flex-1 inline-flex items-center justify-center gap-1.5 rounded-lg border py-2 text-xs font-semibold cursor-pointer ${
                  settings.theme === 'dark'
                    ? 'hl-pill-accent'
                    : 'border-[var(--hl-border-strong)] text-[var(--hl-text-secondary)]'
                }`}
              >
                <Moon className="w-3.5 h-3.5" />
                Cyber Dark
              </button>
              <button
                type="button"
                onClick={() => setTheme('light')}
                className={`flex-1 inline-flex items-center justify-center gap-1.5 rounded-lg border py-2 text-xs font-semibold cursor-pointer ${
                  settings.theme === 'light'
                    ? 'hl-pill-accent'
                    : 'border-[var(--hl-border-strong)] text-[var(--hl-text-secondary)]'
                }`}
              >
                <Sun className="w-3.5 h-3.5" />
                Light
              </button>
            </div>
          </div>
        </div>
      </section>

      {/* Notification & Monitoring Preferences */}
      <section className="hl-card p-5 space-y-4">
        <div className="flex items-center gap-2 text-sm font-bold text-[var(--hl-text)]">
          <Bell className="w-4 h-4 text-blue-400" />
          Notification & Monitoring Preferences
        </div>

        {isLive && notificationPreferencesLoading && (
          <p role="status" className="text-xs text-[var(--hl-text-secondary)]">
            Loading or saving alert preferences...
          </p>
        )}

        {isLive && notificationPreferencesError && (
          <div role="alert" className="space-y-2 text-xs">
            <p className="text-[var(--hl-danger-fg)]">
              {notificationPreferencesError}
            </p>
            <button
              type="button"
              onClick={retryNotificationPreferences}
              disabled={notificationPreferencesLoading}
              className="font-semibold text-[var(--hl-accent-fg)] hover:underline"
            >
              Retry loading preferences
            </button>
          </div>
        )}

        <div className="space-y-3 text-xs">
          <label className="flex items-center justify-between gap-4 rounded-xl border border-[var(--hl-border)] bg-[var(--hl-surface-muted)] p-3.5 cursor-pointer">
            <div>
              <div className="font-semibold text-[var(--hl-text)]">Severe Detection Instant Alerts</div>
              <div className="text-[var(--hl-text-secondary)]">
                {isLive
                  ? 'Receive in-app alerts when retrieved comments are classified as Severe during searches or manual monitoring scans.'
                  : 'Alert immediately when severe cyberbullying content matches a monitored person or issue.'}
              </div>
            </div>
            <input
              type="checkbox"
              checked={settings.severeInstantAlerts}
              disabled={alertPreferencesDisabled}
              onChange={(e) => updateSettings({ severeInstantAlerts: e.target.checked })}
              className="accent-blue-500 w-4 h-4 disabled:opacity-50 disabled:cursor-not-allowed"
            />
          </label>

          <label className="flex items-center justify-between gap-4 rounded-xl border border-[var(--hl-border)] bg-[var(--hl-surface-muted)] p-3.5 cursor-pointer">
            <div>
              <div className="font-semibold text-[var(--hl-text)]">Email Alert Digests</div>
              <div className="text-[var(--hl-text-secondary)]">
                {isLive
                  ? 'Email delivery is not available in the current version.'
                  : 'Receive daily summary alerts for newly detected public videos and report updates.'}
              </div>
            </div>
            <input
              type="checkbox"
              checked={isLive ? false : settings.emailAlerts}
              disabled={isLive}
              onChange={(e) => updateSettings({ emailAlerts: e.target.checked })}
              className="accent-blue-500 w-4 h-4 disabled:opacity-50 disabled:cursor-not-allowed"
            />
          </label>

          <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-3 rounded-xl border border-[var(--hl-border)] bg-[var(--hl-surface-muted)] p-3.5">
            <div className="flex items-center gap-2">
              <Radio className="w-4 h-4 text-blue-400" />
              <div>
                <div className="font-semibold text-[var(--hl-text)]">Default Monitoring Frequency</div>
                <div className="text-[var(--hl-text-secondary)]">
                  {isLive
                  ? 'Automatic monitoring is not enabled. Run saved monitoring scans manually.'
                  : 'Controls how often saved incidents check for new related uploads.'}
                </div>
              </div>
            </div>
            <select
              value={isLive ? 'manual' : settings.monitoringFrequency}
              disabled={isLive}
              onChange={(e) =>
                updateSettings({
                  monitoringFrequency: e.target.value as 'realtime' | 'daily' | 'manual',
                })
              }
              className="hl-select sm:w-44"
            >
              {!isLive && (
                <>
                  <option value="realtime">Real-Time (When Backend Live)</option>
              <option value="daily">Daily – New Content</option>
                </>
              )}
              <option value="manual">Manual Refresh Only</option>
            </select>
          </div>
        </div>
      </section>

      {/* Connected YouTube Channel Settings */}
      <section className="hl-card p-5 space-y-4">
        <div className="flex items-center justify-between gap-3">
          <div className="flex items-center gap-2 text-sm font-bold text-[var(--hl-text)]">
            <Youtube className="w-4 h-4 text-red-400" />
            Connected YouTube Channel
          </div>
          <StatusBadge
            status={youtubeChannel.connectionState === 'connected' ? 'Connected' : 'Disconnected'}
          />
        </div>

        {youtubeChannel.connectionState === 'connected' ? (
          <div className="rounded-xl border border-[var(--hl-border)] bg-[var(--hl-surface-muted)] p-4 flex flex-col sm:flex-row sm:items-center justify-between gap-3">
            <div className="text-xs">
              <div className="font-semibold text-[var(--hl-text)]">
                {youtubeChannel.channelName} ({youtubeChannel.handle})
              </div>
              <div className="text-[var(--hl-text-secondary)] mt-0.5">
                Last synced: {youtubeChannel.lastSyncedAt}
              </div>
            </div>
            <div className="flex items-center gap-2">
              <button
                type="button"
                onClick={() => {
                  setUserRole('creator');
                  navigate('channel-monitoring');
                }}
                className="rounded-lg border border-[var(--hl-border-strong)] px-3 py-1.5 text-xs font-medium text-[var(--hl-text)] hover:bg-[var(--hl-surface-hover)] cursor-pointer"
              >
                Manage Channel
              </button>
              <button
                type="button"
                onClick={() => disconnectYouTubeChannel()}
                className="rounded-lg hl-pill-danger hover:opacity-90 px-3 py-1.5 text-xs font-medium cursor-pointer"
              >
                Disconnect
              </button>
            </div>
          </div>
        ) : (
          <div className="rounded-xl border border-[var(--hl-border)] bg-[var(--hl-surface-muted)] p-4 flex flex-col sm:flex-row sm:items-center justify-between gap-3 text-xs">
            <span className="text-[var(--hl-text-secondary)]">
              No YouTube channel connected. Normal users do not require a channel connection.
            </span>
            <button
              type="button"
              onClick={() => {
                setUserRole('creator');
                navigate('channel-monitoring');
              }}
              className="hl-btn-primary rounded-lg px-3.5 py-2 font-semibold cursor-pointer shrink-0"
            >
              Connect Channel
            </button>
          </div>
        )}
      </section>

      <div className="flex justify-end">
        <button
          type="button"
          onClick={logout}
          className="inline-flex items-center gap-2 rounded-lg hl-pill-danger hover:opacity-90 px-4 py-2 text-xs font-semibold cursor-pointer"
        >
          <LogOut className="w-4 h-4" />
          Logout of HarmLock
        </button>
      </div>
    </div>
  );
};
