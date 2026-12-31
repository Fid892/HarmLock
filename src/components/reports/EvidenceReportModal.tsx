import React, { useEffect, useMemo, useState } from 'react';
import {
  AlertCircle,
  AlertTriangle,
  CheckSquare,
  Clock,
  Download,
  ExternalLink,
  Eye,
  FileCheck2,
  FileEdit,
  Loader2,
  PlusCircle,
  Save,
  ShieldCheck,
  Square,
} from 'lucide-react';
import { useHarmLock } from '../../context/HarmLockContext';
import { isLiveBackendConfigured } from '../../services/apiClient';
import {
  createReport,
  listEvidence,
  listIncidents,
  mapBackendReportToUi,
  updateReport,
  type BackendEvidence,
  type BackendIncident,
} from '../../services/evidenceReportService';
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

const LiveEvidenceReportModal: React.FC = () => {
  const {
    evidenceModal,
    closeEvidenceModal,
    upsertLocalReport,
    saveManualGenuineEvidence,
    finalizeBackendReport,
    downloadReportAsPdf,
    navigate,
    pushToast,
  } = useHarmLock();
  const {
    open,
    draftReport,
    liveIncidentId,
    liveInitialTitle,
    liveInitialSummary,
    livePreselectedEvidenceIds,
  } = evidenceModal;

  const isEditingExisting = Boolean(draftReport?.isLive && draftReport.backendReportId);
  const isFinalizedLocked = Boolean(
    draftReport?.isLive && draftReport.status === 'Generated'
  );

  const [incidents, setIncidents] = useState<BackendIncident[]>([]);
  const [incidentsLoading, setIncidentsLoading] = useState(false);
  const [selectedIncidentId, setSelectedIncidentId] = useState<number | null>(null);

  const [evidenceItems, setEvidenceItems] = useState<BackendEvidence[]>([]);
  const [evidenceLoading, setEvidenceLoading] = useState(false);
  const [selectedEvidenceIds, setSelectedEvidenceIds] = useState<number[]>([]);

  const [title, setTitle] = useState('');
  const [summary, setSummary] = useState('');
  const [remarks, setRemarks] = useState('');
  const [submittingReport, setSubmittingReport] = useState(false);
  const [formError, setFormError] = useState<string | null>(null);
  const [generatedReport, setGeneratedReport] = useState<CybercrimeReport | null>(null);
  const [downloadingPdf, setDownloadingPdf] = useState(false);

  const [showManualForm, setShowManualForm] = useState(false);
  const [manualSubmitting, setManualSubmitting] = useState(false);
  const [manualVideoUrl, setManualVideoUrl] = useState('');
  const [manualVideoTitle, setManualVideoTitle] = useState('');
  const [manualChannelName, setManualChannelName] = useState('');
  const [manualAuthorName, setManualAuthorName] = useState('');
  const [manualAuthorHandle, setManualAuthorHandle] = useState('');
  const [manualCommentId, setManualCommentId] = useState('');
  const [manualCommentText, setManualCommentText] = useState('');
  const [manualPublishedAt, setManualPublishedAt] = useState('');
  const [manualSeverity, setManualSeverity] = useState<SeverityLevel>('Moderate');
  const [manualConfidence, setManualConfidence] = useState('0.85');

  const loadIncidentsForModal = async (preferredId?: number | null) => {
    setIncidentsLoading(true);
    setFormError(null);
    try {
      const res = await listIncidents();
      if (!res.ok || !res.data) {
        setFormError(res.error || 'Could not load incidents from backend.');
        return;
      }
      setIncidents(res.data);
      if (preferredId && res.data.some((i) => i.id === preferredId)) {
        setSelectedIncidentId(preferredId);
      } else if (res.data.length > 0) {
        setSelectedIncidentId((prev) =>
          prev && res.data!.some((i) => i.id === prev) ? prev : res.data![0].id
        );
      } else {
        setSelectedIncidentId(null);
      }
    } finally {
      setIncidentsLoading(false);
    }
  };

  useEffect(() => {
    if (!open) {
      setGeneratedReport(null);
      setFormError(null);
      setShowManualForm(false);
      return;
    }

    if (draftReport?.isLive && draftReport.backendReportId) {
      setTitle(draftReport.title);
      setSummary(draftReport.incidentSummary);
      setRemarks(draftReport.userRemarks);
      const initialIds = draftReport.selectedComments
        .map((c) => c.backendEvidenceId)
        .filter((id): id is number => typeof id === 'number');
      setSelectedEvidenceIds(initialIds);
      void loadIncidentsForModal(draftReport.backendIncidentId ?? null);
    } else if (liveIncidentId) {
      setTitle(liveInitialTitle || '');
      setSummary(liveInitialSummary || '');
      setRemarks('');
      setSelectedEvidenceIds(livePreselectedEvidenceIds || []);
      void loadIncidentsForModal(liveIncidentId);
    } else {
      setTitle('');
      setSummary('');
      setRemarks('');
      setSelectedEvidenceIds([]);
      void loadIncidentsForModal(null);
    }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [open, draftReport?.id, liveIncidentId]);

  useEffect(() => {
    if (!open || !selectedIncidentId) {
      setEvidenceItems([]);
      return;
    }
    let cancelled = false;
    (async () => {
      setEvidenceLoading(true);
      try {
        const res = await listEvidence(selectedIncidentId);
        if (cancelled) return;
        if (!res.ok || !res.data) {
          setFormError(res.error || 'Could not load collected evidence timeline.');
          return;
        }
        setEvidenceItems(res.data);
        setSelectedEvidenceIds((prev) => {
          const valid = prev.filter((id) => res.data!.some((e) => e.id === id));
          if (valid.length > 0) return valid;
          // Auto-select harmful evidence when opening a freshly collected incident
          if (!draftReport && res.data!.length > 0) {
            return res.data!.map((e) => e.id);
          }
          return valid;
        });
      } finally {
        if (!cancelled) setEvidenceLoading(false);
      }
    })();
    return () => {
      cancelled = true;
    };
  }, [open, selectedIncidentId, draftReport]);

  const toggleEvidence = (id: number) => {
    if (isEditingExisting || isFinalizedLocked) return;
    setSelectedEvidenceIds((prev) =>
      prev.includes(id) ? prev.filter((item) => item !== id) : [...prev, id]
    );
  };

  const handleManualEvidenceSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    setFormError(null);
    if (!manualCommentText.trim()) {
      setFormError('Comment text is required to save genuine evidence.');
      return;
    }
    if (!manualVideoUrl.trim()) {
      setFormError('A valid YouTube Video URL (http:// or https://) is required to save genuine evidence.');
      return;
    }
    const parsedConf = Number.parseFloat(manualConfidence);
    const mlConfidence =
      Number.isFinite(parsedConf) && parsedConf >= 0 && parsedConf <= 1 ? parsedConf : undefined;

    setManualSubmitting(true);
    try {
      const incidentTitle =
        incidents.find((i) => i.id === selectedIncidentId)?.title ||
        manualVideoTitle.trim() ||
        'Manual Genuine Evidence Incident';

      const res = await saveManualGenuineEvidence({
        incidentId: selectedIncidentId,
        incidentTitle,
        payload: {
          comment_text: manualCommentText.trim(),
          comment_id: manualCommentId.trim() || undefined,
          author_name: manualAuthorName.trim() || undefined,
          author_handle: manualAuthorHandle.trim() || undefined,
          comment_published_at: manualPublishedAt.trim() || undefined,
          video_url: manualVideoUrl.trim(),
          video_title: manualVideoTitle.trim() || undefined,
          channel_name: manualChannelName.trim() || undefined,
          ml_severity: manualSeverity,
          ml_confidence: mlConfidence,
          is_demo: false,
        },
      });

      if (!res.ok || !res.evidence || !res.incidentId) {
        setFormError(res.error || 'Could not save genuine evidence.');
        return;
      }

      const targetIncidentId = res.incidentId;
      await loadIncidentsForModal(targetIncidentId);
      const evRes = await listEvidence(targetIncidentId);
      if (evRes.ok && evRes.data) {
        setEvidenceItems(evRes.data);
      }
      setSelectedEvidenceIds((prev) =>
        prev.includes(res.evidence!.id) ? prev : [...prev, res.evidence!.id]
      );
      setManualCommentId('');
      setManualCommentText('');
      setShowManualForm(false);
    } finally {
      setManualSubmitting(false);
    }
  };

  const handleSubmitReport = async (targetStatus: 'Draft' | 'Generated') => {
    setFormError(null);
    if (isFinalizedLocked) {
      setFormError('Finalized reports are immutable and cannot be edited.');
      return;
    }
    if (!selectedIncidentId) {
      setFormError(
        'No incident with collected evidence selected. Use Search & Detect → Collect Evidence or add genuine evidence manually.'
      );
      return;
    }
    if (!title.trim()) {
      setFormError('Please enter a report title.');
      return;
    }
    if (targetStatus === 'Generated' && selectedEvidenceIds.length === 0) {
      setFormError('Select at least one collected evidence record to generate a report.');
      return;
    }

    setSubmittingReport(true);
    try {
      if (isEditingExisting && draftReport?.backendReportId) {
        const patchRes = await updateReport(draftReport.backendReportId, {
          title: title.trim(),
          summary: summary.trim(),
          remarks: remarks.trim(),
        });

        if (!patchRes.ok || !patchRes.data) {
          setFormError(patchRes.error || 'Could not update draft report.');
          return;
        }

        const updatedUi = mapBackendReportToUi(patchRes.data);
        upsertLocalReport(updatedUi);

        if (targetStatus === 'Draft') {
          pushToast({
            variant: 'success',
            title: 'Draft updated',
            description: `"${updatedUi.title}" saved securely to the backend.`,
          });
          closeEvidenceModal();
          return;
        }

        const finRes = await finalizeBackendReport(updatedUi);
        if (!finRes.ok || !finRes.report) {
          setFormError(finRes.error || 'Draft was saved, but finalization failed.');
          return;
        }
        setGeneratedReport(finRes.report);
        return;
      }

      const res = await createReport({
        incident_id: selectedIncidentId,
        title: title.trim(),
        summary: summary.trim(),
        remarks: remarks.trim(),
        status: targetStatus,
        evidence_ids: selectedEvidenceIds,
      });

      if (!res.ok || !res.data) {
        setFormError(res.error || 'Could not save report to backend.');
        return;
      }

      const mapped = mapBackendReportToUi(res.data);
      upsertLocalReport(mapped);

      if (targetStatus === 'Draft') {
        pushToast({
          variant: 'success',
          title: 'Saved as Draft',
          description: `"${mapped.title}" saved securely to the backend.`,
        });
        closeEvidenceModal();
      } else {
        setGeneratedReport(mapped);
        pushToast({
          variant: 'success',
          title: 'Report generated',
          description: `${mapped.reportNumber} is ready to view or download as PDF.`,
        });
      }
    } finally {
      setSubmittingReport(false);
    }
  };

  const handleDownloadGeneratedPdf = async () => {
    if (!generatedReport) return;
    setDownloadingPdf(true);
    setFormError(null);
    try {
      const res = await downloadReportAsPdf(generatedReport);
      if (!res.ok) {
        setFormError(res.error || 'Could not download report PDF.');
      }
    } finally {
      setDownloadingPdf(false);
    }
  };

  const firstVideoMeta = evidenceItems.find(
    (e) => e.video_title || e.video_id || e.channel_name || e.video_url
  );

  return (
    <ModalDialog
      open={open}
      onClose={closeEvidenceModal}
      wide
      title={
        generatedReport
          ? `Report Generated — ${generatedReport.reportNumber}`
          : draftReport?.isLive
          ? `Edit Report — ${draftReport.reportNumber}`
          : 'Collected Evidence Timeline & Report'
      }
      subtitle="Review evidence automatically collected from monitored YouTube videos and generate your cybercrime report."
      footer={
        generatedReport ? (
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
          </>
        ) : isFinalizedLocked ? (
          <div className="w-full flex items-center justify-end">
            <button
              type="button"
              onClick={closeEvidenceModal}
              className="rounded-lg border border-[var(--hl-border-strong)] px-3.5 py-2 text-xs font-medium text-[var(--hl-text)] hover:bg-[var(--hl-surface-hover)] cursor-pointer"
            >
              Close
            </button>
          </div>
        ) : (
          <div className="w-full flex flex-wrap items-center justify-end gap-2">
            <button
              type="button"
              disabled={submittingReport}
              onClick={closeEvidenceModal}
              className="rounded-lg border border-[var(--hl-border-strong)] px-3.5 py-2 text-xs font-medium text-[var(--hl-text)] hover:bg-[var(--hl-surface-hover)] cursor-pointer disabled:opacity-60"
            >
              Cancel
            </button>
            <button
              type="button"
              disabled={submittingReport || !selectedIncidentId}
              onClick={() => void handleSubmitReport('Draft')}
              className="inline-flex items-center gap-1.5 rounded-lg border border-[var(--hl-border-strong)] bg-[var(--hl-surface)] hover:bg-[var(--hl-surface-hover)] px-3.5 py-2 text-xs font-semibold text-[var(--hl-text)] cursor-pointer disabled:opacity-65 disabled:cursor-not-allowed"
            >
              <Save className="w-3.5 h-3.5 text-amber-400" />
              {isEditingExisting ? 'Update Draft' : 'Save Draft'}
            </button>
            <button
              type="button"
              disabled={submittingReport || !selectedIncidentId || selectedEvidenceIds.length === 0}
              onClick={() => void handleSubmitReport('Generated')}
              className="hl-btn-primary rounded-lg px-4 py-2 text-xs font-semibold cursor-pointer inline-flex items-center gap-1.5 disabled:opacity-65 disabled:cursor-not-allowed"
            >
              {submittingReport ? (
                <Loader2 className="w-3.5 h-3.5 animate-spin" />
              ) : (
                <FileCheck2 className="w-3.5 h-3.5" />
              )}
              {isEditingExisting ? 'Finalize Report' : 'Generate Report'}
            </button>
          </div>
        )
      }
    >
      <div className="space-y-4">
        <div className="rounded-xl hl-pill-warning px-3.5 py-2.5 flex items-start gap-2.5 text-xs">
          <AlertCircle className="w-4 h-4 shrink-0 mt-0.5" />
          <span>
            <strong>Advisory Notice:</strong> Evidence is automatically collected from real YouTube
            comments classified by ML and preserved with exact UTF-8 SHA-256 hashes. ML severity
            labels are advisory indicators, not legal conclusions.
          </span>
        </div>

        {formError && (
          <div
            role="alert"
            className="rounded-lg border border-[var(--hl-danger-border)] bg-[var(--hl-danger-bg)] px-3 py-2.5 text-xs text-[var(--hl-danger-fg)] flex items-start gap-2"
          >
            <AlertTriangle className="w-4 h-4 shrink-0 mt-0.5" />
            <span>{formError}</span>
          </div>
        )}

        {generatedReport ? (
          <div className="rounded-xl border border-[var(--hl-border-strong)] bg-[var(--hl-surface-muted)] p-5 space-y-3 text-xs">
            <div className="flex flex-wrap items-center justify-between gap-2 border-b border-[var(--hl-border)] pb-3">
              <div>
                <div className="text-[11px] font-mono-code text-[var(--hl-accent-fg)]">
                  {generatedReport.reportNumber}
                </div>
                <h3 className="text-lg font-bold text-[var(--hl-text)] mt-0.5">
                  {generatedReport.title}
                </h3>
              </div>
              <span className="inline-flex items-center gap-1 rounded-full hl-pill-success px-2.5 py-0.5 text-[11px] font-semibold">
                <ShieldCheck className="w-3 h-3" />
                Saved to Backend
              </span>
            </div>
            <p className="text-[var(--hl-text)]">
              {generatedReport.incidentSummary || 'No summary provided.'}
            </p>
            <div className="text-[var(--hl-text-secondary)]">
              Attached genuine evidence records:{' '}
              <strong className="text-[var(--hl-text)]">
                {generatedReport.selectedComments.length}
              </strong>
            </div>
            {generatedReport.missingFields && generatedReport.missingFields.length > 0 && (
              <div className="rounded-lg hl-pill-warning px-3 py-2 text-[11px]">
                <strong>Missing Source Fields Notice:</strong>{' '}
                {generatedReport.missingFields.join(', ')}. Unsupplied metadata was preserved as
                missing without fabrication.
              </div>
            )}
          </div>
        ) : (
          <>
            {/* Incident Selector */}
            <div className="rounded-xl border border-[var(--hl-border)] bg-[var(--hl-surface-muted)] p-4 space-y-2.5">
              <label
                htmlFor="live-inc-select"
                className="block text-xs font-semibold uppercase tracking-wider text-[var(--hl-text-secondary)]"
              >
                Monitored Video Incident
              </label>

              {incidentsLoading ? (
                <div className="flex items-center gap-2 text-xs text-[var(--hl-text-secondary)]">
                  <Loader2 className="w-3.5 h-3.5 animate-spin" />
                  Loading incidents…
                </div>
              ) : incidents.length > 0 ? (
                <select
                  id="live-inc-select"
                  disabled={Boolean(draftReport?.isLive && draftReport.backendIncidentId)}
                  value={selectedIncidentId ?? ''}
                  onChange={(e) => setSelectedIncidentId(Number(e.target.value) || null)}
                  className="hl-select disabled:opacity-70"
                >
                  {incidents.map((inc) => (
                    <option key={inc.id} value={inc.id}>
                      {inc.title} ({inc.evidence_count} collected item
                      {inc.evidence_count === 1 ? '' : 's'})
                    </option>
                  ))}
                </select>
              ) : (
                <div className="rounded-lg border border-dashed border-[var(--hl-border-strong)] p-3 text-xs text-[var(--hl-text-secondary)] flex flex-wrap items-center justify-between gap-2">
                  <span>
                    No evidence collected yet. Run YouTube monitoring in{' '}
                    <strong className="text-[var(--hl-text)]">Search &amp; Detect</strong> and
                    click <strong className="text-[var(--hl-text)]">Collect Evidence</strong> on any
                    flagged video.
                  </span>
                  <button
                    type="button"
                    onClick={() => {
                      closeEvidenceModal();
                      navigate('search');
                    }}
                    className="hl-btn-primary rounded-lg px-3 py-1.5 text-xs font-semibold cursor-pointer"
                  >
                    Go to Search &amp; Detect
                  </button>
                </div>
              )}

              {firstVideoMeta && (
                <div className="pt-2 border-t border-[var(--hl-border)] text-[11px] text-[var(--hl-text-secondary)] flex flex-wrap items-center gap-x-3 gap-y-1">
                  {firstVideoMeta.video_title && (
                    <span>
                      Video:{' '}
                      <strong className="text-[var(--hl-text)]">
                        {firstVideoMeta.video_title}
                      </strong>
                    </span>
                  )}
                  {firstVideoMeta.video_id && (
                    <span>
                      ID:{' '}
                      <span className="font-mono-code text-[var(--hl-text)]">
                        {firstVideoMeta.video_id}
                      </span>
                    </span>
                  )}
                  {firstVideoMeta.channel_name && (
                    <span>
                      Channel:{' '}
                      <strong className="text-[var(--hl-text)]">
                        {firstVideoMeta.channel_name}
                      </strong>
                    </span>
                  )}
                  {firstVideoMeta.video_url && (
                    <a
                      href={firstVideoMeta.video_url}
                      target="_blank"
                      rel="noopener noreferrer"
                      className="inline-flex items-center gap-1 text-[var(--hl-accent-fg)] hover:underline"
                    >
                      Open Video
                      <ExternalLink className="w-2.5 h-2.5" />
                    </a>
                  )}
                </div>
              )}
            </div>

            {/* Collected Evidence Timeline */}
            <div className="space-y-2.5">
              <div className="flex flex-wrap items-center justify-between gap-2">
                <h3 className="text-xs font-semibold uppercase tracking-wider text-[var(--hl-text-secondary)] flex items-center gap-1.5">
                  <Clock className="w-3.5 h-3.5 text-[var(--hl-accent-fg)]" />
                  Evidence Timeline ({selectedEvidenceIds.length} of {evidenceItems.length}{' '}
                  selected)
                </h3>
                <div className="flex items-center gap-2 text-xs">
                  {!isEditingExisting && !isFinalizedLocked && (
                    <button
                      type="button"
                      onClick={() => setShowManualForm((cur) => !cur)}
                      className="inline-flex items-center gap-1 text-emerald-400 hover:underline cursor-pointer"
                    >
                      <PlusCircle className="w-3.5 h-3.5" />
                      {showManualForm ? 'Hide Manual Entry' : 'Add Genuine Evidence'}
                    </button>
                  )}
                  {!isEditingExisting && !isFinalizedLocked && evidenceItems.length > 0 && (
                    <>
                      <span className="text-[var(--hl-text-muted)]">•</span>
                      <button
                        type="button"
                        onClick={() => setSelectedEvidenceIds(evidenceItems.map((e) => e.id))}
                        className="text-[var(--hl-accent-fg)] hover:underline cursor-pointer"
                      >
                        Select All
                      </button>
                      <span className="text-[var(--hl-text-muted)]">•</span>
                      <button
                        type="button"
                        onClick={() => setSelectedEvidenceIds([])}
                        className="text-[var(--hl-text-secondary)] hover:text-[var(--hl-text)] cursor-pointer"
                      >
                        Clear
                      </button>
                    </>
                  )}
                </div>
              </div>

              {isEditingExisting && !isFinalizedLocked && (
                <div className="rounded-lg border border-[var(--hl-border)] bg-[var(--hl-surface-muted)] px-3 py-2 text-[11px] text-[var(--hl-text-secondary)]">
                  Attached evidence records are locked as an immutable snapshot for existing drafts.
                  You can update the report title, incident summary, and remarks below.
                </div>
              )}

              {showManualForm && !isEditingExisting && !isFinalizedLocked && (
                <form
                  onSubmit={(e) => void handleManualEvidenceSubmit(e)}
                  className="rounded-xl border border-[var(--hl-border-strong)] bg-[var(--hl-surface-muted)] p-3.5 space-y-2.5 text-xs"
                >
                  <div className="font-semibold text-[var(--hl-text)]">
                    Save Genuine Comment Evidence (POST /api/evidence)
                  </div>
                  <div className="grid grid-cols-1 sm:grid-cols-2 gap-2">
                    <input
                      type="url"
                      value={manualVideoUrl}
                      onChange={(e) => setManualVideoUrl(e.target.value)}
                      placeholder="YouTube Video URL (optional)"
                      className="hl-input"
                    />
                    <input
                      type="text"
                      value={manualVideoTitle}
                      onChange={(e) => setManualVideoTitle(e.target.value)}
                      placeholder="Video Title (optional)"
                      className="hl-input"
                    />
                    <input
                      type="text"
                      value={manualChannelName}
                      onChange={(e) => setManualChannelName(e.target.value)}
                      placeholder="Channel Name (optional)"
                      className="hl-input"
                    />
                    <input
                      type="text"
                      value={manualAuthorName}
                      onChange={(e) => setManualAuthorName(e.target.value)}
                      placeholder="Comment Author Name (optional)"
                      className="hl-input"
                    />
                    <input
                      type="text"
                      value={manualAuthorHandle}
                      onChange={(e) => setManualAuthorHandle(e.target.value)}
                      placeholder="Author Handle @... (optional)"
                      className="hl-input"
                    />
                    <input
                      type="text"
                      value={manualCommentId}
                      onChange={(e) => setManualCommentId(e.target.value)}
                      placeholder="YouTube Comment ID (optional)"
                      className="hl-input"
                    />
                    <input
                      type="text"
                      value={manualPublishedAt}
                      onChange={(e) => setManualPublishedAt(e.target.value)}
                      placeholder="Published timestamp ISO (optional)"
                      className="hl-input"
                    />
                    <div className="flex gap-2">
                      <select
                        value={manualSeverity}
                        onChange={(e) => setManualSeverity(e.target.value as SeverityLevel)}
                        className="hl-select"
                      >
                        <option value="Severe">Severe</option>
                        <option value="Moderate">Moderate</option>
                        <option value="Low">Low</option>
                        <option value="Neither">Neither</option>
                      </select>
                      <input
                        type="number"
                        step="0.01"
                        min="0"
                        max="1"
                        value={manualConfidence}
                        onChange={(e) => setManualConfidence(e.target.value)}
                        placeholder="Confidence 0-1"
                        className="hl-input w-28"
                      />
                    </div>
                  </div>
                  <textarea
                    rows={2}
                    required
                    value={manualCommentText}
                    onChange={(e) => setManualCommentText(e.target.value)}
                    placeholder="Exact abusive comment text..."
                    className="hl-textarea"
                  />
                  <div className="flex justify-end gap-2">
                    <button
                      type="button"
                      onClick={() => setShowManualForm(false)}
                      className="rounded-lg border border-[var(--hl-border-strong)] px-3 py-1.5 text-xs text-[var(--hl-text)] hover:bg-[var(--hl-surface-hover)] cursor-pointer"
                    >
                      Cancel
                    </button>
                    <button
                      type="submit"
                      disabled={manualSubmitting}
                      className="hl-btn-primary rounded-lg px-3 py-1.5 text-xs font-semibold cursor-pointer inline-flex items-center gap-1.5 disabled:opacity-65"
                    >
                      {manualSubmitting ? (
                        <Loader2 className="w-3.5 h-3.5 animate-spin" />
                      ) : (
                        <ShieldCheck className="w-3.5 h-3.5" />
                      )}
                      Save Genuine Evidence
                    </button>
                  </div>
                </form>
              )}

              {evidenceLoading ? (
                <div className="py-4 flex items-center gap-2 text-xs text-[var(--hl-text-secondary)]">
                  <Loader2 className="w-3.5 h-3.5 animate-spin" />
                  Loading collected evidence timeline…
                </div>
              ) : evidenceItems.length === 0 ? (
                <p className="rounded-xl border border-dashed border-[var(--hl-border-strong)] p-4 text-xs text-[var(--hl-text-muted)] text-center">
                  No collected evidence for this incident yet. Click &ldquo;Collect Evidence&rdquo;
                  on a monitored video in Search &amp; Detect to capture detected comments
                  automatically.
                </p>
              ) : (
                <div className="space-y-2 max-h-64 overflow-y-auto pr-1 border-l-2 border-[var(--hl-border-strong)] pl-3 ml-1">
                  {evidenceItems.map((item, idx) => {
                    const checked = selectedEvidenceIds.includes(item.id);
                    return (
                      <div
                        key={item.id}
                        role="checkbox"
                        aria-checked={checked}
                        tabIndex={0}
                        onClick={() => toggleEvidence(item.id)}
                        onKeyDown={(e) => {
                          if (e.key === ' ' || e.key === 'Enter') {
                            e.preventDefault();
                            toggleEvidence(item.id);
                          }
                        }}
                        className={`rounded-xl border p-3 cursor-pointer transition-colors ${
                          checked
                            ? 'border-[var(--hl-indigo)] bg-[var(--hl-accent-bg)]/60'
                            : 'border-[var(--hl-border)] bg-[var(--hl-surface-muted)] hover:border-[var(--hl-border-strong)]'
                        }`}
                      >
                        <div className="flex items-start gap-2.5 text-xs">
                          <span className="mt-0.5 text-[var(--hl-accent-fg)] shrink-0">
                            {checked ? (
                              <CheckSquare className="w-4 h-4" />
                            ) : (
                              <Square className="w-4 h-4 text-[var(--hl-text-muted)]" />
                            )}
                          </span>
                          <div className="flex-1 min-w-0 space-y-1">
                            <div className="flex flex-wrap items-center justify-between gap-2">
                              <span className="font-semibold text-[var(--hl-text)]">
                                <span className="text-[var(--hl-accent-fg)] mr-1">#{idx + 1}</span>
                                {item.author_name || item.author_handle || 'Author'}{' '}
                                <span className="font-mono-code text-[10px] text-[var(--hl-text-muted)]">
                                  ({item.comment_id || `EV-${item.id}`})
                                </span>
                              </span>
                              <div className="flex items-center gap-1.5">
                                {item.ml_confidence !== null && item.ml_confidence !== undefined && (
                                  <span className="rounded-full hl-pill-accent px-2 py-0.5 text-[10px] font-semibold tabular-nums">
                                    {(item.ml_confidence * 100).toFixed(1)}%
                                  </span>
                                )}
                                {item.ml_severity && (
                                  <SeverityBadge severity={item.ml_severity} size="sm" />
                                )}
                              </div>
                            </div>
                            <div className="text-[10px] text-[var(--hl-text-secondary)] flex flex-wrap gap-x-3 gap-y-0.5">
                              {item.comment_published_at && (
                                <span>Published: {item.comment_published_at}</span>
                              )}
                              <span>Captured: {new Date(item.captured_at).toLocaleString()}</span>
                            </div>
                            <p className="text-[var(--hl-text)] leading-relaxed">
                              &ldquo;{item.comment_text}&rdquo;
                            </p>
                            <div className="text-[10px] font-mono-code text-[var(--hl-text-secondary)] truncate">
                              SHA-256: {item.sha256_hash}
                            </div>
                            {item.missing_fields && item.missing_fields.length > 0 && (
                              <div className="text-[10px] text-amber-400">
                                Missing fields: {item.missing_fields.join(', ')}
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

            {/* Report Fields */}
            <div className="space-y-3">
              <div>
                <label
                  htmlFor="live-rep-title"
                  className="block text-xs font-semibold text-[var(--hl-text-secondary)] mb-1"
                >
                  Report Title
                </label>
                <input
                  id="live-rep-title"
                  type="text"
                  maxLength={255}
                  value={title}
                  onChange={(e) => setTitle(e.target.value)}
                  className="hl-input"
                />
              </div>
              <div>
                <label
                  htmlFor="live-rep-summary"
                  className="block text-xs font-semibold text-[var(--hl-text-secondary)] mb-1"
                >
                  Incident Summary (Editable)
                </label>
                <textarea
                  id="live-rep-summary"
                  rows={3}
                  maxLength={10000}
                  value={summary}
                  onChange={(e) => setSummary(e.target.value)}
                  className="hl-textarea"
                />
              </div>
              <div>
                <label
                  htmlFor="live-rep-remarks"
                  className="block text-xs font-semibold text-[var(--hl-text-secondary)] mb-1"
                >
                  User Remarks
                </label>
                <textarea
                  id="live-rep-remarks"
                  rows={2}
                  maxLength={10000}
                  value={remarks}
                  onChange={(e) => setRemarks(e.target.value)}
                  placeholder="Add context, timeline observations, or verification notes..."
                  className="hl-textarea"
                />
              </div>
            </div>
          </>
        )}
      </div>
    </ModalDialog>
  );
};

const DemoEvidenceReportModal: React.FC = () => {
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
      (best, cur) =>
        SEVERITY_PRIORITY[cur.severity] > SEVERITY_PRIORITY[best] ? cur.severity : best,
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
        <div className="rounded-xl hl-pill-warning px-3.5 py-2.5 flex items-start gap-2.5 text-xs">
          <AlertCircle className="w-4 h-4 shrink-0 mt-0.5" />
          <span>
            <strong>Advisory Notice:</strong> AI classifications and severity assessments are
            automated screening indicators for evidence organization—they are{' '}
            <strong className="text-[var(--hl-text)]">not legal conclusions</strong>.
          </span>
        </div>

        {!initialVideo && !draftReport && (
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
                <span className="text-[var(--hl-text)] font-medium">{activeVideo.channelName}</span>{' '}
                • Published: <span className="text-[var(--hl-text)]">{activeVideo.publishedAt}</span>{' '}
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
            <div className="space-y-2.5">
              <div className="flex items-center justify-between gap-2">
                <h3 className="text-xs font-semibold uppercase tracking-wider text-[var(--hl-text-secondary)]">
                  Detected Comments ({selectedCommentIds.length} of {videoComments.length} selected)
                </h3>
                <div className="flex items-center gap-2 text-xs">
                  <button
                    type="button"
                    onClick={() => setSelectedCommentIds(videoComments.map((c) => c.id))}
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
                          ? 'border-[var(--hl-indigo)] bg-[var(--hl-accent-bg)]/60'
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
                            <span className="font-medium text-[var(--hl-accent-fg)]">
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
          <div className="rounded-xl border border-[var(--hl-border-strong)] bg-[var(--hl-surface-muted)] p-5 space-y-4">
            <div className="flex flex-wrap items-start justify-between gap-3 border-b border-[var(--hl-border)] pb-3">
              <div>
                <div className="text-[11px] font-mono-code uppercase text-[var(--hl-accent-fg)]">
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
                      <p className="text-[11px] text-[var(--hl-accent-fg)]">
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

export const EvidenceReportModal: React.FC = () => {
  return isLiveBackendConfigured() ? <LiveEvidenceReportModal /> : <DemoEvidenceReportModal />;
};
