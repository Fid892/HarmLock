import React from 'react';
import { AppShell } from './components/layout/AppShell';
import { EvidenceReportModal } from './components/reports/EvidenceReportModal';
import { ToastRegion } from './components/ui/ToastRegion';
import { HarmLockProvider, useHarmLock } from './context/HarmLockContext';
import { AuthExperience } from './pages/auth/AuthPages';
import { ChannelMonitoringPage } from './pages/creator/ChannelMonitoringPage';
import { ChannelSettingsPage } from './pages/creator/ChannelSettingsPage';
import { CreatorDashboardPage } from './pages/creator/CreatorDashboardPage';
import { VideosCommentsPage } from './pages/creator/VideosCommentsPage';
import { LatestDetectedPage } from './pages/normal/LatestDetectedPage';
import { NormalDashboardPage } from './pages/normal/NormalDashboardPage';
import { SearchDetectPage } from './pages/normal/SearchDetectPage';
import { NotificationsPage } from './pages/shared/NotificationsPage';
import { ReportsPage } from './pages/shared/ReportsPage';
import { SettingsPage } from './pages/shared/SettingsPage';

const ActiveRouteView: React.FC = () => {
  const { isAuthenticated, currentRoute, userRole } = useHarmLock();

  if (!isAuthenticated) {
    return null;
  }

  switch (currentRoute) {
    // Normal user routes
    case 'dashboard':
      return <NormalDashboardPage />;
    case 'search':
      return <SearchDetectPage />;
    case 'latest-detected':
      return <LatestDetectedPage />;

    // Creator routes
    case 'creator-dashboard':
      return <CreatorDashboardPage />;
    case 'channel-monitoring':
      return <ChannelMonitoringPage />;
    case 'videos-comments':
      return <VideosCommentsPage />;
    case 'channel-settings':
      return <ChannelSettingsPage />;

    // Shared routes
    case 'reports':
      return <ReportsPage />;
    case 'notifications':
      return <NotificationsPage />;
    case 'settings':
      return <SettingsPage />;

    default:
      return userRole === 'creator' ? <CreatorDashboardPage /> : <NormalDashboardPage />;
  }
};

const RootRouter: React.FC = () => {
  const { isAuthenticated, authChecking } = useHarmLock();

  if (authChecking) {
    return (
      <div className="min-h-dvh bg-[var(--hl-bg)] text-[var(--hl-text)] flex flex-col items-center justify-center gap-3 p-6">
        <div
          className="w-8 h-8 rounded-full border-2 border-[var(--hl-border-strong)] border-t-[var(--hl-electric)] animate-spin"
          aria-hidden="true"
        />
        <p className="text-sm font-medium text-[var(--hl-text-secondary)]">
          Checking session...
        </p>
      </div>
    );
  }

  return (
    <>
      {isAuthenticated ? (
        <AppShell>
          <ActiveRouteView />
          <EvidenceReportModal />
        </AppShell>
      ) : (
        <AuthExperience />
      )}
      <ToastRegion />
    </>
  );
};

export function App() {
  return (
    <HarmLockProvider>
      <RootRouter />
    </HarmLockProvider>
  );
}

export default App;
