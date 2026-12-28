import hashlib
import logging
import re
from datetime import datetime, timezone
from io import BytesIO
from xml.sax.saxutils import escape

from fastapi import APIRouter, Depends, HTTPException, Query, status
from fastapi.responses import StreamingResponse
from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import getSampleStyleSheet
from reportlab.lib.units import mm
from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle
from sqlalchemy import func, select
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

if __package__:
    from .auth_router import get_current_session_user
    from .database import get_db
    from .models import Evidence, Incident, Report, ReportEvidence, User, UserSession
    from .schemas import (
        EvidenceCreate,
        EvidenceResponse,
        IncidentCreate,
        IncidentResponse,
        MessageResponse,
        ReportCreate,
        ReportDetailResponse,
        ReportStatusLiteral,
        ReportSummaryResponse,
        ReportUpdate,
    )
    from .security import ensure_utc
else:
    from auth_router import get_current_session_user
    from database import get_db
    from models import Evidence, Incident, Report, ReportEvidence, User, UserSession
    from schemas import (
        EvidenceCreate,
        EvidenceResponse,
        IncidentCreate,
        IncidentResponse,
        MessageResponse,
        ReportCreate,
        ReportDetailResponse,
        ReportStatusLiteral,
        ReportSummaryResponse,
        ReportUpdate,
    )
    from security import ensure_utc

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/api", tags=["Evidence & Reports"])

_SAFE_FILENAME_RE = re.compile(r"[^A-Za-z0-9_-]+")


def _sanitize_pdf_filename(report_number: str) -> str:
    cleaned = _SAFE_FILENAME_RE.sub("_", report_number).strip("_") or "report"
    return f"HarmLock_Report_{cleaned[:80]}.pdf"


def _to_evidence_response(item: Evidence) -> EvidenceResponse:
    return EvidenceResponse(
        id=item.id,
        incident_id=item.incident_id,
        comment_id=item.comment_id,
        comment_text=item.comment_text,
        author_handle=item.author_handle,
        video_url=item.video_url,
        captured_at=ensure_utc(item.captured_at),
        sha256_hash=item.sha256_hash,
        is_demo=item.is_demo,
    )


def _get_owned_incident(db: Session, incident_id: int, user_id: int) -> Incident:
    incident = db.execute(
        select(Incident).where(Incident.id == incident_id, Incident.user_id == user_id)
    ).scalar_one_or_none()
    if incident is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Incident not found.",
        )
    return incident


def _get_owned_report(db: Session, report_id: int, user_id: int) -> Report:
    report = db.execute(
        select(Report).where(Report.id == report_id, Report.user_id == user_id)
    ).scalar_one_or_none()
    if report is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Report not found.",
        )
    return report


def _resolve_evidence_for_report(
    db: Session,
    *,
    user_id: int,
    incident_id: int,
    evidence_ids: list[int] | None,
    require_non_empty: bool,
) -> list[Evidence]:
    if evidence_ids is None:
        evidence_records = (
            db.execute(
                select(Evidence)
                .where(
                    Evidence.incident_id == incident_id,
                    Evidence.user_id == user_id,
                    Evidence.is_demo.is_(False),
                )
                .order_by(Evidence.captured_at.asc(), Evidence.id.asc())
            )
            .scalars()
            .all()
        )
    else:
        if len(set(evidence_ids)) != len(evidence_ids):
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Duplicate evidence IDs are not allowed.",
            )
        if not evidence_ids:
            if require_non_empty:
                raise HTTPException(
                    status_code=status.HTTP_400_BAD_REQUEST,
                    detail="Select at least one genuine evidence record.",
                )
            return []

        evidence_records = (
            db.execute(
                select(Evidence).where(
                    Evidence.id.in_(evidence_ids),
                    Evidence.incident_id == incident_id,
                    Evidence.user_id == user_id,
                    Evidence.is_demo.is_(False),
                )
            )
            .scalars()
            .all()
        )
        if len(evidence_records) != len(evidence_ids):
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="One or more evidence records are invalid or unavailable.",
            )

    if require_non_empty and not evidence_records:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="No genuine saved evidence available for this report.",
        )
    return list(evidence_records)


def _fetch_report_evidence(db: Session, report_id: int, user_id: int) -> list[Evidence]:
    return list(
        db.execute(
            select(Evidence)
            .join(ReportEvidence, ReportEvidence.evidence_id == Evidence.id)
            .where(
                ReportEvidence.report_id == report_id,
                Evidence.user_id == user_id,
            )
            .order_by(Evidence.captured_at.asc(), Evidence.id.asc())
        )
        .scalars()
        .all()
    )


def _build_report_summary(
    report: Report, incident: Incident | None, evidence_records: list[Evidence]
) -> ReportSummaryResponse:
    return ReportSummaryResponse(
        report_id=report.id,
        report_number=report.report_number,
        incident_id=report.incident_id,
        incident_title=incident.title if incident else "Incident",
        title=report.title,
        summary=report.summary or "",
        remarks=report.remarks or "",
        status=report.status,
        evidence_count=len(evidence_records),
        video_url=evidence_records[0].video_url if evidence_records else None,
        created_at=ensure_utc(report.created_at),
        updated_at=ensure_utc(report.updated_at),
    )


# ---------------- INCIDENTS ----------------


@router.post(
    "/incidents",
    response_model=IncidentResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Create a new incident owned by the authenticated user",
)
def create_incident(
    payload: IncidentCreate,
    auth: tuple[User, UserSession] = Depends(get_current_session_user),
    db: Session = Depends(get_db),
):
    user, _session_row = auth
    incident = Incident(
        user_id=user.id,
        title=payload.title,
        description=payload.description,
    )
    try:
        db.add(incident)
        db.commit()
        db.refresh(incident)
    except SQLAlchemyError as exc:
        db.rollback()
        logger.exception("Failed to create incident for user_id=%s", user.id)
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Could not create incident.",
        ) from exc

    return IncidentResponse(
        id=incident.id,
        title=incident.title,
        description=incident.description,
        status=incident.status,
        created_at=ensure_utc(incident.created_at),
        evidence_count=0,
    )


@router.get(
    "/incidents",
    response_model=list[IncidentResponse],
    summary="List incidents owned by the authenticated user",
)
def list_incidents(
    auth: tuple[User, UserSession] = Depends(get_current_session_user),
    db: Session = Depends(get_db),
):
    user, _session_row = auth
    counts_subq = (
        select(Evidence.incident_id, func.count(Evidence.id).label("cnt"))
        .where(Evidence.user_id == user.id)
        .group_by(Evidence.incident_id)
        .subquery()
    )
    rows = db.execute(
        select(Incident, func.coalesce(counts_subq.c.cnt, 0))
        .outerjoin(counts_subq, counts_subq.c.incident_id == Incident.id)
        .where(Incident.user_id == user.id)
        .order_by(Incident.created_at.desc(), Incident.id.desc())
    ).all()

    return [
        IncidentResponse(
            id=incident.id,
            title=incident.title,
            description=incident.description,
            status=incident.status,
            created_at=ensure_utc(incident.created_at),
            evidence_count=int(evidence_count),
        )
        for incident, evidence_count in rows
    ]


# ---------------- EVIDENCE (F8) ----------------


@router.post(
    "/evidence",
    response_model=EvidenceResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Save genuine digital evidence with SHA-256 hash",
)
def save_evidence(
    payload: EvidenceCreate,
    auth: tuple[User, UserSession] = Depends(get_current_session_user),
    db: Session = Depends(get_db),
):
    user, _session_row = auth

    if payload.is_demo:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Demo evidence cannot be saved as genuine evidence.",
        )

    incident = _get_owned_incident(db, payload.incident_id, user.id)

    evidence_hash = hashlib.sha256(payload.comment_text.encode("utf-8")).hexdigest()
    evidence = Evidence(
        incident_id=incident.id,
        user_id=user.id,
        comment_id=payload.comment_id,
        comment_text=payload.comment_text,
        author_handle=payload.author_handle,
        video_url=payload.video_url,
        captured_at=datetime.now(timezone.utc),
        sha256_hash=evidence_hash,
        is_demo=False,
    )
    try:
        db.add(evidence)
        db.commit()
        db.refresh(evidence)
    except SQLAlchemyError as exc:
        db.rollback()
        logger.exception("Failed to save evidence for user_id=%s", user.id)
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Could not save evidence.",
        ) from exc

    return _to_evidence_response(evidence)


@router.get(
    "/evidence",
    response_model=list[EvidenceResponse],
    summary="List evidence owned by the authenticated user",
)
def list_evidence(
    incident_id: int | None = Query(default=None, gt=0),
    auth: tuple[User, UserSession] = Depends(get_current_session_user),
    db: Session = Depends(get_db),
):
    user, _session_row = auth
    stmt = select(Evidence).where(Evidence.user_id == user.id)
    if incident_id is not None:
        _get_owned_incident(db, incident_id, user.id)
        stmt = stmt.where(Evidence.incident_id == incident_id)

    records = (
        db.execute(stmt.order_by(Evidence.captured_at.desc(), Evidence.id.desc()))
        .scalars()
        .all()
    )
    return [_to_evidence_response(item) for item in records]


# ---------------- REPORTS (F9, F10, F11) ----------------


@router.post(
    "/reports",
    response_model=ReportDetailResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Create a draft or generated cybercrime report",
)
def create_report(
    payload: ReportCreate,
    auth: tuple[User, UserSession] = Depends(get_current_session_user),
    db: Session = Depends(get_db),
):
    user, _session_row = auth
    incident = _get_owned_incident(db, payload.incident_id, user.id)

    evidence_records = _resolve_evidence_for_report(
        db,
        user_id=user.id,
        incident_id=incident.id,
        evidence_ids=payload.evidence_ids,
        require_non_empty=(payload.status == "Generated"),
    )

    now = datetime.now(timezone.utc)
    report_number = "HL-" + now.strftime("%Y%m%d%H%M%S%f")

    report = Report(
        user_id=user.id,
        incident_id=incident.id,
        report_number=report_number,
        title=payload.title,
        summary=payload.summary,
        remarks=payload.remarks,
        status=payload.status,
        created_at=now,
        updated_at=now,
    )
    try:
        db.add(report)
        db.flush()

        for evidence in evidence_records:
            db.add(ReportEvidence(report_id=report.id, evidence_id=evidence.id))

        db.commit()
        db.refresh(report)
    except SQLAlchemyError as exc:
        db.rollback()
        logger.exception("Failed to create report for user_id=%s", user.id)
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Could not generate report.",
        ) from exc

    summary = _build_report_summary(report, incident, evidence_records)
    return ReportDetailResponse(
        **summary.model_dump(),
        incident_description=incident.description,
        evidence=[_to_evidence_response(item) for item in evidence_records],
    )


@router.get(
    "/reports",
    response_model=list[ReportSummaryResponse],
    summary="List reports owned by the authenticated user",
)
def list_reports(
    report_status: ReportStatusLiteral | None = Query(default=None, alias="status"),
    auth: tuple[User, UserSession] = Depends(get_current_session_user),
    db: Session = Depends(get_db),
):
    user, _session_row = auth
    stmt = select(Report).where(Report.user_id == user.id)
    if report_status is not None:
        stmt = stmt.where(Report.status == report_status)

    reports = (
        db.execute(stmt.order_by(Report.updated_at.desc(), Report.id.desc()))
        .scalars()
        .all()
    )
    if not reports:
        return []

    incident_ids = {r.incident_id for r in reports}
    incidents = (
        db.execute(
            select(Incident).where(
                Incident.id.in_(incident_ids),
                Incident.user_id == user.id,
            )
        )
        .scalars()
        .all()
    )
    incident_map = {inc.id: inc for inc in incidents}

    results: list[ReportSummaryResponse] = []
    for report in reports:
        ev = _fetch_report_evidence(db, report.id, user.id)
        results.append(_build_report_summary(report, incident_map.get(report.incident_id), ev))
    return results


@router.get(
    "/reports/{report_id}",
    response_model=ReportDetailResponse,
    summary="Get a single report and its linked evidence",
)
def get_report(
    report_id: int,
    auth: tuple[User, UserSession] = Depends(get_current_session_user),
    db: Session = Depends(get_db),
):
    user, _session_row = auth
    report = _get_owned_report(db, report_id, user.id)
    incident = _get_owned_incident(db, report.incident_id, user.id)
    evidence_records = _fetch_report_evidence(db, report.id, user.id)
    summary = _build_report_summary(report, incident, evidence_records)

    return ReportDetailResponse(
        **summary.model_dump(),
        incident_description=incident.description,
        evidence=[_to_evidence_response(item) for item in evidence_records],
    )


@router.put(
    "/reports/{report_id}",
    response_model=ReportDetailResponse,
    summary="Update a report owned by the authenticated user",
)
def update_report(
    report_id: int,
    payload: ReportUpdate,
    auth: tuple[User, UserSession] = Depends(get_current_session_user),
    db: Session = Depends(get_db),
):
    user, _session_row = auth
    report = _get_owned_report(db, report_id, user.id)
    incident = _get_owned_incident(db, report.incident_id, user.id)

    changes = payload.model_dump(exclude_unset=True)
    if not changes:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="No changes provided.",
        )

    target_status = changes.get("status") or report.status
    new_evidence_records: list[Evidence] | None = None

    if "evidence_ids" in changes:
        new_evidence_records = _resolve_evidence_for_report(
            db,
            user_id=user.id,
            incident_id=incident.id,
            evidence_ids=changes["evidence_ids"],
            require_non_empty=(target_status == "Generated"),
        )
    elif target_status == "Generated":
        existing_ev = _fetch_report_evidence(db, report.id, user.id)
        if not existing_ev:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Cannot finalize a report without at least one genuine evidence record.",
            )

    for field in ("title", "summary", "remarks", "status"):
        if field in changes and changes[field] is not None:
            setattr(report, field, changes[field])

    report.updated_at = datetime.now(timezone.utc)

    try:
        if new_evidence_records is not None:
            db.query(ReportEvidence).filter(ReportEvidence.report_id == report.id).delete(
                synchronize_session=False
            )
            db.flush()
            for evidence in new_evidence_records:
                db.add(ReportEvidence(report_id=report.id, evidence_id=evidence.id))

        db.commit()
        db.refresh(report)
    except SQLAlchemyError as exc:
        db.rollback()
        logger.exception("Failed to update report_id=%s for user_id=%s", report_id, user.id)
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Could not update report.",
        ) from exc

    evidence_records = (
        new_evidence_records
        if new_evidence_records is not None
        else _fetch_report_evidence(db, report.id, user.id)
    )
    summary = _build_report_summary(report, incident, evidence_records)
    return ReportDetailResponse(
        **summary.model_dump(),
        incident_description=incident.description,
        evidence=[_to_evidence_response(item) for item in evidence_records],
    )


@router.delete(
    "/reports/{report_id}",
    response_model=MessageResponse,
    summary="Delete a report owned by the authenticated user",
)
def delete_report(
    report_id: int,
    auth: tuple[User, UserSession] = Depends(get_current_session_user),
    db: Session = Depends(get_db),
):
    user, _session_row = auth
    report = _get_owned_report(db, report_id, user.id)
    try:
        db.delete(report)
        db.commit()
    except SQLAlchemyError as exc:
        db.rollback()
        logger.exception("Failed to delete report_id=%s for user_id=%s", report_id, user.id)
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Could not delete report.",
        ) from exc

    return MessageResponse(message="Report deleted successfully.")


@router.get(
    "/reports/{report_id}/pdf",
    summary="Download an owned report as a PDF document",
)
def download_report_pdf(
    report_id: int,
    auth: tuple[User, UserSession] = Depends(get_current_session_user),
    db: Session = Depends(get_db),
):
    user, _session_row = auth
    report = _get_owned_report(db, report_id, user.id)
    incident = _get_owned_incident(db, report.incident_id, user.id)
    evidence_records = _fetch_report_evidence(db, report.id, user.id)

    buffer = BytesIO()
    document = SimpleDocTemplate(
        buffer,
        pagesize=A4,
        rightMargin=20 * mm,
        leftMargin=20 * mm,
        topMargin=20 * mm,
        bottomMargin=20 * mm,
    )

    styles = getSampleStyleSheet()
    story = []

    story.append(Paragraph("HARMLOCK - CYBERCRIME REPORT", styles["Title"]))
    story.append(Spacer(1, 12))

    story.append(
        Paragraph(f"<b>Report Number:</b> {escape(report.report_number)}", styles["Normal"])
    )
    story.append(
        Paragraph(f"<b>Report Title:</b> {escape(report.title)}", styles["Normal"])
    )
    story.append(
        Paragraph(f"<b>Report Status:</b> {escape(report.status or 'Draft')}", styles["Normal"])
    )
    story.append(
        Paragraph(
            f"<b>Created:</b> {escape(str(ensure_utc(report.created_at)))}",
            styles["Normal"],
        )
    )
    story.append(Spacer(1, 12))

    story.append(Paragraph("Incident Details", styles["Heading2"]))
    story.append(
        Paragraph(f"<b>Incident:</b> {escape(incident.title)}", styles["Normal"])
    )
    if incident.description:
        story.append(
            Paragraph(
                f"<b>Description:</b> {escape(incident.description)}",
                styles["Normal"],
            )
        )
    story.append(Spacer(1, 12))

    story.append(Paragraph("Report Summary", styles["Heading2"]))
    story.append(
        Paragraph(escape(report.summary or "No summary provided."), styles["Normal"])
    )
    story.append(Spacer(1, 12))

    story.append(Paragraph("User Remarks", styles["Heading2"]))
    story.append(
        Paragraph(escape(report.remarks or "No remarks provided."), styles["Normal"])
    )
    story.append(Spacer(1, 12))

    story.append(Paragraph("Saved Digital Evidence", styles["Heading2"]))
    if not evidence_records:
        story.append(Paragraph("No evidence records attached.", styles["Normal"]))
    else:
        for index, evidence in enumerate(evidence_records, start=1):
            story.append(Paragraph(f"<b>Evidence {index}</b>", styles["Heading3"]))
            details = [
                ["Comment ID", evidence.comment_id or "N/A"],
                ["Author", evidence.author_handle or "N/A"],
                ["Comment", evidence.comment_text],
                ["Video URL", evidence.video_url],
                ["Captured At", str(ensure_utc(evidence.captured_at))],
                ["SHA-256", evidence.sha256_hash],
            ]
            table = Table(
                [
                    [
                        Paragraph(escape(str(row[0])), styles["Normal"]),
                        Paragraph(escape(str(row[1])), styles["Normal"]),
                    ]
                    for row in details
                ],
                colWidths=[35 * mm, 125 * mm],
            )
            table.setStyle(
                TableStyle(
                    [
                        ("GRID", (0, 0), (-1, -1), 0.5, colors.grey),
                        ("BACKGROUND", (0, 0), (0, -1), colors.lightgrey),
                        ("VALIGN", (0, 0), (-1, -1), "TOP"),
                        ("PADDING", (0, 0), (-1, -1), 6),
                    ]
                )
            )
            story.append(table)
            story.append(Spacer(1, 12))

    story.append(Spacer(1, 20))
    story.append(
        Paragraph(
            "Generated by HarmLock. This is a system-generated "
            "incident report for review; it is not an official "
            "finding by a law-enforcement authority.",
            styles["Italic"],
        )
    )

    document.build(story)
    buffer.seek(0)

    filename = _sanitize_pdf_filename(report.report_number)
    return StreamingResponse(
        buffer,
        media_type="application/pdf",
        headers={
            "Content-Disposition": f'attachment; filename="{filename}"',
            "X-Content-Type-Options": "nosniff",
        },
    )
