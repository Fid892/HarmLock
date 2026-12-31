import React, { useEffect, useState } from 'react';
import {
  Download,
  Edit3,
  Eye,
  FileCheck2,
  FilePlus2,
  Loader2,
  MoreVertical,
  RefreshCw,
  Trash2,
} from 'lucide-react';
import { ReportViewModal } from '../../components/reports/ReportViewModal';
import { ConfirmDialog } from '../../components/ui/ModalDialog';
import {
  EmptyState,
  ErrorState,
  LoadingSkeleton,
  PageHeader,
  SearchInput,
  Tabs,
} from '../../components/ui/Primitives';
import { useHarmLock } from '../../context/HarmLockContext';
import { isLiveBackendConfigured } from '../../services/apiClient';
import {
  getReport,
  mapBackendReportToUi,
} from '../../services/evidenceReportService';
import type { CybercrimeReport } from '../../types/harmlock';

export const ReportsPage: React.FC = () => {
  const {
    reports,
    reportsLoading,
    reportsError,
    refreshReports,
    reportsFilter,
    setReportsFilter,
    openEvidenceModalForDraft,
    openEvidenceModalForVideo,
    videos,
    deleteReport,
    deleteBackendReport,
    finalizeBackendReport,
    downloadReportAsPdf,
    pushToast,
  } = useHarmLock();

  const isLive = isLiveBackendConfigured();

  useEffect(() => {
    if (isLive) {
      void refreshReports();
    }
  }, [isLive, refreshReports]);

  const [draftQuery, setDraftQuery] = useState('');
  const [generatedQuery, setGeneratedQuery] = useState('');
  const [viewingReport, setViewingReport] = useState<CybercrimeReport | null>(null);
  const [viewLoading, setViewLoading] = useState(false);
  const [viewError, setViewError] = useState<string | null>(null);
  const [deletingReport, setDeletingReport] = useState<CybercrimeReport | null>(null);
  const [deletingBusy, setDeletingBusy] = useState(false);
  const [downloadingId, setDownloadingId] = useState<string | null>(null);
  const [openMenuId, setOpenMenuId] = useState<string | null>(null);

  const drafts = reports.filter(
    (r) =>
      r.status === 'Draft' &&
      (!draftQuery.trim() ||
        r.title.toLowerCase().includes(draftQuery.toLowerCase()) ||
        r.videoTitle.toLowerCase().includes(draftQuery.toLowerCase()))
  );

  const generated = reports.filter(
    (r) =>
      r.status === 'Generated' &&
      (!generatedQuery.trim() ||
        r.title.toLowerCase().includes(generatedQuery.toLowerCase()) ||
        r.videoTitle.toLowerCase().includes(generatedQuery.toLowerCase()))
  );

  const totalDrafts = reports.filter((r) => r.status === 'Draft').length;
  const totalGenerated = reports.filter((r) => r.status === 'Generated').length;

  const showDrafts = reportsFilter === 'all' || reportsFilter === 'drafts';
  const showGenerated = reportsFilter === 'all' || reportsFilter === 'generated';

  const handleViewReport = async (report: CybercrimeReport) => {
    setViewError(null);
    if (report.isLive && report.backendReportId) {
      setViewingReport(null);
      setViewLoading(true);
      try {
        const res = await getReport(report.backendReportId);
        if (!res.ok || !res.data) {
          setViewError(res.error || 'Could not load report details.');
          return;
        }
        setViewingReport(mapBackendReportToUi(res.data));
      } finally {
        setViewLoading(false);
      }
      return;
    }
    setViewingReport(report);
  };

  const handleEditReport = async (report: CybercrimeReport) => {
    if (report.isLive && report.backendReportId) {
      const res = await getReport(report.backendReportId);
      if (!res.ok || !res.data) {
        pushToast({
          variant: 'error',
          title: 'Could not open report',
          description: res.error || 'Failed to load full report details from the backend.',
        });
        return;
      }
      openEvidenceModalForDraft(mapBackendReportToUi(res.data));
      return;
    }
    openEvidenceModalForDraft(report);
  };

  const handleDownloadPdf = async (report: CybercrimeReport) => {
    setDownloadingId(report.id);
    try {
      await downloadReportAsPdf(report);
    } finally {
      setDownloadingId(null);
    }
  };

  const handleFinalize = async (report: CybercrimeReport) => {
    await finalizeBackendReport(report);
  };

  const handleConfirmDelete = async () => {
    if (!deletingReport) return;
    if (deletingReport.isLive && deletingReport.backendReportId) {
      setDeletingBusy(true);
      try {
        const res = await deleteBackendReport(deletingReport);
        if (res.ok) {
          setDeletingReport(null);
        }
      } finally {
        setDeletingBusy(false);
      }
      return;
    }
    deleteReport(deletingReport.id);
    setDeletingReport(null);
  };

  return (
    <div className="space-y-6 hl-animate-in">
      <PageHeader
        title="Reports"
        description="Manage saved report drafts separately from finalized cyberbullying reports."
        actions={
          <div className="flex items-center gap-2">
            {isLive && (
              <button
                type="button"
                disabled={reportsLoading}
                onClick={() => void refreshReports()}
                className="rounded-lg border border-[var(--hl-border-strong)] bg-[var(--hl-surface)] hover:bg-[var(--hl-surface-hover)] px-3 py-2 text-xs font-medium text-[var(--hl-text)] cursor-pointer inline-flex items-center gap-1.5 disabled:opacity-60 disabled:cursor-not-allowed"
              >
                <RefreshCw className={`w-3.5 h-3.5 ${reportsLoading ? 'animate-spin' : ''}`} />
                Refresh
              </button>
            )}
            <button
              type="button"
              onClick={() => openEvidenceModalForVideo(isLive ? undefined : videos[0])}
              className="hl-btn-primary rounded-lg px-3.5 py-2 text-xs font-semibold cursor-pointer inline-flex items-center gap-1.5"
            >
              <FilePlus2 className="w-3.5 h-3.5" />
              New Report
            </button>
          </div>
        }
      />

      {isLive && reportsError && (
        <ErrorState
          title="Could Not Load Reports"
          description={reportsError}
          action={
            <button
              type="button"
              onClick={() => void refreshReports()}
              className="rounded-lg bg-red-600 hover:bg-red-700 px-3.5 py-1.5 text-xs font-semibold text-white cursor-pointer"
            >
              Retry
            </button>
          }
        />
      )}

      <Tabs
        ariaLabel="Reports section filter"
        activeTab={reportsFilter}
        onChange={(id) => setReportsFilter(id as 'all' | 'drafts' | 'generated')}
        tabs={[
          { id: 'all', label: 'All Reports', count: totalDrafts + totalGenerated },
          { id: 'drafts', label: 'Drafts', count: totalDrafts },
          { id: 'generated', label: 'Generated Reports', count: totalGenerated },
        ]}
      />

      {isLive && reportsLoading && reports.length === 0 ? (
        <section className="hl-card p-5">
          <LoadingSkeleton rows={4} />
        </section>
      ) : (
        <>
          {/* DRAFTS SECTION */}
          {showDrafts && (
            <section className="hl-card p-5 space-y-4">
              <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-3">
                <h2 className="text-base font-bold text-[var(--hl-text)]">
                  Drafts{' '}
                  <span className="text-[var(--hl-text-secondary)] font-semibold">
                    ({drafts.length})
                  </span>
                </h2>
                <div className="w-full sm:w-72">
                  <SearchInput
                    value={draftQuery}
                    onChange={setDraftQuery}
                    placeholder="Search draft report..."
                    ariaLabel="Search draft report"
                  />
                </div>
              </div>

              {drafts.length === 0 ? (
                <EmptyState
                  title="No matching draft reports"
                  description="Drafts saved during evidence collection appear here so you can continue editing before generating a final report."
                />
              ) : (
                <div className="hl-table-wrapper">
                  <table className="hl-table">
                    <thead>
                      <tr>
                        <th className="w-14">No.</th>
                        <th>Report Title</th>
                        <th>{isLive ? 'Incident' : 'Related Video'}</th>
                        <th>Last Edited</th>
                        <th className="text-right">Actions</th>
                      </tr>
                    </thead>
                    <tbody>
                      {drafts.map((draft, idx) => (
                        <tr key={draft.id}>
                          <td className="tabular-nums text-[var(--hl-text-secondary)] font-medium">
                            {idx + 1}.
                          </td>
                          <td>
                            <div className="font-semibold text-[var(--hl-text)] max-w-[200px] truncate">
                              {draft.title}
                            </div>
                            <div className="text-[11px] font-mono-code text-[var(--hl-text-muted)]">
                              {draft.reportNumber}
                            </div>
                          </td>
                          <td>
                            <div className="text-xs text-[var(--hl-text)] max-w-[200px] truncate">
                              {draft.videoTitle}
                            </div>
                            <div className="text-[11px] text-[var(--hl-text-secondary)] truncate max-w-[200px]">
                              {draft.isLive ? draft.channelName : `YouTube Video • ${draft.channelName}`}
                            </div>
                          </td>
                          <td className="text-xs text-[var(--hl-text-secondary)] tabular-nums whitespace-nowrap">
                            {draft.lastEditedAt}
                          </td>
                          <td className="whitespace-nowrap">
                            <div className="flex items-center justify-end gap-1.5">
                              <button
                                type="button"
                                onClick={() => void handleEditReport(draft)}
                                className="inline-flex items-center gap-1 rounded-lg hl-pill-accent hover:opacity-90 px-2.5 py-1.5 text-xs font-semibold cursor-pointer"
                              >
                                <Edit3 className="w-3.5 h-3.5" />
                                Edit
                              </button>
                              <button
                                type="button"
                                onClick={() => setDeletingReport(draft)}
                                className="inline-flex items-center gap-1 rounded-lg hl-pill-danger hover:opacity-90 px-2.5 py-1.5 text-xs font-medium cursor-pointer"
                              >
                                <Trash2 className="w-3.5 h-3.5" />
                                Delete
                              </button>
                              <div className="relative">
                                <button
                                  type="button"
                                  aria-label={`More actions for ${draft.title}`}
                                  onClick={() =>
                                    setOpenMenuId((cur) => (cur === draft.id ? null : draft.id))
                                  }
                                  className="rounded-lg p-1.5 text-[var(--hl-text-secondary)] hover:text-[var(--hl-text)] hover:bg-[var(--hl-surface-hover)] cursor-pointer"
                                >
                                  <MoreVertical className="w-4 h-4" />
                                </button>
                                {openMenuId === draft.id && (
                                  <div className="absolute right-0 mt-1 w-44 rounded-xl border border-[var(--hl-border-strong)] bg-[var(--hl-surface-elevated)] shadow-[var(--hl-shadow-md)] z-20 p-1">
                                    <button
                                      type="button"
                                      onClick={() => {
                                        setOpenMenuId(null);
                                        void handleEditReport(draft);
                                      }}
                                      className="w-full text-left rounded-lg px-3 py-1.5 text-xs text-[var(--hl-text)] hover:bg-[var(--hl-surface-hover)] cursor-pointer"
                                    >
                                      Edit Evidence &amp; Summary
                                    </button>
                                    <button
                                      type="button"
                                      onClick={() => {
                                        setOpenMenuId(null);
                                        void handleViewReport(draft);
                                      }}
                                      className="w-full text-left rounded-lg px-3 py-1.5 text-xs text-[var(--hl-text)] hover:bg-[var(--hl-surface-hover)] cursor-pointer"
                                    >
                                      Preview Draft
                                    </button>
                                    {draft.isLive && (
                                      <button
                                        type="button"
                                        onClick={() => {
                                          setOpenMenuId(null);
                                          void handleFinalize(draft);
                                        }}
                                        className="w-full text-left rounded-lg px-3 py-1.5 text-xs text-emerald-400 hover:bg-[var(--hl-surface-hover)] cursor-pointer flex items-center gap-1.5"
                                      >
                                        <FileCheck2 className="w-3.5 h-3.5" />
                                        Finalize Report
                                      </button>
                                    )}
                                    <button
                                      type="button"
                                      onClick={() => {
                                        setOpenMenuId(null);
                                        void handleDownloadPdf(draft);
                                      }}
                                      className="w-full text-left rounded-lg px-3 py-1.5 text-xs text-[var(--hl-text)] hover:bg-[var(--hl-surface-hover)] cursor-pointer"
                                    >
                                      Download Draft PDF
                                    </button>
                                  </div>
                                )}
                              </div>
                            </div>
                          </td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
              )}
            </section>
          )}

          {/* GENERATED REPORTS SECTION */}
          {showGenerated && (
            <section className="hl-card p-5 space-y-4">
              <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-3">
                <h2 className="text-base font-bold text-[var(--hl-text)]">
                  Generated Reports{' '}
                  <span className="text-[var(--hl-text-secondary)] font-semibold">
                    ({generated.length})
                  </span>
                </h2>
                <div className="w-full sm:w-72">
                  <SearchInput
                    value={generatedQuery}
                    onChange={setGeneratedQuery}
                    placeholder="Search generated report..."
                    ariaLabel="Search generated report"
                  />
                </div>
              </div>

              {generated.length === 0 ? (
                <EmptyState
                  title="No matching generated reports"
                  description="Finalize any draft or collect genuine evidence to generate a downloadable PDF report."
                />
              ) : (
                <div className="hl-table-wrapper">
                  <table className="hl-table">
                    <thead>
                      <tr>
                        <th className="w-14">No.</th>
                        <th>Report Title</th>
                        <th>{isLive ? 'Incident' : 'Related Video'}</th>
                        <th>Generated On</th>
                        <th className="text-right">Actions</th>
                      </tr>
                    </thead>
                    <tbody>
                      {generated.map((report, idx) => (
                        <tr key={report.id}>
                          <td className="tabular-nums text-[var(--hl-text-secondary)] font-medium">
                            {idx + 1}.
                          </td>
                          <td>
                            <div className="font-semibold text-[var(--hl-text)] max-w-[200px] truncate">
                              {report.title}
                            </div>
                            <div className="text-[11px] font-mono-code text-[var(--hl-text-muted)]">
                              {report.reportNumber}
                            </div>
                          </td>
                          <td>
                            <div className="text-xs text-[var(--hl-text)] max-w-[200px] truncate">
                              {report.videoTitle}
                            </div>
                            <div className="text-[11px] text-[var(--hl-text-secondary)] truncate max-w-[200px]">
                              {report.isLive ? report.channelName : `YouTube Video • ${report.channelName}`}
                            </div>
                          </td>
                          <td className="text-xs text-[var(--hl-text-secondary)] tabular-nums whitespace-nowrap">
                            {report.generatedAt || report.lastEditedAt}
                          </td>
                          <td className="whitespace-nowrap">
                            <div className="flex items-center justify-end gap-1.5">
                              <button
                                type="button"
                                onClick={() => void handleViewReport(report)}
                                className="inline-flex items-center gap-1 rounded-lg border border-[var(--hl-border-strong)] bg-[var(--hl-surface-muted)] hover:bg-[var(--hl-surface-hover)] px-2.5 py-1.5 text-xs font-medium text-[var(--hl-text)] cursor-pointer"
                              >
                                <Eye className="w-3.5 h-3.5 text-blue-400" />
                                View
                              </button>
                              <button
                                type="button"
                                disabled={downloadingId === report.id}
                                onClick={() => void handleDownloadPdf(report)}
                                className="hl-btn-primary inline-flex items-center gap-1 rounded-lg px-2.5 py-1.5 text-xs font-semibold cursor-pointer disabled:opacity-65 disabled:cursor-not-allowed"
                              >
                                {downloadingId === report.id ? (
                                  <Loader2 className="w-3.5 h-3.5 animate-spin" />
                                ) : (
                                  <Download className="w-3.5 h-3.5" />
                                )}
                                Download PDF
                              </button>
                              {!report.isLive && (
                                <div className="relative">
                                  <button
                                    type="button"
                                    aria-label={`More actions for ${report.title}`}
                                    onClick={() =>
                                      setOpenMenuId((cur) => (cur === report.id ? null : report.id))
                                    }
                                    className="rounded-lg p-1.5 text-[var(--hl-text-secondary)] hover:text-[var(--hl-text)] hover:bg-[var(--hl-surface-hover)] cursor-pointer"
                                  >
                                    <MoreVertical className="w-4 h-4" />
                                  </button>
                                  {openMenuId === report.id && (
                                    <div className="absolute right-0 mt-1 w-40 rounded-xl border border-[var(--hl-border-strong)] bg-[var(--hl-surface-elevated)] shadow-[var(--hl-shadow-md)] z-20 p-1">
                                      <button
                                        type="button"
                                        onClick={() => {
                                          setOpenMenuId(null);
                                          void handleEditReport(report);
                                        }}
                                        className="w-full text-left rounded-lg px-3 py-1.5 text-xs text-[var(--hl-text)] hover:bg-[var(--hl-surface-hover)] cursor-pointer"
                                      >
                                        Edit Report
                                      </button>
                                      <button
                                        type="button"
                                        onClick={() => {
                                          setOpenMenuId(null);
                                          setDeletingReport(report);
                                        }}
                                        className="w-full text-left rounded-lg px-3 py-1.5 text-xs text-[var(--hl-danger-fg)] hover:bg-[var(--hl-danger-bg)] cursor-pointer"
                                      >
                                        Delete Report
                                      </button>
                                    </div>
                                  )}
                                </div>
                              )}
                            </div>
                          </td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
              )}
            </section>
          )}
        </>
      )}

      <ReportViewModal
        report={viewingReport}
        loading={viewLoading}
        error={viewError}
        onClose={() => {
          setViewingReport(null);
          setViewError(null);
        }}
      />

      <ConfirmDialog
        open={Boolean(deletingReport)}
        onCancel={() => {
          if (!deletingBusy) setDeletingReport(null);
        }}
        onConfirm={() => void handleConfirmDelete()}
        title={deletingReport?.status === 'Generated' ? 'Delete Generated Report?' : 'Delete Draft Report?'}
        description={`Are you sure you want to delete "${deletingReport?.title}"? This action cannot be undone.`}
        confirmLabel={deletingBusy ? 'Deleting…' : 'Delete Report'}
        destructive
      />
    </div>
  );
};
