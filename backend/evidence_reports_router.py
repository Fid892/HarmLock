import hashlib
import logging
import re
from datetime import datetime, timezone
from io import BytesIO
from xml.sax.saxutils import escape

from fastapi import APIRouter, Depends, HTTPException, Query, status
from fastapi.responses import StreamingResponse
from reportlab.lib import colors
from reportlab.lib.enums import TA_CENTER, TA_LEFT
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.lib.units import mm
from reportlab.platypus import (
    KeepTogether,
    Paragraph,
    SimpleDocTemplate,
    Spacer,
    Table,
    TableStyle,
)
from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError, SQLAlchemyError
from sqlalchemy.orm import Session

if __package__:
    from .auth_router import get_current_session_user
    from .database import get_db
    from .models import (
        Evidence,
        Incident,
        MonitoringAlert,
        Report,
        ReportEvidence,
        User,
        UserSession,
    )
    from .schemas import (
        AlertResponse,
        AlertUpdateRequest,
        CollectVideoEvidenceRequest,
        CollectVideoEvidenceResponse,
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
    from models import (
        Evidence,
        Incident,
        MonitoringAlert,
        Report,
        ReportEvidence,
        User,
        UserSession,
    )
    from schemas import (
        AlertResponse,
        AlertUpdateRequest,
        CollectVideoEvidenceRequest,
        CollectVideoEvidenceResponse,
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
_SEVERITY_RANK = {"Neither": 1, "Low": 2, "Moderate": 3, "Severe": 4}
_HARMFUL_SEVERITIES = frozenset({"Low", "Moderate", "Severe"})


def _clean_opt(value: str | None) -> str | None:
    if value is None:
        return None
    cleaned = value.strip()
    return cleaned or None


def _sanitize_pdf_filename(report_number: str) -> str:
    cleaned = _SAFE_FILENAME_RE.sub("_", report_number).strip("_") or "report"
    return f"HarmLock_Report_{cleaned[:80]}.pdf"


def _parse_sort_timestamp(item: Evidence) -> datetime:
    """Sort evidence chronologically using comment published time, falling back to capture time."""
    raw = (item.comment_published_at or "").strip()
    if raw:
        try:
            iso = raw[:-1] + "+00:00" if raw.endswith("Z") else raw
            return ensure_utc(datetime.fromisoformat(iso))
        except ValueError:
            pass
    return ensure_utc(item.captured_at)


def _compute_severity_metadata(
    evidence_records: list[Evidence],
) -> tuple[str | None, dict[str, int]]:
    counts: dict[str, int] = {}
    highest: str | None = None
    best_rank = 0
    for item in evidence_records:
        sev = item.ml_severity
        if sev and sev in _SEVERITY_RANK:
            counts[sev] = counts.get(sev, 0) + 1
            if _SEVERITY_RANK[sev] > best_rank:
                best_rank = _SEVERITY_RANK[sev]
                highest = sev
    return highest, counts


def _detect_evidence_missing_fields(item: Evidence) -> list[str]:
    missing: list[str] = []
    checks = [
        ("comment_id", item.comment_id),
        ("author_name", item.author_name),
        ("author_handle", item.author_handle),
        ("comment_published_at", item.comment_published_at),
        ("video_title", item.video_title),
        ("channel_name", item.channel_name),
        ("video_published_at", item.video_published_at),
        ("ml_severity", item.ml_severity),
        ("ml_confidence", item.ml_confidence),
        ("classification", item.classification),
        ("explanation", item.explanation),
        ("screenshot_url", item.screenshot_url),
    ]
    for field_name, val in checks:
        if val is None or (isinstance(val, str) and not val.strip()):
            missing.append(field_name)
    return missing


def _compute_report_missing_fields(
    report: Report,
    incident: Incident | None,
    evidence_records: list[Evidence],
) -> list[str]:
    missing: list[str] = []
    if not _clean_opt(report.summary):
        missing.append("report.summary")
    if not _clean_opt(report.video_url) and not any(_clean_opt(e.video_url) for e in evidence_records):
        missing.append("report.video_url")
    if not _clean_opt(report.video_title) and not any(_clean_opt(e.video_title) for e in evidence_records):
        missing.append("report.video_title")
    if not _clean_opt(report.channel_name) and not any(_clean_opt(e.channel_name) for e in evidence_records):
        missing.append("report.channel_name")
    if incident is None:
        missing.append("incident")
    if not evidence_records:
        missing.append("evidence")
    else:
        for idx, ev in enumerate(evidence_records, start=1):
            ev_missing = (
                ev.missing_fields
                if ev.missing_fields is not None
                else _detect_evidence_missing_fields(ev)
            )
            for field_name in ev_missing:
                missing.append(f"evidence[{idx}].{field_name}")
    return missing


def _to_evidence_response(item: Evidence) -> EvidenceResponse:
    missing = (
        list(item.missing_fields)
        if item.missing_fields is not None
        else _detect_evidence_missing_fields(item)
    )
    return EvidenceResponse(
        id=item.id,
        incident_id=item.incident_id,
        video_id=item.video_id,
        video_title=item.video_title,
        channel_id=item.channel_id,
        channel_name=item.channel_name,
        video_published_at=item.video_published_at,
        comment_id=item.comment_id,
        comment_text=item.comment_text,
        author_name=item.author_name,
        author_handle=item.author_handle,
        video_url=item.video_url,
        comment_url=item.comment_url,
        comment_published_at=item.comment_published_at,
        ml_severity=item.ml_severity,
        ml_confidence=item.ml_confidence,
        classification=item.classification,
        explanation=item.explanation,
        moderation_state=item.moderation_state,
        action_timestamp=item.action_timestamp,
        screenshot_url=item.screenshot_url,
        missing_fields=missing,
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


def _get_owned_evidence(db: Session, evidence_id: int, user_id: int) -> Evidence:
    evidence = db.execute(
        select(Evidence).where(Evidence.id == evidence_id, Evidence.user_id == user_id)
    ).scalar_one_or_none()
    if evidence is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Evidence record not found.",
        )
    return evidence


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
        evidence_records = list(
            db.execute(
                select(Evidence).where(
                    Evidence.incident_id == incident_id,
                    Evidence.user_id == user_id,
                    Evidence.is_demo.is_(False),
                )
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

        evidence_records = list(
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
    evidence_records.sort(key=lambda item: (_parse_sort_timestamp(item), item.id))
    return evidence_records


def _fetch_report_evidence(db: Session, report_id: int, user_id: int) -> list[Evidence]:
    records = list(
        db.execute(
            select(Evidence)
            .join(ReportEvidence, ReportEvidence.evidence_id == Evidence.id)
            .where(
                ReportEvidence.report_id == report_id,
                Evidence.user_id == user_id,
            )
        )
        .scalars()
        .all()
    )
    records.sort(key=lambda item: (_parse_sort_timestamp(item), item.id))
    return records


def _build_report_summary(
    report: Report, incident: Incident | None, evidence_records: list[Evidence]
) -> ReportSummaryResponse:
    highest_severity, severity_counts = _compute_severity_metadata(evidence_records)
    first_with_video = next(
        (e for e in evidence_records if e.video_id or e.video_title or e.video_url), None
    )
    missing = (
        list(report.missing_fields)
        if report.missing_fields is not None
        else _compute_report_missing_fields(report, incident, evidence_records)
    )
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
        video_id=report.video_id or (first_with_video.video_id if first_with_video else None),
        video_title=report.video_title or (first_with_video.video_title if first_with_video else None),
        channel_name=report.channel_name or (first_with_video.channel_name if first_with_video else None),
        video_url=report.video_url or (first_with_video.video_url if first_with_video else None),
        video_published_at=report.video_published_at or (
            first_with_video.video_published_at if first_with_video else None
        ),
        highest_severity=highest_severity or report.highest_severity,
        severity_counts=severity_counts,
        owner_role=report.owner_role,
        missing_fields=missing,
        pdf_export_status=report.pdf_export_status,
        created_at=ensure_utc(report.created_at),
        updated_at=ensure_utc(report.updated_at),
        generated_at=ensure_utc(report.generated_at) if report.generated_at else None,
    )


def _generate_report_number(prefix: str) -> str:
    return f"{prefix}-{datetime.now(timezone.utc).strftime('%Y%m%d%H%M%S%f')}"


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


# ---------------- EVIDENCE (F8 - IMMUTABLE) ----------------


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

    if payload.comment_id:
        duplicate = db.execute(
            select(Evidence.id).where(
                Evidence.user_id == user.id,
                Evidence.incident_id == incident.id,
                Evidence.comment_id == payload.comment_id,
            )
        ).scalar_one_or_none()
    else:
        duplicate = db.execute(
            select(Evidence.id).where(
                Evidence.user_id == user.id,
                Evidence.incident_id == incident.id,
                Evidence.sha256_hash == evidence_hash,
                Evidence.video_url == payload.video_url,
            )
        ).scalar_one_or_none()

    if duplicate is not None:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="This comment has already been saved as evidence for this incident.",
        )

    evidence = Evidence(
        incident_id=incident.id,
        user_id=user.id,
        video_id=_clean_opt(payload.video_id),
        video_title=_clean_opt(payload.video_title),
        channel_id=_clean_opt(payload.channel_id),
        channel_name=_clean_opt(payload.channel_name),
        video_published_at=_clean_opt(payload.video_published_at),
        comment_id=payload.comment_id,
        comment_text=payload.comment_text,
        author_name=_clean_opt(payload.author_name),
        author_handle=payload.author_handle,
        video_url=payload.video_url,
        comment_url=payload.comment_url,
        comment_published_at=_clean_opt(payload.comment_published_at),
        ml_severity=payload.ml_severity,
        ml_confidence=payload.ml_confidence,
        classification=_clean_opt(payload.classification),
        explanation=_clean_opt(payload.explanation),
        moderation_state=_clean_opt(payload.moderation_state),
        action_timestamp=_clean_opt(payload.action_timestamp),
        screenshot_url=payload.screenshot_url,
        source_metadata=payload.source_metadata,
        captured_at=datetime.now(timezone.utc),
        sha256_hash=evidence_hash,
        is_demo=False,
    )
    evidence.missing_fields = _detect_evidence_missing_fields(evidence)

    try:
        db.add(evidence)
        db.commit()
        db.refresh(evidence)
    except IntegrityError as exc:
        db.rollback()
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="This comment has already been saved as evidence for this incident.",
        ) from exc
    except SQLAlchemyError as exc:
        db.rollback()
        logger.exception("Failed to save evidence for user_id=%s", user.id)
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Could not save evidence.",
        ) from exc

    return _to_evidence_response(evidence)


@router.post(
    "/evidence/collect-video",
    response_model=CollectVideoEvidenceResponse,
    status_code=status.HTTP_200_OK,
    summary="Automatically collect detected harmful evidence from a monitored YouTube video",
)
def collect_video_evidence(
    payload: CollectVideoEvidenceRequest,
    auth: tuple[User, UserSession] = Depends(get_current_session_user),
    db: Session = Depends(get_db),
):
    user, _session_row = auth

    if any(item.is_demo for item in payload.comments):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Demo evidence cannot be saved as genuine evidence.",
        )

    if payload.incident_id is not None:
        incident = _get_owned_incident(db, payload.incident_id, user.id)
    else:
        existing_video_inc = db.execute(
            select(Incident)
            .join(Evidence, Evidence.incident_id == Incident.id)
            .where(
                Incident.user_id == user.id,
                Evidence.user_id == user.id,
                Evidence.video_id == payload.video_id,
            )
            .order_by(Incident.created_at.desc(), Incident.id.desc())
            .limit(1)
        ).scalar_one_or_none()

        if existing_video_inc is not None:
            incident = existing_video_inc
        else:
            inc_title = (payload.incident_title or payload.video_title).strip()[:255]
            channel_part = f" ({payload.channel_name.strip()})" if payload.channel_name else ""
            inc_desc = (
                payload.incident_description.strip()
                if payload.incident_description and payload.incident_description.strip()
                else f"YouTube monitoring evidence collected for video {payload.video_id}{channel_part}: {payload.video_url}"
            )
            incident = Incident(
                user_id=user.id,
                title=inc_title,
                description=inc_desc,
            )
            try:
                db.add(incident)
                db.flush()
            except SQLAlchemyError as exc:
                db.rollback()
                logger.exception("Failed to create incident during collect-video for user_id=%s", user.id)
                raise HTTPException(
                    status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
                    detail="Could not create incident for video evidence.",
                ) from exc

    existing_comment_ids = {
        cid
        for cid in db.execute(
            select(Evidence.comment_id).where(
                Evidence.user_id == user.id,
                Evidence.incident_id == incident.id,
                Evidence.comment_id.is_not(None),
            )
        )
        .scalars()
        .all()
        if cid
    }

    selected_filter = (
        {cid.strip() for cid in payload.selected_comment_ids if cid.strip()}
        if payload.selected_comment_ids is not None
        else None
    )

    seen_in_payload: set[str] = set()
    skipped_duplicates = 0
    skipped_benign = 0
    skipped_unclassified = 0
    to_insert: list[Evidence] = []
    capture_time = datetime.now(timezone.utc)

    for item in payload.comments:
        cid = item.comment_id
        if selected_filter is not None and cid not in selected_filter:
            continue

        if cid in existing_comment_ids or cid in seen_in_payload:
            skipped_duplicates += 1
            continue
        seen_in_payload.add(cid)

        sev = item.ml_severity
        if sev is None:
            skipped_unclassified += 1
            if selected_filter is None:
                continue
        elif sev not in _HARMFUL_SEVERITIES and not payload.include_benign:
            skipped_benign += 1
            continue

        evidence_hash = hashlib.sha256(item.comment_text.encode("utf-8")).hexdigest()
        ev_obj = Evidence(
            incident_id=incident.id,
            user_id=user.id,
            video_id=payload.video_id,
            video_title=payload.video_title,
            channel_id=_clean_opt(payload.channel_id),
            channel_name=_clean_opt(payload.channel_name),
            video_published_at=_clean_opt(payload.video_published_at),
            comment_id=cid,
            comment_text=item.comment_text,
            author_name=_clean_opt(item.author_name),
            author_handle=_clean_opt(item.author_handle),
            video_url=payload.video_url,
            comment_url=item.comment_url,
            comment_published_at=_clean_opt(item.published_at),
            ml_severity=sev,
            ml_confidence=item.ml_confidence,
            classification=_clean_opt(item.classification),
            explanation=_clean_opt(item.explanation),
            captured_at=capture_time,
            sha256_hash=evidence_hash,
            is_demo=False,
        )
        ev_obj.missing_fields = _detect_evidence_missing_fields(ev_obj)
        to_insert.append(ev_obj)

    try:
        for ev in to_insert:
            db.add(ev)
        if to_insert:
            saved_highest, _counts = _compute_severity_metadata(to_insert)
            sev_label = saved_highest or "Low"
            short_title = payload.video_title[:120]
            db.add(
                MonitoringAlert(
                    user_id=user.id,
                    incident_id=incident.id,
                    video_id=payload.video_id,
                    title=f"Collected {len(to_insert)} harmful evidence item{'s' if len(to_insert) != 1 else ''}"[:255],
                    description=f"Preserved from \"{short_title}\" with SHA-256 verification.",
                    category="severe-detection" if sev_label == "Severe" else "new-video",
                    severity=sev_label,
                    target_route="reports",
                    is_read=False,
                )
            )
        db.commit()
        db.refresh(incident)
        for ev in to_insert:
            db.refresh(ev)
    except SQLAlchemyError as exc:
        db.rollback()
        logger.exception("Failed to persist collected video evidence for user_id=%s", user.id)
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Could not save collected evidence.",
        ) from exc

    all_records = list(
        db.execute(
            select(Evidence).where(
                Evidence.user_id == user.id,
                Evidence.incident_id == incident.id,
            )
        )
        .scalars()
        .all()
    )
    all_records.sort(key=lambda r: (_parse_sort_timestamp(r), r.id))

    return CollectVideoEvidenceResponse(
        incident=IncidentResponse(
            id=incident.id,
            title=incident.title,
            description=incident.description,
            status=incident.status,
            created_at=ensure_utc(incident.created_at),
            evidence_count=len(all_records),
        ),
        saved_count=len(to_insert),
        skipped_duplicates=skipped_duplicates,
        skipped_benign=skipped_benign,
        skipped_unclassified=skipped_unclassified,
        saved_evidence=[_to_evidence_response(item) for item in to_insert],
        all_incident_evidence=[_to_evidence_response(item) for item in all_records],
    )


@router.get(
    "/evidence",
    response_model=list[EvidenceResponse],
    summary="List evidence owned by the authenticated user (chronological timeline)",
)
def list_evidence(
    incident_id: int | None = Query(default=None, gt=0),
    auth: tuple[User, UserSession] = Depends(get_current_session_user),
    db: Session = Depends(get_db),
):
    user, _session_row = auth
    stmt = select(Evidence).where(
        Evidence.user_id == user.id,
        Evidence.is_demo.is_(False),
    )
    if incident_id is not None:
        _get_owned_incident(db, incident_id, user.id)
        stmt = stmt.where(Evidence.incident_id == incident_id)

    records = list(db.execute(stmt).scalars().all())
    records.sort(key=lambda item: (_parse_sort_timestamp(item), item.id))
    return [_to_evidence_response(item) for item in records]


@router.get(
    "/evidence/{evidence_id}",
    response_model=EvidenceResponse,
    summary="Get a single preserved evidence record owned by the authenticated user",
)
def get_evidence(
    evidence_id: int,
    auth: tuple[User, UserSession] = Depends(get_current_session_user),
    db: Session = Depends(get_db),
):
    user, _session_row = auth
    evidence = _get_owned_evidence(db, evidence_id, user.id)
    return _to_evidence_response(evidence)


# ---------------- REPORTS (F9, F10, F11) ----------------


def _create_report_impl(
    payload: ReportCreate,
    user: User,
    db: Session,
) -> ReportDetailResponse:
    incident = _get_owned_incident(db, payload.incident_id, user.id)

    evidence_records = _resolve_evidence_for_report(
        db,
        user_id=user.id,
        incident_id=incident.id,
        evidence_ids=payload.evidence_ids,
        require_non_empty=(payload.status == "Generated"),
    )

    now = datetime.now(timezone.utc)
    prefix = "HL-DRF" if payload.status == "Draft" else "HL-RPT"
    report_number = _generate_report_number(prefix)

    first_ev = evidence_records[0] if evidence_records else None
    resolved_highest, _counts = _compute_severity_metadata(evidence_records)

    report = Report(
        user_id=user.id,
        incident_id=incident.id,
        report_number=report_number,
        title=payload.title,
        summary=payload.summary,
        remarks=payload.remarks,
        status=payload.status,
        video_id=_clean_opt(payload.video_id) or (first_ev.video_id if first_ev else None),
        video_title=_clean_opt(payload.video_title) or (first_ev.video_title if first_ev else None),
        video_url=_clean_opt(payload.video_url) or (first_ev.video_url if first_ev else None),
        channel_name=_clean_opt(payload.channel_name) or (first_ev.channel_name if first_ev else None),
        video_published_at=_clean_opt(payload.video_published_at) or (
            first_ev.video_published_at if first_ev else None
        ),
        highest_severity=resolved_highest,
        owner_role=_clean_opt(payload.owner_role),
        created_at=now,
        updated_at=now,
        generated_at=now if payload.status == "Generated" else None,
    )
    report.missing_fields = _compute_report_missing_fields(report, incident, evidence_records)

    try:
        db.add(report)
        db.flush()

        for evidence in evidence_records:
            db.add(ReportEvidence(report_id=report.id, evidence_id=evidence.id))

        if payload.status == "Generated":
            db.add(
                MonitoringAlert(
                    user_id=user.id,
                    incident_id=incident.id,
                    title=f"Report {report_number} generated"[:255],
                    description=f"\"{payload.title}\" is ready to view or export as PDF.",
                    category="report-status",
                    severity=resolved_highest or "Low",
                    target_route="reports",
                    is_read=False,
                )
            )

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
    return _create_report_impl(payload, user, db)


@router.post(
    "/reports/generate",
    response_model=ReportDetailResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Generate a cybercrime report (alias of POST /api/reports)",
)
def generate_report_alias(
    payload: ReportCreate,
    auth: tuple[User, UserSession] = Depends(get_current_session_user),
    db: Session = Depends(get_db),
):
    user, _session_row = auth
    return _create_report_impl(payload, user, db)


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
    summary="Get a single report and its linked evidence timeline",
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


def _apply_report_update(
    report_id: int,
    payload: ReportUpdate,
    user: User,
    db: Session,
) -> ReportDetailResponse:
    report = _get_owned_report(db, report_id, user.id)

    if report.status == "Generated":
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Finalized reports cannot be edited.",
        )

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

    for opt_field in ("video_id", "video_title", "video_url", "channel_name", "video_published_at"):
        if opt_field in changes:
            setattr(report, opt_field, _clean_opt(changes[opt_field]))

    evidence_records = (
        new_evidence_records
        if new_evidence_records is not None
        else _fetch_report_evidence(db, report.id, user.id)
    )
    resolved_highest, _counts = _compute_severity_metadata(evidence_records)
    report.highest_severity = resolved_highest
    now = datetime.now(timezone.utc)
    report.updated_at = now

    just_finalized = target_status == "Generated" and report.generated_at is None
    if just_finalized:
        if report.report_number.startswith("HL-DRF-"):
            report.report_number = _generate_report_number("HL-RPT")
        report.generated_at = now

    report.missing_fields = _compute_report_missing_fields(report, incident, evidence_records)

    try:
        if new_evidence_records is not None:
            db.query(ReportEvidence).filter(ReportEvidence.report_id == report.id).delete(
                synchronize_session=False
            )
            db.flush()
            for evidence in new_evidence_records:
                db.add(ReportEvidence(report_id=report.id, evidence_id=evidence.id))

        if just_finalized:
            db.add(
                MonitoringAlert(
                    user_id=user.id,
                    incident_id=incident.id,
                    title=f"Report {report.report_number} generated"[:255],
                    description=f"\"{report.title}\" is ready to view or export as PDF.",
                    category="report-status",
                    severity=resolved_highest or "Low",
                    target_route="reports",
                    is_read=False,
                )
            )

        db.commit()
        db.refresh(report)
    except SQLAlchemyError as exc:
        db.rollback()
        logger.exception("Failed to update report_id=%s for user_id=%s", report_id, user.id)
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Could not update report.",
        ) from exc

    summary = _build_report_summary(report, incident, evidence_records)
    return ReportDetailResponse(
        **summary.model_dump(),
        incident_description=incident.description,
        evidence=[_to_evidence_response(item) for item in evidence_records],
    )


@router.put(
    "/reports/{report_id}",
    response_model=ReportDetailResponse,
    summary="Update a draft report owned by the authenticated user",
)
def update_report(
    report_id: int,
    payload: ReportUpdate,
    auth: tuple[User, UserSession] = Depends(get_current_session_user),
    db: Session = Depends(get_db),
):
    user, _session_row = auth
    return _apply_report_update(report_id, payload, user, db)


@router.patch(
    "/reports/{report_id}",
    response_model=ReportDetailResponse,
    summary="Partially update a draft report owned by the authenticated user",
)
def patch_report(
    report_id: int,
    payload: ReportUpdate,
    auth: tuple[User, UserSession] = Depends(get_current_session_user),
    db: Session = Depends(get_db),
):
    user, _session_row = auth
    return _apply_report_update(report_id, payload, user, db)


@router.post(
    "/reports/{report_id}/finalize",
    response_model=ReportDetailResponse,
    summary="Finalize a draft report owned by the authenticated user",
)
def finalize_report(
    report_id: int,
    auth: tuple[User, UserSession] = Depends(get_current_session_user),
    db: Session = Depends(get_db),
):
    user, _session_row = auth
    report = _get_owned_report(db, report_id, user.id)
    if report.status == "Generated":
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Report is already finalized.",
        )

    incident = _get_owned_incident(db, report.incident_id, user.id)
    evidence_records = _fetch_report_evidence(db, report.id, user.id)
    if not evidence_records:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Cannot finalize a report without at least one genuine evidence record.",
        )

    now = datetime.now(timezone.utc)
    if report.report_number.startswith("HL-DRF-"):
        report.report_number = _generate_report_number("HL-RPT")
    report.status = "Generated"
    report.generated_at = now
    report.updated_at = now
    resolved_highest, _counts = _compute_severity_metadata(evidence_records)
    report.highest_severity = resolved_highest
    report.missing_fields = _compute_report_missing_fields(report, incident, evidence_records)

    try:
        db.add(
            MonitoringAlert(
                user_id=user.id,
                incident_id=incident.id,
                title=f"Report {report.report_number} generated"[:255],
                description=f"\"{report.title}\" is ready to view or export as PDF.",
                category="report-status",
                severity=resolved_highest or "Low",
                target_route="reports",
                is_read=False,
            )
        )
        db.commit()
        db.refresh(report)
    except SQLAlchemyError as exc:
        db.rollback()
        logger.exception("Failed to finalize report_id=%s for user_id=%s", report_id, user.id)
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Could not finalize report.",
        ) from exc

    summary = _build_report_summary(report, incident, evidence_records)
    return ReportDetailResponse(
        **summary.model_dump(),
        incident_description=incident.description,
        evidence=[_to_evidence_response(item) for item in evidence_records],
    )


@router.delete(
    "/reports/{report_id}",
    response_model=MessageResponse,
    summary="Delete a draft report owned by the authenticated user",
)
def delete_report(
    report_id: int,
    auth: tuple[User, UserSession] = Depends(get_current_session_user),
    db: Session = Depends(get_db),
):
    user, _session_row = auth
    report = _get_owned_report(db, report_id, user.id)
    if report.status != "Draft":
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Only draft reports can be deleted. Finalized reports are preserved.",
        )

    try:
        db.query(ReportEvidence).filter(ReportEvidence.report_id == report.id).delete(
            synchronize_session=False
        )
        db.delete(report)
        db.commit()
    except SQLAlchemyError as exc:
        db.rollback()
        logger.exception("Failed to delete report_id=%s for user_id=%s", report_id, user.id)
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Could not delete report.",
        ) from exc

    return MessageResponse(message="Draft report deleted successfully.")


# ---------------- PDF EXPORT (F11) ----------------


def _report_value(value, fallback: str = "Not available") -> str:
    if value is None or str(value).strip() == "":
        return fallback
    return str(value)


def _format_dt(value: datetime | None, fallback: str = "Not available") -> str:
    if value is None:
        return fallback
    dt = ensure_utc(value)
    return dt.strftime("%d %b %Y, %H:%M:%S UTC")


def _draw_report_page(canvas, document):
    """Draw a restrained HarmLock header and footer on every PDF page."""
    canvas.saveState()
    page_width, page_height = A4

    navy = colors.HexColor("#17264B")
    purple = colors.HexColor("#7652C7")
    muted = colors.HexColor("#667085")
    line = colors.HexColor("#D9DDE8")

    # Header
    canvas.setFillColor(navy)
    canvas.setFont("Helvetica-Bold", 19)
    canvas.drawString(18 * mm, page_height - 17 * mm, "Harm")
    canvas.setFillColor(purple)
    canvas.drawString(37 * mm, page_height - 17 * mm, "Lock")

    canvas.setFillColor(muted)
    canvas.setFont("Helvetica", 7.5)
    canvas.drawString(
        18 * mm,
        page_height - 22 * mm,
        "AI-Powered Cyberbullying Detection and Prevention System",
    )
    canvas.setFillColor(navy)
    canvas.setFont("Helvetica-Oblique", 9)
    canvas.drawRightString(
        page_width - 18 * mm,
        page_height - 18 * mm,
        "Detect. Prevent. Stay Safe.",
    )

    canvas.setStrokeColor(line)
    canvas.setLineWidth(0.7)
    canvas.line(
        18 * mm,
        page_height - 27 * mm,
        page_width - 18 * mm,
        page_height - 27 * mm,
    )

    # Footer
    canvas.setStrokeColor(purple)
    canvas.setLineWidth(0.8)
    canvas.line(18 * mm, 16 * mm, page_width - 18 * mm, 16 * mm)

    canvas.setFillColor(navy)
    canvas.setFont("Helvetica-Bold", 8)
    canvas.drawString(18 * mm, 10.5 * mm, "HarmLock")

    canvas.setFillColor(muted)
    canvas.setFont("Helvetica", 8)
    canvas.drawCentredString(
        page_width / 2,
        10.5 * mm,
        "Together for a Safer Digital India",
    )
    canvas.drawRightString(
        page_width - 18 * mm,
        10.5 * mm,
        f"Page {document.page}",
    )
    canvas.restoreState()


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
    highest_severity, severity_counts = _compute_severity_metadata(evidence_records)
    missing_fields = (
        list(report.missing_fields)
        if report.missing_fields is not None
        else _compute_report_missing_fields(report, incident, evidence_records)
    )

    buffer = BytesIO()
    document = SimpleDocTemplate(
        buffer,
        pagesize=A4,
        rightMargin=18 * mm,
        leftMargin=18 * mm,
        topMargin=30 * mm,
        bottomMargin=20 * mm,
        title=f"HarmLock Cybercrime Complaint Report {report.report_number}",
        author="HarmLock",
    )

    navy = colors.HexColor("#17264B")
    pale_purple = colors.HexColor("#F2EFFB")
    pale_gray = colors.HexColor("#F6F7FA")
    pale_amber = colors.HexColor("#FEF7E6")
    border = colors.HexColor("#D9DDE8")
    text_color = colors.HexColor("#202939")
    muted = colors.HexColor("#667085")

    styles = getSampleStyleSheet()
    styles.add(ParagraphStyle(
        name="HLMainTitle",
        parent=styles["Title"],
        fontName="Helvetica-Bold",
        fontSize=20,
        leading=24,
        textColor=navy,
        alignment=TA_LEFT,
        spaceAfter=2,
    ))
    styles.add(ParagraphStyle(
        name="HLSubtitle",
        parent=styles["Normal"],
        fontName="Helvetica",
        fontSize=9,
        leading=12,
        textColor=muted,
        spaceAfter=7,
    ))
    styles.add(ParagraphStyle(
        name="HLSectionHeading",
        parent=styles["Heading2"],
        fontName="Helvetica-Bold",
        fontSize=10.5,
        leading=13.5,
        textColor=navy,
        spaceBefore=2,
        spaceAfter=4,
    ))
    styles.add(ParagraphStyle(
        name="HLBody",
        parent=styles["BodyText"],
        fontName="Helvetica",
        fontSize=8.2,
        leading=10.8,
        textColor=text_color,
        spaceAfter=1,
        splitLongWords=1,
    ))
    styles.add(ParagraphStyle(
        name="HLSmall",
        parent=styles["BodyText"],
        fontName="Helvetica",
        fontSize=7.2,
        leading=9.5,
        textColor=muted,
        splitLongWords=1,
    ))
    styles.add(ParagraphStyle(
        name="HLLabel",
        parent=styles["BodyText"],
        fontName="Helvetica-Bold",
        fontSize=8,
        leading=10,
        textColor=navy,
    ))
    styles.add(ParagraphStyle(
        name="HLEvidence",
        parent=styles["BodyText"],
        fontName="Helvetica",
        fontSize=7.5,
        leading=9.5,
        textColor=text_color,
        splitLongWords=1,
    ))
    styles.add(ParagraphStyle(
        name="HLCenter",
        parent=styles["BodyText"],
        fontName="Helvetica",
        fontSize=8,
        leading=10,
        textColor=text_color,
        alignment=TA_CENTER,
    ))

    body = styles["HLBody"]
    label_style = styles["HLLabel"]
    evidence_style = styles["HLEvidence"]

    def cell_label(value: str):
        return Paragraph(escape(value), label_style)

    def cell_value(value, fallback: str = "Not available"):
        safe_val = escape(_report_value(value, fallback)).replace("\n", "<br/>")
        return Paragraph(safe_val, body)

    def make_panel(rows, widths, header=None, background=colors.white, header_bg=pale_purple):
        table_data = []
        if header:
            table_data.append(
                [Paragraph(escape(header), styles["HLSectionHeading"])]
                + [""] * (len(widths) - 1)
            )
        table_data.extend(rows)
        table = Table(table_data, colWidths=widths, hAlign="LEFT")
        commands = [
            ("BOX", (0, 0), (-1, -1), 0.6, border),
            ("VALIGN", (0, 0), (-1, -1), "TOP"),
            ("LEFTPADDING", (0, 0), (-1, -1), 5),
            ("RIGHTPADDING", (0, 0), (-1, -1), 5),
            ("TOPPADDING", (0, 0), (-1, -1), 4),
            ("BOTTOMPADDING", (0, 0), (-1, -1), 4),
            ("BACKGROUND", (0, 0), (-1, -1), background),
        ]
        if header:
            commands.extend([
                ("SPAN", (0, 0), (-1, 0)),
                ("BACKGROUND", (0, 0), (-1, 0), header_bg),
                ("LINEBELOW", (0, 0), (-1, 0), 0.5, border),
            ])
        table.setStyle(TableStyle(commands))
        return table

    story = []
    story.append(Paragraph("Cybercrime Complaint Report", styles["HLMainTitle"]))
    story.append(Paragraph(
        "System-generated incident report for human review — verify all details before manual submission to authorities.",
        styles["HLSubtitle"],
    ))

    timestamp_label = "Generated" if report.generated_at else "Created"
    timestamp_value = _format_dt(report.generated_at or report.created_at)

    metadata = Table(
        [[
            Paragraph(f"<b>Report ID:</b> {escape(report.report_number)}", body),
            Paragraph(f"<b>{timestamp_label}:</b> {escape(timestamp_value)}", body),
            Paragraph(f"<b>Status:</b> {escape(report.status or 'Draft')}", body),
        ]],
        colWidths=[58 * mm, 72 * mm, 44 * mm],
    )
    metadata.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (-1, -1), pale_gray),
        ("BOX", (0, 0), (-1, -1), 0.6, border),
        ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
        ("LEFTPADDING", (0, 0), (-1, -1), 6),
        ("RIGHTPADDING", (0, 0), (-1, -1), 6),
        ("TOPPADDING", (0, 0), (-1, -1), 6),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 6),
    ]))
    story.append(metadata)
    story.append(Spacer(1, 9))

    first_vid = next(
        (e for e in evidence_records if e.video_id or e.video_title or e.channel_name or e.video_url),
        None,
    )
    resolved_video_title = report.video_title or (first_vid.video_title if first_vid else None)
    resolved_video_id = report.video_id or (first_vid.video_id if first_vid else None)
    resolved_channel_name = report.channel_name or (first_vid.channel_name if first_vid else None)
    resolved_video_url = report.video_url or (first_vid.video_url if first_vid else None)
    resolved_video_pub = report.video_published_at or (first_vid.video_published_at if first_vid else None)

    report_info = [
        [cell_label("Platform"), cell_value("YouTube (source platform)")],
        [cell_label("Channel"), cell_value(resolved_channel_name)],
        [cell_label("Video Published"), cell_value(resolved_video_pub)],
    ]
    complainant_info = [
        [cell_label("Complainant"), cell_value(user.full_name)],
        [cell_label("Email Address"), cell_value(user.email)],
        [cell_label("Last Updated"), cell_value(_format_dt(report.updated_at or report.created_at))],
    ]
    info_table = Table(
        [[
            make_panel(report_info, [29 * mm, 56 * mm], "Report Information"),
            "",
            make_panel(complainant_info, [29 * mm, 56 * mm], "Complainant Information"),
        ]],
        colWidths=[85 * mm, 4 * mm, 85 * mm],
    )
    info_table.setStyle(TableStyle([
        ("VALIGN", (0, 0), (-1, -1), "TOP"),
        ("LEFTPADDING", (0, 0), (-1, -1), 0),
        ("RIGHTPADDING", (0, 0), (-1, -1), 0),
        ("TOPPADDING", (0, 0), (-1, -1), 0),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 0),
    ]))
    story.append(info_table)
    story.append(Spacer(1, 9))

    incident_rows = [
        [cell_label("Report Title"), cell_value(report.title)],
        [cell_label("Incident Title"), cell_value(incident.title)],
        [cell_label("Related Video"), cell_value(resolved_video_title)],
        [cell_label("Video ID"), cell_value(resolved_video_id)],
        [cell_label("Original URL"), cell_value(resolved_video_url)],
        [cell_label("Incident Summary"), cell_value(report.summary or incident.description, "No summary provided.")],
        [cell_label("User Remarks"), cell_value(report.remarks, "None provided.")],
    ]
    story.append(make_panel(incident_rows, [40 * mm, 134 * mm], "Incident Details"))
    story.append(Spacer(1, 9))

    breakdown = ", ".join(
        f"{lbl}: {severity_counts[lbl]}"
        for lbl in ("Severe", "Moderate", "Low", "Neither")
        if severity_counts.get(lbl, 0) > 0
    )
    sev_display = (
        f"{highest_severity} ({breakdown})"
        if highest_severity and breakdown
        else (highest_severity or report.highest_severity)
    )
    ai_classifications = sorted({
        ev.classification for ev in evidence_records if _clean_opt(ev.classification)
    })
    ai_confidences = [
        f"Evidence {idx}: {ev.ml_confidence * 100:.1f}%"
        for idx, ev in enumerate(evidence_records, start=1)
        if ev.ml_confidence is not None
    ]
    ai_explanations = [
        f"Evidence {idx}: {ev.explanation}"
        for idx, ev in enumerate(evidence_records, start=1)
        if _clean_opt(ev.explanation)
    ]
    ai_rows = [
        [cell_label("Highest Severity"), cell_value(sev_display)],
        [cell_label("Classifications"), cell_value("; ".join(ai_classifications) if ai_classifications else None)],
        [cell_label("Confidence Scores"), cell_value("; ".join(ai_confidences) if ai_confidences else None)],
        [cell_label("Explanation Notes"), cell_value("\n".join(ai_explanations) if ai_explanations else None, "AI explanation details were not attached to the saved evidence records.")],
    ]
    story.append(make_panel(
        ai_rows,
        [38 * mm, 136 * mm],
        "HarmLock AI Analysis (Automated Indicators — Not Legal Conclusions)",
        background=pale_gray,
    ))
    story.append(Spacer(1, 9))

    story.append(Paragraph(
        escape(f"Preserved Cyberbullying Evidence Timeline ({len(evidence_records)})"),
        styles["HLSectionHeading"],
    ))
    evidence_rows = [[
        Paragraph("<b>#</b>", styles["HLCenter"]),
        Paragraph("<b>Preserved Comment / Author</b>", styles["HLCenter"]),
        Paragraph("<b>Posted / Captured (UTC)</b>", styles["HLCenter"]),
        Paragraph("<b>Severity / Screenshot</b>", styles["HLCenter"]),
    ]]

    for index, evidence in enumerate(evidence_records, start=1):
        author_display = (
            evidence.author_name
            if evidence.author_name and evidence.author_name == evidence.author_handle
            else (
                f"{evidence.author_name} ({evidence.author_handle})"
                if evidence.author_name and evidence.author_handle
                else (evidence.author_name or evidence.author_handle or "Author not available")
            )
        )
        cid_text = f"ID: {escape(evidence.comment_id)}" if _clean_opt(evidence.comment_id) else "ID: Not available"
        comment_and_author = (
            f"<b>{escape(author_display)}</b> &nbsp; [{cid_text}]<br/>"
            f"{escape(_report_value(evidence.comment_text))}"
        )
        time_cell = (
            f"<b>Posted:</b> {escape(_report_value(evidence.comment_published_at))}<br/>"
            f"<b>Captured:</b> {escape(_format_dt(evidence.captured_at))}"
        )
        meta_cell = (
            f"<b>Severity:</b> {escape(_report_value(evidence.ml_severity))}<br/>"
            f"<b>Screenshot:</b> {escape(_report_value(evidence.screenshot_url, 'Not attached'))}"
        )
        evidence_rows.append([
            Paragraph(str(index), styles["HLCenter"]),
            Paragraph(comment_and_author, evidence_style),
            Paragraph(time_cell, evidence_style),
            Paragraph(meta_cell, evidence_style),
        ])

    if not evidence_records:
        evidence_rows.append([
            Paragraph("—", styles["HLCenter"]),
            Paragraph("No linked evidence records", evidence_style),
            Paragraph("—", evidence_style),
            Paragraph("—", evidence_style),
        ])

    evidence_table = Table(
        evidence_rows,
        colWidths=[10 * mm, 84 * mm, 42 * mm, 38 * mm],
        repeatRows=1,
        hAlign="LEFT",
    )
    evidence_table.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (-1, 0), pale_purple),
        ("TEXTCOLOR", (0, 0), (-1, 0), navy),
        ("GRID", (0, 0), (-1, -1), 0.45, border),
        ("VALIGN", (0, 0), (-1, -1), "TOP"),
        ("LEFTPADDING", (0, 0), (-1, -1), 5),
        ("RIGHTPADDING", (0, 0), (-1, -1), 5),
        ("TOPPADDING", (0, 0), (-1, -1), 5),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 5),
    ]))
    story.append(evidence_table)
    story.append(Spacer(1, 9))

    if missing_fields:
        missing_rows = [[
            cell_value(
                "The following fields were unavailable in the saved records and were intentionally left unfabricated: "
                + ", ".join(missing_fields)
            )
        ]]
        story.append(make_panel(
            missing_rows,
            [174 * mm],
            "Missing Source Information Notice",
            background=pale_amber,
            header_bg=pale_amber,
        ))
        story.append(Spacer(1, 9))

    attachment_rows = []
    for index, evidence in enumerate(evidence_records, start=1):
        attachment_rows.append([
            cell_label(f"Evidence {index} — Source URL"),
            cell_value(evidence.comment_url or evidence.video_url),
        ])
        attachment_rows.append([
            cell_label(f"Evidence {index} — SHA-256"),
            cell_value(evidence.sha256_hash),
        ])
    if not attachment_rows:
        attachment_rows = [
            [cell_label("Source URL"), cell_value(None)],
            [cell_label("SHA-256 Hash"), cell_value(None)],
        ]

    attachments_panel = make_panel(
        attachment_rows,
        [38 * mm, 136 * mm],
        "Evidence Source & SHA-256 Integrity Verification",
    )

    declaration_panel = make_panel(
        [
            [Paragraph(
                "I confirm that this report is based on the information and evidence "
                "available in HarmLock. I understand that this is a system-generated "
                "report for manual review before submission to law-enforcement or Cyber Cell portals.",
                body,
            )],
            [Spacer(1, 5)],
            [Paragraph(
                f"<b>Name:</b> ______________________________ &nbsp;&nbsp;&nbsp; "
                f"<b>Signature:</b> ___________________________ &nbsp;&nbsp;&nbsp; "
                f"<b>Date:</b> {escape(datetime.now(timezone.utc).strftime('%d %b %Y'))}",
                body,
            )],
        ],
        [174 * mm],
        "User Declaration",
    )

    story.append(KeepTogether([
        attachments_panel,
        Spacer(1, 9),
        declaration_panel,
        Spacer(1, 7),
        Paragraph(
            "Disclaimer: AI classifications, severity levels, and confidence scores are automated "
            "screening indicators — not verified facts or legal conclusions. This document does not "
            "independently authenticate submitted evidence.",
            styles["HLSmall"],
        ),
    ]))

    try:
        document.build(
            story,
            onFirstPage=_draw_report_page,
            onLaterPages=_draw_report_page,
        )
    except Exception as exc:
        logger.exception("PDF generation failed for report_id=%s", report_id)
        try:
            report.pdf_export_status = "Failed"
            db.commit()
        except SQLAlchemyError:
            db.rollback()
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="PDF export failed. Your saved report remains intact.",
        ) from exc

    try:
        report.pdf_export_status = "Exported"
        db.commit()
    except SQLAlchemyError:
        db.rollback()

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


# ---------------- ALERTS ----------------


def _to_alert_response(alert: MonitoringAlert) -> AlertResponse:
    return AlertResponse(
        id=alert.id,
        incident_id=alert.incident_id,
        video_id=alert.video_id,
        title=alert.title,
        description=alert.description,
        category=alert.category,
        severity=alert.severity,
        target_route=alert.target_route,
        is_read=alert.is_read,
        created_at=ensure_utc(alert.created_at),
    )


@router.get(
    "/alerts",
    response_model=list[AlertResponse],
    summary="List genuine monitoring and report alerts for the authenticated user",
)
def list_alerts(
    auth: tuple[User, UserSession] = Depends(get_current_session_user),
    db: Session = Depends(get_db),
):
    user, _session_row = auth
    rows = (
        db.execute(
            select(MonitoringAlert)
            .where(MonitoringAlert.user_id == user.id)
            .order_by(MonitoringAlert.created_at.desc(), MonitoringAlert.id.desc())
        )
        .scalars()
        .all()
    )
    return [_to_alert_response(row) for row in rows]


@router.patch(
    "/alerts/{alert_id}",
    response_model=AlertResponse,
    summary="Update read status of an alert owned by the authenticated user",
)
def update_alert(
    alert_id: int,
    payload: AlertUpdateRequest,
    auth: tuple[User, UserSession] = Depends(get_current_session_user),
    db: Session = Depends(get_db),
):
    user, _session_row = auth
    alert = db.execute(
        select(MonitoringAlert).where(
            MonitoringAlert.id == alert_id,
            MonitoringAlert.user_id == user.id,
        )
    ).scalar_one_or_none()
    if alert is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Alert not found.",
        )
    alert.is_read = payload.is_read
    db.commit()
    db.refresh(alert)
    return _to_alert_response(alert)


@router.post(
    "/alerts/mark-all-read",
    response_model=MessageResponse,
    summary="Mark all alerts owned by the authenticated user as read",
)
def mark_all_alerts_read(
    auth: tuple[User, UserSession] = Depends(get_current_session_user),
    db: Session = Depends(get_db),
):
    user, _session_row = auth
    db.query(MonitoringAlert).filter(
        MonitoringAlert.user_id == user.id,
        MonitoringAlert.is_read.is_(False),
    ).update({"is_read": True}, synchronize_session=False)
    db.commit()
    return MessageResponse(message="All alerts marked as read.")


@router.delete(
    "/alerts",
    response_model=MessageResponse,
    summary="Clear all alerts owned by the authenticated user",
)
def clear_alerts(
    auth: tuple[User, UserSession] = Depends(get_current_session_user),
    db: Session = Depends(get_db),
):
    user, _session_row = auth
    db.query(MonitoringAlert).filter(MonitoringAlert.user_id == user.id).delete(
        synchronize_session=False
    )
    db.commit()
    return MessageResponse(message="Alerts cleared.")
