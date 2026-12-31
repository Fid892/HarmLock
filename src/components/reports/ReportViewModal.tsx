import React, { useEffect, useState } from 'react';
import {
  AlertTriangle,
  Download,
  ExternalLink,
  FileCheck2,
  Fingerprint,
  Loader2,
  Lock,
} from 'lucide-react';
import { useHarmLock } from '../../context/HarmLockContext';
import { formatIsoTimestamp } from '../../services/evidenceReportApi';
import type { CybercrimeReport } from '../../types/harmlock';
import { SeverityBadge, StatusBadge } from '../ui/Badges';
import { ModalDialog } from '../ui/ModalDialog';

interface ReportViewModalProps {
  report: CybercrimeReport | null;
  onClose: () => void;
}

export const ReportViewModal: React.FC<ReportViewModalProps> = ({ report, onClose }) => {
  const {
    isLiveBackend,
    fetchReportDetails,
    finalizeReportById,
    downloadReportAsPdf,
  } = useHarmLock();

  const [detailedReport, setDetailedReport] = useState<CybercrimeReport | null>(report);
  const [loadingDetails, setLoadingDetails] = useState(false);
  const [downloadingPdf, setDownloadingPdf] = useState(false);
  const [finalizing, setFinalizing] = useState(false);
  const [actionError, setActionError] = useState<string | null>(null);

  useEffect(() => {
    setDetailedReport(report);
    setActionError(null);

    if (!report || !isLiveBackend || !report.backendReportId) {
      setLoadingDetails(false);
      return;
    }

    let cancelled = false;
    setLoadingDetails(true);
    void fetchReportDetails(report)
      .then((fresh) => {
        if (!cancelled) setDetailedReport(fresh);
      })
      .catch((err) => {
        if (!cancelled) {
          setActionError(
            err instanceof Error ? err.message : 'Could not refresh report details.'
          );
        }
      })
      .finally(() => {
        if (!cancelled) setLoadingDetails(false);
      });

    return () => {
      cancelled = true;
    };
  }, [fetchReportDetails, isLiveBackend, report]);

  const active = detailedReport || report;

  const handleDownload = async () => {
    if (!active) return;
    setActionError(null);
    setDownloadingPdf(true);
    try {
      const ok = await downloadReportAsPdf(active);
      if (!ok) {
        setActionError('PDF export failed. Your saved report remains intact—please retry.');
      }
    } finally {
      setDownloadingPdf(false);
    }
  };

  const handleFinalize = async () => {
    if (!active) return;
    setActionError(null);
    setFinalizing(true);
    try {
      const updated = await finalizeReportById(active);
      setDetailedReport(updated);
    } catch (err) {
      setActionError(err instanceof Error ? err.message : 'Could not finalize draft.');
    } finally {
      setFinalizing(false);
    }
  };

  return (
    <ModalDialog
      open={Boolean(active)}
      onClose={onClose}
      wide
      title={active ? `${active.reportNumber} — ${active.title}` : 'Report Details'}
      subtitle={
        active
          ? active.generatedAt
            ? `Generated on ${active.generatedAt}`
            : `Last edited on ${active.lastEditedAt}`
          : undefined
      }
      footer={
        active && (
          <div className="w-full flex flex-wrap items-center justify-between gap-2">
            <button
              type="button"
              onClick={onClose}
              className="rounded-lg border border-[var(--hl-border-strong)] px-4 py-2 text-xs font-medium text-[var(--hl-text)] hover:bg-[var(--hl-surface-hover)] cursor-pointer"
            >
              Close
            </button>
            <div className="flex flex-wrap items-center gap-2">
              {active.status === 'Draft' && (
                <button
                  type="button"
                  disabled={finalizing}
                  onClick={() => void handleFinalize()}
                  className="inline-flex items-center gap-1.5 rounded-lg border border-[var(--hl-border-strong)] bg-[var(--hl-surface)] hover:bg-[var(--hl-surface-hover)] px-3.5 py-2 text-xs font-semibold text-[var(--hl-text)] cursor-pointer disabled:opacity-60"
                >
                  {finalizing ? (
                    <Loader2 className="w-3.5 h-3.5 animate-spin" />
                  ) : (
                    <FileCheck2 className="w-3.5 h-3.5 text-emerald-400" />
                  )}
                  Finalize Report
                </button>
              )}
              <button
                type="button"
                disabled={downloadingPdf}
                onClick={() => void handleDownload()}
                className="hl-btn-primary rounded-lg px-4 py-2 text-xs font-semibold cursor-pointer inline-flex items-center gap-1.5 disabled:opacity-60"
              >
                {downloadingPdf ? (
                  <Loader2 className="w-3.5 h-3.5 animate-spin" />
                ) : (
                  <Download className="w-3.5 h-3.5" />
                )}
                {downloadingPdf ? 'Generating PDF…' : 'Download PDF'}
              </button>
            </div>
          </div>
        )
      }
    >
      {active && (
        <div className="space-y-4 text-xs">
          <div className="flex flex-wrap items-center gap-2">
            <StatusBadge status={active.status} />
            <SeverityBadge severity={active.highestSeverity} />
            {active.backendReportId ? (
              <span className="inline-flex items-center gap-1 rounded-full hl-pill-success px-2.5 py-0.5 text-[11px] font-semibold">
                <Lock className="w-3 h-3" />
                PostgreSQL Verified (#{active.backendReportId})
              </span>
            ) : (
              <span className="rounded-full hl-pill-warning px-2.5 py-0.5 text-[11px] font-semibold">
                Demo Mode Record
              </span>
            )}
            {loadingDetails && (
              <span className="inline-flex items-center gap-1 text-[11px] text-[var(--hl-text-secondary)]">
                <Loader2 className="w-3 h-3 animate-spin" />
                Syncing latest from backend…
              </span>
            )}
          </div>

          {actionError && (
            <div className="rounded-xl hl-pill-danger p-3 flex items-start gap-2">
              <AlertTriangle className="w-4 h-4 shrink-0 mt-0.5" />
              <span>{actionError}</span>
            </div>
          )}

          <div className="rounded-xl border border-[var(--hl-border)] bg-[var(--hl-surface-muted)] p-4 space-y-1.5">
            <div>
              <span className="text-[var(--hl-text-secondary)]">Related Video:</span>{' '}
              <strong className="text-[var(--hl-text)]">
                {active.videoTitle || 'Not available'}
              </strong>
            </div>
            <div>
              <span className="text-[var(--hl-text-secondary)]">Channel:</span>{' '}
              <span className="text-[var(--hl-text)]">
                {active.channelName || 'Not available'}
              </span>{' '}
              • Published:{' '}
              <span className="text-[var(--hl-text)]">
                {active.videoPublishedAt || 'Not available'}
              </span>
            </div>
            {active.videoUrl && (
              <a
                href={active.videoUrl}
                target="_blank"
                rel="noopener noreferrer"
                className="inline-flex items-center gap-1 text-[var(--hl-accent-fg)] hover:underline break-all"
              >
                {active.videoUrl}
                <ExternalLink className="w-3 h-3 shrink-0" />
              </a>
            )}
          </div>

          <div>
            <h3 className="text-[11px] font-semibold uppercase tracking-wider text-[var(--hl-text-secondary)] mb-1">
              Incident Summary
            </h3>
            <p className="text-[var(--hl-text)] leading-relaxed">
              {active.incidentSummary || 'No summary provided.'}
            </p>
          </div>

          {active.userRemarks && (
            <div>
              <h3 className="text-[11px] font-semibold uppercase tracking-wider text-[var(--hl-text-secondary)] mb-1">
                User Remarks
              </h3>
              <p className="text-[var(--hl-text)] leading-relaxed">{active.userRemarks}</p>
            </div>
          )}

          {active.missingFields && active.missingFields.length > 0 && (
            <div className="rounded-xl hl-pill-warning p-3 space-y-1">
              <div className="font-semibold flex items-center gap-1.5">
                <AlertTriangle className="w-3.5 h-3.5 shrink-0" />
                Missing Source Information (Not Fabricated)
              </div>
              <div className="text-[11px] break-words">
                {active.missingFields.join(', ')}
              </div>
            </div>
          )}

          <div className="space-y-2">
            <h3 className="text-[11px] font-semibold uppercase tracking-wider text-[var(--hl-text-secondary)] flex items-center gap-1.5">
              <Lock className="w-3.5 h-3.5 text-[var(--hl-accent-fg)]" />
              Immutable Preserved Evidence ({active.selectedComments.length})
            </h3>
            {active.selectedComments.map((item, idx) => (
              <div
                key={`${item.commentId}-${idx}`}
                className="rounded-xl border border-[var(--hl-border)] bg-[var(--hl-surface-muted)] p-3 space-y-1.5"
              >
                <div className="flex flex-wrap items-center justify-between gap-2">
                  <span className="font-semibold text-[var(--hl-text)]">
                    <span className="font-mono-code text-[11px] text-[var(--hl-text-muted)] mr-1.5">
                      {item.backendEvidenceId ? `EV-${item.backendEvidenceId}` : item.commentId}
                    </span>
                    {item.authorName} ({item.authorHandle}) • {item.publishedAt}
                  </span>
                  <div className="flex items-center gap-1.5">
                    {item.confidenceScore !== undefined && (
                      <span className="rounded-full hl-pill-accent px-2 py-0.5 text-[10px] font-semibold tabular-nums">
                        AI Confidence: {item.confidenceScore}%{item.isDemo !== false ? ' (Demo)' : ''}
                      </span>
                    )}
                    <SeverityBadge severity={item.severity} size="sm" />
                  </div>
                </div>
                <p className="text-[var(--hl-text)]">&ldquo;{item.commentText}&rdquo;</p>
                <p className="text-[11px] text-[var(--hl-accent-fg)]">
                  AI Prediction (not verified fact): {item.classification}
                </p>
                {item.explanation && (
                  <p className="text-[11px] text-[var(--hl-text-muted)]">
                    Detection Reason: {item.explanation}
                  </p>
                )}
                {(item.capturedAt || item.sha256Hash) && (
                  <div className="mt-1.5 pt-1.5 border-t border-[var(--hl-border)]/60 text-[11px] text-[var(--hl-text-secondary)] space-y-0.5">
                    {item.capturedAt && (
                      <div>
                        <strong>Captured At:</strong> {formatIsoTimestamp(item.capturedAt)}
                      </div>
                    )}
                    {item.sha256Hash && (
                      <div className="flex items-start gap-1 font-mono-code text-[10px] break-all">
                        <Fingerprint className="w-3.5 h-3.5 shrink-0 mt-0.5 text-[var(--hl-accent-fg)]" />
                        <span>SHA-256: {item.sha256Hash}</span>
                      </div>
                    )}
                  </div>
                )}
                {(item.moderationState || (item.moderationHistoryNotes && item.moderationHistoryNotes.length > 0)) && (
                  <div className="mt-1.5 pt-1.5 border-t border-[var(--hl-border)]/60 text-[11px] text-[var(--hl-text-secondary)] space-y-0.5">
                    <div>
                      <strong>Moderation Status:</strong> {item.moderationState || 'Recorded'}
                      {item.actionTimestamp ? ` • ${item.actionTimestamp}` : ''}
                    </div>
                    {item.moderationHistoryNotes?.map((note, noteIdx) => (
                      <div key={noteIdx} className="text-[var(--hl-text-muted)]">
                        • {note}
                      </div>
                    ))}
                  </div>
                )}
              </div>
            ))}
          </div>
        </div>
      )}
    </ModalDialog>
  );
};
