import React, { useEffect, useRef, useState } from 'react';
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
  ShieldAlert,
  Tag,
  Trash2,
  User,
  Video,
} from 'lucide-react';
import { SeverityBadge, StatusBadge } from '../../components/ui/Badges';
import { EmptyState, PageHeader } from '../../components/ui/Primitives';
import { VideoThumbnail } from '../../components/VideoThumbnail';
import { useHarmLock } from '../../context/HarmLockContext';
import type { MonitoringMode } from '../../types/harmlock';
import { isLiveBackendConfigured } from '../../services/apiClient';
import {
  deleteMonitoring,
  getMonitoringItems,
  updateMonitoringStatus,
  runMonitoring,
} from '../../services/monitoringService';
import type { LiveMonitoringItem } from '../../services/monitoringService';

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
    monitoredIncidents: demoMonitoredIncidents,
    activeIncidentId,
    setActiveIncidentId,
    addMonitoredIncident,
    toggleIncidentStatus: toggleDemoIncidentStatus,
    deleteMonitoredIncident,
    refreshMonitoringMatches,
    videos,
    reports,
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

  const liveMode = isLiveBackendConfigured();
  const [liveItems, setLiveItems] = useState<LiveMonitoringItem[]>([]);
  const [monitoringLoading, setMonitoringLoading] = useState(liveMode);
  const [monitoringError, setMonitoringError] = useState('');
  const [monitoringBusy, setMonitoringBusy] = useState(false);
  const [reloadVersion, setReloadVersion] = useState(0);
  const [scanning, setScanning] = useState(false);
  const [scanMessage, setScanMessage] = useState('');
  const [scanError, setScanError] = useState('');
  const [deleteConfirmId, setDeleteConfirmId] = useState<string | null>(null);
  const [deleting, setDeleting] = useState(false);
  const [deleteMessage, setDeleteMessage] = useState('');
  const [deleteError, setDeleteError] = useState('');

  // Track active user session + latest load request to ignore stale async responses.
  const requestEpochRef = useRef(0);
  const userId = profile.id ?? null;

  useEffect(() => {
    if (!liveMode) return;
    const epoch = requestEpochRef.current + 1;
    requestEpochRef.current = epoch;

    let cancelled = false;

    const load = async () => {
      setMonitoringLoading(true);
      setMonitoringError('');
      setDeleteConfirmId(null);
      setLiveItems([]);

      if (userId == null) {
        setMonitoringLoading(false);
        return;
      }

      try {
        const response = await getMonitoringItems();
        if (cancelled || requestEpochRef.current !== epoch) return;

        if (!response.ok || !response.data) {
          setMonitoringError('Unable to load saved searches. Check your session and connection.');
          return;
        }

        setLiveItems(response.data.items);
      } catch {
        if (!cancelled && requestEpochRef.current === epoch) {
          setMonitoringError('Unable to load saved searches.');
        }
      } finally {
        if (!cancelled && requestEpochRef.current === epoch) {
          setMonitoringLoading(false);
        }
      }
    };

    void load();
    return () => {
      cancelled = true;
      requestEpochRef.current += 1;
    };
  }, [liveMode, reloadVersion, userId]);

  const monitoredIncidents = liveMode
    ? liveItems.map((item) => ({
        id: String(item.id),
        personOrChannel: [item.personName, item.channelName]
          .filter(Boolean).join(' / '),
        issueOrKeyword: item.keyword ?? '',
        monitoringMode: item.monitoringMode,
        fromDate: item.fromDate?.slice(0, 10) ?? '',
        status: item.status === 'active'
          ? ('Active' as const)
          : ('Paused' as const),
        createdAt: item.createdAt,
        lastCheckedAt: item.lastCheckedAt
          ? new Date(item.lastCheckedAt).toLocaleString()
          : 'Not checked yet',
        matchedVideosCount: item.matchedVideosCount,
      }))
    : demoMonitoredIncidents;

  const handleMonitoringScan = async (id: string) => {
    const item = liveItems.find((row) => String(row.id) === id);

    if (!liveMode || !item || item.status !== 'active'
        || scanning || monitoringBusy || monitoringLoading || deleting) {
      return;
    }

    const epoch = requestEpochRef.current;
    setScanning(true);
    setScanMessage('');
    setScanError('');
    setDeleteMessage('');
    setDeleteError('');

    try {
      const response = await runMonitoring(item.id);
      if (requestEpochRef.current !== epoch) return;

      if (!response.ok || !response.data) {
        setScanError(
          'Monitoring scan failed. Check your connection, session or API quota.'
        );
        return;
      }

      const data = response.data;
      const updated = data.monitoring;

      setLiveItems((previous) =>
        previous.map((row) =>
          row.id === updated.id ? updated : row
        )
      );

      const summary = data.classificationSummary;
      const classification = summary
        ? ` Classified ${summary.classifiedItems}/${summary.totalItems} retrieved comments and replies.`
        : '';

      setScanMessage(
        `Scan ${data.scanStatus === 'partial' ? 'partially completed' : 'completed'}. ` +
        `${updated.matchedVideosCount} videos retrieved.` +
        classification +
        ` ML status: ${data.mlClassificationStatus}.`
      );

      if (data.notificationStatus === 'failed') {
        setScanError(
          'Scan results were saved, but notification creation failed. Review the detected comments directly.'
        );
      }
    } catch {
      if (requestEpochRef.current === epoch) {
        setScanError('Unable to complete the monitoring scan.');
      }
    } finally {
      if (requestEpochRef.current === epoch) {
        setScanning(false);
      }
    }
  };

  const handleDeleteMonitoring = async (id: string) => {
    const item = liveItems.find((row) => String(row.id) === id);
    if (!liveMode || !item || deleting || scanning || monitoringBusy || monitoringLoading) {
      return;
    }

    const epoch = requestEpochRef.current;
    setDeleting(true);
    setDeleteMessage('');
    setDeleteError('');
    setScanMessage('');
    setScanError('');

    try {
      const response = await deleteMonitoring(item.id);
      if (requestEpochRef.current !== epoch) return;

      if (!response.ok || !response.data?.success) {
        setDeleteError('Unable to remove saved monitoring search. Please try again.');
        return;
      }

      setLiveItems((previous) => {
        const next = previous.filter((row) => row.id !== item.id);
        if (activeIncidentId === String(item.id)) {
          setActiveIncidentId(next[0] ? String(next[0].id) : '');
        }
        return next;
      });
      setDeleteConfirmId(null);
      setDeleteMessage(
        'Saved monitoring search removed. Previous search results, comments, and alerts remain intact.'
      );
    } catch {
      if (requestEpochRef.current === epoch) {
        setDeleteError('Unable to remove saved monitoring search. Please try again.');
      }
    } finally {
      if (requestEpochRef.current === epoch) {
        setDeleting(false);
      }
    }
  };

  const toggleIncidentStatus = async (id: string) => {
    if (!liveMode) {
      toggleDemoIncidentStatus(id);
      return;
    }

    const item = liveItems.find((row) => String(row.id) === id);
    if (!item || monitoringBusy || monitoringLoading || scanning || deleting) return;

    const epoch = requestEpochRef.current;
    setMonitoringBusy(true);
    setMonitoringError('');
    setDeleteMessage('');
    setDeleteError('');

    try {
      const response = await updateMonitoringStatus(
        item.id,
        item.status === 'active' ? 'paused' : 'active'
      );
      if (requestEpochRef.current !== epoch) return;

      if (!response.ok || !response.data) {
        setMonitoringError('Unable to update monitoring status.');
        return;
      }

      const updated = response.data;
      setLiveItems((previous) =>
        previous.map((row) =>
          row.id === updated.id ? updated : row
        )
      );
    } catch {
      if (requestEpochRef.current === epoch) {
        setMonitoringError('Monitoring status update failed.');
      }
    } finally {
      if (requestEpochRef.current === epoch) {
        setMonitoringBusy(false);
      }
    }
  };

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

  const severeVideosCount = publicVideos.filter((v) => v.severity === 'Severe').length;
  const savedDraftsCount = reports.filter((r) => r.status === 'Draft').length;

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
    <div className="space-y-6 hl-animate-in">
      <PageHeader
        title={`Welcome back, ${profile.name.split(' ')[0]}`}
        description="Monitor a specific person or issue and review newly detected public YouTube content."
        actions={
          <button
            type="button"
            disabled={monitoringLoading || monitoringBusy || scanning || deleting}
            onClick={() => {
              if (liveMode) {
                setReloadVersion((value) => value + 1);
              } else {
                refreshMonitoringMatches();
              }
            }}
            className="inline-flex items-center gap-2 rounded-lg border border-[var(--hl-border-strong)] bg-[var(--hl-surface)] hover:bg-[var(--hl-surface-hover)] px-3.5 py-2 text-xs font-semibold text-[var(--hl-text)] cursor-pointer transition-colors"
          >
            <RefreshCw className="w-3.5 h-3.5 text-[var(--hl-accent-fg)]" />
            {liveMode ? 'Refresh Saved Searches' : 'Check for Updates'}
          </button>
        }
      />

      {/* Balanced Compact Summary Strip */}
      <section className="grid grid-cols-2 lg:grid-cols-4 gap-3.5">
        <div className="hl-card px-4 py-3.5 flex items-center justify-between gap-3">
          <div>
            <div className="text-[11px] font-medium text-[var(--hl-text-secondary)]">
              Monitored Incidents
            </div>
            <div className="text-xl font-bold text-[var(--hl-text)] mt-0.5 tabular-nums">
              {liveMode && monitoringLoading
                ? 'Loading'
                : liveMode && monitoringError
                ? 'Unavailable'
                : monitoredIncidents.length}
            </div>
          </div>
          <div className="w-9 h-9 rounded-xl hl-pill-accent flex items-center justify-center shrink-0">
            <Bookmark className="w-4 h-4" />
          </div>
        </div>

        <button
          type="button"
          onClick={() => navigate('latest-detected')}
          className="text-left hl-card-interactive px-4 py-3.5 flex items-center justify-between gap-3 cursor-pointer"
        >
          <div>
            <div className="text-[11px] font-medium text-[var(--hl-text-secondary)]">
              Detected Videos
            </div>
            <div className="text-xl font-bold text-[var(--hl-text)] mt-0.5 tabular-nums">
              {publicVideos.length}
            </div>
          </div>
          <div className="w-9 h-9 rounded-xl hl-pill-violet flex items-center justify-center shrink-0">
            <Video className="w-4 h-4" />
          </div>
        </button>

        <button
          type="button"
          onClick={() => navigate('latest-detected', { severityTab: 'Severe' })}
          className="text-left hl-card-interactive px-4 py-3.5 flex items-center justify-between gap-3 cursor-pointer"
        >
          <div>
            <div className="text-[11px] font-medium text-[var(--hl-text-secondary)]">
              Severe Detections
            </div>
            <div className="text-xl font-bold text-[var(--hl-severe-fg)] mt-0.5 tabular-nums">
              {severeVideosCount}
            </div>
          </div>
          <div
            className="w-9 h-9 rounded-xl border flex items-center justify-center shrink-0"
            style={{
              color: 'var(--hl-severe-fg)',
              backgroundColor: 'var(--hl-severe-bg)',
              borderColor: 'var(--hl-severe-border)',
            }}
          >
            <ShieldAlert className="w-4 h-4" />
          </div>
        </button>

        <button
          type="button"
          onClick={() => navigate('reports', { reportsFilter: 'drafts' })}
          className="text-left hl-card-interactive px-4 py-3.5 flex items-center justify-between gap-3 cursor-pointer"
        >
          <div>
            <div className="text-[11px] font-medium text-[var(--hl-text-secondary)]">
              Saved Drafts
            </div>
            <div className="text-xl font-bold text-[var(--hl-text)] mt-0.5 tabular-nums">
              {savedDraftsCount}
            </div>
          </div>
          <div className="w-9 h-9 rounded-xl hl-pill-warning flex items-center justify-center shrink-0">
            <FileEdit className="w-4 h-4" />
          </div>
        </button>
      </section>

      {liveMode && (
        <section className="hl-card p-3 text-xs space-y-2">
          <p>Automatic monitoring is not enabled yet.</p>
          {monitoringLoading && (
            <p role="status">Loading saved searches...</p>
          )}
          {monitoringError && (
            <p role="alert" className="text-red-600">
              {monitoringError}
            </p>
          )}
          {deleteMessage && (
            <p role="status" className="text-emerald-600 font-medium">
              {deleteMessage}
            </p>
          )}
          {deleteError && (
            <p role="alert" className="text-red-600 font-medium">
              {deleteError}
            </p>
          )}
        </section>
      )}

      {/* Active Monitored Incident */}
      {activeIncident ? (
        <section className="hl-card p-4 sm:p-5 space-y-3">
          <div className="flex flex-col lg:flex-row lg:items-center justify-between gap-4">
            <div className="flex items-start gap-3.5 min-w-0">
              <div className="w-10 h-10 rounded-xl hl-pill-accent flex items-center justify-center shrink-0 mt-0.5">
                <Bookmark className="w-4 h-4" />
              </div>
              <div className="min-w-0">
                <div className="text-[11px] font-semibold uppercase tracking-wider text-[var(--hl-text-muted)]">
                  {liveMode ? 'Saved Monitoring Search' : 'Active Monitored Incident'}
                </div>
                <h2 className="text-base font-bold text-[var(--hl-text)] truncate">
                  {[activeIncident.personOrChannel, activeIncident.issueOrKeyword]
                    .filter(Boolean)
                    .join(' – ')}
                </h2>
                <div className="text-xs text-[var(--hl-text-secondary)] mt-0.5">
                  Keyword:{' '}
                  <span className="text-[var(--hl-text)] font-medium">
                    {activeIncident.issueOrKeyword || activeIncident.personOrChannel}
                  </span>
                  <span className="mx-2 text-[var(--hl-text-muted)]">•</span>
                  Last checked: {activeIncident.lastCheckedAt}
                </div>
              </div>
            </div>

            <div className="flex flex-wrap items-center gap-4 lg:gap-5">
              <div className="flex items-center gap-2 text-xs">
                <Calendar className="w-4 h-4 text-[var(--hl-accent-fg)] shrink-0" />
                <div>
                  <div className="font-semibold text-[var(--hl-text)]">Monitoring Period</div>
                  <div className="text-[var(--hl-text-secondary)]">
                    {activeIncident.monitoringMode === 'daily'
                      ? 'Daily (New content only)'
                      : `From: ${formatDisplayDate(activeIncident.fromDate)}`}
                  </div>
                </div>
              </div>

              {liveMode ? (
                <span className="text-xs font-semibold">
                  {activeIncident.status === 'Active'
                    ? 'Saved / Active preference'
                    : 'Paused'}
                </span>
              ) : (
                <StatusBadge
                  status={activeIncident.status === 'Active' ? 'Monitoring Active' : 'Paused'}
                />
              )}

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
                      disabled={monitoringBusy || monitoringLoading || scanning || deleting}
                      onClick={() => {
                        void toggleIncidentStatus(activeIncident.id);
                        setIncidentMenuOpen(false);
                      }}
                      className="w-full text-left rounded-lg px-3 py-2 text-xs text-[var(--hl-text)] hover:bg-[var(--hl-surface-hover)] cursor-pointer flex items-center gap-2 disabled:opacity-50 disabled:cursor-not-allowed"
                    >
                      {activeIncident.status === 'Active' ? (
                        <>
                          <PauseCircle className="w-3.5 h-3.5 text-[var(--hl-warning-fg)]" />
                          Pause Monitoring
                        </>
                      ) : (
                        <>
                          <PlayCircle className="w-3.5 h-3.5 text-[var(--hl-success-fg)]" />
                          Resume Monitoring
                        </>
                      )}
                    </button>
                    <button
                      type="button"
                      disabled={liveMode && (deleting || scanning || monitoringBusy || monitoringLoading)}
                      onClick={() => {
                        if (liveMode) {
                          setDeleteConfirmId(activeIncident.id);
                          setDeleteMessage('');
                          setDeleteError('');
                          setIncidentMenuOpen(false);
                          return;
                        }
                        deleteMonitoredIncident(activeIncident.id);
                        setIncidentMenuOpen(false);
                      }}
                      className="w-full text-left rounded-lg px-3 py-2 text-xs text-[var(--hl-danger-fg)] hover:bg-[var(--hl-danger-bg)] cursor-pointer flex items-center gap-2 disabled:opacity-50 disabled:cursor-not-allowed"
                    >
                      <Trash2 className="w-3.5 h-3.5" />
                      {liveMode ? 'Remove Monitoring' : 'Remove Incident'}
                    </button>
                  </div>
                )}
              </div>
            </div>
          </div>

          {liveMode && (
            <div className="pt-3 border-t border-[var(--hl-border)] space-y-2">
              {liveMode && deleteConfirmId === activeIncident.id && (
                <div
                  role="alertdialog"
                  aria-label="Confirm monitoring removal"
                  className="rounded-lg border border-red-300 dark:border-red-800 bg-red-50/70 dark:bg-red-950/30 p-3 space-y-2 text-xs"
                >
                  <p className="font-semibold text-[var(--hl-danger-fg)]">
                    Remove this saved monitoring search?
                  </p>
                  <p className="text-[var(--hl-text-secondary)]">
                    This stops saved monitoring without deleting previous search results,
                    videos, comments, or alerts.
                  </p>
                  <div className="flex flex-wrap items-center gap-2">
                    <button
                      type="button"
                      disabled={deleting}
                      onClick={() => {
                        void handleDeleteMonitoring(activeIncident.id);
                      }}
                      className="rounded-lg bg-red-600 hover:bg-red-700 text-white px-3 py-1.5 font-semibold cursor-pointer disabled:opacity-50 disabled:cursor-not-allowed"
                    >
                      {deleting ? 'Removing...' : 'Confirm Remove'}
                    </button>
                    <button
                      type="button"
                      disabled={deleting}
                      onClick={() => setDeleteConfirmId(null)}
                      className="rounded-lg border border-[var(--hl-border-strong)] px-3 py-1.5 font-medium text-[var(--hl-text)] hover:bg-[var(--hl-surface-hover)] cursor-pointer disabled:opacity-50 disabled:cursor-not-allowed"
                    >
                      Cancel
                    </button>
                  </div>
                </div>
              )}

              <div className="flex flex-wrap items-center gap-3">
                <button
                  type="button"
                  disabled={
                    scanning || monitoringBusy || monitoringLoading || deleting ||
                    activeIncident.status !== 'Active'
                  }
                  onClick={() => {
                    void handleMonitoringScan(activeIncident.id);
                  }}
                  className="hl-btn-primary rounded-lg px-4 py-2 text-xs font-semibold disabled:opacity-50 disabled:cursor-not-allowed"
                >
                  {scanning ? 'Scanning...' : 'Run Monitoring Scan'}
                </button>

                <span className="text-xs text-[var(--hl-text-secondary)]">
                  Last scan: {activeIncident.matchedVideosCount} videos
                </span>
              </div>

              {activeIncident.status === 'Paused' && (
                <p className="text-xs text-[var(--hl-text-secondary)]">
                  Resume monitoring before running a scan.
                </p>
              )}

              {scanning && (
                <p role="status" className="text-xs">
                  Retrieving fresh YouTube results and classifying comments...
                </p>
              )}

              {scanMessage && (
                <p role="status" className="text-xs text-[var(--hl-text)]">
                  {scanMessage}
                </p>
              )}

              {scanError && (
                <p role="alert" className="text-xs text-red-600">
                  {scanError}
                </p>
              )}
            </div>
          )}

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
                    disabled={liveMode && scanning}
                    onClick={() => {
                      setActiveIncidentId(inc.id);
                      setScanMessage('');
                      setScanError('');
                    }}
                    className={`rounded-full px-3 py-1 text-xs font-medium cursor-pointer transition-colors ${
                      selected
                        ? 'hl-pill-accent font-semibold'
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
          title={
            liveMode && monitoringLoading
              ? 'Loading saved searches'
              : liveMode && monitoringError
              ? 'Saved searches unavailable'
              : 'No Monitored Incidents Saved'
          }
          description="Add a person, channel, or keyword below to start tracking public YouTube content."
        />
      )}

      {liveMode ? (
        <section className="hl-card p-4 space-y-2">
          <h2 className="text-sm font-bold">
            Monitor a New Person / Issue
          </h2>
          <p className="text-xs">
            Run a live search and save its results for monitoring.
          </p>
          <button
            type="button"
            onClick={() => navigate('search')}
            className="hl-btn-primary rounded-lg px-4 py-2 text-xs"
          >
            Open Search &amp; Detect
          </button>
        </section>
      ) : (
      <>
      {/* Monitor a New Person / Issue Form */}
      <section className="hl-card p-4 sm:p-5">
        <form onSubmit={handleAddMonitor} className="space-y-3.5">
          <div className="grid grid-cols-1 lg:grid-cols-12 gap-3 items-center">
            <div className="lg:col-span-4 flex items-center gap-2">
              <PlusSquare className="w-4 h-4 text-[var(--hl-violet-fg)] shrink-0" />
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
                  className="accent-indigo-600"
                />
                From a specific date
              </label>

              <label className="inline-flex items-center gap-2 cursor-pointer text-[var(--hl-text)]">
                <input
                  type="radio"
                  name="dash-monitoring-mode"
                  checked={monitoringMode === 'daily'}
                  onChange={() => setMonitoringMode('daily')}
                  className="accent-indigo-600"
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
            <p className="text-xs text-[var(--hl-danger-fg)] flex items-center gap-1.5" role="alert">
              <AlertTriangle className="w-3.5 h-3.5 shrink-0" />
              {formError}
            </p>
          )}
        </form>
      </section>

      </>
      )}

      {/* Main Content Grid: Latest Detected Content + Recent Alerts & Quick Actions */}
      <div className="grid grid-cols-1 xl:grid-cols-12 gap-5 items-start">
        <section className="xl:col-span-7 hl-card p-5 space-y-3">
          <div className="flex items-center justify-between gap-2">
            <h2 className="text-base font-bold text-[var(--hl-text)]">
              Latest Detected Content
            </h2>
            <button
              type="button"
              onClick={() => navigate('latest-detected')}
              className="inline-flex items-center gap-1 text-xs font-semibold text-[var(--hl-accent-fg)] hover:underline cursor-pointer"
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
                        className="inline-flex items-center gap-1 text-[var(--hl-danger-fg)] hover:underline font-medium"
                      >
                        YouTube
                        <ExternalLink className="w-3 h-3" />
                      </a>
                      <span>•</span>
                      <span>{vid.publishedRelative}</span>
                    </div>
                  </div>
                </div>

                <div className="flex items-center gap-2 shrink-0">
                  <SeverityBadge severity={vid.severity} size="sm" />
                  <button
                    type="button"
                    onClick={() => openEvidenceModalForVideo(vid)}
                    className="inline-flex items-center gap-1.5 rounded-lg border border-[var(--hl-border-strong)] bg-[var(--hl-surface-muted)] hover:bg-[var(--hl-surface-hover)] px-3 py-1.5 text-xs font-semibold text-[var(--hl-text)] cursor-pointer transition-colors"
                  >
                    <FileText className="w-3.5 h-3.5 text-[var(--hl-accent-fg)]" />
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

        <div className="xl:col-span-5 space-y-5">
          {/* Recent Alerts */}
          <section className="hl-card p-5 space-y-3">
            <div className="flex items-center justify-between gap-2">
              <h2 className="text-base font-bold text-[var(--hl-text)]">Recent Alerts</h2>
              <button
                type="button"
                onClick={() => navigate('notifications')}
                className="inline-flex items-center gap-1 text-xs font-semibold text-[var(--hl-accent-fg)] hover:underline cursor-pointer"
              >
                View All
                <ArrowRight className="w-3.5 h-3.5" />
              </button>
            </div>

            <div className="divide-y divide-[var(--hl-border)]">
              {recentAlerts.map((alert) => (
                <button
                  key={alert.id}
                  type="button"
                  onClick={() => navigate(alert.targetRoute)}
                  className="w-full text-left py-3 first:pt-1 last:pb-1 hover:bg-[var(--hl-surface-hover)]/60 rounded-lg px-2 -mx-2 flex items-start justify-between gap-3 cursor-pointer transition-colors"
                >
                  <div className="flex items-start gap-2.5 min-w-0">
                    <AlertTriangle
                      className={`w-4 h-4 shrink-0 mt-0.5 ${
                        alert.severity === 'Severe'
                          ? 'text-[var(--hl-severe-fg)]'
                          : 'text-[var(--hl-moderate-fg)]'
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

          {/* Quick Actions */}
          <section className="hl-card p-5 space-y-3">
            <h2 className="text-base font-bold text-[var(--hl-text)]">Quick Actions</h2>
            <div className="grid grid-cols-1 sm:grid-cols-3 xl:grid-cols-1 gap-2.5">
              <button
                type="button"
                onClick={() => navigate('search')}
                className="text-left rounded-xl border border-[var(--hl-border)] bg-[var(--hl-surface-muted)] hover:border-[var(--hl-accent-border)] hover:bg-[var(--hl-accent-bg)]/50 p-3 flex items-start gap-3 cursor-pointer transition-colors"
              >
                <div className="w-8 h-8 rounded-lg hl-pill-accent flex items-center justify-center shrink-0">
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
                className="text-left rounded-xl border border-[var(--hl-border)] bg-[var(--hl-surface-muted)] hover:border-[var(--hl-violet-border)] hover:bg-[var(--hl-violet-bg)]/50 p-3 flex items-start gap-3 cursor-pointer transition-colors"
              >
                <div className="w-8 h-8 rounded-lg hl-pill-violet flex items-center justify-center shrink-0">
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
                className="text-left rounded-xl border border-[var(--hl-border)] bg-[var(--hl-surface-muted)] hover:border-[var(--hl-accent-border)] hover:bg-[var(--hl-accent-bg)]/50 p-3 flex items-start gap-3 cursor-pointer transition-colors"
              >
                <div className="w-8 h-8 rounded-lg hl-pill-accent flex items-center justify-center shrink-0">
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
