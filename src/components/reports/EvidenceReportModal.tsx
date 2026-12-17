import React, { useEffect, useMemo, useState } from 'react';
import {
  AlertCircle,
  CheckSquare,
  Download,
  ExternalLink,
  Eye,
  FileCheck2,
  FileEdit,
  Save,
  Square,
} from 'lucide-react';
import { useHarmLock } from '../../context/HarmLockContext';
import type {
  CybercrimeReport,
  DetectedVideo,
  ReportEvidenceComment,
  SeverityLevel,
} from '../../types/harmlock';
import { downloadCybercrimeReportPdf } from '../../utils/pdfExport';
import { SeverityBadge } from '../ui/Badges';
import { ModalDialog } from '../ui/ModalDialog';
import { VideoThumbnail } from '../VideoThumbnail';

const SEVERITY_PRIORITY: Record<SeverityLevel, number> = {
  Severe: 4,
  Moderate: 3,
  Low: 2,
  Neither: 1,
};

export const EvidenceReportModal: React.FC = () => {
  const {
    evidenceModal,
    closeEvidenceModal,
    videos,
    comments,
    userRole,
    saveReportDraft,
    generateFinalReport,
  } = useHarmLock();

  const { open, video: initialVideo, draftReport } = evidenceModal;

  const [selectedVideoId, setSelectedVideoId] = useState<string>('');
  const [title, setTitle] = useState('');
  const [incidentSummary, setIncidentSummary] = useState('');
  const [userRemarks, setUserRemarks] = useState('');
  const [selectedCommentIds, setSelectedCommentIds] = useState<string[]>([]);
  const [viewMode, setViewMode] = useState<'edit' | 'preview'>('edit');
  const [generatedResult, setGeneratedResult] = useState<CybercrimeReport | null>(null);

  const activeVideo: DetectedVideo | undefined = useMemo(() => {
    if (draftReport) {
      return videos.find((v) => v.id === draftReport.videoId) || videos[0];
    }
    return videos.find((v) => v.id === selectedVideoId) || initialVideo || videos[0];
  }, [draftReport, initialVideo, selectedVideoId, videos]);

  const videoComments = useMemo(() => {
    if (!activeVideo) return [];
    const matched = comments.filter((c) => c.videoId === activeVideo.id);
    // If a newly added monitored video has no pre-seeded comments, surface illustrative matching comments
    if (matched.length > 0) return matched;
    return [
      {
        id: `sim-${activeVideo.id}-1`,
        videoId: activeVideo.id,
        videoTitle: activeVideo.title,
        channelName: activeVideo.channelName,
        videoUrl: activeVideo.youtubeUrl,
        authorName: 'SampleCommenter01',
        authorHandle: '@samplecommenter01',
        publishedAt: activeVideo.publishedAt,
        commentText: `Sample flagged comment associated with "${activeVideo.title}" requiring user verification.`,
        classification: 'Targeted Harassment Indicator (Sample)',
        severity: activeVideo.severity,
        explanation:
          'Illustrative demo evidence item generated for newly monitored incident testing.',
        moderationState: 'Pending' as const,
        isOwnChannel: activeVideo.isOwnChannel,
      },
    ];
  }, [activeVideo, comments]);

  useEffect(() => {
    if (!open) {
      setGeneratedResult(null);
      setViewMode('edit');
      return;
    }

    if (draftReport) {
      setSelectedVideoId(draftReport.videoId);
      setTitle(draftReport.title);
      setIncidentSummary(draftReport.incidentSummary);
      setUserRemarks(draftReport.userRemarks);
      setSelectedCommentIds(draftReport.selectedComments.map((c) => c.commentId));
      setGeneratedResult(null);
      setViewMode('edit');
    } else {
      const targetVideo = initialVideo || videos[0];
      setSelectedVideoId(targetVideo?.id || '');
      setTitle(targetVideo ? targetVideo.title : 'Cyberbullying Evidence Report');
      setIncidentSummary(
        targetVideo
          ? `Evidence review for "${targetVideo.title}" (${targetVideo.channelName}), published ${targetVideo.publishedAt}.`
          : ''
      );
      setUserRemarks('');
      const initialComments = comments
        .filter((c) => c.videoId === targetVideo?.id && c.severity !== 'Neither')
        .map((c) => c.id);
      setSelectedCommentIds(
        initialComments.length > 0
          ? initialComments
          : targetVideo
          ? [`sim-${targetVideo.id}-1`]
          : []
      );
      setGeneratedResult(null);
      setViewMode('edit');
    }
  }, [comments, draftReport, initialVideo, open, videos]);

  const selectedEvidenceList: ReportEvidenceComment[] = useMemo(() => {
    const fromPool = videoComments
      .filter((c) => selectedCommentIds.includes(c.id))
      .map((c) => ({
        commentId: c.id,
        authorName: c.authorName,
        authorHandle: c.authorHandle,
        commentText: c.commentText,
        publishedAt: c.publishedAt,
        classification: c.classification,
        severity: c.severity,
        explanation: c.explanation,
      }));

    if (fromPool.length > 0) return fromPool;
    if (draftReport && draftReport.selectedComments.length > 0) {
      return draftReport.selectedComments.filter((c) =>
        selectedCommentIds.includes(c.commentId)
      );
    }
    return [];
  }, [draftReport, selectedCommentIds, videoComments]);

  const highestSeverity: SeverityLevel = useMemo(() => {
    if (selectedEvidenceList.length === 0) return activeVideo?.severity || 'Low';
    return selectedEvidenceList.reduce<SeverityLevel>(
      (best, cur) => (SEVERITY_PRIORITY[cur.severity] > SEVERITY_PRIORITY[best] ? cur.severity : best),
      'Neither'
    );
  }, [activeVideo?.severity, selectedEvidenceList]);

  const toggleComment = (commentId: string) => {
    setSelectedCommentIds((prev) =>
      prev.includes(commentId) ? prev.filter((id) => id !== commentId) : [...prev, commentId]
    );
  };

  const buildPayload = () => ({
    id: draftReport?.id,
    title: title.trim() || activeVideo?.title || 'Untitled Report',
    status: 'Draft' as const,
    videoId: activeVideo?.id || draftReport?.videoId || 'unknown',
    videoTitle: activeVideo?.title || draftReport?.videoTitle || 'Selected Video',
    videoUrl: activeVideo?.youtubeUrl || draftReport?.videoUrl || '',
    channelName: activeVideo?.channelName || draftReport?.channelName || '',
    videoPublishedAt: activeVideo?.publishedAt || draftReport?.videoPublishedAt || '',
    highestSeverity,
    selectedComments: selectedEvidenceList,
    incidentSummary: incidentSummary.trim(),
    userRemarks: userRemarks.trim(),
    ownerRole: userRole,
  });

  const handleSaveDraft = () => {
    saveReportDraft(buildPayload());
    closeEvidenceModal();
  };

  const handleGenerateReport = () => {
    const created = generateFinalReport({
      ...buildPayload(),
      status: 'Generated',
    });
    setGeneratedResult(created);
    setViewMode('preview');
  };

  return (
    <ModalDialog
      open={open}
      onClose={closeEvidenceModal}
      wide
      title={
        generatedResult
          ? `Report Generated — ${generatedResult.reportNumber}`
          : draftReport
          ? `Edit Draft — ${draftReport.reportNumber}`
          : 'Collect Evidence & Report Preview'
      }
      subtitle="Select harmful comments, review AI screening notes, and edit summary before saving or generating your report."
      footer={
        generatedResult ? (
          <>
            <button
              type="button"
              onClick={closeEvidenceModal}
              className="rounded-lg border border-[var(--hl-border-strong)] px-4 py-2 text-xs font-medium text-[var(--hl-text)] hover:bg-[var(--hl-surface-hover)] cursor-pointer"
            >
              Close
            </button>
            <button
              type="button"
              onClick={() => downloadCybercrimeReportPdf(generatedResult)}
              className="hl-btn-primary rounded-lg px-4 py-2 text-xs font-semibold cursor-pointer inline-flex items-center gap-1.5"
            >
              <Download className="w-3.5 h-3.5" />
              Download PDF
            </button>
          </>
        ) : (
          <div className="w-full flex flex-wrap items-center justify-between gap-2">
            <button
              type="button"
              onClick={() => setViewMode((m) => (m === 'edit' ? 'preview' : 'edit'))}
              className="inline-flex items-center gap-1.5 rounded-lg border border-[var(--hl-border-strong)] bg-[var(--hl-surface)] hover:bg-[var(--hl-surface-hover)] px-3.5 py-2 text-xs font-medium text-[var(--hl-text)] cursor-pointer"
            >
              {viewMode === 'edit' ? (
                <>
                  <Eye className="w-3.5 h-3.5 text-blue-400" />
                  Review Report Preview
                </>
              ) : (
                <>
                  <FileEdit className="w-3.5 h-3.5 text-blue-400" />
                  Back to Editor
                </>
              )}
            </button>
            <div className="flex items-center gap-2">
              <button
                type="button"
                onClick={handleSaveDraft}
                className="inline-flex items-center gap-1.5 rounded-lg border border-[var(--hl-border-strong)] bg-[var(--hl-surface)] hover:bg-[var(--hl-surface-hover)] px-3.5 py-2 text-xs font-semibold text-[var(--hl-text)] cursor-pointer"
              >
                <Save className="w-3.5 h-3.5 text-amber-400" />
                Save Draft
              </button>
              <button
                type="button"
                onClick={handleGenerateReport}
                className="hl-btn-primary rounded-lg px-4 py-2 text-xs font-semibold cursor-pointer inline-flex items-center gap-1.5"
              >
                <FileCheck2 className="w-3.5 h-3.5" />
                Generate Report
              </button>
            </div>
          </div>
        )
      }
    >
      <div className="space-y-5">
        {/* Legal / AI Classification Disclaimer */}
        <div className="rounded-xl border border-amber-500/30 bg-amber-500/10 px-3.5 py-2.5 flex items-start gap-2.5 text-xs text-[var(--hl-text-secondary)]">
          <AlertCircle className="w-4 h-4 text-amber-400 shrink-0 mt-0.5" />
          <span>
            <strong className="text-amber-200">Advisory Notice:</strong> AI classifications and severity assessments are automated screening indicators for evidence organization—they are{' '}
            <strong className="text-[var(--hl-text)]">not legal conclusions</strong>.
          </span>
        </div>

        {/* Video Selector when launched generically */}
        {!initialVideo && !draftReport && (
          <div>
            <label htmlFor="ev-video-select" className="block text-xs font-semibold text-[var(--hl-text-secondary)] mb-1">
              Related YouTube Video
            </label>
            <select
              id="ev-video-select"
              value={selectedVideoId}
              onChange={(e) => {
                const nextId = e.target.value;
                setSelectedVideoId(nextId);
                const nextVid = videos.find((v) => v.id === nextId);
                if (nextVid) {
                  setTitle(nextVid.title);
                  setIncidentSummary(
                    `Evidence review for "${nextVid.title}" (${nextVid.channelName}), published ${nextVid.publishedAt}.`
                  );
                  const nextIds = comments
                    .filter((c) => c.videoId === nextVid.id && c.severity !== 'Neither')
                    .map((c) => c.id);
                  setSelectedCommentIds(nextIds);
                }
              }}
              className="hl-select"
            >
              {videos.map((v) => (
                <option key={v.id} value={v.id}>
                  {v.title} ({v.channelName})
                </option>
              ))}
            </select>
          </div>
        )}

        {/* Video Metadata Card */}
        {activeVideo && (
          <div className="rounded-xl border border-[var(--hl-border)] bg-[var(--hl-surface-muted)] p-3.5 flex flex-col sm:flex-row gap-3.5 items-start">
            <VideoThumbnail
              title={activeVideo.title}
              channelName={activeVideo.channelName}
              duration={activeVideo.duration}
              theme={activeVideo.thumbnailTheme}
              size="sm"
            />
            <div className="flex-1 min-w-0 space-y-1">
              <div className="flex flex-wrap items-center gap-2">
                <h2 className="text-sm font-bold text-[var(--hl-text)] leading-snug">
                  {activeVideo.title}
                </h2>
                <SeverityBadge severity={highestSeverity} size="sm" />
              </div>
              <div className="text-xs text-[var(--hl-text-secondary)]">
                Channel: <span className="text-[var(--hl-text)] font-medium">{activeVideo.channelName}</span> • Published:{' '}
                <span className="text-[var(--hl-text)]">{activeVideo.publishedAt}</span> ({activeVideo.publishedRelative})
              </div>
              <a
                href={activeVideo.youtubeUrl}
                target="_blank"
                rel="noopener noreferrer"
                className="inline-flex items-center gap-1 text-xs text-blue-400 hover:text-blue-300 break-all"
              >
                {activeVideo.youtubeUrl}
                <ExternalLink className="w-3 h-3 shrink-0" />
              </a>
            </div>
          </div>
        )}

        {viewMode === 'edit' && !generatedResult ? (
          <>
            {/* Selectable Harmful Comments */}
            <div className="space-y-2.5">
              <div className="flex items-center justify-between gap-2">
                <h3 className="text-xs font-semibold uppercase tracking-wider text-[var(--hl-text-secondary)]">
                  Detected Comments ({selectedCommentIds.length} of {videoComments.length} selected)
                </h3>
                <div className="flex items-center gap-2 text-xs">
                  <button
                    type="button"
                    onClick={() => setSelectedCommentIds(videoComments.map((c) => c.id))}
                    className="text-blue-400 hover:text-blue-300 cursor-pointer"
                  >
                    Select All
                  </button>
                  <span className="text-[var(--hl-text-muted)]">•</span>
                  <button
                    type="button"
                    onClick={() => setSelectedCommentIds([])}
                    className="text-[var(--hl-text-secondary)] hover:text-[var(--hl-text)] cursor-pointer"
                  >
                    Clear
                  </button>
                </div>
              </div>

              <div className="space-y-2 max-h-64 overflow-y-auto pr-1">
                {videoComments.map((c) => {
                  const checked = selectedCommentIds.includes(c.id);
                  return (
                    <div
                      key={c.id}
                      onClick={() => toggleComment(c.id)}
                      role="checkbox"
                      aria-checked={checked}
                      tabIndex={0}
                      onKeyDown={(e) => {
                        if (e.key === ' ' || e.key === 'Enter') {
                          e.preventDefault();
                          toggleComment(c.id);
                        }
                      }}
                      className={`rounded-xl border p-3 cursor-pointer transition-colors ${
                        checked
                          ? 'border-blue-500/50 bg-blue-500/8'
                          : 'border-[var(--hl-border)] bg-[var(--hl-surface-muted)] hover:border-[var(--hl-border-strong)]'
                      }`}
                    >
                      <div className="flex items-start gap-3">
                        <span className="mt-0.5 text-blue-400 shrink-0">
                          {checked ? (
                            <CheckSquare className="w-4 h-4" />
                          ) : (
                            <Square className="w-4 h-4 text-[var(--hl-text-muted)]" />
                          )}
                        </span>
                        <div className="flex-1 min-w-0 space-y-1">
                          <div className="flex flex-wrap items-center justify-between gap-2">
                            <div className="text-xs">
                              <span className="font-semibold text-[var(--hl-text)]">
                                {c.authorName}
                              </span>{' '}
                              <span className="text-[var(--hl-text-muted)]">{c.authorHandle}</span>{' '}
                              <span className="text-[var(--hl-text-muted)]">• {c.publishedAt}</span>
                            </div>
                            <SeverityBadge severity={c.severity} size="sm" />
                          </div>
                          <p className="text-xs text-[var(--hl-text)] leading-relaxed">
                            &ldquo;{c.commentText}&rdquo;
                          </p>
                          <div className="text-[11px] text-[var(--hl-text-secondary)]">
                            <span className="font-medium text-blue-300">
                              AI Classification: {c.classification}
                            </span>
                            {c.explanation && (
                              <span className="block text-[var(--hl-text-muted)] mt-0.5">
                                Rationale: {c.explanation}
                              </span>
                            )}
                          </div>
                        </div>
                      </div>
                    </div>
                  );
                })}
              </div>
            </div>

            {/* Editable Report Fields */}
            <div className="space-y-3">
              <div>
                <label htmlFor="rep-title" className="block text-xs font-semibold text-[var(--hl-text-secondary)] mb-1">
                  Report Title
                </label>
                <input
                  id="rep-title"
                  type="text"
                  value={title}
                  onChange={(e) => setTitle(e.target.value)}
                  className="hl-input"
                />
              </div>
              <div>
                <label htmlFor="rep-summary" className="block text-xs font-semibold text-[var(--hl-text-secondary)] mb-1">
                  Incident Summary (Editable)
                </label>
                <textarea
                  id="rep-summary"
                  rows={3}
                  value={incidentSummary}
                  onChange={(e) => setIncidentSummary(e.target.value)}
                  className="hl-textarea"
                />
              </div>
              <div>
                <label htmlFor="rep-remarks" className="block text-xs font-semibold text-[var(--hl-text-secondary)] mb-1">
                  User Remarks
                </label>
                <textarea
                  id="rep-remarks"
                  rows={2}
                  value={userRemarks}
                  onChange={(e) => setUserRemarks(e.target.value)}
                  placeholder="Add context, timeline observations, or verification notes..."
                  className="hl-textarea"
                />
              </div>
            </div>
          </>
        ) : (
          /* Formatted Report Preview */
          <div className="rounded-xl border border-[var(--hl-border-strong)] bg-[var(--hl-surface-muted)] p-5 space-y-4">
            <div className="flex flex-wrap items-start justify-between gap-3 border-b border-[var(--hl-border)] pb-3">
              <div>
                <div className="text-[11px] font-mono-code uppercase text-blue-400">
                  {generatedResult?.reportNumber || draftReport?.reportNumber || 'PREVIEW DRAFT'}
                </div>
                <h3 className="text-lg font-bold text-[var(--hl-text)] mt-0.5">
                  {generatedResult?.title || title}
                </h3>
              </div>
              <SeverityBadge severity={generatedResult?.highestSeverity || highestSeverity} />
            </div>

            <div className="space-y-2 text-xs">
              <div>
                <div className="font-semibold text-[var(--hl-text-secondary)] uppercase text-[11px]">
                  Incident Summary
                </div>
                <p className="text-[var(--hl-text)] mt-1 leading-relaxed">
                  {generatedResult?.incidentSummary || incidentSummary || 'No summary provided.'}
                </p>
              </div>
              {(generatedResult?.userRemarks || userRemarks) && (
                <div>
                  <div className="font-semibold text-[var(--hl-text-secondary)] uppercase text-[11px]">
                    User Remarks
                  </div>
                  <p className="text-[var(--hl-text)] mt-1 leading-relaxed">
                    {generatedResult?.userRemarks || userRemarks}
                  </p>
                </div>
              )}
            </div>

            <div className="space-y-2">
              <div className="font-semibold text-[var(--hl-text-secondary)] uppercase text-[11px]">
                Included Comment Evidence ({selectedEvidenceList.length})
              </div>
              {selectedEvidenceList.length === 0 ? (
                <p className="text-xs text-[var(--hl-text-muted)]">
                  No comments selected. Switch back to Editor to select comments.
                </p>
              ) : (
                <div className="space-y-2">
                  {selectedEvidenceList.map((ev) => (
                    <div
                      key={ev.commentId}
                      className="rounded-lg border border-[var(--hl-border)] bg-[var(--hl-surface)] p-3 text-xs space-y-1"
                    >
                      <div className="flex items-center justify-between gap-2">
                        <span className="font-semibold text-[var(--hl-text)]">
                          {ev.authorName} ({ev.authorHandle}) • {ev.publishedAt}
                        </span>
                        <SeverityBadge severity={ev.severity} size="sm" />
                      </div>
                      <p className="text-[var(--hl-text)]">&ldquo;{ev.commentText}&rdquo;</p>
                      <p className="text-[11px] text-blue-300">
                        AI Classification: {ev.classification}
                      </p>
                    </div>
                  ))}
                </div>
              )}
            </div>
          </div>
        )}
      </div>
    </ModalDialog>
  );
};
