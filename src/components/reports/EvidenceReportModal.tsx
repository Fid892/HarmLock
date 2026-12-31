import React, { useEffect, useMemo, useState } from 'react';
import {
  AlertCircle,
  AlertTriangle,
  CheckCircle2,
  CheckSquare,
  Download,
  ExternalLink,
  Eye,
  FileCheck2,
  FileEdit,
  Fingerprint,
  Loader2,
  Lock,
  Plus,
  Save,
  ShieldCheck,
  Square,
} from 'lucide-react';
import { useHarmLock } from '../../context/HarmLockContext';
import {
  formatIsoTimestamp,
  mapBackendEvidenceToReportComment,
} from '../../services/evidenceReportApi';
import type {
  CybercrimeReport,
  DetectedVideo,
  ReportEvidenceComment,
  SavedEvidenceRecord,
  SeverityLevel,
  VideoCommentItem,
} from '../../types/harmlock';
import { SeverityBadge } from '../ui/Badges';
import { ModalDialog } from '../ui/ModalDialog';
import { VideoThumbnail } from '../VideoThumbnail';

const SEVERITY_PRIORITY: Record<SeverityLevel, number> = {
  Severe: 4,
  Moderate: 3,
  Low: 2,
  Neither: 1,
};

const savedRecordToSelectableItem = (ev: SavedEvidenceRecord) => ({
  id: `ev-${ev.evidenceId}`,
  backendEvidenceId: ev.evidenceId,
  videoId: ev.videoId || '',
  videoTitle: ev.videoTitle || 'Video title not available',
  channelName: ev.channelName || 'Not available',
  videoUrl: ev.videoUrl,
  authorName: ev.authorName || 'Not available',
  authorHandle: ev.authorHandle || 'Not available',
  publishedAt: ev.commentPublishedAt || 'Not available',
  commentText: ev.commentText,
  classification: ev.classification || 'Not classified',
  severity: (ev.severity || 'Low') as SeverityLevel,
  confidenceScore: ev.confidenceScore ?? undefined,
  explanation: ev.explanation ?? undefined,
  moderationState: ev.moderationState ?? undefined,
  actionTimestamp: ev.actionTimestamp ?? undefined,
  screenshotUrl: ev.screenshotUrl ?? undefined,
  capturedAt: ev.capturedAt,
  sha256Hash: ev.sha256Hash,
  missingFields: ev.missingFields,
  isDemo: false as const,
});

export const EvidenceReportModal: React.FC = () => {
  const {
    evidenceModal,
    closeEvidenceModal,
    videos,
    comments,
    userRole,
    isLiveBackend,
    savedEvidence,
    saveEvidenceItem,
    fetchReportDetails,
    saveReportDraft,
    generateFinalReport,
    downloadReportAsPdf,
  } = useHarmLock();

  const { open, video: initialVideo, draftReport } = evidenceModal;

  const [selectedVideoId, setSelectedVideoId] = useState('');
  const [title, setTitle] = useState('');
  const [incidentSummary, setIncidentSummary] = useState('');
  const [userRemarks, setUserRemarks] = useState('');
  const [selectedCommentIds, setSelectedCommentIds] = useState<string[]>([]);
  const [selectedBackendEvidenceIds, setSelectedBackendEvidenceIds] = useState<number[]>([]);
  const [viewMode, setViewMode] = useState<'edit' | 'preview'>('edit');
  const [generatedResult, setGeneratedResult] = useState<CybercrimeReport | null>(null);
  const [activeDraft, setActiveDraft] = useState<CybercrimeReport | undefined>(draftReport);

  // F8 Manual Genuine Evidence form state (Live Mode testing & real incident entry)
  const [showGenuineForm, setShowGenuineForm] = useState(false);
  const [evCommentText, setEvCommentText] = useState('');
  const [evVideoUrl, setEvVideoUrl] = useState('');
  const [evVideoTitle, setEvVideoTitle] = useState('');
  const [evChannelName, setEvChannelName] = useState('');
  const [evVideoPublishedAt, setEvVideoPublishedAt] = useState('');
  const [evAuthorName, setEvAuthorName] = useState('');
  const [evAuthorHandle, setEvAuthorHandle] = useState('');
  const [evCommentId, setEvCommentId] = useState('');
  const [evCommentPublishedAt, setEvCommentPublishedAt] = useState('');
  const [evSeverity, setEvSeverity] = useState<SeverityLevel | ''>('');
  const [evClassification, setEvClassification] = useState('');
  const [evExplanation, setEvExplanation] = useState('');
  const [evScreenshotUrl, setEvScreenshotUrl] = useState('');
  const [lastSavedEvidence, setLastSavedEvidence] = useState<SavedEvidenceRecord | null>(null);

  const [savingEvidence, setSavingEvidence] = useState(false);
  const [submittingReport, setSubmittingReport] = useState(false);
  const [downloadingPdf, setDownloadingPdf] = useState(false);
  const [modalError, setModalError] = useState<string | null>(null);

  const activeVideo: DetectedVideo | undefined = useMemo(() => {
    if (activeDraft) {
      return videos.find((v) => v.id === activeDraft.videoId);
    }
    if (initialVideo) {
      return videos.find((v) => v.id === selectedVideoId) || initialVideo;
    }
    if (isLiveBackend) {
      return videos.find((v) => v.id === selectedVideoId);
    }
    return videos.find((v) => v.id === selectedVideoId) || videos[0];
  }, [activeDraft, initialVideo, isLiveBackend, selectedVideoId, videos]);

  const videoComments: VideoCommentItem[] = useMemo(() => {
    if (!activeVideo) return [];

    const matched = comments.filter((c) => c.videoId === activeVideo.id);
    if (matched.length > 0) return matched;

    // Illustrative comments are always marked as demo evidence.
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
        confidenceScore: 0,
        explanation:
          'Illustrative demo evidence item generated for newly monitored incident testing.',
        moderationState: 'Pending' as const,
        isOwnChannel: activeVideo.isOwnChannel,
        isDemo: true,
      },
    ];
  }, [activeVideo, comments]);

  const genuinePoolComments = useMemo(
    () => videoComments.filter((c) => c.isDemo === false),
    [videoComments]
  );

  const demoPoolComments = useMemo(
    () => videoComments.filter((c) => c.isDemo !== false),
    [videoComments]
  );

  useEffect(() => {
    if (!open) {
      setGeneratedResult(null);
      setViewMode('edit');
      setModalError(null);
      setLastSavedEvidence(null);
      setShowGenuineForm(false);
      return;
    }

    setModalError(null);
    setLastSavedEvidence(null);

    if (draftReport) {
      setActiveDraft(draftReport);
      setSelectedVideoId(draftReport.videoId);
      setTitle(draftReport.title);
      setIncidentSummary(draftReport.incidentSummary);
      setUserRemarks(draftReport.userRemarks);
      setSelectedCommentIds(draftReport.selectedComments.map((c) => c.commentId));
      setSelectedBackendEvidenceIds(
        draftReport.selectedComments
          .map((c) => c.backendEvidenceId)
          .filter((id): id is number => typeof id === 'number' && id > 0)
      );
      setGeneratedResult(null);
      setViewMode('edit');
      setShowGenuineForm(false);

      if (isLiveBackend && draftReport.backendReportId) {
        void fetchReportDetails(draftReport)
          .then((fresh) => {
            setActiveDraft(fresh);
            setTitle(fresh.title);
            setIncidentSummary(fresh.incidentSummary);
            setUserRemarks(fresh.userRemarks);
            setSelectedBackendEvidenceIds(
              fresh.selectedComments
                .map((c) => c.backendEvidenceId)
                .filter((id): id is number => typeof id === 'number' && id > 0)
            );
          })
          .catch((err) => {
            setModalError(
              err instanceof Error ? err.message : 'Could not refresh draft details.'
            );
          });
      }
    } else {
      setActiveDraft(undefined);
      const targetVideo = initialVideo || (isLiveBackend ? undefined : videos[0]);

      setSelectedVideoId(targetVideo?.id || '');
      setTitle(targetVideo ? targetVideo.title : 'Cyberbullying Incident Report');
      setIncidentSummary(
        targetVideo
          ? `Evidence review for "${targetVideo.title}" (${targetVideo.channelName}), published ${targetVideo.publishedAt}.`
          : ''
      );
      setUserRemarks('');

      // Pre-fill manual genuine evidence video URL only if non-demo/real, else leave blank so user supplies real URL
      setEvCommentText('');
      setEvVideoUrl('');
      setEvVideoTitle('');
      setEvChannelName('');
      setEvVideoPublishedAt('');
      setEvAuthorName('');
      setEvAuthorHandle('');
      setEvCommentId('');
      setEvCommentPublishedAt('');
      setEvSeverity('');
      setEvClassification('');
      setEvExplanation('');
      setEvScreenshotUrl('');

      if (isLiveBackend) {
        const genuineMatches = comments
          .filter(
            (c) =>
              c.videoId === targetVideo?.id &&
              c.isDemo === false &&
              c.severity !== 'Neither'
          )
          .map((c) => c.id);
        setSelectedCommentIds(genuineMatches);
        setSelectedBackendEvidenceIds(
          savedEvidence.length > 0 ? [savedEvidence[0].evidenceId] : []
        );
        setShowGenuineForm(genuineMatches.length === 0 && savedEvidence.length === 0);
      } else {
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
        setSelectedBackendEvidenceIds([]);
        setShowGenuineForm(false);
      }

      setGeneratedResult(null);
      setViewMode('edit');
    }
  }, [
    comments,
    draftReport,
    fetchReportDetails,
    initialVideo,
    isLiveBackend,
    open,
    savedEvidence,
    videos,
  ]);

  const selectedEvidenceList: ReportEvidenceComment[] = useMemo(() => {
    if (activeDraft && activeDraft.backendReportId) {
      return activeDraft.selectedComments;
    }

    if (isLiveBackend) {
      const fromVault = savedEvidence
        .filter((ev) => selectedBackendEvidenceIds.includes(ev.evidenceId))
        .map((ev) =>
          mapBackendEvidenceToReportComment({
            evidence_id: ev.evidenceId,
            incident_id: ev.incidentId,
            user_id: ev.userId,
            comment_id: ev.commentId,
            comment_text: ev.commentText,
            author_name: ev.authorName,
            author_handle: ev.authorHandle,
            comment_published_at: ev.commentPublishedAt,
            video_id: ev.videoId,
            video_title: ev.videoTitle,
            channel_name: ev.channelName,
            video_published_at: ev.videoPublishedAt,
            video_url: ev.videoUrl,
            classification: ev.classification,
            severity: ev.severity,
            confidence_score: ev.confidenceScore,
            explanation: ev.explanation,
            moderation_state: ev.moderationState,
            action_timestamp: ev.actionTimestamp,
            screenshot_url: ev.screenshotUrl,
            missing_fields: ev.missingFields,
            captured_at: ev.capturedAt,
            sha256_hash: ev.sha256Hash,
            is_demo: ev.isDemo,
          })
        );

      const fromGenuineComments = genuinePoolComments
        .filter((c) => selectedCommentIds.includes(c.id))
        .map((c) => ({
          commentId: c.id,
          authorName: c.authorName,
          authorHandle: c.authorHandle,
          commentText: c.commentText,
          publishedAt: c.publishedAt,
          classification: c.classification,
          severity: c.severity,
          confidenceScore: c.confidenceScore,
          explanation: c.explanation,
          moderationState: c.moderationState,
          actionTimestamp: c.actionTimestamp,
          videoUrl: c.videoUrl,
          isDemo: false as const,
        }));

      return [...fromVault, ...fromGenuineComments];
    }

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
        confidenceScore: c.confidenceScore,
        explanation: c.explanation,
        moderationState: c.moderationState,
        actionTimestamp: c.actionTimestamp,
        videoUrl: c.videoUrl,
        isDemo: c.isDemo,
      }));

    if (fromPool.length > 0) return fromPool;

    if (activeDraft && activeDraft.selectedComments.length > 0) {
      return activeDraft.selectedComments.filter((c) =>
        selectedCommentIds.includes(c.commentId)
      );
    }

    return [];
  }, [
    activeDraft,
    genuinePoolComments,
    isLiveBackend,
    savedEvidence,
    selectedBackendEvidenceIds,
    selectedCommentIds,
    videoComments,
  ]);

  const highestSeverity: SeverityLevel = useMemo(() => {
    if (selectedEvidenceList.length === 0) {
      return activeDraft?.highestSeverity || activeVideo?.severity || 'Low';
    }

    return selectedEvidenceList.reduce<SeverityLevel>(
      (best, cur) =>
        SEVERITY_PRIORITY[cur.severity] > SEVERITY_PRIORITY[best]
          ? cur.severity
          : best,
      'Neither'
    );
  }, [activeDraft?.highestSeverity, activeVideo?.severity, selectedEvidenceList]);

  const toggleComment = (commentId: string) => {
    setSelectedCommentIds((prev) =>
      prev.includes(commentId)
        ? prev.filter((id) => id !== commentId)
        : [...prev, commentId]
    );
  };

  const toggleBackendEvidence = (evidenceId: number) => {
    setSelectedBackendEvidenceIds((prev) =>
      prev.includes(evidenceId)
        ? prev.filter((id) => id !== evidenceId)
        : [...prev, evidenceId]
    );
  };

  const handleSaveManualGenuineEvidence = async (e: React.FormEvent) => {
    e.preventDefault();
    setModalError(null);
    if (!evCommentText.trim() || !evVideoUrl.trim()) {
      setModalError('Comment text and Source Video URL are required to save genuine evidence.');
      return;
    }

    setSavingEvidence(true);
    try {
      const saved = await saveEvidenceItem({
        incidentTitle: evVideoTitle.trim() || title.trim() || 'Cyberbullying Incident',
        incidentDescription: incidentSummary.trim() || undefined,
        commentId: evCommentId.trim() || undefined,
        commentText: evCommentText.trim(),
        authorName: evAuthorName.trim() || undefined,
        authorHandle: evAuthorHandle.trim() || undefined,
        commentPublishedAt: evCommentPublishedAt.trim() || undefined,
        videoTitle: evVideoTitle.trim() || undefined,
        channelName: evChannelName.trim() || undefined,
        videoPublishedAt: evVideoPublishedAt.trim() || undefined,
        videoUrl: evVideoUrl.trim(),
        classification: evClassification.trim() || undefined,
        severity: evSeverity || undefined,
        explanation: evExplanation.trim() || undefined,
        screenshotUrl: evScreenshotUrl.trim() || undefined,
        isDemo: false,
      });

      setLastSavedEvidence(saved);
      setSelectedBackendEvidenceIds((prev) =>
        prev.includes(saved.evidenceId) ? prev : [saved.evidenceId, ...prev]
      );
      if (!title.trim() || title === videos[0]?.title) {
        if (saved.videoTitle) setTitle(saved.videoTitle);
      }
      setEvCommentText('');
      setEvCommentId('');
      setEvAuthorName('');
      setEvAuthorHandle('');
      setEvCommentPublishedAt('');
      setEvExplanation('');
      setEvScreenshotUrl('');
      setShowGenuineForm(false);
    } catch (err) {
      setModalError(err instanceof Error ? err.message : 'Failed to save evidence.');
    } finally {
      setSavingEvidence(false);
    }
  };

  const ensureSelectedGenuineEvidenceSaved = async (): Promise<number[]> => {
    const ids = [...selectedBackendEvidenceIds];

    if (!isLiveBackend) return ids;

    // Auto-save any newly selected real (isDemo === false) YouTube comments that aren't in the vault yet
    const unsavedGenuineComments = genuinePoolComments.filter((c) =>
      selectedCommentIds.includes(c.id)
    );

    for (const cmt of unsavedGenuineComments) {
      const alreadySaved = savedEvidence.find(
        (ev) =>
          (ev.commentId && ev.commentId === cmt.id) ||
          (ev.commentText === cmt.commentText && ev.videoUrl === cmt.videoUrl)
      );
      if (alreadySaved) {
        if (!ids.includes(alreadySaved.evidenceId)) {
          ids.push(alreadySaved.evidenceId);
        }
        continue;
      }

      const saved = await saveEvidenceItem({
        incidentTitle: cmt.videoTitle || title.trim() || 'Cyberbullying Incident',
        incidentDescription: incidentSummary.trim() || undefined,
        commentId: cmt.id,
        commentText: cmt.commentText,
        authorName: cmt.authorName,
        authorHandle: cmt.authorHandle,
        commentPublishedAt: cmt.publishedAt,
        videoId: cmt.videoId,
        videoTitle: cmt.videoTitle,
        channelName: cmt.channelName,
        videoPublishedAt: activeVideo?.publishedAt,
        videoUrl: cmt.videoUrl,
        classification: cmt.classification,
        severity: cmt.severity,
        confidenceScore: cmt.confidenceScore,
        explanation: cmt.explanation,
        moderationState: cmt.moderationState,
        actionTimestamp: cmt.actionTimestamp,
        isDemo: false,
      });
      if (!ids.includes(saved.evidenceId)) {
        ids.push(saved.evidenceId);
      }
    }

    return ids;
  };

  const buildPayload = (resolvedEvidenceIds?: number[]) => {
    const firstVaultEvidence = savedEvidence.find((ev) =>
      resolvedEvidenceIds?.includes(ev.evidenceId)
    );

    const useVaultVideo = Boolean(isLiveBackend && firstVaultEvidence);

    return {
      id: activeDraft?.id,
      backendReportId: activeDraft?.backendReportId,
      backendIncidentId: activeDraft?.backendIncidentId ?? firstVaultEvidence?.incidentId,
      evidenceIds: resolvedEvidenceIds,
      title:
        title.trim() ||
        firstVaultEvidence?.videoTitle ||
        activeVideo?.title ||
        'Untitled Report',
      status: 'Draft' as const,
      videoId:
        activeDraft?.videoId ||
        (useVaultVideo ? firstVaultEvidence?.videoId || '' : activeVideo?.id || ''),
      videoTitle:
        activeDraft?.videoTitle ||
        (useVaultVideo ? firstVaultEvidence?.videoTitle || '' : activeVideo?.title || ''),
      videoUrl:
        activeDraft?.videoUrl ||
        (useVaultVideo ? firstVaultEvidence?.videoUrl || '' : activeVideo?.youtubeUrl || ''),
      channelName:
        activeDraft?.channelName ||
        (useVaultVideo ? firstVaultEvidence?.channelName || '' : activeVideo?.channelName || ''),
      videoPublishedAt:
        activeDraft?.videoPublishedAt ||
        (useVaultVideo
          ? firstVaultEvidence?.videoPublishedAt || ''
          : activeVideo?.publishedAt || ''),
      highestSeverity,
      selectedComments: selectedEvidenceList,
      incidentSummary: incidentSummary.trim(),
      userRemarks: userRemarks.trim(),
      ownerRole: userRole,
    };
  };

  const handleSaveDraft = async () => {
    setModalError(null);
    setSubmittingReport(true);
    try {
      const evidenceIds =
        isLiveBackend && !activeDraft?.backendReportId
          ? await ensureSelectedGenuineEvidenceSaved()
          : undefined;
      await saveReportDraft(buildPayload(evidenceIds));
      closeEvidenceModal();
    } catch (err) {
      setModalError(err instanceof Error ? err.message : 'Could not save draft.');
    } finally {
      setSubmittingReport(false);
    }
  };

  const handleGenerateReport = async () => {
    setModalError(null);
    setSubmittingReport(true);
    try {
      const evidenceIds =
        isLiveBackend && !activeDraft?.backendReportId
          ? await ensureSelectedGenuineEvidenceSaved()
          : undefined;

      if (isLiveBackend && !activeDraft?.backendReportId && (!evidenceIds || evidenceIds.length === 0)) {
        setModalError(
          'Select or save at least one genuine evidence record above before generating a backend report. Demo items are blocked.'
        );
        return;
      }

      const created = await generateFinalReport({
        ...buildPayload(evidenceIds),
        status: 'Generated',
      });
      setGeneratedResult(created);
      setViewMode('preview');
    } catch (err) {
      setModalError(err instanceof Error ? err.message : 'Could not generate report.');
    } finally {
      setSubmittingReport(false);
    }
  };

  const handleDownloadGeneratedPdf = async () => {
    if (!generatedResult) return;
    setModalError(null);
    setDownloadingPdf(true);
    try {
      const ok = await downloadReportAsPdf(generatedResult);
      if (!ok) {
        setModalError('PDF export failed. Your generated report remains saved in PostgreSQL.');
      }
    } finally {
      setDownloadingPdf(false);
    }
  };

  const selectableVaultItems = useMemo(
    () => savedEvidence.map(savedRecordToSelectableItem),
    [savedEvidence]
  );

  return (
    <ModalDialog
      open={open}
      onClose={closeEvidenceModal}
      wide
      title={
        generatedResult
          ? `Report Generated — ${generatedResult.reportNumber}`
          : activeDraft
            ? `Edit Draft — ${activeDraft.reportNumber}`
            : 'Collect Evidence & Report Preview'
      }
      subtitle="Select genuine harmful comments, review AI screening notes, and edit summary before saving or generating your report."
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
              disabled={downloadingPdf}
              onClick={() => void handleDownloadGeneratedPdf()}
              className="hl-btn-primary rounded-lg px-4 py-2 text-xs font-semibold cursor-pointer inline-flex items-center gap-1.5 disabled:opacity-60"
            >
              {downloadingPdf ? (
                <Loader2 className="w-3.5 h-3.5 animate-spin" />
              ) : (
                <Download className="w-3.5 h-3.5" />
              )}
              {downloadingPdf ? 'Generating PDF…' : 'Download PDF'}
            </button>
          </>
        ) : (
          <div className="w-full flex flex-wrap items-center justify-between gap-2">
            <button
              type="button"
              disabled={submittingReport}
              onClick={() => setViewMode((m) => (m === 'edit' ? 'preview' : 'edit'))}
              className="inline-flex items-center gap-1.5 rounded-lg border border-[var(--hl-border-strong)] bg-[var(--hl-surface)] hover:bg-[var(--hl-surface-hover)] px-3.5 py-2 text-xs font-medium text-[var(--hl-text)] cursor-pointer disabled:opacity-60"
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
                disabled={submittingReport || savingEvidence}
                onClick={() => void handleSaveDraft()}
                className="inline-flex items-center gap-1.5 rounded-lg border border-[var(--hl-border-strong)] bg-[var(--hl-surface)] hover:bg-[var(--hl-surface-hover)] px-3.5 py-2 text-xs font-semibold text-[var(--hl-text)] cursor-pointer disabled:opacity-60"
              >
                {submittingReport ? (
                  <Loader2 className="w-3.5 h-3.5 animate-spin" />
                ) : (
                  <Save className="w-3.5 h-3.5 text-amber-400" />
                )}
                Save Draft
              </button>

              <button
                type="button"
                disabled={submittingReport || savingEvidence}
                onClick={() => void handleGenerateReport()}
                className="hl-btn-primary rounded-lg px-4 py-2 text-xs font-semibold cursor-pointer inline-flex items-center gap-1.5 disabled:opacity-60"
              >
                {submittingReport ? (
                  <Loader2 className="w-3.5 h-3.5 animate-spin" />
                ) : (
                  <FileCheck2 className="w-3.5 h-3.5" />
                )}
                Generate Report
              </button>
            </div>
          </div>
        )
      }
    >
      <div className="space-y-5">
        {/* Legal / AI Classification Disclaimer */}
        <div className="rounded-xl hl-pill-warning px-3.5 py-2.5 flex items-start gap-2.5 text-xs">
          <AlertCircle className="w-4 h-4 shrink-0 mt-0.5" />
          <span>
            <strong>Advisory Notice:</strong> AI classifications and severity assessments are automated screening indicators for evidence organization—they are{' '}
            <strong className="text-[var(--hl-text)]">not legal conclusions</strong>.
          </span>
        </div>

        {modalError && (
          <div className="rounded-xl hl-pill-danger px-3.5 py-2.5 flex items-start gap-2 text-xs">
            <AlertTriangle className="w-4 h-4 shrink-0 mt-0.5" />
            <span>{modalError}</span>
          </div>
        )}

        {lastSavedEvidence && (
          <div className="rounded-xl hl-pill-success px-3.5 py-3 text-xs space-y-1">
            <div className="font-semibold flex items-center gap-1.5">
              <CheckCircle2 className="w-4 h-4 shrink-0" />
              Genuine Evidence #{lastSavedEvidence.evidenceId} Saved &amp; Locked
            </div>
            <div className="text-[11px]">
              <strong>Captured At:</strong> {formatIsoTimestamp(lastSavedEvidence.capturedAt)}
            </div>
            <div className="font-mono-code text-[10px] break-all">
              <strong>SHA-256:</strong> {lastSavedEvidence.sha256Hash}
            </div>
            {lastSavedEvidence.missingFields.length > 0 && (
              <div className="text-[11px] text-amber-300">
                <strong>Missing source fields flagged (not fabricated):</strong>{' '}
                {lastSavedEvidence.missingFields.join(', ')}
              </div>
            )}
          </div>
        )}

        {/* Video Selector (Demo Mode / Video Context) */}
        {!initialVideo && !activeDraft && (
          <div>
            <label
              htmlFor="ev-video-select"
              className="block text-xs font-semibold text-[var(--hl-text-secondary)] mb-1"
            >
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
                    .filter(
                      (c) =>
                        c.videoId === nextVid.id &&
                        c.severity !== 'Neither' &&
                        (!isLiveBackend || c.isDemo === false)
                    )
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
              {isLiveBackend && <option value="">None (use genuine evidence source)</option>}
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
                Channel:{' '}
                <span className="text-[var(--hl-text)] font-medium">
                  {activeVideo.channelName}
                </span>{' '}
                • Published:{' '}
                <span className="text-[var(--hl-text)]">
                  {activeVideo.publishedAt}
                </span>{' '}
                ({activeVideo.publishedRelative})
              </div>

              <a
                href={activeVideo.youtubeUrl}
                target="_blank"
                rel="noopener noreferrer"
                className="inline-flex items-center gap-1 text-xs text-[var(--hl-accent-fg)] hover:underline break-all"
              >
                {activeVideo.youtubeUrl}
                <ExternalLink className="w-3 h-3 shrink-0" />
              </a>
            </div>
          </div>
        )}

        {viewMode === 'edit' && !generatedResult ? (
          <>
            {/* F8: IMMUTABLE LINKED EVIDENCE WHEN EDITING AN EXISTING BACKEND DRAFT */}
            {activeDraft?.backendReportId ? (
              <div className="space-y-2.5">
                <div className="flex items-center justify-between gap-2">
                  <h3 className="text-xs font-semibold uppercase tracking-wider text-[var(--hl-text-secondary)] flex items-center gap-1.5">
                    <Lock className="w-3.5 h-3.5 text-emerald-400" />
                    Immutable Linked Evidence ({activeDraft.selectedComments.length})
                  </h3>
                  <span className="rounded-full hl-pill-success px-2.5 py-0.5 text-[10px] font-semibold">
                    Read-Only Snapshot
                  </span>
                </div>
                <p className="text-[11px] text-[var(--hl-text-secondary)]">
                  Per HarmLock integrity policy, preserved evidence comments and SHA-256 hashes cannot be altered while reviewing or editing a report.
                </p>
                <div className="space-y-2 max-h-56 overflow-y-auto pr-1">
                  {activeDraft.selectedComments.map((ev, idx) => (
                    <div
                      key={`${ev.commentId}-${idx}`}
                      className="rounded-xl border border-[var(--hl-border)] bg-[var(--hl-surface-muted)] p-3 text-xs space-y-1"
                    >
                      <div className="flex flex-wrap items-center justify-between gap-2">
                        <span className="font-semibold text-[var(--hl-text)]">
                          {ev.backendEvidenceId ? `EV-${ev.backendEvidenceId} • ` : ''}
                          {ev.authorName} ({ev.authorHandle}) • {ev.publishedAt}
                        </span>
                        <SeverityBadge severity={ev.severity} size="sm" />
                      </div>
                      <p className="text-[var(--hl-text)]">&ldquo;{ev.commentText}&rdquo;</p>
                      {ev.capturedAt && (
                        <div className="text-[11px] text-[var(--hl-text-secondary)]">
                          Captured At: {formatIsoTimestamp(ev.capturedAt)}
                        </div>
                      )}
                      {ev.sha256Hash && (
                        <div className="font-mono-code text-[10px] text-[var(--hl-text-muted)] break-all">
                          SHA-256: {ev.sha256Hash}
                        </div>
                      )}
                    </div>
                  ))}
                </div>
              </div>
            ) : (
              <>
                {/* F8: LIVE BACKEND GENUINE EVIDENCE VAULT + MANUAL ENTRY */}
                {isLiveBackend && (
                  <div className="space-y-3 rounded-xl border border-[var(--hl-accent-border)] bg-[var(--hl-accent-bg)]/30 p-3.5">
                    <div className="flex flex-wrap items-center justify-between gap-2">
                      <div>
                        <h3 className="text-xs font-bold text-[var(--hl-text)] flex items-center gap-1.5">
                          <ShieldCheck className="w-4 h-4 text-emerald-400" />
                          Digital Evidence Vault (F8 — Genuine Only)
                        </h3>
                        <p className="text-[11px] text-[var(--hl-text-secondary)]">
                          Select saved immutable evidence or add genuine incident evidence. Demo comments are rejected.
                        </p>
                      </div>
                      <button
                        type="button"
                        onClick={() => setShowGenuineForm((prev) => !prev)}
                        className="inline-flex items-center gap-1 rounded-lg border border-[var(--hl-border-strong)] bg-[var(--hl-surface)] hover:bg-[var(--hl-surface-hover)] px-2.5 py-1.5 text-xs font-semibold text-[var(--hl-text)] cursor-pointer"
                      >
                        <Plus className="w-3.5 h-3.5 text-[var(--hl-accent-fg)]" />
                        {showGenuineForm ? 'Hide Genuine Form' : 'Add Genuine Evidence'}
                      </button>
                    </div>

                    {showGenuineForm && (
                      <form
                        onSubmit={(e) => void handleSaveManualGenuineEvidence(e)}
                        className="rounded-xl border border-[var(--hl-border)] bg-[var(--hl-surface)] p-3.5 space-y-3 text-xs"
                      >
                        <div className="text-[11px] text-[var(--hl-text-secondary)]">
                          Leave unknown optional metadata blank—HarmLock never invents missing fields and flags them transparently.
                        </div>
                        <div>
                          <label className="block font-semibold text-[var(--hl-text-secondary)] mb-1">
                            Original Comment Text <span className="text-red-400">*</span>
                          </label>
                          <textarea
                            rows={2}
                            required
                            value={evCommentText}
                            onChange={(e) => setEvCommentText(e.target.value)}
                            placeholder="Paste exact abusive comment text to preserve with SHA-256 hash..."
                            className="hl-textarea"
                          />
                        </div>
                        <div className="grid grid-cols-1 sm:grid-cols-2 gap-2.5">
                          <div>
                            <label className="block font-semibold text-[var(--hl-text-secondary)] mb-1">
                              Source YouTube Video URL <span className="text-red-400">*</span>
                            </label>
                            <input
                              type="url"
                              required
                              value={evVideoUrl}
                              onChange={(e) => setEvVideoUrl(e.target.value)}
                              placeholder="https://www.youtube.com/watch?v=..."
                              className="hl-input"
                            />
                          </div>
                          <div>
                            <label className="block font-semibold text-[var(--hl-text-secondary)] mb-1">
                              Video Title (optional)
                            </label>
                            <input
                              type="text"
                              value={evVideoTitle}
                              onChange={(e) => setEvVideoTitle(e.target.value)}
                              placeholder="Leave blank if unavailable"
                              className="hl-input"
                            />
                          </div>
                          <div>
                            <label className="block font-semibold text-[var(--hl-text-secondary)] mb-1">
                              Author Name (optional)
                            </label>
                            <input
                              type="text"
                              value={evAuthorName}
                              onChange={(e) => setEvAuthorName(e.target.value)}
                              className="hl-input"
                            />
                          </div>
                          <div>
                            <label className="block font-semibold text-[var(--hl-text-secondary)] mb-1">
                              Author Handle (optional)
                            </label>
                            <input
                              type="text"
                              value={evAuthorHandle}
                              onChange={(e) => setEvAuthorHandle(e.target.value)}
                              placeholder="@handle"
                              className="hl-input"
                            />
                          </div>
                          <div>
                            <label className="block font-semibold text-[var(--hl-text-secondary)] mb-1">
                              Comment ID (optional)
                            </label>
                            <input
                              type="text"
                              value={evCommentId}
                              onChange={(e) => setEvCommentId(e.target.value)}
                              className="hl-input"
                            />
                          </div>
                          <div>
                            <label className="block font-semibold text-[var(--hl-text-secondary)] mb-1">
                              Comment Timestamp (optional)
                            </label>
                            <input
                              type="text"
                              value={evCommentPublishedAt}
                              onChange={(e) => setEvCommentPublishedAt(e.target.value)}
                              placeholder="e.g., 2026-12-29T14:20:00Z"
                              className="hl-input"
                            />
                          </div>
                          <div>
                            <label className="block font-semibold text-[var(--hl-text-secondary)] mb-1">
                              Channel Name (optional)
                            </label>
                            <input
                              type="text"
                              value={evChannelName}
                              onChange={(e) => setEvChannelName(e.target.value)}
                              className="hl-input"
                            />
                          </div>
                          <div>
                            <label className="block font-semibold text-[var(--hl-text-secondary)] mb-1">
                              Severity (optional)
                            </label>
                            <select
                              value={evSeverity}
                              onChange={(e) =>
                                setEvSeverity(e.target.value as SeverityLevel | '')
                              }
                              className="hl-select"
                            >
                              <option value="">Not classified</option>
                              <option value="Severe">Severe</option>
                              <option value="Moderate">Moderate</option>
                              <option value="Low">Low</option>
                              <option value="Neither">Neither</option>
                            </select>
                          </div>
                          <div>
                            <label className="block font-semibold text-[var(--hl-text-secondary)] mb-1">
                              AI / Incident Classification (optional)
                            </label>
                            <input
                              type="text"
                              value={evClassification}
                              onChange={(e) => setEvClassification(e.target.value)}
                              className="hl-input"
                            />
                          </div>
                          <div>
                            <label className="block font-semibold text-[var(--hl-text-secondary)] mb-1">
                              Screenshot URL / Reference (optional)
                            </label>
                            <input
                              type="text"
                              value={evScreenshotUrl}
                              onChange={(e) => setEvScreenshotUrl(e.target.value)}
                              className="hl-input"
                            />
                          </div>
                        </div>
                        <div className="flex justify-end gap-2">
                          <button
                            type="button"
                            onClick={() => setShowGenuineForm(false)}
                            className="rounded-lg border border-[var(--hl-border-strong)] px-3 py-1.5 font-medium text-[var(--hl-text-secondary)] cursor-pointer"
                          >
                            Cancel
                          </button>
                          <button
                            type="submit"
                            disabled={savingEvidence}
                            className="hl-btn-primary rounded-lg px-3.5 py-1.5 font-semibold cursor-pointer inline-flex items-center gap-1.5 disabled:opacity-60"
                          >
                            {savingEvidence ? (
                              <Loader2 className="w-3.5 h-3.5 animate-spin" />
                            ) : (
                              <Lock className="w-3.5 h-3.5" />
                            )}
                            {savingEvidence ? 'Hashing & Saving…' : 'Save Evidence to Vault'}
                          </button>
                        </div>
                      </form>
                    )}

                    {selectableVaultItems.length > 0 && (
                      <div className="space-y-2 max-h-56 overflow-y-auto pr-1">
                        {selectableVaultItems.map((ev) => {
                          const checked = selectedBackendEvidenceIds.includes(
                            ev.backendEvidenceId
                          );
                          return (
                            <div
                              key={ev.id}
                              onClick={() => toggleBackendEvidence(ev.backendEvidenceId)}
                              role="checkbox"
                              aria-checked={checked}
                              tabIndex={0}
                              onKeyDown={(e) => {
                                if (e.key === ' ' || e.key === 'Enter') {
                                  e.preventDefault();
                                  toggleBackendEvidence(ev.backendEvidenceId);
                                }
                              }}
                              className={`rounded-xl border p-3 cursor-pointer transition-colors ${
                                checked
                                  ? 'border-[var(--hl-indigo)] bg-[var(--hl-surface)]'
                                  : 'border-[var(--hl-border)] bg-[var(--hl-surface-muted)] hover:border-[var(--hl-border-strong)]'
                              }`}
                            >
                              <div className="flex items-start gap-3">
                                <span className="mt-0.5 text-[var(--hl-accent-fg)] shrink-0">
                                  {checked ? (
                                    <CheckSquare className="w-4 h-4" />
                                  ) : (
                                    <Square className="w-4 h-4 text-[var(--hl-text-muted)]" />
                                  )}
                                </span>
                                <div className="flex-1 min-w-0 space-y-1 text-xs">
                                  <div className="flex flex-wrap items-center justify-between gap-2">
                                    <span>
                                      <span className="font-mono-code font-semibold text-emerald-400 mr-1.5">
                                        EV-{ev.backendEvidenceId}
                                      </span>
                                      <span className="font-semibold text-[var(--hl-text)]">
                                        {ev.authorName} ({ev.authorHandle})
                                      </span>{' '}
                                      <span className="text-[var(--hl-text-muted)]">
                                        • {ev.publishedAt}
                                      </span>
                                    </span>
                                    <SeverityBadge severity={ev.severity} size="sm" />
                                  </div>
                                  <p className="text-[var(--hl-text)]">
                                    &ldquo;{ev.commentText}&rdquo;
                                  </p>
                                  <div className="text-[11px] text-[var(--hl-text-secondary)]">
                                    Captured: {formatIsoTimestamp(ev.capturedAt)}
                                  </div>
                                  <div className="font-mono-code text-[10px] text-[var(--hl-text-muted)] break-all flex items-center gap-1">
                                    <Fingerprint className="w-3 h-3 shrink-0 text-[var(--hl-accent-fg)]" />
                                    <span>SHA-256: {ev.sha256Hash}</span>
                                  </div>
                                  {ev.missingFields.length > 0 && (
                                    <div className="text-[10px] text-amber-400">
                                      Missing fields: {ev.missingFields.join(', ')}
                                    </div>
                                  )}
                                </div>
                              </div>
                            </div>
                          );
                        })}
                      </div>
                    )}
                  </div>
                )}

                {/* Detected Comments Pool (Real YouTube comments selectable in Live Mode; Demo comments active in Demo Mode) */}
                <div className="space-y-2.5">
                  <div className="flex items-center justify-between gap-2">
                    <h3 className="text-xs font-semibold uppercase tracking-wider text-[var(--hl-text-secondary)]">
                      {isLiveBackend
                        ? `Detected Video Comments (${genuinePoolComments.length} genuine, ${demoPoolComments.length} demo blocked)`
                        : `Detected Comments (${selectedCommentIds.length} of ${videoComments.length} selected)`}
                    </h3>

                    {!isLiveBackend && (
                      <div className="flex items-center gap-2 text-xs">
                        <button
                          type="button"
                          onClick={() =>
                            setSelectedCommentIds(videoComments.map((c) => c.id))
                          }
                          className="text-[var(--hl-accent-fg)] hover:underline cursor-pointer"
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
                    )}
                  </div>

                  <div className="space-y-2 max-h-64 overflow-y-auto pr-1">
                    {videoComments.map((c) => {
                      const isDemoItem = c.isDemo !== false;
                      const blockedInLive = isLiveBackend && isDemoItem;
                      const checked =
                        !blockedInLive && selectedCommentIds.includes(c.id);

                      return (
                        <div
                          key={c.id}
                          onClick={() => {
                            if (!blockedInLive) toggleComment(c.id);
                          }}
                          role="checkbox"
                          aria-checked={checked}
                          aria-disabled={blockedInLive}
                          tabIndex={blockedInLive ? -1 : 0}
                          onKeyDown={(e) => {
                            if (!blockedInLive && (e.key === ' ' || e.key === 'Enter')) {
                              e.preventDefault();
                              toggleComment(c.id);
                            }
                          }}
                          className={`rounded-xl border p-3 transition-colors ${
                            blockedInLive
                              ? 'border-[var(--hl-border)] bg-[var(--hl-surface-muted)]/60 opacity-65 cursor-not-allowed'
                              : checked
                                ? 'border-[var(--hl-indigo)] bg-[var(--hl-accent-bg)]/60 cursor-pointer'
                                : 'border-[var(--hl-border)] bg-[var(--hl-surface-muted)] hover:border-[var(--hl-border-strong)] cursor-pointer'
                          }`}
                        >
                          <div className="flex items-start gap-3">
                            <span className="mt-0.5 text-[var(--hl-accent-fg)] shrink-0">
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
                                  <span className="text-[var(--hl-text-muted)]">
                                    {c.authorHandle}
                                  </span>{' '}
                                  <span className="text-[var(--hl-text-muted)]">
                                    • {c.publishedAt}
                                  </span>
                                </div>

                                <SeverityBadge severity={c.severity} size="sm" />
                              </div>

                              <p className="text-xs text-[var(--hl-text)] leading-relaxed">
                                &ldquo;{c.commentText}&rdquo;
                              </p>

                              <div className="text-[11px] text-[var(--hl-text-secondary)]">
                                <span className="font-medium text-[var(--hl-accent-fg)]">
                                  AI Classification: {c.classification}
                                </span>

                                {c.explanation && (
                                  <span className="block text-[var(--hl-text-muted)] mt-0.5">
                                    Rationale: {c.explanation}
                                  </span>
                                )}

                                {isDemoItem && (
                                  <span className="block mt-1 text-amber-500">
                                    {isLiveBackend
                                      ? 'Demo content — rejected by backend F8 policy. Use "Add Genuine Evidence" above.'
                                      : 'Demo content — not verified source evidence.'}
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
              </>
            )}

            {/* Editable Report Fields */}
            <div className="space-y-3">
              <div>
                <label
                  htmlFor="rep-title"
                  className="block text-xs font-semibold text-[var(--hl-text-secondary)] mb-1"
                >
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
                <label
                  htmlFor="rep-summary"
                  className="block text-xs font-semibold text-[var(--hl-text-secondary)] mb-1"
                >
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
                <label
                  htmlFor="rep-remarks"
                  className="block text-xs font-semibold text-[var(--hl-text-secondary)] mb-1"
                >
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
          /* Report Preview */
          <div className="rounded-xl border border-[var(--hl-border-strong)] bg-[var(--hl-surface-muted)] p-5 space-y-4">
            <div className="flex flex-wrap items-start justify-between gap-3 border-b border-[var(--hl-border)] pb-3">
              <div>
                <div className="text-[11px] font-mono-code uppercase text-[var(--hl-accent-fg)]">
                  {generatedResult?.reportNumber ||
                    activeDraft?.reportNumber ||
                    'PREVIEW DRAFT'}
                </div>

                <h3 className="text-lg font-bold text-[var(--hl-text)] mt-0.5">
                  {generatedResult?.title || title}
                </h3>
              </div>

              <SeverityBadge
                severity={generatedResult?.highestSeverity || highestSeverity}
              />
            </div>

            {generatedResult?.missingFields && generatedResult.missingFields.length > 0 && (
              <div className="rounded-lg hl-pill-warning p-2.5 text-[11px]">
                <strong>Missing fields noted (not fabricated):</strong>{' '}
                {generatedResult.missingFields.join(', ')}
              </div>
            )}

            <div className="space-y-2 text-xs">
              <div>
                <div className="font-semibold text-[var(--hl-text-secondary)] uppercase text-[11px]">
                  Incident Summary
                </div>

                <p className="text-[var(--hl-text)] mt-1 leading-relaxed">
                  {generatedResult?.incidentSummary ||
                    incidentSummary ||
                    'No summary provided.'}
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
                Included Comment Evidence (
                {(generatedResult?.selectedComments || selectedEvidenceList).length})
              </div>

              {(generatedResult?.selectedComments || selectedEvidenceList).length === 0 ? (
                <p className="text-xs text-[var(--hl-text-muted)]">
                  No evidence selected. Switch back to Editor to select or add genuine evidence.
                </p>
              ) : (
                <div className="space-y-2">
                  {(generatedResult?.selectedComments || selectedEvidenceList).map(
                    (ev, idx) => (
                      <div
                        key={`${ev.commentId}-${idx}`}
                        className="rounded-lg border border-[var(--hl-border)] bg-[var(--hl-surface)] p-3 text-xs space-y-1"
                      >
                        <div className="flex items-center justify-between gap-2">
                          <span className="font-semibold text-[var(--hl-text)]">
                            {ev.backendEvidenceId ? `EV-${ev.backendEvidenceId} • ` : ''}
                            {ev.authorName} ({ev.authorHandle}) • {ev.publishedAt}
                          </span>

                          <SeverityBadge severity={ev.severity} size="sm" />
                        </div>

                        <p className="text-[var(--hl-text)]">
                          &ldquo;{ev.commentText}&rdquo;
                        </p>

                        <p className="text-[11px] text-[var(--hl-accent-fg)]">
                          AI Classification: {ev.classification}
                        </p>

                        {ev.capturedAt && (
                          <p className="text-[11px] text-[var(--hl-text-secondary)]">
                            Captured: {formatIsoTimestamp(ev.capturedAt)}
                          </p>
                        )}
                        {ev.sha256Hash && (
                          <p className="font-mono-code text-[10px] text-[var(--hl-text-muted)] break-all">
                            SHA-256: {ev.sha256Hash}
                          </p>
                        )}
                      </div>
                    )
                  )}
                </div>
              )}
            </div>
          </div>
        )}
      </div>
    </ModalDialog>
  );
};
