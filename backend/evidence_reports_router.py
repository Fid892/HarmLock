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


def _to_evidence_response(item: Evidence) -> EvidenceResponse:
    return EvidenceResponse(
        id=item.id,
        incident_id=item.incident_id,
        video_id=item.video_id,
        video_title=item.video_title,
        channel_id=item.channel_id,
        channel_name=item.channel_name,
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
    first_with_video = next((e for e in evidence_records if e.video_id or e.video_title or e.video_url), None)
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
        video_id=first_with_video.video_id if first_with_video else None,
        video_title=first_with_video.video_title if first_with_video else None,
        channel_name=first_with_video.channel_name if first_with_video else None,
        video_url=first_with_video.video_url if first_with_video else None,
        highest_severity=highest_severity,
        severity_counts=severity_counts,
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

    duplicate = db.execute(
        select(Evidence.id).where(
            Evidence.user_id == user.id,
            Evidence.incident_id == incident.id,
            Evidence.comment_id == payload.comment_id,
        )
    ).scalar_one_or_none()
    if duplicate is not None:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="This comment has already been saved as evidence for this incident.",
        )

    evidence_hash = hashlib.sha256(payload.comment_text.encode("utf-8")).hexdigest()
    evidence = Evidence(
        incident_id=incident.id,
        user_id=user.id,
        video_id=payload.video_id.strip() if payload.video_id else None,
        video_title=payload.video_title.strip() if payload.video_title else None,
        channel_id=payload.channel_id.strip() if payload.channel_id else None,
        channel_name=payload.channel_name.strip() if payload.channel_name else None,
        comment_id=payload.comment_id,
        comment_text=payload.comment_text,
        author_name=payload.author_name.strip() if payload.author_name else None,
        author_handle=payload.author_handle,
        video_url=payload.video_url,
        comment_url=payload.comment_url,
        comment_published_at=(
            payload.comment_published_at.strip() if payload.comment_published_at else None
        ),
        ml_severity=payload.ml_severity,
        ml_confidence=payload.ml_confidence,
        classification=payload.classification.strip() if payload.classification else None,
        explanation=payload.explanation.strip() if payload.explanation else None,
        captured_at=datetime.now(timezone.utc),
        sha256_hash=evidence_hash,
        is_demo=False,
    )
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

    # Resolve or create the authenticated user's incident for this video.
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
        to_insert.append(
            Evidence(
                incident_id=incident.id,
                user_id=user.id,
                video_id=payload.video_id,
                video_title=payload.video_title,
                channel_id=payload.channel_id.strip() if payload.channel_id else None,
                channel_name=payload.channel_name.strip() if payload.channel_name else None,
                comment_id=cid,
                comment_text=item.comment_text,
                author_name=item.author_name.strip() if item.author_name else None,
                author_handle=item.author_handle.strip() if item.author_handle else None,
                video_url=payload.video_url,
                comment_url=item.comment_url,
                comment_published_at=(
                    item.published_at.strip() if item.published_at else None
                ),
                ml_severity=sev,
                ml_confidence=item.ml_confidence,
                classification=item.classification.strip() if item.classification else None,
                explanation=item.explanation.strip() if item.explanation else None,
                captured_at=capture_time,
                sha256_hash=evidence_hash,
                is_demo=False,
            )
        )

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
    stmt = select(Evidence).where(Evidence.user_id == user.id)
    if incident_id is not None:
        _get_owned_incident(db, incident_id, user.id)
        stmt = stmt.where(Evidence.incident_id == incident_id)

    records = list(db.execute(stmt).scalars().all())
    records.sort(key=lambda item: (_parse_sort_timestamp(item), item.id))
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

        if payload.status == "Generated":
            rep_highest, _rep_counts = _compute_severity_metadata(evidence_records)
            db.add(
                MonitoringAlert(
                    user_id=user.id,
                    incident_id=incident.id,
                    title=f"Report {report_number} generated"[:255],
                    description=f"\"{payload.title}\" is ready to view or export as PDF.",
                    category="report-status",
                    severity=rep_highest or "Low",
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
    highest_severity, severity_counts = _compute_severity_metadata(evidence_records)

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
    story.append(Spacer(1, 10))

    story.append(
        Paragraph(f"<b>Report Number:</b> {escape(report.report_number)}", styles["Normal"])
    )
    story.append(Paragraph(f"<b>Report Title:</b> {escape(report.title)}", styles["Normal"]))
    story.append(
        Paragraph(f"<b>Report Status:</b> {escape(report.status or 'Draft')}", styles["Normal"])
    )
    story.append(
        Paragraph(
            f"<b>Created:</b> {escape(str(ensure_utc(report.created_at)))}",
            styles["Normal"],
        )
    )
    if highest_severity:
        breakdown = ", ".join(
            f"{label}: {severity_counts[label]}"
            for label in ("Severe", "Moderate", "Low", "Neither")
            if severity_counts.get(label, 0) > 0
        )
        story.append(
            Paragraph(
                f"<b>Highest ML Severity:</b> {escape(highest_severity)} ({escape(breakdown)})",
                styles["Normal"],
            )
        )
    story.append(Spacer(1, 12))

    story.append(Paragraph("Incident &amp; Video Details", styles["Heading2"]))
    story.append(Paragraph(f"<b>Incident:</b> {escape(incident.title)}", styles["Normal"]))
    if incident.description:
        story.append(
            Paragraph(f"<b>Description:</b> {escape(incident.description)}", styles["Normal"])
        )

    first_vid = next(
        (e for e in evidence_records if e.video_id or e.video_title or e.channel_name), None
    )
    if first_vid is not None:
        if first_vid.video_title:
            story.append(
                Paragraph(f"<b>Video Title:</b> {escape(first_vid.video_title)}", styles["Normal"])
            )
        if first_vid.video_id:
            story.append(
                Paragraph(f"<b>Video ID:</b> {escape(first_vid.video_id)}", styles["Normal"])
            )
        if first_vid.channel_name or first_vid.channel_id:
            ch_text = first_vid.channel_name or "Unknown channel"
            if first_vid.channel_id:
                ch_text += f" ({first_vid.channel_id})"
            story.append(Paragraph(f"<b>Channel:</b> {escape(ch_text)}", styles["Normal"]))
        if first_vid.video_url:
            story.append(
                Paragraph(f"<b>Video URL:</b> {escape(first_vid.video_url)}", styles["Normal"])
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

    story.append(
        Paragraph("Preserved Digital Evidence Timeline (Chronological)", styles["Heading2"])
    )
    if not evidence_records:
        story.append(Paragraph("No evidence records attached.", styles["Normal"]))
    else:
        for index, evidence in enumerate(evidence_records, start=1):
            story.append(Paragraph(f"<b>Evidence #{index}</b>", styles["Heading3"]))
            author_display = (
                evidence.author_name
                if evidence.author_name and evidence.author_name == evidence.author_handle
                else (
                    f"{evidence.author_name} ({evidence.author_handle})"
                    if evidence.author_name and evidence.author_handle
                    else (evidence.author_name or evidence.author_handle or "N/A")
                )
            )
            details = [
                ["Comment ID", evidence.comment_id or "N/A"],
                ["Author", author_display],
                ["Published At", evidence.comment_published_at or "Not available"],
                ["Captured At", str(ensure_utc(evidence.captured_at))],
                ["ML Severity", evidence.ml_severity or "Not classified"],
                [
                    "ML Confidence",
                    (
                        f"{evidence.ml_confidence * 100:.1f}%"
                        if evidence.ml_confidence is not None
                        else "Not available"
                    ),
                ],
                ["Video URL", evidence.comment_url or evidence.video_url],
                ["Original Comment", evidence.comment_text],
                ["SHA-256 Hash", evidence.sha256_hash],
            ]
            if evidence.classification:
                details.insert(6, ["Classification", evidence.classification])
            if evidence.explanation:
                details.insert(7, ["Explanation", evidence.explanation])

            table = Table(
                [
                    [
                        Paragraph(escape(str(row[0])), styles["Normal"]),
                        Paragraph(escape(str(row[1])), styles["Normal"]),
                    ]
                    for row in details
                ],
                colWidths=[38 * mm, 122 * mm],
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

    story.append(Spacer(1, 16))
    story.append(
        Paragraph(
            "Generated by HarmLock. ML severity classifications are advisory automated "
            "indicators only. This is a system-generated incident report for review; "
            "it is not an official finding by a law-enforcement authority.",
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
