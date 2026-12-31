import React, { useState } from 'react';
import {
  AlertTriangle,
  Clock,
  Download,
  ExternalLink,
  FileCheck2,
  Loader2,
  Lock,
  ShieldCheck,
} from 'lucide-react';
import { useHarmLock } from '../../context/HarmLockContext';
import type { CybercrimeReport } from '../../types/harmlock';
import { SeverityBadge, StatusBadge } from '../ui/Badges';
import { ModalDialog } from '../ui/ModalDialog';

interface ReportViewModalProps {
  report: CybercrimeReport | null;
  onClose: () => void;
  loading?: boolean;
  error?: string | null;
}

export const ReportViewModal: React.FC<ReportViewModalProps> = ({
  report,
  onClose,
  loading = false,
  error = null,
}) => {
  const { finalizeBackendReport, downloadReportAsPdf } = useHarmLock();
  const [activeReport, setActiveReport] = useState<CybercrimeReport | null>(report);
  const [downloadingPdf, setDownloadingPdf] = useState(false);
  const [finalizing, setFinalizing] = useState(false);
  const [pdfError, setPdfError] = useState<string | null>(null);

  React.useEffect(() => {
    setActiveReport(report);
    setPdfError(null);
  }, [report]);

  const current = activeReport || report;

  const handleFinalize = async () => {
    if (!current) return;
    setPdfError(null);
    setFinalizing(true);
    try {
      const res = await finalizeBackendReport(current);
      if (res.ok && res.report) {
        setActiveReport(res.report);
      } else if (res.error) {
        setPdfError(res.error);
      }
    } finally {
      setFinalizing(false);
    }
  };

  const handleDownloadPdf = async () => {
    if (!current) return;
    setPdfError(null);
    setDownloadingPdf(true);
    try {
      const res = await downloadReportAsPdf(current);
      if (!res.ok) {
        setPdfError(res.error || 'Could not download report PDF. Saved report remains intact.');
      }
    } finally {
      setDownloadingPdf(false);
    }
  };

  return (
    <ModalDialog
      open={Boolean(current) || loading || Boolean(error)}
      onClose={() => {
        setPdfError(null);
        onClose();
      }}
      wide
      title={current ? `${current.reportNumber} — ${current.title}` : 'Report Details'}
      subtitle={
        current
          ? `${current.status === 'Generated' ? 'Generated' : 'Last updated'} on ${
              current.generatedAt || current.lastEditedAt
            }`
          : undefined
      }
      footer={
        current && (
          <div className="w-full flex flex-wrap items-center justify-between gap-2">
            <button
              type="button"
              onClick={() => {
                setPdfError(null);
                onClose();
              }}
              className="rounded-lg border border-[var(--hl-border-strong)] px-4 py-2 text-xs font-medium text-[var(--hl-text)] hover:bg-[var(--hl-surface-hover)] cursor-pointer"
            >
              Close
            </button>
            <div className="flex flex-wrap items-center gap-2">
              {current.status === 'Draft' && (
                <button
                  type="button"
                  disabled={finalizing || loading}
                  onClick={() => void handleFinalize()}
                  className="inline-flex items-center gap-1.5 rounded-lg border border-[var(--hl-border-strong)] bg-[var(--hl-surface)] hover:bg-[var(--hl-surface-hover)] px-3.5 py-2 text-xs font-semibold text-[var(--hl-text)] cursor-pointer disabled:opacity-65"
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
                disabled={downloadingPdf || loading}
                onClick={() => void handleDownloadPdf()}
                className="hl-btn-primary rounded-lg px-4 py-2 text-xs font-semibold cursor-pointer inline-flex items-center gap-1.5 disabled:opacity-65 disabled:cursor-not-allowed"
              >
                {downloadingPdf ? (
                  <>
                    <Loader2 className="w-3.5 h-3.5 animate-spin" />
                    Downloading…
                  </>
                ) : (
                  <>
                    <Download className="w-3.5 h-3.5" />
                    Download PDF
                  </>
                )}
              </button>
            </div>
          </div>
        )
      }
    >
      {loading && (
        <div className="py-8 flex items-center justify-center gap-2.5 text-xs text-[var(--hl-text-secondary)]">
          <Loader2 className="w-4 h-4 animate-spin text-[var(--hl-accent-fg)]" />
          Loading report details from backend…
        </div>
      )}

      {!loading && error && (
        <div
          role="alert"
          className="rounded-xl border border-[var(--hl-danger-border)] bg-[var(--hl-danger-bg)] p-4 flex items-start gap-2.5 text-xs text-[var(--hl-danger-fg)]"
        >
          <AlertTriangle className="w-4 h-4 shrink-0 mt-0.5" />
          <span>{error}</span>
        </div>
      )}

      {!loading && !error && current && (
        <div className="space-y-4 text-xs">
          {pdfError && (
            <div
              role="alert"
              className="rounded-lg border border-[var(--hl-danger-border)] bg-[var(--hl-danger-bg)] px-3 py-2 text-xs text-[var(--hl-danger-fg)] flex items-start gap-2"
            >
              <AlertTriangle className="w-4 h-4 shrink-0 mt-0.5" />
              <span>{pdfError}</span>
            </div>
          )}

          <div className="flex flex-wrap items-center gap-2">
            <StatusBadge status={current.status} />
            {(!current.isLive || current.hasMlSeverity) && (
              <SeverityBadge severity={current.highestSeverity} />
            )}
            {current.isLive && (
              <span className="inline-flex items-center gap-1 rounded-full hl-pill-success px-2.5 py-0.5 text-[11px] font-semibold">
                <ShieldCheck className="w-3 h-3" />
                Live Backend Record
              </span>
            )}
            {current.status === 'Generated' && current.isLive && (
              <span className="inline-flex items-center gap-1 rounded-full hl-pill-accent px-2.5 py-0.5 text-[11px] font-semibold">
                <Lock className="w-3 h-3" />
                Finalized &amp; Locked
              </span>
            )}
            {current.severityCounts && Object.keys(current.severityCounts).length > 0 && (
              <span className="text-[11px] text-[var(--hl-text-secondary)] tabular-nums">
                {(['Severe', 'Moderate', 'Low', 'Neither'] as const)
                  .filter((lbl) => (current.severityCounts?.[lbl] || 0) > 0)
                  .map((lbl) => `${lbl}: ${current.severityCounts?.[lbl]}`)
                  .join(' • ')}
              </span>
            )}
          </div>

          {current.missingFields && current.missingFields.length > 0 && (
            <div className="rounded-xl hl-pill-warning p-3 space-y-1">
              <div className="font-semibold flex items-center gap-1.5">
                <AlertTriangle className="w-3.5 h-3.5 shrink-0" />
                Missing Source Information (Not Fabricated)
              </div>
              <div className="text-[11px] break-words">
                {current.missingFields.join(', ')}
              </div>
            </div>
          )}

          <div className="rounded-xl border border-[var(--hl-border)] bg-[var(--hl-surface-muted)] p-4 space-y-1.5">
            <div>
              <span className="text-[var(--hl-text-secondary)]">Related Video:</span>{' '}
              <strong className="text-[var(--hl-text)]">{current.videoTitle}</strong>
            </div>
            <div className="flex flex-wrap items-center gap-x-2 gap-y-1">
              {current.backendVideoId && (
                <span>
                  <span className="text-[var(--hl-text-secondary)]">Video ID:</span>{' '}
                  <span className="font-mono-code text-[var(--hl-text)]">
                    {current.backendVideoId}
                  </span>
                </span>
              )}
              <span>
                <span className="text-[var(--hl-text-secondary)]">Channel:</span>{' '}
                <span className="text-[var(--hl-text)]">{current.channelName}</span>
              </span>
              <span>•</span>
              <span>
                <span className="text-[var(--hl-text-secondary)]">Recorded:</span>{' '}
                <span className="text-[var(--hl-text)]">{current.videoPublishedAt}</span>
              </span>
            </div>
            {current.videoUrl && (
              <a
                href={current.videoUrl}
                target="_blank"
                rel="noopener noreferrer"
                className="inline-flex items-center gap-1 text-[var(--hl-accent-fg)] hover:underline break-all"
              >
                {current.videoUrl}
                <ExternalLink className="w-3 h-3 shrink-0" />
              </a>
            )}
          </div>

          <div>
            <h3 className="text-[11px] font-semibold uppercase tracking-wider text-[var(--hl-text-secondary)] mb-1">
              Incident Summary
            </h3>
            <p className="text-[var(--hl-text)] leading-relaxed">
              {current.incidentSummary || 'No summary provided.'}
            </p>
          </div>

          {current.userRemarks && (
            <div>
              <h3 className="text-[11px] font-semibold uppercase tracking-wider text-[var(--hl-text-secondary)] mb-1">
                User Remarks
              </h3>
              <p className="text-[var(--hl-text)] leading-relaxed">{current.userRemarks}</p>
            </div>
          )}

          <div className="space-y-2.5">
            <h3 className="text-[11px] font-semibold uppercase tracking-wider text-[var(--hl-text-secondary)] flex items-center gap-1.5">
              <Clock className="w-3.5 h-3.5 text-[var(--hl-accent-fg)]" />
              Evidence Timeline — Chronological &amp; Immutable ({current.selectedComments.length})
            </h3>
            {current.selectedComments.length === 0 ? (
              <p className="text-xs text-[var(--hl-text-muted)]">
                No evidence items attached to this report yet.
              </p>
            ) : (
              <div className="space-y-2.5 border-l-2 border-[var(--hl-border-strong)] pl-3.5 ml-1.5">
                {current.selectedComments.map((item, idx) => (
                  <div
                    key={`${item.backendEvidenceId ?? item.commentId}`}
                    className="rounded-xl border border-[var(--hl-border)] bg-[var(--hl-surface-muted)] p-3 space-y-1.5 relative"
                  >
                    <div className="flex flex-wrap items-center justify-between gap-2">
                      <span className="font-semibold text-[var(--hl-text)]">
                        <span className="text-[var(--hl-accent-fg)] mr-1.5">#{idx + 1}</span>
                        <span className="font-mono-code text-[11px] text-[var(--hl-text-muted)] mr-1.5">
                          {item.commentId}
                        </span>
                        {item.authorName}
                        {item.authorHandle && item.authorHandle !== item.authorName
                          ? ` (${item.authorHandle})`
                          : ''}
                      </span>
                      <div className="flex items-center gap-1.5">
                        {item.confidenceScore !== undefined && (
                          <span className="rounded-full hl-pill-accent px-2 py-0.5 text-[10px] font-semibold tabular-nums">
                            ML Confidence: {item.confidenceScore.toFixed(1)}%
                            {!current.isLive ? ' (Demo)' : ''}
                          </span>
                        )}
                        {(!current.isLive || item.mlSeverity) && (
                          <SeverityBadge severity={item.mlSeverity || item.severity} size="sm" />
                        )}
                      </div>
                    </div>

                    <div className="flex flex-wrap items-center gap-x-3 gap-y-0.5 text-[11px] text-[var(--hl-text-secondary)]">
                      {item.commentPublishedAt && <span>Published: {item.commentPublishedAt}</span>}
                      {item.capturedAt && <span>Captured: {item.capturedAt}</span>}
                      {!item.commentPublishedAt && !item.capturedAt && (
                        <span>Date: {item.publishedAt}</span>
                      )}
                      {item.commentUrl && (
                        <a
                          href={item.commentUrl}
                          target="_blank"
                          rel="noopener noreferrer"
                          className="inline-flex items-center gap-1 text-[var(--hl-accent-fg)] hover:underline"
                        >
                          Source
                          <ExternalLink className="w-2.5 h-2.5" />
                        </a>
                      )}
                    </div>

                    <p className="text-[var(--hl-text)] leading-relaxed">
                      &ldquo;{item.commentText}&rdquo;
                    </p>

                    {item.classification && (
                      <p className="text-[11px] text-[var(--hl-accent-fg)]">
                        {current.isLive ? 'Classification:' : 'AI Prediction (not verified fact):'}{' '}
                        {item.classification}
                      </p>
                    )}
                    {item.explanation && (
                      <p className="text-[11px] text-[var(--hl-text-muted)]">
                        Explanation: {item.explanation}
                      </p>
                    )}
                    {item.sha256Hash && (
                      <p className="text-[10px] font-mono-code text-[var(--hl-text-secondary)] break-all">
                        SHA-256: {item.sha256Hash}
                      </p>
                    )}
                    {(item.moderationState ||
                      (item.moderationHistoryNotes && item.moderationHistoryNotes.length > 0)) && (
                      <div className="mt-1.5 pt-1.5 border-t border-[var(--hl-border)]/60 text-[11px] text-[var(--hl-text-secondary)] space-y-0.5">
                        <div>
                          <strong>Moderation Status (Demo):</strong>{' '}
                          {item.moderationState || 'Recorded'}
                          {item.actionTimestamp ? ` • ${item.actionTimestamp}` : ''}
                        </div>
                        {item.moderationHistoryNotes?.map((note, nIdx) => (
                          <div key={nIdx} className="text-[var(--hl-text-muted)]">
                            • {note}
                          </div>
                        ))}
                      </div>
                    )}
                  </div>
                ))}
              </div>
            )}
          </div>
        </div>
      )}
    </ModalDialog>
  );
};
