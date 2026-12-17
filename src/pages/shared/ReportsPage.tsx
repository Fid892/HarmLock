import React, { useState } from 'react';
import {
  Download,
  Edit3,
  Eye,
  FilePlus2,
  MoreVertical,
  Trash2,
} from 'lucide-react';
import { ReportViewModal } from '../../components/reports/ReportViewModal';
import { ConfirmDialog } from '../../components/ui/ModalDialog';
import { EmptyState, PageHeader, SearchInput, Tabs } from '../../components/ui/Primitives';
import { useHarmLock } from '../../context/HarmLockContext';
import type { CybercrimeReport } from '../../types/harmlock';
import { downloadCybercrimeReportPdf } from '../../utils/pdfExport';

export const ReportsPage: React.FC = () => {
  const {
    reports,
    reportsFilter,
    setReportsFilter,
    openEvidenceModalForDraft,
    openEvidenceModalForVideo,
    videos,
    deleteReport,
  } = useHarmLock();

  const [draftQuery, setDraftQuery] = useState('');
  const [generatedQuery, setGeneratedQuery] = useState('');
  const [viewingReport, setViewingReport] = useState<CybercrimeReport | null>(null);
  const [deletingDraft, setDeletingDraft] = useState<CybercrimeReport | null>(null);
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

  return (
    <div className="space-y-6 hl-animate-in">
      <PageHeader
        title="Reports"
        description="Manage saved report drafts separately from finalized cyberbullying reports."
        actions={
          <button
            type="button"
            onClick={() => openEvidenceModalForVideo(videos[0])}
            className="hl-btn-primary rounded-lg px-3.5 py-2 text-xs font-semibold cursor-pointer inline-flex items-center gap-1.5"
          >
            <FilePlus2 className="w-3.5 h-3.5" />
            New Report
          </button>
        }
      />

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

      {/* DRAFTS SECTION (Matches Sketch 3) */}
      {showDrafts && (
        <section className="hl-card p-5 space-y-4">
          <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-3">
            <h2 className="text-base font-bold text-[var(--hl-text)]">
              Drafts <span className="text-[var(--hl-text-secondary)] font-semibold">({drafts.length})</span>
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
                    <th>Related Video</th>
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
                        <div className="font-semibold text-[var(--hl-text)] max-w-[200px] truncate">{draft.title}</div>
                        <div className="text-[11px] font-mono-code text-[var(--hl-text-muted)]">
                          {draft.reportNumber}
                        </div>
                      </td>
                      <td>
                        <div className="text-xs text-[var(--hl-text)] max-w-[200px] truncate">
                          {draft.videoTitle}
                        </div>
                        <div className="text-[11px] text-[var(--hl-text-secondary)] truncate max-w-[200px]">
                          YouTube Video • {draft.channelName}
                        </div>
                      </td>
                      <td className="text-xs text-[var(--hl-text-secondary)] tabular-nums whitespace-nowrap">
                        {draft.lastEditedAt}
                      </td>
                      <td className="whitespace-nowrap">
                        <div className="flex items-center justify-end gap-1.5">
                          <button
                            type="button"
                            onClick={() => openEvidenceModalForDraft(draft)}
                            className="inline-flex items-center gap-1 rounded-lg border border-blue-500/35 bg-blue-500/12 hover:bg-blue-500/20 px-2.5 py-1.5 text-xs font-semibold text-blue-200 cursor-pointer"
                          >
                            <Edit3 className="w-3.5 h-3.5" />
                            Edit
                          </button>
                          <button
                            type="button"
                            onClick={() => setDeletingDraft(draft)}
                            className="inline-flex items-center gap-1 rounded-lg border border-red-500/30 hover:bg-red-500/15 px-2.5 py-1.5 text-xs font-medium text-red-300 cursor-pointer"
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
                                    openEvidenceModalForDraft(draft);
                                  }}
                                  className="w-full text-left rounded-lg px-3 py-1.5 text-xs text-[var(--hl-text)] hover:bg-[var(--hl-surface-hover)] cursor-pointer"
                                >
                                  Edit Evidence & Summary
                                </button>
                                <button
                                  type="button"
                                  onClick={() => {
                                    setOpenMenuId(null);
                                    setViewingReport(draft);
                                  }}
                                  className="w-full text-left rounded-lg px-3 py-1.5 text-xs text-[var(--hl-text)] hover:bg-[var(--hl-surface-hover)] cursor-pointer"
                                >
                                  Preview Draft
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

      {/* GENERATED REPORTS SECTION (Matches Sketch 3) */}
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
              description="Finalize any draft or collect evidence on a flagged video to generate a downloadable PDF report."
            />
          ) : (
            <div className="hl-table-wrapper">
              <table className="hl-table">
                <thead>
                  <tr>
                    <th className="w-14">No.</th>
                    <th>Report Title</th>
                    <th>Related Video</th>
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
                        <div className="font-semibold text-[var(--hl-text)] max-w-[200px] truncate">{report.title}</div>
                        <div className="text-[11px] font-mono-code text-[var(--hl-text-muted)]">
                          {report.reportNumber}
                        </div>
                      </td>
                      <td>
                        <div className="text-xs text-[var(--hl-text)] max-w-[200px] truncate">
                          {report.videoTitle}
                        </div>
                        <div className="text-[11px] text-[var(--hl-text-secondary)] truncate max-w-[200px]">
                          YouTube Video • {report.channelName}
                        </div>
                      </td>
                      <td className="text-xs text-[var(--hl-text-secondary)] tabular-nums whitespace-nowrap">
                        {report.generatedAt || report.lastEditedAt}
                      </td>
                      <td className="whitespace-nowrap">
                        <div className="flex items-center justify-end gap-1.5">
                          <button
                            type="button"
                            onClick={() => setViewingReport(report)}
                            className="inline-flex items-center gap-1 rounded-lg border border-[var(--hl-border-strong)] bg-[var(--hl-surface-muted)] hover:bg-[var(--hl-surface-hover)] px-2.5 py-1.5 text-xs font-medium text-[var(--hl-text)] cursor-pointer"
                          >
                            <Eye className="w-3.5 h-3.5 text-blue-400" />
                            View
                          </button>
                          <button
                            type="button"
                            onClick={() => downloadCybercrimeReportPdf(report)}
                            className="hl-btn-primary inline-flex items-center gap-1 rounded-lg px-2.5 py-1.5 text-xs font-semibold cursor-pointer"
                          >
                            <Download className="w-3.5 h-3.5" />
                            Download PDF
                          </button>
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

      <ReportViewModal report={viewingReport} onClose={() => setViewingReport(null)} />

      <ConfirmDialog
        open={Boolean(deletingDraft)}
        onCancel={() => setDeletingDraft(null)}
        onConfirm={() => {
          if (deletingDraft) {
            deleteReport(deletingDraft.id);
            setDeletingDraft(null);
          }
        }}
        title="Delete Draft Report?"
        description={`Are you sure you want to delete "${deletingDraft?.title}"? This action cannot be undone.`}
        confirmLabel="Delete Draft"
        destructive
      />
    </div>
  );
};
