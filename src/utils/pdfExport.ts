import { jsPDF } from 'jspdf';
import type { CybercrimeReport } from '../types/harmlock';

export function downloadCybercrimeReportPdf(report: CybercrimeReport): void {
  const doc = new jsPDF({ unit: 'pt', format: 'a4' });
  const pageWidth = doc.internal.pageSize.getWidth();
  const margin = 44;
  const maxWidth = pageWidth - margin * 2;
  let y = 46;

  const ensureSpace = (needed: number) => {
    if (y + needed > 780) {
      doc.addPage();
      y = 48;
    }
  };

  // Header Banner
  doc.setFillColor(10, 17, 32);
  doc.rect(0, 0, pageWidth, 82, 'F');
  doc.setTextColor(255, 255, 255);
  doc.setFont('helvetica', 'bold');
  doc.setFontSize(15);
  doc.text('HARMLOCK — CYBERBULLYING INCIDENT REPORT', margin, 35);
  doc.setFont('helvetica', 'normal');
  doc.setFontSize(9.5);
  doc.text(
    `Report ID: ${report.reportNumber}   |   Status: ${report.status}   |   Generated: ${report.generatedAt || report.lastEditedAt}`,
    margin,
    56
  );

  y = 104;

  // Advisory Notice
  doc.setFillColor(244, 247, 252);
  doc.setDrawColor(203, 213, 225);
  doc.roundedRect(margin, y, maxWidth, 44, 4, 4, 'FD');
  doc.setTextColor(15, 23, 42);
  doc.setFont('helvetica', 'bold');
  doc.setFontSize(8.5);
  doc.text('ANALYTICAL NOTICE — USER-PREPARED EVIDENCE DOCUMENTATION', margin + 10, y + 15);
  doc.setFont('helvetica', 'normal');
  doc.text(
    'AI classifications and severity labels are automated screening indicators for review and documentation. They do not constitute formal legal conclusions.',
    margin + 10,
    y + 29,
    { maxWidth: maxWidth - 20 }
  );

  y += 64;

  // Title & Video Metadata
  doc.setTextColor(15, 23, 42);
  doc.setFont('helvetica', 'bold');
  doc.setFontSize(13);
  doc.text(report.title, margin, y, { maxWidth });
  y += 22;

  doc.setFontSize(9.5);
  const metaRows: Array<[string, string]> = [
    ['Related Video:', report.videoTitle],
    ['Channel Name:', report.channelName],
    ['Original URL:', report.videoUrl],
    ['Video Published:', report.videoPublishedAt],
    ['Highest Severity:', report.highestSeverity],
    ['Last Updated:', report.lastEditedAt],
  ];

  for (const [label, value] of metaRows) {
    ensureSpace(16);
    doc.setFont('helvetica', 'bold');
    doc.text(label, margin, y);
    doc.setFont('helvetica', 'normal');
    doc.text(value || 'Not available', margin + 110, y, { maxWidth: maxWidth - 110 });
    y += 15;
  }

  y += 10;
  ensureSpace(48);
  doc.setFont('helvetica', 'bold');
  doc.setFontSize(11);
  doc.text('1. Incident Summary', margin, y);
  y += 14;
  doc.setFont('helvetica', 'normal');
  doc.setFontSize(9.5);
  const summaryLines = doc.splitTextToSize(report.incidentSummary || 'No summary provided.', maxWidth);
  doc.text(summaryLines, margin, y);
  y += summaryLines.length * 13 + 12;

  if (report.userRemarks.trim()) {
    ensureSpace(44);
    doc.setFont('helvetica', 'bold');
    doc.setFontSize(11);
    doc.text('2. User Remarks', margin, y);
    y += 14;
    doc.setFont('helvetica', 'normal');
    doc.setFontSize(9.5);
    const remarkLines = doc.splitTextToSize(report.userRemarks, maxWidth);
    doc.text(remarkLines, margin, y);
    y += remarkLines.length * 13 + 12;
  }

  ensureSpace(40);
  doc.setFont('helvetica', 'bold');
  doc.setFontSize(11);
  doc.text(`3. Selected Harmful Comments & Evidence (${report.selectedComments.length})`, margin, y);
  y += 16;

  doc.setFontSize(9);
  for (const item of report.selectedComments) {
    ensureSpace(88);
    doc.setFont('helvetica', 'bold');
    const confPart =
      item.confidenceScore !== undefined ? `  |  AI Confidence (Demo): ${item.confidenceScore}%` : '';
    doc.text(
      `[${item.commentId}] ${item.authorName} (${item.authorHandle})  |  ${item.publishedAt}  |  Severity: ${item.severity}${confPart}`,
      margin,
      y,
      { maxWidth }
    );
    y += 14;
    doc.setFont('helvetica', 'normal');
    doc.text(
      `AI Prediction (not verified fact): ${item.classification}`,
      margin + 8,
      y,
      { maxWidth: maxWidth - 8 }
    );
    y += 12;
    const commentLines = doc.splitTextToSize(`"${item.commentText}"`, maxWidth - 8);
    doc.text(commentLines, margin + 8, y);
    y += commentLines.length * 11 + 4;
    if (item.explanation) {
      ensureSpace(26);
      const expLines = doc.splitTextToSize(`Detection Reason: ${item.explanation}`, maxWidth - 8);
      doc.text(expLines, margin + 8, y);
      y += expLines.length * 11 + 4;
    }
    if (item.capturedAt || item.sha256Hash) {
      ensureSpace(24);
      if (item.capturedAt) {
        doc.text(`Captured At (UTC): ${item.capturedAt}`, margin + 8, y, { maxWidth: maxWidth - 8 });
        y += 11;
      }
      if (item.sha256Hash) {
        const hashLines = doc.splitTextToSize(`SHA-256: ${item.sha256Hash}`, maxWidth - 8);
        doc.text(hashLines, margin + 8, y);
        y += hashLines.length * 11 + 2;
      }
    }
    if (item.moderationState || (item.moderationHistoryNotes && item.moderationHistoryNotes.length > 0)) {
      ensureSpace(26);
      const statusLine = `Moderation Status (Demo): ${item.moderationState || 'Recorded'}${
        item.actionTimestamp ? ` (${item.actionTimestamp})` : ''
      }`;
      doc.text(statusLine, margin + 8, y, { maxWidth: maxWidth - 8 });
      y += 12;
      if (item.moderationHistoryNotes) {
        for (const histLine of item.moderationHistoryNotes) {
          ensureSpace(16);
          const hLines = doc.splitTextToSize(`• ${histLine}`, maxWidth - 16);
          doc.text(hLines, margin + 16, y);
          y += hLines.length * 11 + 2;
        }
      }
    }
    y += 8;
  }

  const safeName = report.reportNumber.replace(/[^a-zA-Z0-9_-]/g, '_');
  doc.save(`${safeName}_HarmLock_Report.pdf`);
}
