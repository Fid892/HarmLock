import React, { useMemo, useState } from 'react';
import {
  AlertTriangle,
  ArrowLeft,
  CheckCircle2,
  Clock,
  Download,
  ExternalLink,
  Eye,
  FileCheck2,
  FilePlus2,
  FileText,
  Flag,
  History,
  PauseOctagon,
  RefreshCw,
  ShieldAlert,
  Sliders,
  Sparkles,
  Trash2,
} from 'lucide-react';
import { SeverityBadge, StatusBadge } from '../../components/ui/Badges';
import { ConfirmDialog, ModalDialog } from '../../components/ui/ModalDialog';
import {
  DemoNoticeBanner,
  EmptyState,
  PageHeader,
  Tabs,
} from '../../components/ui/Primitives';
import { VideoThumbnail } from '../../components/VideoThumbnail';
import { useHarmLock } from '../../context/HarmLockContext';
import type { CybercrimeReport, SeverityLevel, VideoCommentItem } from '../../types/harmlock';
import { downloadCybercrimeReportPdf } from '../../utils/pdfExport';

/**
 * Highlights detected important words/phrases inline within a comment string
 * for clear human-readable explainability.
 */
function renderHighlightedComment(text: string, phrases?: string[]): React.ReactNode {
  if (!phrases || phrases.length === 0) return text;

  const escaped = phrases
    .filter((p) => p.trim().length > 0)
    .map((p) => p.replace(/[.*+?^${}()|[\]\\]/g, '\\$&'));
  if (escaped.length === 0) return text;

  const regex = new RegExp(`(${escaped.join('|')})`, 'gi');
  const parts = text.split(regex);

  return parts.map((part, idx) => {
    const isMatch = phrases.some((p) => p.toLowerCase() === part.toLowerCase());
    if (!isMatch) return <React.Fragment key={idx}>{part}</React.Fragment>;
    return (
      <mark
        key={idx}
        className="rounded px-1 py-0.5 bg-red-500/20 text-red-200 border-b border-red-400 font-medium"
      >
        {part}
      </mark>
    );
  });
}

export const VideosCommentsPage: React.FC = () => {
  const {
    youtubeChannel,
    videos,
    comments,
    moderationHistory,
    moderateComment,
    dismissComment,
    runAutoModerationSweep,
    retryAutoModeration,
    openEvidenceModalForVideo,
    generateFinalReport,
    navigate,
    settings,
    creatorSeverityPreset,
    setCreatorSeverityPreset,
  } = useHarmLock();

  const ownVideos = useMemo(() => videos.filter((v) => v.isOwnChannel), [videos]);
  const [pageTab, setPageTab] = useState<'comments' | 'history'>('comments');
  const [selectedVideoId, setSelectedVideoId] = useState(ownVideos[0]?.id || '');
  const severityFilter = creatorSeverityPreset;
  const setSeverityFilter = setCreatorSeverityPreset;
  const [reviewingComment, setReviewingComment] = useState<VideoCommentItem | null>(null);
  const [reviewStep, setReviewStep] = useState<'review' | 'report-preview'>('review');
  const [reportTitle, setReportTitle] = useState('');
  const [reportRemarks, setReportRemarks] = useState('');
  const [generatedSingleReport, setGeneratedSingleReport] = useState<CybercrimeReport | null>(null);
  const [confirmRejectItem, setConfirmRejectItem] = useState<VideoCommentItem | null>(null);

  const openCommentReviewModal = (cmt: VideoCommentItem) => {
    setReviewingComment(cmt);
    setReviewStep('review');
    setReportTitle(`Incident Report — ${cmt.id} (${cmt.authorHandle})`);
    setReportRemarks('');
    setGeneratedSingleReport(null);
  };

  const closeCommentReviewModal = () => {
    setReviewingComment(null);
    setReviewStep('review');
    setGeneratedSingleReport(null);
  };

  const selectedVideo = ownVideos.find((v) => v.id === selectedVideoId) || ownVideos[0];

  const allForVideo = useMemo(
    () => comments.filter((c) => c.isOwnChannel && c.videoId === selectedVideo?.id),
    [comments, selectedVideo?.id]
  );

  const videoComments = useMemo(() => {
    if (severityFilter === 'All') return allForVideo;
    return allForVideo.filter((c) => c.severity === severityFilter);
  }, [allForVideo, severityFilter]);

  const handleManualRejectFromReview = (cmt: VideoCommentItem) => {
    if (settings.requireConfirmBeforeModeration) {
      setConfirmRejectItem(cmt);
    } else {
      moderateComment(cmt.id, 'remove');
    }
  };

  return (
    <div className="space-y-6 hl-animate-in">
      <PageHeader
        title="Videos & Comments"
        description="Severity-based automatic comment moderation, explainable AI confidence indicators, and creator review workflow."
        actions={
          <div className="flex flex-wrap items-center gap-2">
            <button
              type="button"
              onClick={() => navigate('channel-settings')}
              className="inline-flex items-center gap-1.5 rounded-lg border border-[var(--hl-border-strong)] bg-[var(--hl-surface)] hover:bg-[var(--hl-surface-hover)] px-3 py-2 text-xs font-medium text-[var(--hl-text)] cursor-pointer"
            >
              <Sliders className="w-3.5 h-3.5 text-blue-400" />
              Thresholds ({settings.severeConfidenceThreshold}% Demo)
            </button>
          </div>
        }
      />

      <DemoNoticeBanner
        compact
        customText="DEMO SIMULATION: AI severity labels, confidence percentages (e.g., 96%, 82%, 91%, 98%), and automatic comment rejections are illustrative frontend sample outputs—not real ML model evaluations or live YouTube removals."
      />

      {/* Active Policy Summary & Simulation Controls */}
      <section className="hl-card p-4 flex flex-col lg:flex-row lg:items-center justify-between gap-3 text-xs">
        <div className="flex flex-wrap items-center gap-2.5">
          <span className="inline-flex items-center gap-1.5 rounded-full border border-violet-500/35 bg-violet-500/15 px-2.5 py-1 font-semibold text-violet-200">
            <Sparkles className="w-3.5 h-3.5" />
            Severity Policy (Demo)
          </span>
          <span className="text-[var(--hl-text-secondary)]">
            Severe ≥ <strong className="text-[var(--hl-text)]">{settings.severeConfidenceThreshold}%</strong>:{' '}
            <strong className="text-red-300">
              {settings.autoModerationEnabled ? 'Auto-Reject (Demo)' : 'Pending Review'}
            </strong>
          </span>
          <span className="text-[var(--hl-text-muted)]">•</span>
          <span className="text-[var(--hl-text-secondary)]">
            Moderate: <strong className="text-amber-300">Creator Review</strong>
          </span>
          <span className="text-[var(--hl-text-muted)]">•</span>
          <span className="text-[var(--hl-text-secondary)]">
            Low / Neither: <strong className="text-emerald-300">Kept Visible</strong>
          </span>
        </div>

        <div className="flex flex-wrap items-center gap-2 shrink-0">
          <button
            type="button"
            onClick={() => runAutoModerationSweep({ simulateFailure: false })}
            className="hl-btn-primary rounded-lg px-3 py-1.5 text-xs font-semibold cursor-pointer inline-flex items-center gap-1.5"
          >
            <RefreshCw className="w-3.5 h-3.5" />
            Run Auto-Moderation (Demo)
          </button>
          <button
            type="button"
            onClick={() => runAutoModerationSweep({ simulateFailure: true })}
            className="rounded-lg border border-red-500/35 bg-red-500/10 hover:bg-red-500/20 px-3 py-1.5 text-xs font-medium text-red-200 cursor-pointer inline-flex items-center gap-1.5"
          >
            <AlertTriangle className="w-3.5 h-3.5" />
            Simulate Auto-Action Failure
          </button>
        </div>
      </section>

      {/* Main Workspace Tabs: Channel Comments vs Moderation History */}
      <Tabs
        ariaLabel="Videos and moderation history"
        activeTab={pageTab}
        onChange={(id) => setPageTab(id as 'comments' | 'history')}
        tabs={[
          { id: 'comments', label: 'Channel Videos & Comments' },
          { id: 'history', label: 'Moderation History (Demo)', count: moderationHistory.length },
        ]}
      />

      {pageTab === 'history' ? (
        <section className="hl-card p-5 space-y-4">
          <div className="flex flex-wrap items-center justify-between gap-2">
            <div>
              <h2 className="text-base font-bold text-[var(--hl-text)] flex items-center gap-2">
                <History className="w-4 h-4 text-blue-400" />
                Moderation Action History (Demo)
              </h2>
              <p className="text-xs text-[var(--hl-text-secondary)] mt-0.5">
                Simulated log of automatic Severe rejections, failed action attempts, and creator review decisions.
              </p>
            </div>
            <span className="rounded-full border border-violet-500/35 bg-violet-500/15 px-2.5 py-0.5 text-[11px] font-semibold text-violet-200">
              Simulated Demo Audit Log
            </span>
          </div>

          {moderationHistory.length === 0 ? (
            <EmptyState
              title="No moderation history yet"
              description="Simulated automatic rejections and creator review actions will appear here."
            />
          ) : (
            <div className="hl-table-wrapper" tabIndex={0} role="region" aria-label="Moderation history table">
              <table className="hl-table">
                <thead>
                  <tr>
                    <th scope="col">Comment ID</th>
                    <th scope="col">Author</th>
                    <th scope="col">Predicted Severity</th>
                    <th scope="col">AI Confidence</th>
                    <th scope="col">Action Taken</th>
                    <th scope="col">Action Timestamp</th>
                    <th scope="col">Action Result</th>
                  </tr>
                </thead>
                <tbody>
                  {moderationHistory.map((entry) => (
                    <tr key={entry.id}>
                      <td className="font-mono-code text-xs font-semibold text-[var(--hl-text)]">
                        {entry.commentId}
                      </td>
                      <td className="text-xs text-[var(--hl-text-secondary)]">
                        {entry.authorHandle}
                      </td>
                      <td>
                        <SeverityBadge severity={entry.predictedSeverity} size="sm" />
                      </td>
                      <td className="text-xs font-semibold text-[var(--hl-text)] tabular-nums">
                        {entry.confidenceScore}% <span className="text-[var(--hl-text-muted)] font-normal">(Sample)</span>
                      </td>
                      <td className="text-xs text-[var(--hl-text)]">{entry.actionTaken}</td>
                      <td className="text-xs text-[var(--hl-text-secondary)] tabular-nums">
                        {entry.actionTimestamp}
                      </td>
                      <td>
                        <StatusBadge status={entry.actionResult} />
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}
        </section>
      ) : (
        <>
          {/* Video Selector */}
          <section className="hl-card p-4 space-y-3">
            <div className="text-xs font-semibold uppercase tracking-wider text-[var(--hl-text-secondary)]">
              Select Channel Video ({ownVideos.length})
            </div>
            <div className="grid grid-cols-1 md:grid-cols-3 gap-3">
              {ownVideos.map((vid) => {
                const active = vid.id === selectedVideo?.id;
                return (
                  <button
                    key={vid.id}
                    type="button"
                    onClick={() => setSelectedVideoId(vid.id)}
                    className={`text-left rounded-xl border p-3 transition-colors cursor-pointer flex flex-col gap-2.5 ${
                      active
                        ? 'border-blue-500 bg-blue-500/12'
                        : 'border-[var(--hl-border)] bg-[var(--hl-surface-muted)] hover:border-[var(--hl-border-strong)]'
                    }`}
                  >
                    <div className="flex items-start gap-3">
                      <VideoThumbnail
                        title={vid.title}
                        channelName={vid.channelName}
                        duration={vid.duration}
                        theme={vid.thumbnailTheme}
                        size="sm"
                      />
                      <div className="min-w-0 flex-1">
                        <div className="text-xs font-semibold text-[var(--hl-text)] line-clamp-2 leading-snug">
                          {vid.title}
                        </div>
                      </div>
                    </div>
                    <div className="flex flex-wrap items-center justify-between gap-2 pt-1 border-t border-[var(--hl-border)]/70">
                      <SeverityBadge severity={vid.severity} size="sm" />
                      <span className="text-[11px] text-[var(--hl-text-muted)] tabular-nums whitespace-nowrap">
                        {vid.harmfulComments} flagged
                      </span>
                    </div>
                  </button>
                );
              })}
            </div>
          </section>

          {/* Comments Panel */}
          {selectedVideo && (
            <section className="hl-card p-5 space-y-4">
              <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-3">
                <div>
                  <h2 className="text-base font-bold text-[var(--hl-text)]">
                    {selectedVideo.title}
                  </h2>
                  <div className="text-xs text-[var(--hl-text-secondary)] mt-0.5 flex flex-wrap items-center gap-2">
                    <span>Published {selectedVideo.publishedAt}</span>
                    <span>•</span>
                    <a
                      href={selectedVideo.youtubeUrl}
                      target="_blank"
                      rel="noopener noreferrer"
                      className="inline-flex items-center gap-1 text-blue-400 hover:text-blue-300"
                    >
                      View on YouTube
                      <ExternalLink className="w-3 h-3" />
                    </a>
                  </div>
                </div>
                <button
                  type="button"
                  onClick={() => openEvidenceModalForVideo(selectedVideo)}
                  className="inline-flex items-center gap-1.5 rounded-lg border border-[var(--hl-border-strong)] bg-[var(--hl-surface-muted)] hover:bg-[var(--hl-surface-hover)] px-3 py-2 text-xs font-semibold text-[var(--hl-text)] cursor-pointer shrink-0"
                >
                  <FileText className="w-3.5 h-3.5 text-blue-400" />
                  Collect Evidence
                </button>
              </div>

              <Tabs
                ariaLabel="Filter comments by severity"
                activeTab={severityFilter}
                onChange={(id) => setSeverityFilter(id as 'All' | SeverityLevel)}
                tabs={[
                  { id: 'All', label: 'All Comments', count: allForVideo.length },
                  {
                    id: 'Severe',
                    label: 'Severe',
                    count: allForVideo.filter((c) => c.severity === 'Severe').length,
                  },
                  {
                    id: 'Moderate',
                    label: 'Moderate',
                    count: allForVideo.filter((c) => c.severity === 'Moderate').length,
                  },
                  {
                    id: 'Low',
                    label: 'Low',
                    count: allForVideo.filter((c) => c.severity === 'Low').length,
                  },
                  {
                    id: 'Neither',
                    label: 'Neither',
                    count: allForVideo.filter((c) => c.severity === 'Neither').length,
                  },
                ]}
              />

              {videoComments.length === 0 ? (
                <EmptyState
                  title="No comments match this severity filter"
                  description="Switch tabs above to inspect other comments on this video."
                />
              ) : (
                <div className="space-y-3.5">
                  {videoComments.map((cmt) => {
                    const isSevere = cmt.severity === 'Severe';
                    const isModerate = cmt.severity === 'Moderate';
                    const isLow = cmt.severity === 'Low';
                    const isNeither = cmt.severity === 'Neither';

                    const statusBadgeLabel =
                      cmt.moderationState === 'Pending' && isModerate
                        ? 'Pending Review'
                        : cmt.moderationState === 'Pending' && isSevere
                        ? 'Pending Review'
                        : cmt.moderationState;

                    return (
                      <article
                        key={cmt.id}
                        className="rounded-xl border border-[var(--hl-border)] bg-[var(--hl-surface-muted)] p-4 space-y-3"
                      >
                        {/* Header Row: Author + Severity + Separate Confidence + Action Status */}
                        <div className="flex flex-wrap items-center justify-between gap-2">
                          <div className="text-xs">
                            <span className="font-mono-code text-[11px] text-[var(--hl-text-muted)] mr-2">
                              {cmt.id}
                            </span>
                            <span className="font-semibold text-[var(--hl-text)]">
                              {cmt.authorName}
                            </span>{' '}
                            <span className="text-[var(--hl-text-muted)]">{cmt.authorHandle}</span>{' '}
                            <span className="text-[var(--hl-text-muted)]">• {cmt.publishedAt}</span>
                          </div>

                          <div className="flex flex-wrap items-center gap-2">
                            <SeverityBadge severity={cmt.severity} size="sm" />
                            <span
                              title="Illustrative sample AI confidence score (separate from severity category)"
                              className="inline-flex items-center gap-1 rounded-full border border-blue-500/35 bg-blue-500/12 px-2.5 py-0.5 text-[11px] font-semibold text-blue-200 tabular-nums"
                            >
                              Confidence: {cmt.confidenceScore}% (Sample)
                            </span>
                            <StatusBadge status={statusBadgeLabel} />
                          </div>
                        </div>

                        {/* Comment Text with Highlighted Important Phrases */}
                        <blockquote className="rounded-lg border border-[var(--hl-border)] bg-[var(--hl-surface)] px-3.5 py-2.5 text-sm text-[var(--hl-text)] leading-relaxed">
                          &ldquo;{renderHighlightedComment(cmt.commentText, cmt.importantPhrases)}&rdquo;
                        </blockquote>

                        {/* Explainability & Prediction Metadata */}
                        <div className="rounded-lg border border-[var(--hl-border)] bg-[var(--hl-surface)]/70 p-3 space-y-2 text-xs">
                          <div className="flex flex-wrap items-center justify-between gap-2">
                            <div>
                              <span className="font-semibold text-blue-300">
                                AI Prediction: {cmt.classification}
                              </span>
                              <span className="text-[11px] text-[var(--hl-text-muted)] ml-2">
                                (AI indicator — not verified fact)
                              </span>
                            </div>
                            {cmt.recommendedAction && (
                              <span className="text-[11px] text-amber-300 font-medium">
                                Recommended Action: <strong>{cmt.recommendedAction}</strong>
                              </span>
                            )}
                          </div>

                          {cmt.explanation && (
                            <p className="text-[var(--hl-text-secondary)] leading-relaxed">
                              <strong className="text-[var(--hl-text)]">Reason:</strong> {cmt.explanation}
                            </p>
                          )}

                          {cmt.importantPhrases && cmt.importantPhrases.length > 0 && (
                            <div className="flex flex-wrap items-center gap-1.5 pt-0.5">
                              <span className="text-[11px] text-[var(--hl-text-muted)]">
                                Important detected phrases:
                              </span>
                              {cmt.importantPhrases.map((phrase) => (
                                <span
                                  key={phrase}
                                  className="rounded border border-red-500/30 bg-red-500/10 px-2 py-0.5 text-[11px] font-medium text-red-200"
                                >
                                  {phrase}
                                </span>
                              ))}
                            </div>
                          )}

                          {/* Action Result + Timestamp Strip */}
                          <div className="pt-1.5 border-t border-[var(--hl-border)]/70 flex flex-wrap items-center justify-between gap-2 text-[11px] text-[var(--hl-text-secondary)]">
                            <span>
                              Moderation Status:{' '}
                              <strong className="text-[var(--hl-text)]">{statusBadgeLabel}</strong>
                              {cmt.moderationResultNote ? ` — ${cmt.moderationResultNote}` : ''}
                            </span>
                            {cmt.actionTimestamp && (
                              <span className="inline-flex items-center gap-1 text-[var(--hl-text-muted)] tabular-nums shrink-0">
                                <Clock className="w-3 h-3" />
                                {cmt.actionTimestamp}
                              </span>
                            )}
                          </div>
                        </div>

                        {/* Severity-Specific Actions (No generic Remove Comment button!) */}
                        <div className="flex flex-wrap items-center justify-between gap-2 pt-0.5">
                          <span className="text-[11px] text-[var(--hl-text-muted)]">
                            {isSevere && cmt.moderationState === 'Auto-Rejected by HarmLock (Demo)'
                              ? 'Evidence preserved prior to automatic moderation under Severe threshold (Demo).'
                              : isSevere && cmt.moderationState === 'Action Failed'
                              ? 'Automatic rejection failed — manual review or retry required.'
                              : isModerate
                              ? 'Creator review required before any moderation decision.'
                              : isLow
                              ? 'Low severity comments remain visible — No Action Required.'
                              : 'Benign comment kept visible — Normal Comment.'}
                          </span>

                          <div className="flex flex-wrap items-center gap-2">
                            {/* SEVERE: Auto-rejected -> no redundant Remove button */}
                            {isSevere && cmt.moderationState === 'Action Failed' && (
                              <>
                                <button
                                  type="button"
                                  onClick={() => retryAutoModeration(cmt.id)}
                                  className="inline-flex items-center gap-1 rounded-lg border border-red-500/40 bg-red-500/15 hover:bg-red-500/25 px-3 py-1.5 text-xs font-semibold text-red-200 cursor-pointer"
                                >
                                  <RefreshCw className="w-3.5 h-3.5" />
                                  Retry Auto-Reject (Demo)
                                </button>
                                <button
                                  type="button"
                                  onClick={() => openCommentReviewModal(cmt)}
                                  className="inline-flex items-center gap-1 rounded-lg border border-[var(--hl-border-strong)] bg-[var(--hl-surface)] hover:bg-[var(--hl-surface-hover)] px-3 py-1.5 text-xs font-medium text-[var(--hl-text)] cursor-pointer"
                                >
                                  <Eye className="w-3.5 h-3.5" />
                                  Review Comment
                                </button>
                              </>
                            )}

                            {isSevere &&
                              cmt.moderationState !== 'Auto-Rejected by HarmLock (Demo)' &&
                              cmt.moderationState !== 'Action Failed' && (
                                <>
                                  <button
                                    type="button"
                                    onClick={() => openCommentReviewModal(cmt)}
                                    className="inline-flex items-center gap-1 rounded-lg border border-[var(--hl-border-strong)] bg-[var(--hl-surface)] hover:bg-[var(--hl-surface-hover)] px-3 py-1.5 text-xs font-medium text-[var(--hl-text)] cursor-pointer"
                                  >
                                    <Eye className="w-3.5 h-3.5" />
                                    Review Comment
                                  </button>
                                  <button
                                    type="button"
                                    onClick={() => moderateComment(cmt.id, 'hold')}
                                    className="inline-flex items-center gap-1 rounded-lg border border-amber-500/35 bg-amber-500/12 hover:bg-amber-500/20 px-3 py-1.5 text-xs font-semibold text-amber-200 cursor-pointer"
                                  >
                                    <PauseOctagon className="w-3.5 h-3.5" />
                                    Hold for Review
                                  </button>
                                </>
                              )}

                            {/* MODERATE: Review Comment + Hold for Review */}
                            {isModerate && (
                              <>
                                <button
                                  type="button"
                                  onClick={() => openCommentReviewModal(cmt)}
                                  className="inline-flex items-center gap-1 rounded-lg border border-[var(--hl-border-strong)] bg-[var(--hl-surface)] hover:bg-[var(--hl-surface-hover)] px-3 py-1.5 text-xs font-medium text-[var(--hl-text)] cursor-pointer"
                                >
                                  <Eye className="w-3.5 h-3.5" />
                                  Review Comment
                                </button>
                                <button
                                  type="button"
                                  onClick={() => moderateComment(cmt.id, 'hold')}
                                  className="inline-flex items-center gap-1 rounded-lg border border-amber-500/35 bg-amber-500/12 hover:bg-amber-500/20 px-3 py-1.5 text-xs font-semibold text-amber-200 cursor-pointer"
                                >
                                  <PauseOctagon className="w-3.5 h-3.5" />
                                  Hold for Review
                                </button>
                              </>
                            )}

                            {/* LOW & NEITHER: No Remove or Hold buttons */}
                            {isLow && (
                              <span className="inline-flex items-center gap-1.5 rounded-lg border border-emerald-500/30 bg-emerald-500/10 px-3 py-1 text-xs font-medium text-emerald-200">
                                <CheckCircle2 className="w-3.5 h-3.5" />
                                No Action Required
                              </span>
                            )}

                            {isNeither && (
                              <span className="inline-flex items-center gap-1.5 rounded-lg border border-blue-500/30 bg-blue-500/10 px-3 py-1 text-xs font-medium text-blue-200">
                                <CheckCircle2 className="w-3.5 h-3.5" />
                                Normal Comment
                              </span>
                            )}
                          </div>
                        </div>
                      </article>
                    );
                  })}
                </div>
              )}
            </section>
          )}
        </>
      )}

      {/* Creator Review Modal + Single-Comment Incident Report Preview */}
      <ModalDialog
        open={Boolean(reviewingComment)}
        onClose={closeCommentReviewModal}
        wide={reviewStep === 'report-preview'}
        title={
          reviewStep === 'report-preview'
            ? generatedSingleReport
              ? `Incident Report Generated — ${generatedSingleReport.reportNumber}`
              : 'Incident Report Preview (Demo)'
            : 'Creator Comment Review'
        }
        subtitle={
          reviewingComment
            ? `${reviewingComment.authorName} (${reviewingComment.authorHandle}) • ${reviewingComment.publishedAt}`
            : undefined
        }
        footer={
          reviewingComment &&
          (reviewStep === 'review' ? (
            <div className="w-full flex flex-wrap items-center justify-between gap-2">
              <button
                type="button"
                onClick={() => {
                  setReportTitle(`Incident Report — ${reviewingComment.id} (${reviewingComment.authorHandle})`);
                  setReportRemarks('');
                  setGeneratedSingleReport(null);
                  setReviewStep('report-preview');
                }}
                className="inline-flex items-center gap-1.5 rounded-lg border border-violet-500/40 bg-violet-500/15 hover:bg-violet-500/25 px-3 py-2 text-xs font-semibold text-violet-200 cursor-pointer"
              >
                <FilePlus2 className="w-3.5 h-3.5" />
                Generate Incident Report
              </button>

              <div className="flex flex-wrap items-center justify-end gap-2">
                <button
                  type="button"
                  onClick={() => {
                    dismissComment(reviewingComment.id);
                    closeCommentReviewModal();
                  }}
                  className="inline-flex items-center gap-1.5 rounded-lg border border-[var(--hl-border-strong)] px-3 py-2 text-xs font-medium text-[var(--hl-text)] cursor-pointer"
                >
                  <CheckCircle2 className="w-3.5 h-3.5 text-emerald-400" />
                  Approve / Keep Visible
                </button>
                <button
                  type="button"
                  onClick={() => {
                    moderateComment(reviewingComment.id, 'hold');
                    closeCommentReviewModal();
                  }}
                  className="inline-flex items-center gap-1.5 rounded-lg border border-amber-500/35 bg-amber-500/12 px-3 py-2 text-xs font-semibold text-amber-200 cursor-pointer"
                >
                  <PauseOctagon className="w-3.5 h-3.5" />
                  Hold for Review
                </button>
                <button
                  type="button"
                  onClick={() => {
                    moderateComment(reviewingComment.id, 'flag');
                    closeCommentReviewModal();
                  }}
                  className="inline-flex items-center gap-1.5 rounded-lg border border-blue-500/35 px-3 py-2 text-xs font-medium text-blue-200 cursor-pointer"
                >
                  <Flag className="w-3.5 h-3.5" />
                  Flag for Audit
                </button>
                <button
                  type="button"
                  onClick={() => {
                    const target = reviewingComment;
                    closeCommentReviewModal();
                    handleManualRejectFromReview(target);
                  }}
                  className="inline-flex items-center gap-1.5 rounded-lg bg-red-600 hover:bg-red-700 px-3.5 py-2 text-xs font-semibold text-white cursor-pointer"
                >
                  <Trash2 className="w-3.5 h-3.5" />
                  Manual Reject (Demo)
                </button>
              </div>
            </div>
          ) : generatedSingleReport ? (
            <div className="w-full flex flex-wrap items-center justify-between gap-2">
              <button
                type="button"
                onClick={closeCommentReviewModal}
                className="rounded-lg border border-[var(--hl-border-strong)] px-3.5 py-2 text-xs font-medium text-[var(--hl-text)] hover:bg-[var(--hl-surface-hover)] cursor-pointer"
              >
                Close
              </button>
              <div className="flex flex-wrap items-center gap-2">
                <button
                  type="button"
                  onClick={() => {
                    closeCommentReviewModal();
                    navigate('reports', { reportsFilter: 'generated' });
                  }}
                  className="rounded-lg border border-[var(--hl-border-strong)] bg-[var(--hl-surface)] hover:bg-[var(--hl-surface-hover)] px-3.5 py-2 text-xs font-semibold text-[var(--hl-text)] cursor-pointer"
                >
                  View in Reports → Generated Reports
                </button>
                <button
                  type="button"
                  onClick={() => downloadCybercrimeReportPdf(generatedSingleReport)}
                  className="hl-btn-primary rounded-lg px-4 py-2 text-xs font-semibold cursor-pointer inline-flex items-center gap-1.5"
                >
                  <Download className="w-3.5 h-3.5" />
                  Download PDF
                </button>
              </div>
            </div>
          ) : (
            <div className="w-full flex flex-wrap items-center justify-between gap-2">
              <button
                type="button"
                onClick={() => setReviewStep('review')}
                className="inline-flex items-center gap-1.5 rounded-lg border border-[var(--hl-border-strong)] px-3.5 py-2 text-xs font-medium text-[var(--hl-text)] hover:bg-[var(--hl-surface-hover)] cursor-pointer"
              >
                <ArrowLeft className="w-3.5 h-3.5" />
                Back to Comment Review
              </button>
              <div className="flex flex-wrap items-center gap-2">
                <button
                  type="button"
                  onClick={() => {
                    const parentVid = ownVideos.find((v) => v.id === reviewingComment.videoId);
                    const matchingHistory = moderationHistory
                      .filter((h) => h.commentId === reviewingComment.id)
                      .map(
                        (h) =>
                          `${h.actionTimestamp} — ${h.actionTaken} → ${h.actionResult}`
                      );
                    const created = generateFinalReport({
                      title:
                        reportTitle.trim() ||
                        `Incident Report — ${reviewingComment.id} (${reviewingComment.authorHandle})`,
                      status: 'Generated',
                      videoId: reviewingComment.videoId,
                      videoTitle: reviewingComment.videoTitle,
                      videoUrl: reviewingComment.videoUrl,
                      channelName: reviewingComment.channelName,
                      videoPublishedAt: parentVid?.publishedAt || reviewingComment.publishedAt,
                      highestSeverity: reviewingComment.severity,
                      selectedComments: [
                        {
                          commentId: reviewingComment.id,
                          authorName: reviewingComment.authorName,
                          authorHandle: reviewingComment.authorHandle,
                          commentText: reviewingComment.commentText,
                          publishedAt: reviewingComment.publishedAt,
                          classification: reviewingComment.classification,
                          severity: reviewingComment.severity,
                          confidenceScore: reviewingComment.confidenceScore,
                          explanation: reviewingComment.explanation,
                          moderationState: reviewingComment.moderationState,
                          actionTimestamp: reviewingComment.actionTimestamp,
                          moderationHistoryNotes:
                            matchingHistory.length > 0
                              ? matchingHistory
                              : ['No prior moderation action executed (Demo).'],
                        },
                      ],
                      incidentSummary: `Single-comment incident documentation for ${reviewingComment.id} posted by ${reviewingComment.authorName} (${reviewingComment.authorHandle}) on "${reviewingComment.videoTitle}". AI predicted ${reviewingComment.severity} (${reviewingComment.confidenceScore}% sample confidence) — automated indicator requiring human verification.`,
                      userRemarks: reportRemarks.trim(),
                      ownerRole: 'creator',
                    });
                    setGeneratedSingleReport(created);
                  }}
                  className="inline-flex items-center gap-1.5 rounded-lg border border-blue-500/40 bg-blue-500/15 hover:bg-blue-500/25 px-3.5 py-2 text-xs font-semibold text-blue-200 cursor-pointer"
                >
                  <FileCheck2 className="w-3.5 h-3.5" />
                  Save to Generated Reports
                </button>
                <button
                  type="button"
                  onClick={() => {
                    const parentVid = ownVideos.find((v) => v.id === reviewingComment.videoId);
                    const matchingHistory = moderationHistory
                      .filter((h) => h.commentId === reviewingComment.id)
                      .map(
                        (h) =>
                          `${h.actionTimestamp} — ${h.actionTaken} → ${h.actionResult}`
                      );
                    const created = generateFinalReport({
                      title:
                        reportTitle.trim() ||
                        `Incident Report — ${reviewingComment.id} (${reviewingComment.authorHandle})`,
                      status: 'Generated',
                      videoId: reviewingComment.videoId,
                      videoTitle: reviewingComment.videoTitle,
                      videoUrl: reviewingComment.videoUrl,
                      channelName: reviewingComment.channelName,
                      videoPublishedAt: parentVid?.publishedAt || reviewingComment.publishedAt,
                      highestSeverity: reviewingComment.severity,
                      selectedComments: [
                        {
                          commentId: reviewingComment.id,
                          authorName: reviewingComment.authorName,
                          authorHandle: reviewingComment.authorHandle,
                          commentText: reviewingComment.commentText,
                          publishedAt: reviewingComment.publishedAt,
                          classification: reviewingComment.classification,
                          severity: reviewingComment.severity,
                          confidenceScore: reviewingComment.confidenceScore,
                          explanation: reviewingComment.explanation,
                          moderationState: reviewingComment.moderationState,
                          actionTimestamp: reviewingComment.actionTimestamp,
                          moderationHistoryNotes:
                            matchingHistory.length > 0
                              ? matchingHistory
                              : ['No prior moderation action executed (Demo).'],
                        },
                      ],
                      incidentSummary: `Single-comment incident documentation for ${reviewingComment.id} posted by ${reviewingComment.authorName} (${reviewingComment.authorHandle}) on "${reviewingComment.videoTitle}". AI predicted ${reviewingComment.severity} (${reviewingComment.confidenceScore}% sample confidence) — automated indicator requiring human verification.`,
                      userRemarks: reportRemarks.trim(),
                      ownerRole: 'creator',
                    });
                    setGeneratedSingleReport(created);
                    downloadCybercrimeReportPdf(created);
                  }}
                  className="hl-btn-primary rounded-lg px-4 py-2 text-xs font-semibold cursor-pointer inline-flex items-center gap-1.5"
                >
                  <Download className="w-3.5 h-3.5" />
                  Generate &amp; Download PDF
                </button>
              </div>
            </div>
          ))
        }
      >
        {reviewingComment && reviewStep === 'review' && (
          <div className="space-y-4 text-xs">
            <div className="flex flex-wrap items-center gap-2">
              <SeverityBadge severity={reviewingComment.severity} />
              <span className="rounded-full border border-blue-500/35 bg-blue-500/12 px-2.5 py-0.5 text-[11px] font-semibold text-blue-200 tabular-nums">
                AI Confidence: {reviewingComment.confidenceScore}% (Sample)
              </span>
              <StatusBadge status={reviewingComment.moderationState} />
            </div>
            <div className="rounded-xl border border-[var(--hl-border)] bg-[var(--hl-surface-muted)] p-4">
              <p className="text-sm text-[var(--hl-text)] leading-relaxed">
                &ldquo;
                {renderHighlightedComment(
                  reviewingComment.commentText,
                  reviewingComment.importantPhrases
                )}
                &rdquo;
              </p>
            </div>
            <div className="space-y-1.5">
              <div className="font-semibold text-blue-300">
                AI Prediction: {reviewingComment.classification} (not verified conduct)
              </div>
              {reviewingComment.explanation && (
                <p className="text-[var(--hl-text-secondary)]">
                  Reason: {reviewingComment.explanation}
                </p>
              )}
              <div className="flex items-center gap-1.5 text-amber-300 pt-1">
                <ShieldAlert className="w-4 h-4 shrink-0" />
                <span>
                  Recommended Moderation Action:{' '}
                  <strong>{reviewingComment.recommendedAction || 'Hold for Review'}</strong>
                </span>
              </div>
              {youtubeChannel.connectionState !== 'connected' && (
                <div className="rounded-lg border border-amber-500/30 bg-amber-500/10 p-2.5 text-[11px] text-amber-200 mt-2">
                  Note: Channel connection is currently inactive — manual rejection actions will report Action Failed until the channel is authorized.
                </div>
              )}
            </div>
          </div>
        )}

        {reviewingComment && reviewStep === 'report-preview' && (
          <div className="space-y-4 text-xs">
            {generatedSingleReport ? (
              <div
                role="status"
                className="rounded-xl border border-emerald-500/40 bg-emerald-500/12 p-4 flex items-start gap-3"
              >
                <CheckCircle2 className="w-5 h-5 text-emerald-400 shrink-0 mt-0.5" />
                <div>
                  <div className="text-sm font-bold text-emerald-200">
                    Incident Report Generated &amp; Saved ({generatedSingleReport.reportNumber})
                  </div>
                  <p className="text-xs text-emerald-100/90 mt-0.5">
                    Saved under <strong>Reports → Generated Reports</strong> (Demo). The YouTube comment was NOT modified or removed.
                  </p>
                </div>
              </div>
            ) : (
              <div className="rounded-xl border border-amber-500/35 bg-amber-500/10 p-3 flex items-start gap-2.5 text-[11px] text-amber-100/90">
                <AlertTriangle className="w-4 h-4 text-amber-300 shrink-0 mt-0.5" />
                <span>
                  <strong>Report Preview (Demo Mode):</strong> AI severity and confidence scores are automated screening predictions, not verified facts. Generating this report records evidence for this single comment only and does <strong>not</strong> remove or alter the YouTube comment.
                </span>
              </div>
            )}

            {!generatedSingleReport && (
              <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
                <div>
                  <label htmlFor="single-rep-title" className="block font-semibold text-[var(--hl-text-secondary)] mb-1">
                    Report Title
                  </label>
                  <input
                    id="single-rep-title"
                    type="text"
                    value={reportTitle}
                    onChange={(e) => setReportTitle(e.target.value)}
                    className="hl-input"
                  />
                </div>
                <div>
                  <label htmlFor="single-rep-remarks" className="block font-semibold text-[var(--hl-text-secondary)] mb-1">
                    Creator Verification Remarks (optional)
                  </label>
                  <input
                    id="single-rep-remarks"
                    type="text"
                    value={reportRemarks}
                    onChange={(e) => setReportRemarks(e.target.value)}
                    placeholder="Add review context..."
                    className="hl-input"
                  />
                </div>
              </div>
            )}

            {/* Formal Single-Comment Report Preview Document */}
            <article className="rounded-xl border border-[var(--hl-border-strong)] bg-[var(--hl-surface-muted)] p-5 space-y-4">
              <div className="flex flex-wrap items-start justify-between gap-3 border-b border-[var(--hl-border)] pb-3">
                <div>
                  <div className="flex items-center gap-2">
                    <span className="font-mono-code text-[11px] uppercase text-blue-400">
                      {generatedSingleReport?.reportNumber || 'REPORT PREVIEW (DEMO)'}
                    </span>
                    <span className="rounded-full border border-violet-500/35 bg-violet-500/15 px-2 py-0.5 text-[10px] font-semibold text-violet-200">
                      Single Comment Scope
                    </span>
                  </div>
                  <h3 className="text-base font-bold text-[var(--hl-text)] mt-1">
                    {generatedSingleReport?.title || reportTitle}
                  </h3>
                </div>
                <div className="flex items-center gap-2">
                  <SeverityBadge severity={reviewingComment.severity} />
                  <span className="rounded-full border border-blue-500/35 bg-blue-500/12 px-2.5 py-0.5 text-[11px] font-semibold text-blue-200 tabular-nums">
                    AI Confidence: {reviewingComment.confidenceScore}% (Demo)
                  </span>
                </div>
              </div>

              <dl className="grid grid-cols-1 sm:grid-cols-2 gap-3">
                <div>
                  <dt className="text-[var(--hl-text-secondary)]">Comment ID</dt>
                  <dd className="font-mono-code font-semibold text-[var(--hl-text)] mt-0.5">
                    {reviewingComment.id}
                  </dd>
                </div>
                <div>
                  <dt className="text-[var(--hl-text-secondary)]">Author</dt>
                  <dd className="font-semibold text-[var(--hl-text)] mt-0.5">
                    {reviewingComment.authorName} ({reviewingComment.authorHandle})
                  </dd>
                </div>
                <div>
                  <dt className="text-[var(--hl-text-secondary)]">Comment Timestamp</dt>
                  <dd className="font-medium text-[var(--hl-text)] mt-0.5 tabular-nums">
                    {reviewingComment.publishedAt}
                  </dd>
                </div>
                <div>
                  <dt className="text-[var(--hl-text-secondary)]">Video Title</dt>
                  <dd className="font-medium text-[var(--hl-text)] mt-0.5">
                    {reviewingComment.videoTitle}
                  </dd>
                </div>
                <div className="sm:col-span-2">
                  <dt className="text-[var(--hl-text-secondary)]">Video URL</dt>
                  <dd className="mt-0.5">
                    <a
                      href={reviewingComment.videoUrl}
                      target="_blank"
                      rel="noopener noreferrer"
                      className="inline-flex items-center gap-1 text-blue-400 hover:underline break-all"
                    >
                      {reviewingComment.videoUrl} <ExternalLink className="w-3 h-3 shrink-0" />
                    </a>
                  </dd>
                </div>
              </dl>

              <div>
                <div className="font-semibold text-[var(--hl-text-secondary)] uppercase text-[11px] mb-1">
                  Original Comment Text
                </div>
                <blockquote className="rounded-lg border border-[var(--hl-border)] bg-[var(--hl-surface)] p-3 text-sm text-[var(--hl-text)] leading-relaxed">
                  &ldquo;{reviewingComment.commentText}&rdquo;
                </blockquote>
              </div>

              <div className="space-y-1">
                <div className="font-semibold text-[var(--hl-text-secondary)] uppercase text-[11px]">
                  AI Detection Reason (Demo Indicator — Not Verified Fact)
                </div>
                <div className="font-semibold text-blue-300">
                  {reviewingComment.classification}
                </div>
                {reviewingComment.explanation && (
                  <p className="text-[var(--hl-text-secondary)] leading-relaxed">
                    {reviewingComment.explanation}
                  </p>
                )}
              </div>

              <div className="space-y-1.5 pt-2 border-t border-[var(--hl-border)]">
                <div className="font-semibold text-[var(--hl-text-secondary)] uppercase text-[11px]">
                  Moderation History for {reviewingComment.id} (Demo)
                </div>
                <div className="text-[var(--hl-text)]">
                  Current Moderation Status:{' '}
                  <strong>{reviewingComment.moderationState}</strong>
                  {reviewingComment.actionTimestamp ? ` (${reviewingComment.actionTimestamp})` : ''}
                </div>
                {moderationHistory.filter((h) => h.commentId === reviewingComment.id).length > 0 ? (
                  <ul className="list-disc pl-5 text-[var(--hl-text-secondary)] space-y-0.5">
                    {moderationHistory
                      .filter((h) => h.commentId === reviewingComment.id)
                      .map((h) => (
                        <li key={h.id}>
                          {h.actionTimestamp} — {h.actionTaken} → {h.actionResult}
                        </li>
                      ))}
                  </ul>
                ) : (
                  <div className="text-[var(--hl-text-muted)]">
                    No prior moderation actions executed for this comment (Demo).
                  </div>
                )}
              </div>
            </article>
          </div>
        )}
      </ModalDialog>

      <ConfirmDialog
        open={Boolean(confirmRejectItem)}
        onCancel={() => setConfirmRejectItem(null)}
        onConfirm={() => {
          if (confirmRejectItem) {
            moderateComment(confirmRejectItem.id, 'remove');
            setConfirmRejectItem(null);
          }
        }}
        title="Confirm Manual Comment Rejection (Demo)"
        description={`Confirm simulated rejection for ${confirmRejectItem?.authorHandle}? HarmLock checks channel authorization and logs the outcome in Moderation History (Demo).`}
        confirmLabel="Confirm Reject (Demo)"
        destructive
      />
    </div>
  );
};
