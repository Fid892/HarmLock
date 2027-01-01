import React, { useEffect, useId, useRef, useState } from 'react';
import {
  Activity,
  Bell,
  ChevronDown,
  ChevronLeft,
  ChevronRight,
  FileCheck2,
  FileEdit,
  FileText,
  LayoutDashboard,
  LogOut,
  Menu,
  MessageSquareWarning,
  Moon,
  Search,
  Settings,
  ShieldCheck,
  Sun,
  User,
  X,
  Youtube,
} from 'lucide-react';
import { useHarmLock } from '../../context/HarmLockContext';
import { isLiveBackendConfigured } from '../../services/apiClient';
import type { NavRoute, ReportsTabFilter } from '../../types/harmlock';
import { BrandLogo } from '../BrandLogo';
import { SeverityBadge } from '../ui/Badges';

interface NavEntry {
  id: NavRoute;
  label: string;
  icon: React.ComponentType<{ className?: string }>;
}

const NORMAL_NAV: NavEntry[] = [
  { id: 'dashboard', label: 'Dashboard', icon: LayoutDashboard },
  { id: 'search', label: 'Search & Detect', icon: Search },
];

const CREATOR_NAV: NavEntry[] = [
  { id: 'creator-dashboard', label: 'Creator Dashboard', icon: LayoutDashboard },
  { id: 'channel-monitoring', label: 'Channel Monitoring', icon: Activity },
  { id: 'videos-comments', label: 'Videos & Comments', icon: MessageSquareWarning },
];

export const AppShell: React.FC<{ children: React.ReactNode }> = ({ children }) => {
  const {
    userRole,
    setUserRole,
    currentRoute,
    navigate,
    reportsFilter,
    sidebarCollapsed,
    setSidebarCollapsed,
    mobileNavOpen,
    setMobileNavOpen,
    notifications,
    notificationUnreadCount,
    notificationsLoading,
    notificationsError,
    refreshNotifications,
    markNotificationRead,
    profile,
    youtubeChannel,
    settings,
    setTheme,
    logout,
  } = useHarmLock();

  const [reportsExpanded, setReportsExpanded] = useState(true);
  const [notifOpen, setNotifOpen] = useState(false);
  const [profileOpen, setProfileOpen] = useState(false);

  const notifRef = useRef<HTMLDivElement>(null);
  const profileRef = useRef<HTMLDivElement>(null);
  const drawerRef = useRef<HTMLDialogElement>(null);
  const drawerId = useId();

  const roleNotifications = notifications.filter(
    (n) => n.roleScope === 'both' || n.roleScope === userRole
  );
  const unreadCount = notificationUnreadCount;
  const isLive = isLiveBackendConfigured();

  useEffect(() => {
    const onDocClick = (e: MouseEvent) => {
      if (notifRef.current && !notifRef.current.contains(e.target as Node)) {
        setNotifOpen(false);
      }
      if (profileRef.current && !profileRef.current.contains(e.target as Node)) {
        setProfileOpen(false);
      }
    };
    const onKeyDown = (e: KeyboardEvent) => {
      if (e.key === 'Escape') {
        setNotifOpen(false);
        setProfileOpen(false);
      }
    };
    document.addEventListener('mousedown', onDocClick);
    document.addEventListener('keydown', onKeyDown);
    return () => {
      document.removeEventListener('mousedown', onDocClick);
      document.removeEventListener('keydown', onKeyDown);
    };
  }, []);

  useEffect(() => {
    const dialog = drawerRef.current;
    if (!dialog) return;
    if (mobileNavOpen && !dialog.open) {
      dialog.showModal();
    } else if (!mobileNavOpen && dialog.open) {
      dialog.close();
    }
  }, [mobileNavOpen]);

  useEffect(() => {
    const dialog = drawerRef.current;
    if (!dialog) return;
    const onClose = () => setMobileNavOpen(false);
    dialog.addEventListener('close', onClose);
    return () => dialog.removeEventListener('close', onClose);
  }, [setMobileNavOpen]);

  const primaryItems = userRole === 'creator' ? CREATOR_NAV : NORMAL_NAV;

  const handleReportsNav = (filter: ReportsTabFilter) => {
    navigate('reports', { reportsFilter: filter });
  };

  const renderSidebarInner = (collapsed: boolean, isMobile = false) => (
    <div className="flex flex-col h-full bg-[var(--hl-sidebar-bg)] text-[var(--hl-sidebar-text)]">
      {/* Compact Brand Header */}
      <div
        className={`h-[60px] flex items-center border-b border-[var(--hl-sidebar-border)] px-4 shrink-0 ${
          collapsed && !isMobile ? 'justify-center px-2' : 'justify-between'
        }`}
      >
        <BrandLogo compact={collapsed && !isMobile} />
        {isMobile ? (
          <button
            type="button"
            autoFocus
            onClick={() => setMobileNavOpen(false)}
            aria-label="Close navigation menu"
            className="rounded-lg p-1.5 text-slate-400 hover:text-white hover:bg-[var(--hl-sidebar-hover)] cursor-pointer"
          >
            <X className="w-4 h-4" />
          </button>
        ) : (
          <button
            type="button"
            onClick={() => setSidebarCollapsed((c) => !c)}
            aria-label={collapsed ? 'Expand sidebar' : 'Collapse sidebar'}
            className="rounded-lg p-1.5 text-slate-400 hover:text-white hover:bg-[var(--hl-sidebar-hover)] cursor-pointer hidden lg:inline-flex"
          >
            {collapsed ? <ChevronRight className="w-4 h-4" /> : <ChevronLeft className="w-4 h-4" />}
          </button>
        )}
      </div>

      {/* Navigation Sections */}
      <nav aria-label="Primary navigation" className="flex-1 overflow-y-auto px-3 py-4 space-y-5">
        {/* Section 1: Workspace */}
        <div className="space-y-1">
          {(!collapsed || isMobile) && (
            <div className="px-2.5 pb-1 text-[10px] font-semibold uppercase tracking-widest text-slate-500">
              {userRole === 'creator' ? 'Creator Studio' : 'Monitoring'}
            </div>
          )}
          {primaryItems.map((item) => {
            const Icon = item.icon;
            const isActive =
              currentRoute === item.id ||
              (item.id === 'dashboard' && currentRoute === 'latest-detected');
            return (
              <button
                key={item.id}
                type="button"
                onClick={() => navigate(item.id)}
                aria-current={isActive ? 'page' : undefined}
                title={collapsed && !isMobile ? item.label : undefined}
                style={isActive ? { background: 'var(--hl-sidebar-active)' } : undefined}
                className={`w-full flex items-center gap-2.5 rounded-lg px-3 py-2 text-[13px] font-medium transition-colors cursor-pointer ${
                  isActive
                    ? 'text-white border border-indigo-400/30'
                    : 'text-[var(--hl-sidebar-text)] hover:bg-[var(--hl-sidebar-hover)] hover:text-white border border-transparent'
                } ${collapsed && !isMobile ? 'justify-center px-2' : ''}`}
              >
                <Icon
                  className={`w-[17px] h-[17px] shrink-0 ${
                    isActive ? 'text-blue-400' : 'text-slate-400'
                  }`}
                />
                {(!collapsed || isMobile) && <span className="truncate">{item.label}</span>}
              </button>
            );
          })}
        </div>

        {/* Section 2: Evidence & Reports */}
        <div className="space-y-1">
          {(!collapsed || isMobile) && (
            <div className="px-2.5 pb-1 text-[10px] font-semibold uppercase tracking-widest text-slate-500">
              Reports &amp; Alerts
            </div>
          )}

          <div>
            <button
              type="button"
              onClick={() => {
                if (collapsed && !isMobile) {
                  handleReportsNav('all');
                } else {
                  setReportsExpanded((e) => !e);
                  handleReportsNav('all');
                }
              }}
              aria-expanded={reportsExpanded}
              aria-current={currentRoute === 'reports' && reportsFilter === 'all' ? 'page' : undefined}
              title={collapsed && !isMobile ? 'Reports' : undefined}
              style={
                currentRoute === 'reports'
                  ? { background: 'var(--hl-sidebar-active)' }
                  : undefined
              }
              className={`w-full flex items-center gap-2.5 rounded-lg px-3 py-2 text-[13px] font-medium transition-colors cursor-pointer ${
                currentRoute === 'reports'
                  ? 'text-white border border-indigo-400/30'
                  : 'text-[var(--hl-sidebar-text)] hover:bg-[var(--hl-sidebar-hover)] hover:text-white border border-transparent'
              } ${collapsed && !isMobile ? 'justify-center px-2' : ''}`}
            >
              <FileText
                className={`w-[17px] h-[17px] shrink-0 ${
                  currentRoute === 'reports' ? 'text-blue-400' : 'text-slate-400'
                }`}
              />
              {(!collapsed || isMobile) && (
                <>
                  <span className="flex-1 text-left truncate">Reports</span>
                  <ChevronDown
                    className={`w-3.5 h-3.5 text-slate-400 transition-transform ${
                      reportsExpanded ? 'rotate-0' : '-rotate-90'
                    }`}
                  />
                </>
              )}
            </button>

            {(!collapsed || isMobile) && reportsExpanded && (
              <div className="mt-1 ml-4 pl-3 border-l border-[var(--hl-sidebar-border)] space-y-0.5">
                <button
                  type="button"
                  onClick={() => handleReportsNav('drafts')}
                  aria-current={
                    currentRoute === 'reports' && reportsFilter === 'drafts' ? 'page' : undefined
                  }
                  className={`w-full flex items-center gap-2 rounded-md px-2.5 py-1.5 text-xs font-medium cursor-pointer transition-colors ${
                    currentRoute === 'reports' && reportsFilter === 'drafts'
                      ? 'bg-indigo-500/20 text-blue-300'
                      : 'text-slate-400 hover:text-white hover:bg-[var(--hl-sidebar-hover)]'
                  }`}
                >
                  <FileEdit className="w-3.5 h-3.5 shrink-0" />
                  <span>Drafts</span>
                </button>
                <button
                  type="button"
                  onClick={() => handleReportsNav('generated')}
                  aria-current={
                    currentRoute === 'reports' && reportsFilter === 'generated' ? 'page' : undefined
                  }
                  className={`w-full flex items-center gap-2 rounded-md px-2.5 py-1.5 text-xs font-medium cursor-pointer transition-colors ${
                    currentRoute === 'reports' && reportsFilter === 'generated'
                      ? 'bg-indigo-500/20 text-blue-300'
                      : 'text-slate-400 hover:text-white hover:bg-[var(--hl-sidebar-hover)]'
                  }`}
                >
                  <FileCheck2 className="w-3.5 h-3.5 shrink-0" />
                  <span>Generated Reports</span>
                </button>
              </div>
            )}
          </div>

          <button
            type="button"
            onClick={() => navigate('notifications')}
            aria-current={currentRoute === 'notifications' ? 'page' : undefined}
            title={collapsed && !isMobile ? 'Alerts & Notifications' : undefined}
            style={
              currentRoute === 'notifications'
                ? { background: 'var(--hl-sidebar-active)' }
                : undefined
            }
            className={`w-full flex items-center gap-2.5 rounded-lg px-3 py-2 text-[13px] font-medium transition-colors cursor-pointer ${
              currentRoute === 'notifications'
                ? 'text-white border border-indigo-400/30'
                : 'text-[var(--hl-sidebar-text)] hover:bg-[var(--hl-sidebar-hover)] hover:text-white border border-transparent'
            } ${collapsed && !isMobile ? 'justify-center px-2' : ''}`}
          >
            <span className="relative shrink-0">
              <Bell
                className={`w-[17px] h-[17px] ${
                  currentRoute === 'notifications' ? 'text-blue-400' : 'text-slate-400'
                }`}
              />
              {collapsed && !isMobile && unreadCount > 0 && (
                <span className="absolute -top-1 -right-1 w-2 h-2 rounded-full bg-red-500" />
              )}
            </span>
            {(!collapsed || isMobile) && (
              <>
                <span className="flex-1 text-left truncate">Alerts &amp; Notifications</span>
                {unreadCount > 0 && (
                  <span className="rounded-full bg-red-500 px-1.5 py-0.5 text-[10px] font-bold text-white tabular-nums">
                    {unreadCount}
                  </span>
                )}
              </>
            )}
          </button>
        </div>

        {/* Section 3: Account */}
        <div className="space-y-1">
          {(!collapsed || isMobile) && (
            <div className="px-2.5 pb-1 text-[10px] font-semibold uppercase tracking-widest text-slate-500">
              Configuration
            </div>
          )}
          <button
            type="button"
            onClick={() => navigate(userRole === 'creator' ? 'channel-settings' : 'settings')}
            aria-current={
              currentRoute === 'settings' || currentRoute === 'channel-settings' ? 'page' : undefined
            }
            title={
              collapsed && !isMobile
                ? userRole === 'creator'
                  ? 'Channel Settings'
                  : 'Settings'
                : undefined
            }
            style={
              currentRoute === 'settings' || currentRoute === 'channel-settings'
                ? { background: 'var(--hl-sidebar-active)' }
                : undefined
            }
            className={`w-full flex items-center gap-2.5 rounded-lg px-3 py-2 text-[13px] font-medium transition-colors cursor-pointer ${
              currentRoute === 'settings' || currentRoute === 'channel-settings'
                ? 'text-white border border-indigo-400/30'
                : 'text-[var(--hl-sidebar-text)] hover:bg-[var(--hl-sidebar-hover)] hover:text-white border border-transparent'
            } ${collapsed && !isMobile ? 'justify-center px-2' : ''}`}
          >
            <Settings
              className={`w-[17px] h-[17px] shrink-0 ${
                currentRoute === 'settings' || currentRoute === 'channel-settings'
                  ? 'text-blue-400'
                  : 'text-slate-400'
              }`}
            />
            {(!collapsed || isMobile) && (
              <span className="truncate">
                {userRole === 'creator' ? 'Channel Settings' : 'Settings'}
              </span>
            )}
          </button>
        </div>
      </nav>

      {/* Compact Logout Footer */}
      <div className="p-3 border-t border-[var(--hl-sidebar-border)] shrink-0">
        <button
          type="button"
          onClick={logout}
          title={collapsed && !isMobile ? 'Logout' : undefined}
          className={`w-full flex items-center gap-2.5 rounded-lg hover:bg-red-500/15 hover:text-red-200 px-3 py-2 text-[13px] font-medium text-slate-300 transition-colors cursor-pointer ${
            collapsed && !isMobile ? 'justify-center px-2' : ''
          }`}
        >
          <LogOut className="w-[17px] h-[17px] shrink-0" />
          {(!collapsed || isMobile) && <span>Logout</span>}
        </button>
      </div>
    </div>
  );

  return (
    <div className="min-h-dvh flex bg-[var(--hl-bg)] text-[var(--hl-text)]">
      {/* Desktop Sidebar */}
      <aside
        className={`hidden lg:block shrink-0 border-r border-[var(--hl-sidebar-border)] sticky top-0 h-dvh transition-[width] duration-200 ${
          sidebarCollapsed ? 'w-[68px]' : 'w-[236px]'
        }`}
      >
        {renderSidebarInner(sidebarCollapsed)}
      </aside>

      {/* Mobile Native Top-Layer Navigation Drawer */}
      <dialog
        ref={drawerRef}
        id={drawerId}
        aria-label="Mobile navigation menu"
        className="hl-drawer lg:hidden"
        onClick={(e) => {
          if (e.target === drawerRef.current) {
            setMobileNavOpen(false);
          }
        }}
      >
        {renderSidebarInner(false, true)}
      </dialog>

      {/* Main Column */}
      <div className="flex-1 flex flex-col min-w-0">
        {/* Clean, Slim Top Bar */}
        <header className="sticky top-0 z-20 h-[60px] border-b border-[var(--hl-border)] bg-[var(--hl-surface)]/92 backdrop-blur-md px-4 sm:px-6 lg:px-8 flex items-center justify-between gap-3 no-print">
          <div className="flex items-center gap-2.5 min-w-0">
            <button
              type="button"
              onClick={() => setMobileNavOpen(true)}
              aria-label="Open navigation menu"
              aria-expanded={mobileNavOpen}
              aria-controls={drawerId}
              className="lg:hidden rounded-lg border border-[var(--hl-border)] p-1.5 text-[var(--hl-text-secondary)] hover:text-[var(--hl-text)] hover:bg-[var(--hl-surface-hover)] cursor-pointer"
            >
              <Menu className="w-5 h-5" />
            </button>

            <span className="hidden sm:inline-flex items-center gap-1.5 rounded-full border border-[var(--hl-border)] bg-[var(--hl-surface-muted)] px-3 py-1 text-xs font-medium text-[var(--hl-text-secondary)]">
              <span
                className={`w-2 h-2 rounded-full ${
                  userRole === 'creator' ? 'bg-indigo-500' : 'bg-blue-500'
                }`}
              />
              {userRole === 'creator'
                ? `Creator${
                    youtubeChannel.connectionState === 'connected'
                      ? ` • ${youtubeChannel.channelName}`
                      : ''
                  }`
                : 'Normal User'}
            </span>

            {!isLive && (
              <span
                title="Running in transparent Demo Mode with sample YouTube datasets"
                className="hidden md:inline-flex items-center gap-1 rounded-full hl-pill-accent px-2.5 py-0.5 text-[11px] font-semibold"
              >
                <ShieldCheck className="w-3 h-3" />
                Demo Mode
              </span>
            )}
          </div>

          <div className="flex items-center gap-2">
            {/* Quick Role Switcher */}
            <button
              type="button"
              onClick={() => setUserRole(userRole === 'normal' ? 'creator' : 'normal')}
              className="hidden md:inline-flex items-center gap-1.5 rounded-lg border border-[var(--hl-border)] bg-[var(--hl-surface-muted)] hover:bg-[var(--hl-surface-hover)] px-3 py-1.5 text-xs font-medium text-[var(--hl-text)] cursor-pointer transition-colors"
            >
              {userRole === 'normal' ? (
                <>
                  <Youtube className="w-3.5 h-3.5 text-red-500" />
                  Creator View
                </>
              ) : (
                <>
                  <User className="w-3.5 h-3.5 text-[var(--hl-accent-fg)]" />
                  Normal User View
                </>
              )}
            </button>

            {/* Quick Light / Dark Mode Toggle */}
            <button
              type="button"
              onClick={() => setTheme(settings.theme === 'dark' ? 'light' : 'dark')}
              aria-label={`Switch to ${settings.theme === 'dark' ? 'light' : 'dark'} mode`}
              title={`Switch to ${settings.theme === 'dark' ? 'Light' : 'Dark'} theme`}
              className="rounded-lg border border-[var(--hl-border)] bg-[var(--hl-surface-muted)] hover:bg-[var(--hl-surface-hover)] p-2 text-[var(--hl-text-secondary)] hover:text-[var(--hl-text)] cursor-pointer transition-colors"
            >
              {settings.theme === 'dark' ? (
                <Sun className="w-4 h-4 text-amber-400" />
              ) : (
                <Moon className="w-4 h-4 text-indigo-600" />
              )}
            </button>

            {/* Notification Bell Dropdown */}
            <div ref={notifRef} className="relative">
              <button
                type="button"
                onClick={() => {
                  if (!notifOpen && isLive) {
                    refreshNotifications();
                  }
                  setNotifOpen((o) => !o);
                  setProfileOpen(false);
                }}
                aria-label={`Notifications (${unreadCount} unread)`}
                aria-expanded={notifOpen}
                className="relative rounded-lg border border-[var(--hl-border)] bg-[var(--hl-surface-muted)] hover:bg-[var(--hl-surface-hover)] p-2 text-[var(--hl-text-secondary)] hover:text-[var(--hl-text)] cursor-pointer transition-colors"
              >
                <Bell className="w-4 h-4" />
                {unreadCount > 0 && (
                  <span className="absolute -top-1 -right-1 min-w-[16px] h-4 rounded-full bg-red-500 px-1 text-[10px] font-bold text-white flex items-center justify-center tabular-nums">
                    {unreadCount}
                  </span>
                )}
              </button>

              {notifOpen && (
                <div className="absolute right-0 mt-2 w-80 sm:w-96 rounded-xl border border-[var(--hl-border-strong)] bg-[var(--hl-surface-elevated)] shadow-[var(--hl-shadow-md)] z-30 overflow-hidden">
                  <div className="px-4 py-3 border-b border-[var(--hl-border)] flex items-center justify-between">
                    <span className="text-xs font-semibold text-[var(--hl-text)]">
                      Recent Alerts ({unreadCount} unread)
                    </span>
                    <button
                      type="button"
                      onClick={() => {
                        setNotifOpen(false);
                        navigate('notifications');
                      }}
                      className="text-xs font-semibold text-[var(--hl-accent-fg)] hover:underline cursor-pointer"
                    >
                      View All →
                    </button>
                  </div>
                  <div className="max-h-80 overflow-y-auto divide-y divide-[var(--hl-border)]">
                    {isLive && notificationsLoading && (
                      <p className="px-4 py-3 text-xs text-[var(--hl-text-secondary)]">
                        Loading notifications...
                      </p>
                    )}

                    {isLive && notificationsError && (
                      <div className="px-4 py-3 text-xs">
                        <p className="text-[var(--hl-danger-fg)]">
                          {notificationsError}
                        </p>
                        <button
                          type="button"
                          onClick={refreshNotifications}
                          className="mt-2 font-semibold text-[var(--hl-accent-fg)] hover:underline"
                        >
                          Retry
                        </button>
                      </div>
                    )}

                    {!notificationsLoading && !notificationsError &&
                      roleNotifications.length === 0 && (
                        <p className="px-4 py-6 text-center text-xs text-[var(--hl-text-secondary)]">
                          No notifications yet.
                        </p>
                    )}

                    {roleNotifications.slice(0, 4).map((n) => (
                      <button
                        key={n.id}
                        type="button"
                        onClick={() => {
                          markNotificationRead(n.id, true);
                          setNotifOpen(false);
                          navigate(
                            isLive && userRole === 'creator' && n.targetRoute === 'search'
                              ? 'notifications'
                              : n.targetRoute
                          );
                        }}
                        className={`w-full text-left px-4 py-3 hover:bg-[var(--hl-surface-hover)] cursor-pointer transition-colors ${
                          !n.read ? 'bg-[var(--hl-accent-bg)]/50' : ''
                        }`}
                      >
                        <div className="flex items-center justify-between gap-2">
                          <span className="text-xs font-semibold text-[var(--hl-text)] truncate">
                            {n.title}
                          </span>
                          <SeverityBadge severity={n.severity} size="sm" showIcon={false} />
                        </div>
                        <p className="text-[11px] text-[var(--hl-text-secondary)] mt-1 line-clamp-2">
                          {n.description}
                        </p>
                        <span className="text-[10px] text-[var(--hl-text-muted)] mt-1 block">
                          {isLive && !Number.isNaN(Date.parse(n.timestamp))
                            ? new Date(n.timestamp).toLocaleString()
                            : n.timestamp}
                        </span>
                      </button>
                    ))}
                  </div>
                </div>
              )}
            </div>

            {/* Profile Dropdown */}
            <div ref={profileRef} className="relative">
              <button
                type="button"
                onClick={() => {
                  setProfileOpen((o) => !o);
                  setNotifOpen(false);
                }}
                aria-expanded={profileOpen}
                aria-label="Account menu"
                className="flex items-center gap-2 rounded-lg border border-[var(--hl-border)] bg-[var(--hl-surface-muted)] hover:bg-[var(--hl-surface-hover)] px-2 py-1.5 cursor-pointer transition-colors"
              >
                <div className="w-6 h-6 rounded-full bg-gradient-to-br from-blue-500 to-indigo-600 text-white text-[11px] font-bold flex items-center justify-center">
                  {profile.avatarInitials}
                </div>
                <span className="hidden sm:inline text-xs font-medium text-[var(--hl-text)] max-w-[115px] truncate">
                  {profile.name}
                </span>
                <ChevronDown className="w-3.5 h-3.5 text-[var(--hl-text-muted)]" />
              </button>

              {profileOpen && (
                <div className="absolute right-0 mt-2 w-60 rounded-xl border border-[var(--hl-border-strong)] bg-[var(--hl-surface-elevated)] shadow-[var(--hl-shadow-md)] z-30 overflow-hidden p-1.5">
                  <div className="px-3 py-2 border-b border-[var(--hl-border)] mb-1">
                    <div className="text-xs font-semibold text-[var(--hl-text)] truncate">
                      {profile.name}
                    </div>
                    <div className="text-[11px] text-[var(--hl-text-secondary)] truncate">
                      {profile.email}
                    </div>
                  </div>
                  <button
                    type="button"
                    onClick={() => {
                      setProfileOpen(false);
                      setUserRole(userRole === 'normal' ? 'creator' : 'normal');
                    }}
                    className="w-full text-left rounded-lg px-3 py-2 text-xs text-[var(--hl-text)] hover:bg-[var(--hl-surface-hover)] cursor-pointer flex items-center gap-2"
                  >
                    {userRole === 'normal' ? (
                      <>
                        <Youtube className="w-3.5 h-3.5 text-red-500" />
                        Switch to Creator Dashboard
                      </>
                    ) : (
                      <>
                        <User className="w-3.5 h-3.5 text-[var(--hl-accent-fg)]" />
                        Switch to Normal User
                      </>
                    )}
                  </button>
                  <button
                    type="button"
                    onClick={() => {
                      setProfileOpen(false);
                      navigate(userRole === 'creator' ? 'channel-settings' : 'settings');
                    }}
                    className="w-full text-left rounded-lg px-3 py-2 text-xs text-[var(--hl-text)] hover:bg-[var(--hl-surface-hover)] cursor-pointer flex items-center gap-2"
                  >
                    <Settings className="w-3.5 h-3.5 text-[var(--hl-text-muted)]" />
                    {userRole === 'creator' ? 'Channel Settings' : 'Settings'}
                  </button>
                  <button
                    type="button"
                    onClick={() => {
                      setProfileOpen(false);
                      logout();
                    }}
                    className="w-full text-left rounded-lg px-3 py-2 text-xs text-[var(--hl-danger-fg)] hover:bg-[var(--hl-danger-bg)] cursor-pointer flex items-center gap-2"
                  >
                    <LogOut className="w-3.5 h-3.5" />
                    Logout
                  </button>
                </div>
              )}
            </div>
          </div>
        </header>

        {/* Main Content Area */}
        <main className="flex-1 p-4 sm:p-6 lg:p-8 max-w-[1320px] w-full mx-auto">
          {children}
        </main>
      </div>
    </div>
  );
};
