import React, { useState } from 'react';
import {
  AlertTriangle,
  ArrowRight,
  Bookmark,
  Calendar,
  ExternalLink,
  FileEdit,
  FilePlus2,
  FileText,
  Info,
  MoreVertical,
  PauseCircle,
  PlayCircle,
  PlusSquare,
  RefreshCw,
  Search,
  Tag,
  Trash2,
  User,
} from 'lucide-react';
import { CyberBackground } from '../../components/graphics/CyberBackground';
import { SeverityBadge, StatusBadge } from '../../components/ui/Badges';
import { DemoNoticeBanner, EmptyState } from '../../components/ui/Primitives';
import { VideoThumbnail } from '../../components/VideoThumbnail';
import { useHarmLock } from '../../context/HarmLockContext';
import type { MonitoringMode } from '../../types/harmlock';

function formatDisplayDate(iso: string): string {
  if (!iso) return '02 Oct 2026';
  const dt = new Date(`${iso}T00:00:00`);
  if (Number.isNaN(dt.getTime())) return iso;
  return dt.toLocaleDateString('en-GB', {
    day: '2-digit',
    month: 'short',
    year: 'numeric',
  });
}

export const NormalDashboardPage: React.FC = () => {
  const {
    profile,
    monitoredIncidents,
    activeIncidentId,
    setActiveIncidentId,
    addMonitoredIncident,
    toggleIncidentStatus,
    deleteMonitoredIncident,
    refreshMonitoringMatches,
    videos,
    notifications,
    navigate,
    openEvidenceModalForVideo,
    pushToast,
  } = useHarmLock();

  const [personOrChannel, setPersonOrChannel] = useState('');
  const [issueOrKeyword, setIssueOrKeyword] = useState('');
  const [monitoringMode, setMonitoringMode] = useState<MonitoringMode>('from-date');
  const [fromDate, setFromDate] = useState('2026-10-02');
  const [formError, setFormError] = useState('');
  const [incidentMenuOpen, setIncidentMenuOpen] = useState(false);
  const [videoMenuId, setVideoMenuId] = useState<string | null>(null);

  const activeIncident =
    monitoredIncidents.find((i) => i.id === activeIncidentId) || monitoredIncidents[0];

  const publicVideos = videos.filter((v) => !v.isOwnChannel);
  const matchedVideos = activeIncident
    ? publicVideos.filter((v) => {
        if (v.incidentId === activeIncident.id) return true;
        const terms = [
          activeIncident.personOrChannel,
          ...activeIncident.issueOrKeyword.split(','),
        ]
          .map((t) => t.trim().toLowerCase())
          .filter(Boolean);
        return terms.some(
          (term) =>
            v.title.toLowerCase().includes(term) ||
            v.keywords.some((k) => k.toLowerCase().includes(term)) ||
            v.persons.some((p) => p.toLowerCase().includes(term))
        );
      })
    : publicVideos;

  const latestVideos = (matchedVideos.length > 0 ? matchedVideos : publicVideos).slice(0, 4);

  const recentAlerts = notifications
    .filter((n) => n.roleScope === 'both' || n.roleScope === 'normal')
    .slice(0, 3);

  const handleAddMonitor = (e: React.FormEvent) => {
    e.preventDefault();
    setFormError('');
    if (!personOrChannel.trim() && !issueOrKeyword.trim()) {
      setFormError('Enter at least a Person / Channel Name or an Issue / Keyword to monitor.');
      return;
    }
    if (monitoringMode === 'from-date' && !fromDate) {
      setFormError('Please select a monitoring start date.');
      return;
    }
    addMonitoredIncident({
      personOrChannel,
      issueOrKeyword,
      monitoringMode,
      fromDate,
    });
    setPersonOrChannel('');
    setIssueOrKeyword('');
  };

  return (
    <div className="space-y-5 hl-animate-in">
      <DemoNoticeBanner compact />

      {/* Welcome & Header Banner */}
      <section className="relative overflow-hidden hl-card p-5 sm:p-6">
        <CyberBackground variant="panel" className="absolute inset-0 w-full h-full opacity-55" />
        <div className="relative z-10 flex flex-col sm:flex-row sm:items-center justify-between gap-4">
          <div>
            <div className="text-xs font-semibold uppercase tracking-wider text-blue-400">
              Welcome back, {profile.name}
            </div>
            <h1 className="text-2xl sm:text-3xl font-bold text-[var(--hl-text)] tracking-tight mt-0.5">
              Dashboard
            </h1>
            <p className="text-sm text-[var(--hl-text-secondary)] mt-1">
              Monitor a specific person or issue and get automatic updates on new related content.
            </p>
          </div>
          <button
            type="button"
            onClick={refreshMonitoringMatches}
            className="inline-flex items-center gap-2 rounded-lg border border-[var(--hl-border-strong)] bg-[var(--hl-surface-muted)] hover:bg-[var(--hl-surface-hover)] px-3.5 py-2 text-xs font-semibold text-[var(--hl-text)] cursor-pointer shrink-0"
          >
            <RefreshCw className="w-3.5 h-3.5 text-blue-400" />
            Check for Updates
          </button>
        </div>
      </section>

      {/* Active Monitored Incident Card (Matches Sketch 2 & 6) */}
      {activeIncident ? (
        <section className="hl-card p-4 sm:p-5 space-y-3">
          <div className="flex flex-col lg:flex-row lg:items-center justify-between gap-4">
            <div className="flex items-start gap-3.5 min-w-0">
              <div className="w-10 h-10 rounded-xl bg-blue-500/15 border border-blue-500/30 flex items-center justify-center text-blue-400 shrink-0 mt-0.5">
                <Bookmark className="w-5 h-5" />
              </div>
              <div className="min-w-0">
                <div className="text-[11px] font-semibold uppercase tracking-wider text-[var(--hl-text-secondary)]">
                  Monitored Incident
                </div>
                <h2 className="text-base sm:text-lg font-bold text-[var(--hl-text)] truncate">
                  {[activeIncident.personOrChannel, activeIncident.issueOrKeyword]
                    .filter(Boolean)
                    .join(' – ')}
                </h2>
                <div className="text-xs text-[var(--hl-text-secondary)] mt-0.5">
                  Keyword:{' '}
                  <span className="text-[var(--hl-text)]">
                    {activeIncident.issueOrKeyword || activeIncident.personOrChannel}
                  </span>
                  <span className="mx-2 text-[var(--hl-text-muted)]">•</span>
                  Last checked: {activeIncident.lastCheckedAt}
                </div>
              </div>
            </div>

            <div className="flex flex-wrap items-center gap-4 lg:gap-6">
              <div className="flex items-center gap-2.5 text-xs">
                <Calendar className="w-4 h-4 text-blue-400 shrink-0" />
                <div>
                  <div className="font-semibold text-[var(--hl-text)]">Monitoring Period</div>
                  <div className="text-[var(--hl-text-secondary)]">
                    {activeIncident.monitoringMode === 'daily'
                      ? 'Daily (New content only)'
                      : `From: ${formatDisplayDate(activeIncident.fromDate)}`}
                  </div>
                </div>
              </div>

              <StatusBadge
                status={
                  activeIncident.status === 'Active' ? 'Monitoring Active' : 'Paused'
                }
              />

              <div className="relative">
                <button
                  type="button"
                  aria-label="Monitored incident options"
                  onClick={() => setIncidentMenuOpen((o) => !o)}
                  className="rounded-lg p-1.5 text-[var(--hl-text-secondary)] hover:text-[var(--hl-text)] hover:bg-[var(--hl-surface-hover)] cursor-pointer"
                >
                  <MoreVertical className="w-4 h-4" />
                </button>
                {incidentMenuOpen && (
                  <div className="absolute right-0 mt-1 w-48 rounded-xl border border-[var(--hl-border-strong)] bg-[var(--hl-surface-elevated)] shadow-[var(--hl-shadow-md)] z-20 p-1">
                    <button
                      type="button"
                      onClick={() => {
                        toggleIncidentStatus(activeIncident.id);
                        setIncidentMenuOpen(false);
                      }}
                      className="w-full text-left rounded-lg px-3 py-2 text-xs text-[var(--hl-text)] hover:bg-[var(--hl-surface-hover)] cursor-pointer flex items-center gap-2"
                    >
                      {activeIncident.status === 'Active' ? (
                        <>
                          <PauseCircle className="w-3.5 h-3.5 text-amber-400" />
                          Pause Monitoring
                        </>
                      ) : (
                        <>
                          <PlayCircle className="w-3.5 h-3.5 text-emerald-400" />
                          Resume Monitoring
                        </>
                      )}
                    </button>
                    <button
                      type="button"
                      onClick={() => {
                        deleteMonitoredIncident(activeIncident.id);
                        setIncidentMenuOpen(false);
                      }}
                      className="w-full text-left rounded-lg px-3 py-2 text-xs text-red-300 hover:bg-red-500/15 cursor-pointer flex items-center gap-2"
                    >
                      <Trash2 className="w-3.5 h-3.5" />
                      Remove Incident
                    </button>
                  </div>
                )}
              </div>
            </div>
          </div>

          {/* Saved Incidents Switcher Pills */}
          {monitoredIncidents.length > 1 && (
            <div className="pt-2.5 border-t border-[var(--hl-border)] flex flex-wrap items-center gap-2">
              <span className="text-[11px] font-medium text-[var(--hl-text-muted)] mr-1">
                Saved Incidents ({monitoredIncidents.length}):
              </span>
              {monitoredIncidents.map((inc) => {
                const selected = inc.id === activeIncident.id;
                const label = inc.personOrChannel || inc.issueOrKeyword;
                return (
                  <button
                    key={inc.id}
                    type="button"
                    onClick={() => setActiveIncidentId(inc.id)}
                    className={`rounded-full px-3 py-1 text-xs font-medium cursor-pointer transition-colors ${
                      selected
                        ? 'bg-blue-500/20 text-blue-200 border border-blue-500/40'
                        : 'bg-[var(--hl-surface-muted)] text-[var(--hl-text-secondary)] border border-[var(--hl-border)] hover:text-[var(--hl-text)]'
                    }`}
                  >
                    {label}
                  </button>
                );
              })}
            </div>
          )}
        </section>
      ) : (
        <EmptyState
          title="No Monitored Incidents Saved"
          description="Add a person, channel, or keyword below to start tracking public YouTube content."
        />
      )}

      {/* Monitor a New Person / Issue Form Card (Matches Sketch 2 & 6) */}
      <section className="hl-card p-4 sm:p-5">
        <form onSubmit={handleAddMonitor} className="space-y-4">
          <div className="grid grid-cols-1 lg:grid-cols-12 gap-3 items-center">
            <div className="lg:col-span-4 flex items-center gap-2.5">
              <PlusSquare className="w-5 h-5 text-violet-400 shrink-0" />
              <h2 className="text-sm font-bold text-[var(--hl-text)]">
                Monitor a New Person / Issue
              </h2>
            </div>

            <div className="lg:col-span-4 relative">
              <User className="w-4 h-4 text-[var(--hl-text-muted)] absolute left-3 top-1/2 -translate-y-1/2 pointer-events-none" />
              <input
                type="text"
                value={personOrChannel}
                onChange={(e) => {
                  setPersonOrChannel(e.target.value);
                  setFormError('');
                }}
                aria-label="Person or Channel Name"
                placeholder="Person / Channel Name"
                className="hl-input pl-9"
              />
            </div>

            <div className="lg:col-span-4 relative">
              <Tag className="w-4 h-4 text-[var(--hl-text-muted)] absolute left-3 top-1/2 -translate-y-1/2 pointer-events-none" />
              <input
                type="text"
                value={issueOrKeyword}
                onChange={(e) => {
                  setIssueOrKeyword(e.target.value);
                  setFormError('');
                }}
                aria-label="Issue or Keyword"
                placeholder="Issue / Keyword"
                className="hl-input pl-9"
              />
            </div>
          </div>

          <div className="flex flex-col lg:flex-row lg:items-center justify-between gap-3 pt-1">
            <div className="flex flex-wrap items-center gap-4 text-xs">
              <span className="font-semibold text-[var(--hl-text)]">Monitoring Period:</span>

              <label className="inline-flex items-center gap-2 cursor-pointer text-[var(--hl-text)]">
                <input
                  type="radio"
                  name="dash-monitoring-mode"
                  checked={monitoringMode === 'from-date'}
                  onChange={() => setMonitoringMode('from-date')}
                  className="accent-violet-500"
                />
                From a specific date
              </label>

              <label className="inline-flex items-center gap-2 cursor-pointer text-[var(--hl-text)]">
                <input
                  type="radio"
                  name="dash-monitoring-mode"
                  checked={monitoringMode === 'daily'}
                  onChange={() => setMonitoringMode('daily')}
                  className="accent-violet-500"
                />
                <span>Daily (New content only)</span>
                <span title="Checks daily for newly published videos matching this person or keyword.">
                  <Info className="w-3.5 h-3.5 text-[var(--hl-text-muted)]" />
                </span>
              </label>
            </div>

            <div className="flex flex-wrap items-center gap-3">
              {monitoringMode === 'from-date' && (
                <div className="flex items-center gap-2">
                  <label htmlFor="dash-from-date" className="text-xs text-[var(--hl-text-secondary)]">
                    From:
                  </label>
                  <input
                    id="dash-from-date"
                    type="date"
                    value={fromDate}
                    onChange={(e) => setFromDate(e.target.value)}
                    className="hl-input w-auto py-1.5 text-xs"
                  />
                </div>
              )}

              <button
                type="submit"
                className="hl-btn-primary rounded-lg px-4 py-2 text-xs font-semibold cursor-pointer"
              >
                Add &amp; Monitor
              </button>
            </div>
          </div>

          {formError && (
            <p className="text-xs text-red-400 flex items-center gap-1.5" role="alert">
              <AlertTriangle className="w-3.5 h-3.5 shrink-0" />
              {formError}
            </p>
          )}
        </form>
      </section>

      {/* Lower Grid: Latest Detected Content + Recent Alerts & Quick Actions (No charts!) */}
      <div className="grid grid-cols-1 xl:grid-cols-12 gap-5 items-start">
        {/* Latest Detected Content */}
        <section className="xl:col-span-7 hl-card p-5 space-y-4">
          <div className="flex items-center justify-between gap-2">
            <h2 className="text-base font-bold text-[var(--hl-text)]">
              Latest Detected Content
            </h2>
            <button
              type="button"
              onClick={() => navigate('latest-detected')}
              className="inline-flex items-center gap-1 text-xs font-semibold text-blue-400 hover:text-blue-300 cursor-pointer"
            >
              View All
              <ArrowRight className="w-3.5 h-3.5" />
            </button>
          </div>

          <div className="divide-y divide-[var(--hl-border)]">
            {latestVideos.map((vid) => (
              <div
                key={vid.id}
                className="py-3.5 first:pt-1 last:pb-1 flex flex-col sm:flex-row sm:items-center justify-between gap-3"
              >
                <div className="flex items-start gap-3 min-w-0 flex-1">
                  <VideoThumbnail
                    title={vid.title}
                    channelName={vid.channelName}
                    duration={vid.duration}
                    theme={vid.thumbnailTheme}
                    size="sm"
                  />
                  <div className="min-w-0 flex-1">
                    <h3 className="text-sm font-semibold text-[var(--hl-text)] leading-snug line-clamp-2">
                      {vid.title}
                    </h3>
                    <div className="mt-1 flex flex-wrap items-center gap-2 text-xs text-[var(--hl-text-secondary)]">
                      <a
                        href={vid.youtubeUrl}
                        target="_blank"
                        rel="noopener noreferrer"
                        className="inline-flex items-center gap-1 text-red-300 hover:text-red-200 font-medium"
                      >
                        YouTube
                        <ExternalLink className="w-3 h-3" />
                      </a>
                      <span>•</span>
                      <span>{vid.publishedRelative}</span>
                    </div>
                  </div>
                </div>

                <div className="flex items-center gap-2.5 shrink-0">
                  <SeverityBadge severity={vid.severity} size="sm" />
                  <button
                    type="button"
                    onClick={() => openEvidenceModalForVideo(vid)}
                    className="inline-flex items-center gap-1.5 rounded-lg border border-[var(--hl-border-strong)] bg-[var(--hl-surface-muted)] hover:bg-[var(--hl-surface-hover)] px-3 py-1.5 text-xs font-semibold text-[var(--hl-text)] cursor-pointer transition-colors"
                  >
                    <FileText className="w-3.5 h-3.5 text-blue-400" />
                    Collect Evidence
                  </button>

                  <div className="relative">
                    <button
                      type="button"
                      aria-label={`Actions for ${vid.title}`}
                      onClick={() =>
                        setVideoMenuId((cur) => (cur === vid.id ? null : vid.id))
                      }
                      className="rounded-lg p-1.5 text-[var(--hl-text-secondary)] hover:text-[var(--hl-text)] hover:bg-[var(--hl-surface-hover)] cursor-pointer"
                    >
                      <MoreVertical className="w-4 h-4" />
                    </button>
                    {videoMenuId === vid.id && (
                      <div className="absolute right-0 mt-1 w-44 rounded-xl border border-[var(--hl-border-strong)] bg-[var(--hl-surface-elevated)] shadow-[var(--hl-shadow-md)] z-20 p-1">
                        <button
                          type="button"
                          onClick={() => {
                            setVideoMenuId(null);
                            openEvidenceModalForVideo(vid);
                          }}
                          className="w-full text-left rounded-lg px-3 py-1.5 text-xs text-[var(--hl-text)] hover:bg-[var(--hl-surface-hover)] cursor-pointer"
                        >
                          Collect Evidence
                        </button>
                        <a
                          href={vid.youtubeUrl}
                          target="_blank"
                          rel="noopener noreferrer"
                          onClick={() => setVideoMenuId(null)}
                          className="block w-full text-left rounded-lg px-3 py-1.5 text-xs text-[var(--hl-text)] hover:bg-[var(--hl-surface-hover)]"
                        >
                          Open Original Video
                        </a>
                        <button
                          type="button"
                          onClick={() => {
                            setVideoMenuId(null);
                            pushToast({
                              variant: 'info',
                              title: 'Link copied',
                              description: vid.youtubeUrl,
                            });
                          }}
                          className="w-full text-left rounded-lg px-3 py-1.5 text-xs text-[var(--hl-text)] hover:bg-[var(--hl-surface-hover)] cursor-pointer"
                        >
                          Copy Video URL
                        </button>
                      </div>
                    )}
                  </div>
                </div>
              </div>
            ))}
          </div>
        </section>

        {/* Right Column: Recent Alerts + Quick Actions */}
        <div className="xl:col-span-5 space-y-5">
          {/* Recent Alerts */}
          <section className="hl-card p-5 space-y-3.5">
            <div className="flex items-center justify-between gap-2">
              <h2 className="text-base font-bold text-[var(--hl-text)]">Recent Alerts</h2>
              <button
                type="button"
                onClick={() => navigate('notifications')}
                className="inline-flex items-center gap-1 text-xs font-semibold text-blue-400 hover:text-blue-300 cursor-pointer"
              >
                View All
                <ArrowRight className="w-3.5 h-3.5" />
              </button>
            </div>

            <div className="space-y-2.5">
              {recentAlerts.map((alert) => (
                <button
                  key={alert.id}
                  type="button"
                  onClick={() => navigate(alert.targetRoute)}
                  className="w-full text-left rounded-xl border border-[var(--hl-border)] bg-[var(--hl-surface-muted)] hover:border-[var(--hl-border-strong)] p-3 flex items-start justify-between gap-3 cursor-pointer transition-colors"
                >
                  <div className="flex items-start gap-2.5 min-w-0">
                    <AlertTriangle
                      className={`w-4 h-4 shrink-0 mt-0.5 ${
                        alert.severity === 'Severe' ? 'text-red-400' : 'text-amber-400'
                      }`}
                    />
                    <div className="min-w-0">
                      <div className="text-xs font-semibold text-[var(--hl-text)] truncate">
                        {alert.title}
                      </div>
                      <div className="text-[11px] text-[var(--hl-text-secondary)] mt-0.5 line-clamp-1">
                        {alert.description}
                      </div>
                    </div>
                  </div>
                  <span className="text-[11px] text-[var(--hl-text-muted)] shrink-0">
                    {alert.timestamp}
                  </span>
                </button>
              ))}
            </div>
          </section>

          {/* Quick Actions (Search & Detect, Review Drafts, Generate Report) */}
          <section className="hl-card p-5 space-y-3.5">
            <h2 className="text-base font-bold text-[var(--hl-text)]">Quick Actions</h2>
            <div className="grid grid-cols-1 sm:grid-cols-3 xl:grid-cols-1 gap-2.5">
              <button
                type="button"
                onClick={() => navigate('search')}
                className="text-left rounded-xl border border-[var(--hl-border)] bg-[var(--hl-surface-muted)] hover:border-blue-500/40 hover:bg-blue-500/8 p-3.5 flex items-start gap-3 cursor-pointer transition-colors"
              >
                <div className="w-8 h-8 rounded-lg bg-blue-500/15 border border-blue-500/30 flex items-center justify-center text-blue-400 shrink-0">
                  <Search className="w-4 h-4" />
                </div>
                <div>
                  <div className="text-xs font-bold text-[var(--hl-text)]">Search &amp; Detect</div>
                  <div className="text-[11px] text-[var(--hl-text-secondary)] mt-0.5">
                    Scan public YouTube content by person, channel, or keyword
                  </div>
                </div>
              </button>

              <button
                type="button"
                onClick={() => navigate('reports', { reportsFilter: 'drafts' })}
                className="text-left rounded-xl border border-[var(--hl-border)] bg-[var(--hl-surface-muted)] hover:border-violet-500/40 hover:bg-violet-500/8 p-3.5 flex items-start gap-3 cursor-pointer transition-colors"
              >
                <div className="w-8 h-8 rounded-lg bg-violet-500/15 border border-violet-500/30 flex items-center justify-center text-violet-400 shrink-0">
                  <FileEdit className="w-4 h-4" />
                </div>
                <div>
                  <div className="text-xs font-bold text-[var(--hl-text)]">Review Drafts</div>
                  <div className="text-[11px] text-[var(--hl-text-secondary)] mt-0.5">
                    Continue and edit saved report drafts
                  </div>
                </div>
              </button>

              <button
                type="button"
                onClick={() => openEvidenceModalForVideo(latestVideos[0])}
                className="text-left rounded-xl border border-[var(--hl-border)] bg-[var(--hl-surface-muted)] hover:border-blue-500/40 hover:bg-blue-500/8 p-3.5 flex items-start gap-3 cursor-pointer transition-colors"
              >
                <div className="w-8 h-8 rounded-lg bg-sky-500/15 border border-sky-500/30 flex items-center justify-center text-sky-400 shrink-0">
                  <FilePlus2 className="w-4 h-4" />
                </div>
                <div>
                  <div className="text-xs font-bold text-[var(--hl-text)]">Generate Report</div>
                  <div className="text-[11px] text-[var(--hl-text-secondary)] mt-0.5">
                    Select evidence and create a final cyberbullying report
                  </div>
                </div>
              </button>
            </div>
          </section>
        </div>
      </div>
    </div>
  );
};
