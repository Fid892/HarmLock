import React, { useEffect, useMemo, useState } from 'react';
import {
  AlertCircle,
  AlertTriangle,
  CheckSquare,
  Download,
  ExternalLink,
  Eye,
  FileCheck2,
  FileEdit,
  Loader2,
  Plus,
  Save,
  ShieldCheck,
  Square,
} from 'lucide-react';
import { useHarmLock } from '../../context/HarmLockContext';
import { isLiveBackendConfigured } from '../../services/apiClient';
import {
  createIncident,
  createReport,
  downloadBackendReportPdf,
  listEvidence,
  listIncidents,
  mapBackendReportToUi,
  saveEvidence,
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
    pushToast,
  } = useHarmLock();
  const { open, video: initialVideo, draftReport } = evidenceModal;

  const [incidents, setIncidents] = useState<BackendIncident[]>([]);
  const [incidentsLoading, setIncidentsLoading] = useState(false);
  const [selectedIncidentId, setSelectedIncidentId] = useState<number | null>(null);
  const [showNewIncident, setShowNewIncident] = useState(false);
  const [newIncTitle, setNewIncTitle] = useState('');
  const [newIncDesc, setNewIncDesc] = useState('');
  const [creatingIncident, setCreatingIncident] = useState(false);

  const [evidenceItems, setEvidenceItems] = useState<BackendEvidence[]>([]);
  const [evidenceLoading, setEvidenceLoading] = useState(false);
  const [selectedEvidenceIds, setSelectedEvidenceIds] = useState<number[]>([]);

  const [showAddEvidence, setShowAddEvidence] = useState(false);
  const [evCommentId, setEvCommentId] = useState('');
  const [evAuthorHandle, setEvAuthorHandle] = useState('');
  const [evVideoUrl, setEvVideoUrl] = useState('');
  const [evCommentText, setEvCommentText] = useState('');
  const [evConfirmedGenuine, setEvConfirmedGenuine] = useState(false);
  const [savingEvidence, setSavingEvidence] = useState(false);

  const [title, setTitle] = useState('');
  const [summary, setSummary] = useState('');
  const [remarks, setRemarks] = useState('');
  const [submittingReport, setSubmittingReport] = useState(false);
  const [formError, setFormError] = useState<string | null>(null);
  const [generatedReport, setGeneratedReport] = useState<CybercrimeReport | null>(null);
  const [downloadingPdf, setDownloadingPdf] = useState(false);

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
        setShowNewIncident(true);
      }
    } finally {
      setIncidentsLoading(false);
    }
  };

  useEffect(() => {
    if (!open) {
      setGeneratedReport(null);
      setFormError(null);
      setShowAddEvidence(false);
      setShowNewIncident(false);
      setEvConfirmedGenuine(false);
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
      setEvVideoUrl(draftReport.videoUrl || '');
      void loadIncidentsForModal(draftReport.backendIncidentId ?? null);
    } else {
      setTitle(initialVideo?.title || '');
      setSummary(
        initialVideo
          ? `Evidence review for "${initialVideo.title}" (${initialVideo.channelName}).`
          : ''
      );
      setRemarks('');
      setSelectedEvidenceIds([]);
      setEvVideoUrl(initialVideo?.youtubeUrl || '');
      setNewIncTitle(initialVideo?.title || '');
      void loadIncidentsForModal(null);
    }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [open, draftReport?.id, initialVideo?.id]);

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
          setFormError(res.error || 'Could not load saved evidence for this incident.');
          return;
        }
        setEvidenceItems(res.data);
        setSelectedEvidenceIds((prev) => prev.filter((id) => res.data!.some((e) => e.id === id)));
      } finally {
        if (!cancelled) setEvidenceLoading(false);
      }
    })();
    return () => {
      cancelled = true;
    };
  }, [open, selectedIncidentId]);

  const handleCreateIncident = async (e: React.FormEvent) => {
    e.preventDefault();
    setFormError(null);
    if (!newIncTitle.trim()) {
      setFormError('Please enter an incident title.');
      return;
    }
    setCreatingIncident(true);
    try {
      const res = await createIncident({
        title: newIncTitle.trim(),
        description: newIncDesc.trim() || null,
      });
      if (!res.ok || !res.data) {
        setFormError(res.error || 'Could not create incident.');
        return;
      }
      const created = res.data;
      setIncidents((prev) => [created, ...prev]);
      setSelectedIncidentId(created.id);
      setShowNewIncident(false);
      setNewIncTitle('');
      setNewIncDesc('');
      if (!title.trim()) setTitle(created.title);
      pushToast({
        variant: 'success',
        title: 'Incident created',
        description: `"${created.title}" is ready for genuine evidence collection.`,
      });
    } finally {
      setCreatingIncident(false);
    }
  };

  const handleSaveEvidence = async (e: React.FormEvent) => {
    e.preventDefault();
    setFormError(null);
    if (!selectedIncidentId) {
      setFormError('Create or select an incident before saving evidence.');
      return;
    }
    if (!evCommentId.trim() || !evAuthorHandle.trim() || !evVideoUrl.trim() || !evCommentText.trim()) {
      setFormError('Please fill in Comment ID, Author Handle, Video URL, and Comment Text.');
      return;
    }
    if (!evConfirmedGenuine) {
      setFormError(
        'Please confirm this is genuine captured comment evidence (demo/sample comments cannot be saved).'
      );
      return;
    }

    setSavingEvidence(true);
    try {
      const res = await saveEvidence({
        incident_id: selectedIncidentId,
        comment_id: evCommentId.trim(),
        author_handle: evAuthorHandle.trim(),
        video_url: evVideoUrl.trim(),
        comment_text: evCommentText,
        is_demo: false,
      });
      if (!res.ok || !res.data) {
        setFormError(res.error || 'Could not save evidence record.');
        return;
      }
      const saved = res.data;
      setEvidenceItems((prev) => [saved, ...prev]);
      setSelectedEvidenceIds((prev) => [...prev, saved.id]);
      setEvCommentId('');
      setEvAuthorHandle('');
      setEvCommentText('');
      setEvConfirmedGenuine(false);
      setShowAddEvidence(false);
      pushToast({
        variant: 'success',
        title: 'Evidence preserved',
        description: `SHA-256 hash recorded (${saved.sha256_hash.slice(0, 12)}…).`,
      });
    } finally {
      setSavingEvidence(false);
    }
  };

  const toggleEvidence = (id: number) => {
    setSelectedEvidenceIds((prev) =>
      prev.includes(id) ? prev.filter((item) => item !== id) : [...prev, id]
    );
  };

  const handleSubmitReport = async (targetStatus: 'Draft' | 'Generated') => {
    setFormError(null);
    if (!selectedIncidentId) {
      setFormError('Please create or select an incident first.');
      return;
    }
    if (!title.trim()) {
      setFormError('Please enter a report title.');
      return;
    }
    if (targetStatus === 'Generated' && selectedEvidenceIds.length === 0) {
      setFormError('Select at least one genuine saved evidence record to generate a report.');
      return;
    }

    setSubmittingReport(true);
    try {
      const isEditingExisting = Boolean(draftReport?.isLive && draftReport.backendReportId);
      const res = isEditingExisting
        ? await updateReport(draftReport!.backendReportId!, {
            title: title.trim(),
            summary: summary.trim(),
            remarks: remarks.trim(),
            status: targetStatus,
            evidence_ids: selectedEvidenceIds,
          })
        : await createReport({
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
          title: isEditingExisting ? 'Draft updated' : 'Saved as Draft',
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
    if (!generatedReport?.backendReportId) return;
    setDownloadingPdf(true);
    setFormError(null);
    try {
      const res = await downloadBackendReportPdf(
        generatedReport.backendReportId,
        generatedReport.reportNumber
      );
      if (!res.ok) {
        setFormError(res.error || 'Could not download report PDF.');
      }
    } finally {
      setDownloadingPdf(false);
    }
  };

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
          : 'Collect Evidence & Create Report'
      }
      subtitle="Attach genuine SHA-256 hashed comment evidence to an incident. Synthetic demo comments are never submitted."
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
              disabled={submittingReport}
              onClick={() => void handleSubmitReport('Draft')}
              className="inline-flex items-center gap-1.5 rounded-lg border border-[var(--hl-border-strong)] bg-[var(--hl-surface)] hover:bg-[var(--hl-surface-hover)] px-3.5 py-2 text-xs font-semibold text-[var(--hl-text)] cursor-pointer disabled:opacity-65 disabled:cursor-not-allowed"
            >
              <Save className="w-3.5 h-3.5 text-amber-400" />
              Save Draft
            </button>
            <button
              type="button"
              disabled={submittingReport}
              onClick={() => void handleSubmitReport('Generated')}
              className="hl-btn-primary rounded-lg px-4 py-2 text-xs font-semibold cursor-pointer inline-flex items-center gap-1.5 disabled:opacity-65 disabled:cursor-not-allowed"
            >
              {submittingReport ? (
                <Loader2 className="w-3.5 h-3.5 animate-spin" />
              ) : (
                <FileCheck2 className="w-3.5 h-3.5" />
              )}
              Generate Report
            </button>
          </div>
        )
      }
    >
      <div className="space-y-4">
        <div className="rounded-xl hl-pill-warning px-3.5 py-2.5 flex items-start gap-2.5 text-xs">
          <AlertCircle className="w-4 h-4 shrink-0 mt-0.5" />
          <span>
            <strong>Genuine Evidence Only:</strong> Saved comments are hashed with SHA-256 on the
            backend and stored under your authenticated account. Do not enter sample or demo text.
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
          </div>
        ) : (
          <>
            {/* Incident Selection / Creation */}
            <div className="rounded-xl border border-[var(--hl-border)] bg-[var(--hl-surface-muted)] p-4 space-y-3">
              <div className="flex flex-wrap items-center justify-between gap-2">
                <label
                  htmlFor="live-inc-select"
                  className="text-xs font-semibold uppercase tracking-wider text-[var(--hl-text-secondary)]"
                >
                  Incident Case
                </label>
                <button
                  type="button"
                  onClick={() => setShowNewIncident((v) => !v)}
                  className="inline-flex items-center gap-1 text-xs font-semibold text-[var(--hl-accent-fg)] hover:underline cursor-pointer"
                >
                  <Plus className="w-3.5 h-3.5" />
                  {showNewIncident ? 'Cancel New Incident' : 'New Incident'}
                </button>
              </div>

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
                      {inc.title} ({inc.evidence_count} evidence item
                      {inc.evidence_count === 1 ? '' : 's'})
                    </option>
                  ))}
                </select>
              ) : (
                <p className="text-xs text-[var(--hl-text-muted)]">
                  No incidents yet. Create your first incident below.
                </p>
              )}

              {showNewIncident && (
                <form
                  onSubmit={(e) => void handleCreateIncident(e)}
                  className="rounded-lg border border-[var(--hl-border)] bg-[var(--hl-surface)] p-3 space-y-2.5"
                >
                  <input
                    type="text"
                    required
                    maxLength={255}
                    value={newIncTitle}
                    onChange={(e) => setNewIncTitle(e.target.value)}
                    placeholder="Incident title (e.g., Harassment thread on video X)"
                    className="hl-input text-xs"
                  />
                  <textarea
                    rows={2}
                    maxLength={5000}
                    value={newIncDesc}
                    onChange={(e) => setNewIncDesc(e.target.value)}
                    placeholder="Optional incident description..."
                    className="hl-textarea text-xs"
                  />
                  <div className="flex justify-end">
                    <button
                      type="submit"
                      disabled={creatingIncident}
                      className="hl-btn-primary rounded-lg px-3 py-1.5 text-xs font-semibold cursor-pointer inline-flex items-center gap-1.5 disabled:opacity-65"
                    >
                      {creatingIncident && <Loader2 className="w-3 h-3 animate-spin" />}
                      Create Incident
                    </button>
                  </div>
                </form>
              )}
            </div>

            {/* Genuine Evidence Selection / Creation */}
            <div className="space-y-2.5">
              <div className="flex flex-wrap items-center justify-between gap-2">
                <h3 className="text-xs font-semibold uppercase tracking-wider text-[var(--hl-text-secondary)]">
                  Saved Genuine Evidence ({selectedEvidenceIds.length} of {evidenceItems.length}{' '}
                  selected)
                </h3>
                <button
                  type="button"
                  disabled={!selectedIncidentId}
                  onClick={() => setShowAddEvidence((v) => !v)}
                  className="inline-flex items-center gap-1 text-xs font-semibold text-[var(--hl-accent-fg)] hover:underline cursor-pointer disabled:opacity-50"
                >
                  <Plus className="w-3.5 h-3.5" />
                  {showAddEvidence ? 'Close Evidence Form' : 'Add Genuine Evidence'}
                </button>
              </div>

              {showAddEvidence && (
                <form
                  onSubmit={(e) => void handleSaveEvidence(e)}
                  className="rounded-xl border border-[var(--hl-border-strong)] bg-[var(--hl-surface-muted)] p-3.5 space-y-2.5 text-xs"
                >
                  <div className="grid grid-cols-1 sm:grid-cols-2 gap-2.5">
                    <input
                      type="text"
                      required
                      maxLength={255}
                      value={evCommentId}
                      onChange={(e) => setEvCommentId(e.target.value)}
                      placeholder="Comment ID (e.g., Ugx123...)"
                      className="hl-input text-xs"
                    />
                    <input
                      type="text"
                      required
                      maxLength={255}
                      value={evAuthorHandle}
                      onChange={(e) => setEvAuthorHandle(e.target.value)}
                      placeholder="Author handle (e.g., @username)"
                      className="hl-input text-xs"
                    />
                  </div>
                  <input
                    type="url"
                    required
                    maxLength={2048}
                    value={evVideoUrl}
                    onChange={(e) => setEvVideoUrl(e.target.value)}
                    placeholder="https://www.youtube.com/watch?v=..."
                    className="hl-input text-xs"
                  />
                  <textarea
                    rows={3}
                    required
                    maxLength={10000}
                    value={evCommentText}
                    onChange={(e) => setEvCommentText(e.target.value)}
                    placeholder="Paste exact original comment text to hash with SHA-256..."
                    className="hl-textarea text-xs"
                  />
                  <label className="flex items-start gap-2 text-[11px] text-[var(--hl-text-secondary)] cursor-pointer select-none">
                    <input
                      type="checkbox"
                      checked={evConfirmedGenuine}
                      onChange={(e) => setEvConfirmedGenuine(e.target.checked)}
                      className="mt-0.5 accent-blue-500"
                    />
                    <span>
                      I confirm this is genuine captured comment evidence, not sample or demo data.
                    </span>
                  </label>
                  <div className="flex justify-end">
                    <button
                      type="submit"
                      disabled={savingEvidence}
                      className="hl-btn-primary rounded-lg px-3.5 py-1.5 text-xs font-semibold cursor-pointer inline-flex items-center gap-1.5 disabled:opacity-65"
                    >
                      {savingEvidence && <Loader2 className="w-3 h-3 animate-spin" />}
                      Save &amp; Hash Evidence
                    </button>
                  </div>
                </form>
              )}

              {evidenceLoading ? (
                <div className="py-4 flex items-center gap-2 text-xs text-[var(--hl-text-secondary)]">
                  <Loader2 className="w-3.5 h-3.5 animate-spin" />
                  Loading evidence records…
                </div>
              ) : evidenceItems.length === 0 ? (
                <p className="rounded-xl border border-dashed border-[var(--hl-border-strong)] p-4 text-xs text-[var(--hl-text-muted)] text-center">
                  No genuine evidence saved for this incident yet. Click &ldquo;Add Genuine
                  Evidence&rdquo; above to preserve a comment with a SHA-256 hash.
                </p>
              ) : (
                <div className="space-y-2 max-h-56 overflow-y-auto pr-1">
                  {evidenceItems.map((item) => {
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
                                {item.author_handle || 'Author'}{' '}
                                <span className="font-mono-code text-[10px] text-[var(--hl-text-muted)]">
                                  ({item.comment_id || `EV-${item.id}`})
                                </span>
                              </span>
                            </div>
                            <p className="text-[var(--hl-text)] leading-relaxed">
                              &ldquo;{item.comment_text}&rdquo;
                            </p>
                            <div className="text-[10px] font-mono-code text-[var(--hl-text-secondary)] truncate">
                              SHA-256: {item.sha256_hash}
                            </div>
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
