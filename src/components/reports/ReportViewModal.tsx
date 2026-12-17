import React from 'react';
import { Download, ExternalLink } from 'lucide-react';
import type { CybercrimeReport } from '../../types/harmlock';
import { downloadCybercrimeReportPdf } from '../../utils/pdfExport';
import { SeverityBadge, StatusBadge } from '../ui/Badges';
import { ModalDialog } from '../ui/ModalDialog';

interface ReportViewModalProps {
  report: CybercrimeReport | null;
  onClose: () => void;
}

export const ReportViewModal: React.FC<ReportViewModalProps> = ({ report, onClose }) => {
  return (
    <ModalDialog
      open={Boolean(report)}
      onClose={onClose}
      wide
      title={report ? `${report.reportNumber} — ${report.title}` : 'Report Details'}
      subtitle={report ? `Generated on ${report.generatedAt || report.lastEditedAt}` : undefined}
      footer={
        report && (
          <>
            <button
              type="button"
              onClick={onClose}
              className="rounded-lg border border-[var(--hl-border-strong)] px-4 py-2 text-xs font-medium text-[var(--hl-text)] hover:bg-[var(--hl-surface-hover)] cursor-pointer"
            >
              Close
            </button>
            <button
              type="button"
              onClick={() => downloadCybercrimeReportPdf(report)}
              className="hl-btn-primary rounded-lg px-4 py-2 text-xs font-semibold cursor-pointer inline-flex items-center gap-1.5"
            >
              <Download className="w-3.5 h-3.5" />
              Download PDF
            </button>
          </>
        )
      }
    >
      {report && (
        <div className="space-y-4 text-xs">
          <div className="flex flex-wrap items-center gap-2">
            <StatusBadge status={report.status} />
            <SeverityBadge severity={report.highestSeverity} />
          </div>

          <div className="rounded-xl border border-[var(--hl-border)] bg-[var(--hl-surface-muted)] p-4 space-y-1.5">
            <div>
              <span className="text-[var(--hl-text-secondary)]">Related Video:</span>{' '}
              <strong className="text-[var(--hl-text)]">{report.videoTitle}</strong>
            </div>
            <div>
              <span className="text-[var(--hl-text-secondary)]">Channel:</span>{' '}
              <span className="text-[var(--hl-text)]">{report.channelName}</span> • Published:{' '}
              <span className="text-[var(--hl-text)]">{report.videoPublishedAt}</span>
            </div>
            {report.videoUrl && (
              <a
                href={report.videoUrl}
                target="_blank"
                rel="noopener noreferrer"
                className="inline-flex items-center gap-1 text-blue-400 hover:text-blue-300"
              >
                {report.videoUrl}
                <ExternalLink className="w-3 h-3" />
              </a>
            )}
          </div>

          <div>
            <h3 className="text-[11px] font-semibold uppercase tracking-wider text-[var(--hl-text-secondary)] mb-1">
              Incident Summary
            </h3>
            <p className="text-[var(--hl-text)] leading-relaxed">{report.incidentSummary}</p>
          </div>

          {report.userRemarks && (
            <div>
              <h3 className="text-[11px] font-semibold uppercase tracking-wider text-[var(--hl-text-secondary)] mb-1">
                User Remarks
              </h3>
              <p className="text-[var(--hl-text)] leading-relaxed">{report.userRemarks}</p>
            </div>
          )}

          <div className="space-y-2">
            <h3 className="text-[11px] font-semibold uppercase tracking-wider text-[var(--hl-text-secondary)]">
              Preserved Harmful Comments ({report.selectedComments.length})
            </h3>
            {report.selectedComments.map((item) => (
              <div
                key={item.commentId}
                className="rounded-xl border border-[var(--hl-border)] bg-[var(--hl-surface-muted)] p-3 space-y-1"
              >
                <div className="flex flex-wrap items-center justify-between gap-2">
                  <span className="font-semibold text-[var(--hl-text)]">
                    <span className="font-mono-code text-[11px] text-[var(--hl-text-muted)] mr-1.5">
                      {item.commentId}
                    </span>
                    {item.authorName} ({item.authorHandle}) • {item.publishedAt}
                  </span>
                  <div className="flex items-center gap-1.5">
                    {item.confidenceScore !== undefined && (
                      <span className="rounded-full border border-blue-500/35 bg-blue-500/12 px-2 py-0.5 text-[10px] font-semibold text-blue-200 tabular-nums">
                        AI Confidence: {item.confidenceScore}% (Demo)
                      </span>
                    )}
                    <SeverityBadge severity={item.severity} size="sm" />
                  </div>
                </div>
                <p className="text-[var(--hl-text)]">&ldquo;{item.commentText}&rdquo;</p>
                <p className="text-[11px] text-blue-300">
                  AI Prediction (not verified fact): {item.classification}
                </p>
                {item.explanation && (
                  <p className="text-[11px] text-[var(--hl-text-muted)]">
                    Detection Reason: {item.explanation}
                  </p>
                )}
                {(item.moderationState || (item.moderationHistoryNotes && item.moderationHistoryNotes.length > 0)) && (
                  <div className="mt-1.5 pt-1.5 border-t border-[var(--hl-border)]/60 text-[11px] text-[var(--hl-text-secondary)] space-y-0.5">
                    <div>
                      <strong>Moderation Status (Demo):</strong> {item.moderationState || 'Recorded'}
                      {item.actionTimestamp ? ` • ${item.actionTimestamp}` : ''}
                    </div>
                    {item.moderationHistoryNotes?.map((note, idx) => (
                      <div key={idx} className="text-[var(--hl-text-muted)]">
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
