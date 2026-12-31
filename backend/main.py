import hashlib
import json
from datetime import datetime, timezone
from io import BytesIO
from xml.sax.saxutils import escape

from fastapi import Depends, FastAPI, HTTPException, Query
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import StreamingResponse
from pydantic import BaseModel, Field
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
from sqlalchemy import text
from sqlalchemy.orm import Session

from database import Base, engine, get_db
from models import Evidence, Incident, Report, ReportEvidence, User


# Create any missing database tables (non-destructive; does not alter existing tables).
# For existing databases, run backend/migrations/001_f8_f11_additive_schema.sql after review.
Base.metadata.create_all(bind=engine)


app = FastAPI(
    title="HarmLock API",
    description="Backend API for HarmLock Cyberbullying Detection System",
    version="1.1.0",
)


# Allow React frontend to communicate with backend
app.add_middleware(
    CORSMiddleware,
    allow_origins=[
        "http://localhost:5173",
        "http://127.0.0.1:5173",
    ],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
    expose_headers=["Content-Disposition"],
)


# ---------------- CONSTANTS & HELPERS ----------------

ALLOWED_SEVERITIES = ("Severe", "Moderate", "Low", "Neither")
SEVERITY_PRIORITY = {
    "Severe": 4,
    "Moderate": 3,
    "Low": 2,
    "Neither": 1,
}
ALLOWED_REPORT_STATUSES = ("Draft", "Generated")


def _clean_opt(value: str | None) -> str | None:
    if value is None:
        return None
    cleaned = value.strip()
    return cleaned if cleaned else None


def _compute_evidence_hash(
    *,
    comment_id: str | None,
    comment_text: str,
    author_name: str | None,
    author_handle: str | None,
    comment_published_at: str | None,
    video_id: str | None,
    video_url: str,
    captured_at: datetime,
) -> str:
    canonical_payload = {
        "comment_id": comment_id,
        "comment_text": comment_text,
        "author_name": author_name,
        "author_handle": author_handle,
        "comment_published_at": comment_published_at,
        "video_id": video_id,
        "video_url": video_url,
        "captured_at": captured_at.isoformat(),
    }
    serialized = json.dumps(
        canonical_payload,
        sort_keys=True,
        ensure_ascii=False,
        separators=(",", ":"),
    ).encode("utf-8")
    return hashlib.sha256(serialized).hexdigest()


def _detect_evidence_missing_fields(evidence: Evidence) -> list[str]:
    missing: list[str] = []
    checks = [
        ("comment_id", evidence.comment_id),
        ("author_name", evidence.author_name),
        ("author_handle", evidence.author_handle),
        ("comment_published_at", evidence.comment_published_at),
        ("video_title", evidence.video_title),
        ("channel_name", evidence.channel_name),
        ("video_published_at", evidence.video_published_at),
        ("classification", evidence.classification),
        ("severity", evidence.severity),
        ("confidence_score", evidence.confidence_score),
        ("explanation", evidence.explanation),
        ("screenshot_url", evidence.screenshot_url),
    ]
    for field_name, value in checks:
        if value is None or (isinstance(value, str) and not value.strip()):
            missing.append(field_name)
    return missing


def _serialize_evidence(evidence: Evidence) -> dict:
    return {
        "evidence_id": evidence.id,
        "incident_id": evidence.incident_id,
        "user_id": evidence.user_id,
        "comment_id": evidence.comment_id,
        "comment_text": evidence.comment_text,
        "author_name": evidence.author_name,
        "author_handle": evidence.author_handle,
        "comment_published_at": evidence.comment_published_at,
        "video_id": evidence.video_id,
        "video_title": evidence.video_title,
        "channel_name": evidence.channel_name,
        "video_published_at": evidence.video_published_at,
        "video_url": evidence.video_url,
        "classification": evidence.classification,
        "severity": evidence.severity,
        "confidence_score": evidence.confidence_score,
        "explanation": evidence.explanation,
        "moderation_state": evidence.moderation_state,
        "action_timestamp": evidence.action_timestamp,
        "screenshot_url": evidence.screenshot_url,
        "source_metadata": evidence.source_metadata,
        "missing_fields": (
            evidence.missing_fields
            if evidence.missing_fields is not None
            else _detect_evidence_missing_fields(evidence)
        ),
        "captured_at": evidence.captured_at,
        "sha256_hash": evidence.sha256_hash,
        "is_demo": evidence.is_demo,
    }


def _highest_severity(evidence_records: list[Evidence]) -> str | None:
    best: str | None = None
    best_rank = 0
    for ev in evidence_records:
        if ev.severity in SEVERITY_PRIORITY and SEVERITY_PRIORITY[ev.severity] > best_rank:
            best = ev.severity
            best_rank = SEVERITY_PRIORITY[ev.severity]
    return best


def _compute_report_missing_fields(
    report: Report,
    incident: Incident | None,
    evidence_records: list[Evidence],
) -> list[str]:
    missing: list[str] = []
    if not _clean_opt(report.summary):
        missing.append("report.summary")
    if not _clean_opt(report.video_url):
        missing.append("report.video_url")
    if not _clean_opt(report.video_title):
        missing.append("report.video_title")
    if not _clean_opt(report.channel_name):
        missing.append("report.channel_name")
    if not _clean_opt(report.video_published_at):
        missing.append("report.video_published_at")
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


def _get_report_evidence_records(db: Session, report_id: int) -> list[Evidence]:
    return (
        db.query(Evidence)
        .join(ReportEvidence, ReportEvidence.evidence_id == Evidence.id)
        .filter(ReportEvidence.report_id == report_id)
        .order_by(Evidence.id.asc())
        .all()
    )


def _serialize_report(report: Report, evidence_records: list[Evidence]) -> dict:
    return {
        "report_id": report.id,
        "report_number": report.report_number,
        "user_id": report.user_id,
        "incident_id": report.incident_id,
        "title": report.title,
        "summary": report.summary or "",
        "remarks": report.remarks or "",
        "status": report.status,
        "video_id": report.video_id,
        "video_title": report.video_title,
        "video_url": report.video_url,
        "channel_name": report.channel_name,
        "video_published_at": report.video_published_at,
        "highest_severity": report.highest_severity,
        "owner_role": report.owner_role,
        "missing_fields": report.missing_fields or [],
        "pdf_export_status": report.pdf_export_status,
        "created_at": report.created_at,
        "updated_at": report.updated_at,
        "generated_at": report.generated_at,
        "evidence_count": len(evidence_records),
        "evidence": [_serialize_evidence(ev) for ev in evidence_records],
    }


def _generate_report_number(prefix: str) -> str:
    return f"{prefix}-{datetime.now(timezone.utc).strftime('%Y%m%d%H%M%S%f')}"


def _require_user(db: Session, user_id: int) -> User:
    user = db.query(User).filter(User.id == user_id).first()
    if not user:
        raise HTTPException(status_code=404, detail="User not found")
    return user


# ---------------- ROOT & HEALTH APIs ----------------

@app.get("/")
def root():
    return {
        "message": "Welcome to HarmLock Backend"
    }


@app.get("/health")
def health_check():
    return {
        "status": "ok"
    }


@app.get("/health/db")
def database_health_check(db: Session = Depends(get_db)):
    try:
        db_name = db.execute(
            text("SELECT current_database()")
        ).scalar_one()

        return {
            "status": "ok",
            "database": "connected",
            "database_name": db_name,
        }

    except Exception as exc:
        print("DATABASE HEALTH CHECK ERROR:", repr(exc))
        raise HTTPException(
            status_code=503,
            detail="Database connection failed. Check the backend terminal.",
        ) from exc


# ---------------- REQUEST SCHEMAS ----------------

class UserCreate(BaseModel):
    email: str = Field(min_length=5, max_length=255)


class IncidentCreate(BaseModel):
    user_id: int
    title: str = Field(min_length=1, max_length=255)
    description: str | None = None


class EvidenceCreate(BaseModel):
    incident_id: int
    user_id: int
    comment_id: str | None = Field(default=None, max_length=255)
    comment_text: str = Field(min_length=1)
    author_name: str | None = Field(default=None, max_length=255)
    author_handle: str | None = Field(default=None, max_length=255)
    comment_published_at: str | None = Field(default=None, max_length=100)
    video_id: str | None = Field(default=None, max_length=255)
    video_title: str | None = Field(default=None, max_length=500)
    channel_name: str | None = Field(default=None, max_length=255)
    video_published_at: str | None = Field(default=None, max_length=100)
    video_url: str = Field(min_length=1)
    classification: str | None = Field(default=None, max_length=255)
    severity: str | None = Field(default=None, max_length=50)
    confidence_score: float | None = Field(default=None, ge=0, le=100)
    explanation: str | None = None
    moderation_state: str | None = Field(default=None, max_length=100)
    action_timestamp: str | None = Field(default=None, max_length=100)
    screenshot_url: str | None = None
    source_metadata: dict | None = None
    is_demo: bool = False


class ReportCreate(BaseModel):
    user_id: int
    incident_id: int
    title: str = Field(min_length=1, max_length=255)
    summary: str = ""
    remarks: str = ""
    status: str = "Generated"
    evidence_ids: list[int] | None = None
    video_id: str | None = Field(default=None, max_length=255)
    video_title: str | None = Field(default=None, max_length=500)
    video_url: str | None = None
    channel_name: str | None = Field(default=None, max_length=255)
    video_published_at: str | None = Field(default=None, max_length=100)
    highest_severity: str | None = Field(default=None, max_length=50)
    owner_role: str | None = Field(default=None, max_length=50)


class ReportUpdate(BaseModel):
    user_id: int
    title: str | None = Field(default=None, max_length=255)
    summary: str | None = None
    remarks: str | None = None
    video_id: str | None = Field(default=None, max_length=255)
    video_title: str | None = Field(default=None, max_length=500)
    video_url: str | None = None
    channel_name: str | None = Field(default=None, max_length=255)
    video_published_at: str | None = Field(default=None, max_length=100)


# ---------------- USER API ----------------

@app.post("/users")
def create_user(data: UserCreate, db: Session = Depends(get_db)):
    clean_email = data.email.strip().lower()
    if len(clean_email) < 5 or "@" not in clean_email:
        raise HTTPException(status_code=400, detail="Valid email address is required")

    existing_user = db.query(User).filter(
        User.email == clean_email
    ).first()

    if existing_user:
        return {
            "id": existing_user.id,
            "email": existing_user.email,
        }

    user = User(email=clean_email)

    db.add(user)
    db.commit()
    db.refresh(user)

    return {
        "message": "User created successfully",
        "id": user.id,
        "email": user.email,
    }


# ---------------- INCIDENT API ----------------

@app.post("/incidents")
def create_incident(data: IncidentCreate, db: Session = Depends(get_db)):
    _require_user(db, data.user_id)

    clean_title = data.title.strip()
    if not clean_title:
        raise HTTPException(status_code=400, detail="Incident title cannot be blank")

    incident = Incident(
        user_id=data.user_id,
        title=clean_title,
        description=_clean_opt(data.description),
    )

    db.add(incident)
    db.commit()
    db.refresh(incident)

    return {
        "message": "Incident created successfully",
        "id": incident.id,
        "user_id": incident.user_id,
        "title": incident.title,
        "description": incident.description,
        "status": incident.status,
        "created_at": incident.created_at,
    }


@app.get("/incidents")
def list_incidents(
    user_id: int = Query(..., description="Owner user ID"),
    db: Session = Depends(get_db),
):
    _require_user(db, user_id)

    incidents = (
        db.query(Incident)
        .filter(Incident.user_id == user_id)
        .order_by(Incident.created_at.desc(), Incident.id.desc())
        .all()
    )

    results = []
    for inc in incidents:
        evidence_count = (
            db.query(Evidence)
            .filter(
                Evidence.incident_id == inc.id,
                Evidence.user_id == user_id,
                Evidence.is_demo.is_(False),
            )
            .count()
        )
        report_count = (
            db.query(Report)
            .filter(
                Report.incident_id == inc.id,
                Report.user_id == user_id,
            )
            .count()
        )
        results.append({
            "id": inc.id,
            "user_id": inc.user_id,
            "title": inc.title,
            "description": inc.description,
            "status": inc.status,
            "created_at": inc.created_at,
            "evidence_count": evidence_count,
            "report_count": report_count,
        })

    return {"incidents": results}


# ---------------- EVIDENCE API (F8 - IMMUTABLE) ----------------

@app.post("/evidence")
def save_evidence(data: EvidenceCreate, db: Session = Depends(get_db)):
    # Reject sample or demonstration evidence
    if data.is_demo:
        raise HTTPException(
            status_code=400,
            detail="Demo evidence cannot be saved as genuine evidence",
        )

    _require_user(db, data.user_id)

    incident = db.query(Incident).filter(
        Incident.id == data.incident_id
    ).first()

    if not incident:
        raise HTTPException(status_code=404, detail="Incident not found")

    if incident.user_id != data.user_id:
        raise HTTPException(
            status_code=403,
            detail="Incident does not belong to this user",
        )

    clean_comment_text = data.comment_text.strip()
    clean_video_url = data.video_url.strip()
    if not clean_comment_text:
        raise HTTPException(status_code=400, detail="Comment text cannot be blank")
    if not clean_video_url:
        raise HTTPException(status_code=400, detail="Source video URL cannot be blank")

    clean_severity = _clean_opt(data.severity)
    if clean_severity is not None and clean_severity not in ALLOWED_SEVERITIES:
        raise HTTPException(
            status_code=400,
            detail=f"Severity must be one of: {', '.join(ALLOWED_SEVERITIES)}",
        )

    captured_at = datetime.now(timezone.utc)
    clean_comment_id = _clean_opt(data.comment_id)
    clean_author_name = _clean_opt(data.author_name)
    clean_author_handle = _clean_opt(data.author_handle)
    clean_comment_published_at = _clean_opt(data.comment_published_at)
    clean_video_id = _clean_opt(data.video_id)

    evidence_hash = _compute_evidence_hash(
        comment_id=clean_comment_id,
        comment_text=clean_comment_text,
        author_name=clean_author_name,
        author_handle=clean_author_handle,
        comment_published_at=clean_comment_published_at,
        video_id=clean_video_id,
        video_url=clean_video_url,
        captured_at=captured_at,
    )

    evidence = Evidence(
        incident_id=data.incident_id,
        user_id=data.user_id,
        comment_id=clean_comment_id,
        comment_text=clean_comment_text,
        author_name=clean_author_name,
        author_handle=clean_author_handle,
        comment_published_at=clean_comment_published_at,
        video_id=clean_video_id,
        video_title=_clean_opt(data.video_title),
        channel_name=_clean_opt(data.channel_name),
        video_published_at=_clean_opt(data.video_published_at),
        video_url=clean_video_url,
        classification=_clean_opt(data.classification),
        severity=clean_severity,
        confidence_score=data.confidence_score,
        explanation=_clean_opt(data.explanation),
        moderation_state=_clean_opt(data.moderation_state),
        action_timestamp=_clean_opt(data.action_timestamp),
        screenshot_url=_clean_opt(data.screenshot_url),
        source_metadata=data.source_metadata,
        captured_at=captured_at,
        sha256_hash=evidence_hash,
        is_demo=False,
    )
    evidence.missing_fields = _detect_evidence_missing_fields(evidence)

    db.add(evidence)
    db.commit()
    db.refresh(evidence)

    payload = _serialize_evidence(evidence)
    payload["message"] = "Evidence saved successfully"
    return payload


@app.get("/evidence")
def list_evidence(
    user_id: int = Query(..., description="Owner user ID"),
    incident_id: int | None = Query(default=None, description="Optional incident ID filter"),
    db: Session = Depends(get_db),
):
    _require_user(db, user_id)

    query = db.query(Evidence).filter(
        Evidence.user_id == user_id,
        Evidence.is_demo.is_(False),
    )

    if incident_id is not None:
        incident = db.query(Incident).filter(Incident.id == incident_id).first()
        if not incident:
            raise HTTPException(status_code=404, detail="Incident not found")
        if incident.user_id != user_id:
            raise HTTPException(
                status_code=403,
                detail="Incident does not belong to this user",
            )
        query = query.filter(Evidence.incident_id == incident_id)

    records = query.order_by(Evidence.captured_at.desc(), Evidence.id.desc()).all()
    return {"evidence": [_serialize_evidence(ev) for ev in records]}


@app.get("/evidence/{evidence_id}")
def get_evidence(
    evidence_id: int,
    user_id: int = Query(..., description="Owner user ID"),
    db: Session = Depends(get_db),
):
    evidence = db.query(Evidence).filter(Evidence.id == evidence_id).first()
    if not evidence:
        raise HTTPException(status_code=404, detail="Evidence record not found")
    if evidence.user_id != user_id:
        raise HTTPException(
            status_code=403,
            detail="Evidence record does not belong to this user",
        )
    return _serialize_evidence(evidence)


# =====================================================
# F9, F10, F11 - CYBERCRIME REPORT MANAGEMENT
# =====================================================

# ---------------- F9: GENERATE OR SAVE DRAFT REPORT ----------------

@app.post("/reports")
def generate_report(data: ReportCreate, db: Session = Depends(get_db)):
    _require_user(db, data.user_id)

    clean_title = data.title.strip()
    if not clean_title:
        raise HTTPException(status_code=400, detail="Report title cannot be blank")

    report_status = data.status.strip()
    if report_status not in ALLOWED_REPORT_STATUSES:
        raise HTTPException(
            status_code=400,
            detail=f"Report status must be one of: {', '.join(ALLOWED_REPORT_STATUSES)}",
        )

    clean_severity = _clean_opt(data.highest_severity)
    if clean_severity is not None and clean_severity not in ALLOWED_SEVERITIES:
        raise HTTPException(
            status_code=400,
            detail=f"Severity must be one of: {', '.join(ALLOWED_SEVERITIES)}",
        )

    incident = db.query(Incident).filter(Incident.id == data.incident_id).first()
    if not incident:
        raise HTTPException(status_code=404, detail="Incident not found")
    if incident.user_id != data.user_id:
        raise HTTPException(
            status_code=403,
            detail="Incident does not belong to this user",
        )

    if data.evidence_ids is None:
        evidence_records = (
            db.query(Evidence)
            .filter(
                Evidence.incident_id == data.incident_id,
                Evidence.user_id == data.user_id,
                Evidence.is_demo.is_(False),
            )
            .order_by(Evidence.id.asc())
            .all()
        )
    else:
        if len(data.evidence_ids) == 0:
            if report_status == "Generated":
                raise HTTPException(
                    status_code=400,
                    detail="Select at least one evidence record",
                )
            evidence_records = []
        else:
            if len(set(data.evidence_ids)) != len(data.evidence_ids):
                raise HTTPException(
                    status_code=400,
                    detail="Duplicate evidence IDs are not allowed",
                )

            evidence_records = (
                db.query(Evidence)
                .filter(
                    Evidence.id.in_(data.evidence_ids),
                    Evidence.incident_id == data.incident_id,
                    Evidence.user_id == data.user_id,
                    Evidence.is_demo.is_(False),
                )
                .order_by(Evidence.id.asc())
                .all()
            )

            if len(evidence_records) != len(data.evidence_ids):
                raise HTTPException(
                    status_code=400,
                    detail="One or more evidence records are invalid",
                )

    if report_status == "Generated" and not evidence_records:
        raise HTTPException(
            status_code=400,
            detail="No genuine saved evidence available for this report",
        )

    first_ev = evidence_records[0] if evidence_records else None
    resolved_video_id = _clean_opt(data.video_id) or (first_ev.video_id if first_ev else None)
    resolved_video_title = _clean_opt(data.video_title) or (first_ev.video_title if first_ev else None)
    resolved_video_url = _clean_opt(data.video_url) or (first_ev.video_url if first_ev else None)
    resolved_channel_name = _clean_opt(data.channel_name) or (first_ev.channel_name if first_ev else None)
    resolved_video_published_at = _clean_opt(data.video_published_at) or (
        first_ev.video_published_at if first_ev else None
    )
    resolved_severity = clean_severity or _highest_severity(evidence_records)

    prefix = "HL-DRF" if report_status == "Draft" else "HL-RPT"
    now_utc = datetime.now(timezone.utc)

    report = Report(
        user_id=data.user_id,
        incident_id=data.incident_id,
        report_number=_generate_report_number(prefix),
        title=clean_title,
        summary=data.summary.strip(),
        remarks=data.remarks.strip(),
        status=report_status,
        video_id=resolved_video_id,
        video_title=resolved_video_title,
        video_url=resolved_video_url,
        channel_name=resolved_channel_name,
        video_published_at=resolved_video_published_at,
        highest_severity=resolved_severity,
        owner_role=_clean_opt(data.owner_role),
        generated_at=now_utc if report_status == "Generated" else None,
    )
    report.missing_fields = _compute_report_missing_fields(report, incident, evidence_records)

    try:
        db.add(report)
        db.flush()

        for evidence in evidence_records:
            db.add(ReportEvidence(report_id=report.id, evidence_id=evidence.id))

        db.commit()
        db.refresh(report)

    except Exception as exc:
        db.rollback()
        print("REPORT CREATE ERROR:", repr(exc))
        raise HTTPException(
            status_code=500,
            detail="Could not generate report",
        ) from exc

    payload = _serialize_report(report, evidence_records)
    payload["message"] = (
        "Draft report saved successfully"
        if report_status == "Draft"
        else "Report generated successfully"
    )
    return payload


# ---------------- F10: LIST, VIEW, EDIT, FINALIZE & DELETE REPORTS ----------------

@app.get("/reports")
def list_reports(
    user_id: int = Query(..., description="Owner user ID"),
    status: str | None = Query(default=None, description="Optional filter: Draft or Generated"),
    db: Session = Depends(get_db),
):
    _require_user(db, user_id)

    query = db.query(Report).filter(Report.user_id == user_id)
    if status is not None:
        clean_status = status.strip()
        if clean_status not in ALLOWED_REPORT_STATUSES:
            raise HTTPException(
                status_code=400,
                detail=f"Status filter must be one of: {', '.join(ALLOWED_REPORT_STATUSES)}",
            )
        query = query.filter(Report.status == clean_status)

    reports = query.order_by(Report.created_at.desc(), Report.id.desc()).all()
    return {
        "reports": [
            _serialize_report(rep, _get_report_evidence_records(db, rep.id))
            for rep in reports
        ]
    }


@app.get("/reports/{report_id}")
def get_report(
    report_id: int,
    user_id: int = Query(..., description="Owner user ID"),
    db: Session = Depends(get_db),
):
    report = db.query(Report).filter(Report.id == report_id).first()
    if not report:
        raise HTTPException(status_code=404, detail="Report not found")
    if report.user_id != user_id:
        raise HTTPException(
            status_code=403,
            detail="Report does not belong to this user",
        )

    evidence_records = _get_report_evidence_records(db, report_id)
    return _serialize_report(report, evidence_records)


def _apply_report_update(report_id: int, data: ReportUpdate, db: Session) -> dict:
    report = db.query(Report).filter(Report.id == report_id).first()
    if not report:
        raise HTTPException(status_code=404, detail="Report not found")
    if report.user_id != data.user_id:
        raise HTTPException(
            status_code=403,
            detail="Report does not belong to this user",
        )

    changes = data.model_dump(exclude_unset=True)
    changes.pop("user_id", None)

    if not changes:
        raise HTTPException(status_code=400, detail="No changes provided")

    if "title" in changes:
        if changes["title"] is None or not changes["title"].strip():
            raise HTTPException(status_code=400, detail="Report title cannot be blank")
        report.title = changes["title"].strip()

    if "summary" in changes and changes["summary"] is not None:
        report.summary = changes["summary"].strip()

    if "remarks" in changes and changes["remarks"] is not None:
        report.remarks = changes["remarks"].strip()

    for opt_field in (
        "video_id",
        "video_title",
        "video_url",
        "channel_name",
        "video_published_at",
    ):
        if opt_field in changes:
            setattr(report, opt_field, _clean_opt(changes[opt_field]))

    # Linked evidence rows and their SHA-256 hashes are strictly never modified.
    incident = db.query(Incident).filter(Incident.id == report.incident_id).first()
    evidence_records = _get_report_evidence_records(db, report_id)
    report.missing_fields = _compute_report_missing_fields(report, incident, evidence_records)
    report.updated_at = datetime.now(timezone.utc)

    db.commit()
    db.refresh(report)

    payload = _serialize_report(report, evidence_records)
    payload["message"] = "Report updated successfully"
    return payload


@app.put("/reports/{report_id}")
def update_report(
    report_id: int,
    data: ReportUpdate,
    db: Session = Depends(get_db),
):
    return _apply_report_update(report_id, data, db)


@app.patch("/reports/{report_id}")
def patch_report(
    report_id: int,
    data: ReportUpdate,
    db: Session = Depends(get_db),
):
    return _apply_report_update(report_id, data, db)


@app.post("/reports/{report_id}/finalize")
def finalize_report(
    report_id: int,
    user_id: int = Query(..., description="Owner user ID"),
    db: Session = Depends(get_db),
):
    report = db.query(Report).filter(Report.id == report_id).first()
    if not report:
        raise HTTPException(status_code=404, detail="Report not found")
    if report.user_id != user_id:
        raise HTTPException(
            status_code=403,
            detail="Report does not belong to this user",
        )
    if report.status == "Generated":
        raise HTTPException(
            status_code=409,
            detail="Report is already finalized",
        )

    evidence_records = _get_report_evidence_records(db, report_id)
    if not evidence_records:
        raise HTTPException(
            status_code=400,
            detail="Attach at least one genuine evidence record before finalizing",
        )

    incident = db.query(Incident).filter(Incident.id == report.incident_id).first()
    now_utc = datetime.now(timezone.utc)

    if report.report_number.startswith("HL-DRF-"):
        report.report_number = _generate_report_number("HL-RPT")
    report.status = "Generated"
    report.generated_at = now_utc
    report.updated_at = now_utc
    report.highest_severity = report.highest_severity or _highest_severity(evidence_records)
    report.missing_fields = _compute_report_missing_fields(report, incident, evidence_records)

    db.commit()
    db.refresh(report)

    payload = _serialize_report(report, evidence_records)
    payload["message"] = "Report finalized successfully"
    return payload


@app.delete("/reports/{report_id}")
def delete_draft_report(
    report_id: int,
    user_id: int = Query(..., description="Owner user ID"),
    db: Session = Depends(get_db),
):
    report = db.query(Report).filter(Report.id == report_id).first()
    if not report:
        raise HTTPException(status_code=404, detail="Report not found")
    if report.user_id != user_id:
        raise HTTPException(
            status_code=403,
            detail="Report does not belong to this user",
        )
    if report.status != "Draft":
        raise HTTPException(
            status_code=409,
            detail="Only draft reports can be deleted. Generated reports are preserved.",
        )

    # Remove only link rows and the draft report; immutable evidence rows remain intact.
    try:
        db.query(ReportEvidence).filter(
            ReportEvidence.report_id == report_id
        ).delete(synchronize_session=False)
        db.delete(report)
        db.commit()
    except Exception as exc:
        db.rollback()
        print("REPORT DELETE ERROR:", repr(exc))
        raise HTTPException(
            status_code=500,
            detail="Could not delete draft report",
        ) from exc

    return {
        "message": "Draft report deleted successfully",
        "report_id": report_id,
    }


# ---------------- F11: DOWNLOAD REPORT AS PDF ----------------

def _report_value(value, fallback="Not available"):
    """Return a safe display value without inventing missing information."""
    if value is None or str(value).strip() == "":
        return fallback
    return str(value)


def _format_dt(value: datetime | None, fallback="Not available") -> str:
    if value is None:
        return fallback
    if value.tzinfo is None:
        return value.strftime("%d %b %Y, %H:%M:%S UTC")
    return value.astimezone(timezone.utc).strftime("%d %b %Y, %H:%M:%S UTC")


def _report_paragraph(value, style, fallback="Not available"):
    safe_value = escape(_report_value(value, fallback))
    safe_value = safe_value.replace("\n", "<br/>")
    return Paragraph(safe_value, style)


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


@app.get("/reports/{report_id}/pdf")
def download_report_pdf(
    report_id: int,
    user_id: int = Query(..., description="Owner user ID"),
    db: Session = Depends(get_db),
):
    report = db.query(Report).filter(Report.id == report_id).first()
    if not report:
        raise HTTPException(status_code=404, detail="Report not found")
    if report.user_id != user_id:
        raise HTTPException(
            status_code=403,
            detail="Report does not belong to this user",
        )

    incident = db.query(Incident).filter(Incident.id == report.incident_id).first()
    user = db.query(User).filter(User.id == report.user_id).first()
    evidence_records = _get_report_evidence_records(db, report_id)
    missing_fields = report.missing_fields or _compute_report_missing_fields(
        report, incident, evidence_records
    )

    buffer = BytesIO()

    # A4 usable width: 210 mm - 36 mm margins = 174 mm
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
        name="ReportMainTitle",
        parent=styles["Title"],
        fontName="Helvetica-Bold",
        fontSize=20,
        leading=24,
        textColor=navy,
        alignment=TA_LEFT,
        spaceAfter=2,
    ))
    styles.add(ParagraphStyle(
        name="ReportSubtitle",
        parent=styles["Normal"],
        fontName="Helvetica",
        fontSize=9,
        leading=12,
        textColor=muted,
        spaceAfter=7,
    ))
    styles.add(ParagraphStyle(
        name="SectionHeadingCustom",
        parent=styles["Heading2"],
        fontName="Helvetica-Bold",
        fontSize=10.5,
        leading=13.5,
        textColor=navy,
        spaceBefore=2,
        spaceAfter=4,
    ))
    styles.add(ParagraphStyle(
        name="ReportBodyCustom",
        parent=styles["BodyText"],
        fontName="Helvetica",
        fontSize=8.2,
        leading=10.8,
        textColor=text_color,
        spaceAfter=1,
        splitLongWords=1,
    ))
    styles.add(ParagraphStyle(
        name="ReportSmallCustom",
        parent=styles["BodyText"],
        fontName="Helvetica",
        fontSize=7.2,
        leading=9.5,
        textColor=muted,
        splitLongWords=1,
    ))
    styles.add(ParagraphStyle(
        name="ReportLabelCustom",
        parent=styles["BodyText"],
        fontName="Helvetica-Bold",
        fontSize=8,
        leading=10,
        textColor=navy,
    ))
    styles.add(ParagraphStyle(
        name="ReportEvidenceCustom",
        parent=styles["BodyText"],
        fontName="Helvetica",
        fontSize=7.5,
        leading=9.5,
        textColor=text_color,
        splitLongWords=1,
    ))
    styles.add(ParagraphStyle(
        name="ReportCenterCustom",
        parent=styles["BodyText"],
        fontName="Helvetica",
        fontSize=8,
        leading=10,
        textColor=text_color,
        alignment=TA_CENTER,
    ))

    body = styles["ReportBodyCustom"]
    label = styles["ReportLabelCustom"]
    evidence_style = styles["ReportEvidenceCustom"]

    def cell_label(value):
        return Paragraph(escape(str(value)), label)

    def cell_value(value, fallback="Not available"):
        return _report_paragraph(value, body, fallback)

    def section(title):
        return Paragraph(escape(title), styles["SectionHeadingCustom"])

    def make_panel(rows, widths, header=None, background=colors.white, header_bg=pale_purple):
        table_data = []
        if header:
            table_data.append(
                [Paragraph(escape(header), styles["SectionHeadingCustom"])]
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

    # Report title and metadata
    story.append(Paragraph("Cybercrime Complaint Report", styles["ReportMainTitle"]))
    story.append(Paragraph(
        "System-generated report for human review — verify all details before manual submission to authorities.",
        styles["ReportSubtitle"],
    ))

    timestamp_label = "Generated" if report.generated_at else "Created"
    timestamp_value = _format_dt(report.generated_at or report.created_at)

    metadata = Table(
        [[
            Paragraph(
                f"<b>Report ID:</b> {escape(_report_value(report.report_number))}",
                body,
            ),
            Paragraph(
                f"<b>{timestamp_label}:</b> {escape(timestamp_value)}",
                body,
            ),
            Paragraph(
                f"<b>Status:</b> {escape(_report_value(report.status, 'Draft'))}",
                body,
            ),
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

    # Report and complainant information
    report_info = [
        [cell_label("Platform"), cell_value("YouTube (source platform)")],
        [cell_label("Channel"), cell_value(report.channel_name)],
        [cell_label("Video Published"), cell_value(report.video_published_at)],
    ]
    complainant_info = [
        [cell_label("Email Address"), cell_value(user.email if user else None)],
        [cell_label("Workspace Role"), cell_value(report.owner_role)],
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

    # Incident details
    incident_rows = [
        [cell_label("Report Title"), cell_value(report.title)],
        [cell_label("Incident Title"), cell_value(incident.title if incident else None)],
        [cell_label("Related Video"), cell_value(report.video_title)],
        [cell_label("Original URL"), cell_value(report.video_url)],
        [cell_label("Incident Summary"), cell_value(report.summary or (incident.description if incident else None))],
        [cell_label("User Remarks"), cell_value(report.remarks, "None provided")],
    ]
    story.append(make_panel(incident_rows, [40 * mm, 134 * mm], "Incident Details"))
    story.append(Spacer(1, 9))

    # AI analysis summary (honest values from saved evidence only)
    ai_classifications = sorted({
        ev.classification for ev in evidence_records if _clean_opt(ev.classification)
    })
    ai_explanations = [
        f"Evidence {idx}: {ev.explanation}"
        for idx, ev in enumerate(evidence_records, start=1)
        if _clean_opt(ev.explanation)
    ]
    ai_confidences = [
        f"Evidence {idx}: {ev.confidence_score:.1f}%"
        for idx, ev in enumerate(evidence_records, start=1)
        if ev.confidence_score is not None
    ]
    ai_rows = [
        [cell_label("Highest Severity"), cell_value(report.highest_severity or _highest_severity(evidence_records))],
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

    # Evidence table (multi-page safe with repeatRows=1)
    story.append(section(f"Cyberbullying Evidence ({len(evidence_records)})"))
    evidence_rows = [[
        Paragraph("<b>#</b>", styles["ReportCenterCustom"]),
        Paragraph("<b>Preserved Comment / Author</b>", styles["ReportCenterCustom"]),
        Paragraph("<b>Comment / Capture Time</b>", styles["ReportCenterCustom"]),
        Paragraph("<b>Severity / Screenshot</b>", styles["ReportCenterCustom"]),
    ]]

    for index, evidence in enumerate(evidence_records, start=1):
        author_display = " ".join(
            part for part in [
                _clean_opt(evidence.author_name),
                f"({evidence.author_handle})" if _clean_opt(evidence.author_handle) else None,
            ]
            if part
        ) or "Author not available"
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
            f"<b>Severity:</b> {escape(_report_value(evidence.severity))}<br/>"
            f"<b>Screenshot:</b> {escape(_report_value(evidence.screenshot_url, 'Not attached'))}"
        )
        evidence_rows.append([
            Paragraph(str(index), styles["ReportCenterCustom"]),
            Paragraph(comment_and_author, evidence_style),
            Paragraph(time_cell, evidence_style),
            Paragraph(meta_cell, evidence_style),
        ])

    if not evidence_records:
        evidence_rows.append([
            Paragraph("—", styles["ReportCenterCustom"]),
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

    # Explicit missing-fields notice (never fabricate missing source data)
    if missing_fields:
        missing_rows = [[
            cell_value(
                "The following fields were unavailable in the saved records and were intentionally left unfabricated: "
                + ", ".join(missing_fields)
            )
        ]]
        story.append(
            make_panel(
                missing_rows,
                [174 * mm],
                "Missing Source Information Notice",
                background=pale_amber,
                header_bg=pale_amber,
            )
        )
        story.append(Spacer(1, 9))

    # Attachments & Verification (full width so long URLs and SHA-256 hashes read clearly)
    attachment_rows = []
    for index, evidence in enumerate(evidence_records, start=1):
        attachment_rows.append([
            cell_label(f"Evidence {index} — URL"),
            cell_value(evidence.video_url),
        ])
        attachment_rows.append([
            cell_label(f"Evidence {index} — SHA-256"),
            cell_value(evidence.sha256_hash),
        ])

    if not attachment_rows:
        attachment_rows = [
            [cell_label("Original URL"), cell_value(None)],
            [cell_label("SHA-256 Hash"), cell_value(None)],
        ]

    attachments_panel = make_panel(
        attachment_rows,
        [38 * mm, 136 * mm],
        "Evidence Source & SHA-256 Integrity Verification",
    )

    declaration_content = [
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
    ]
    declaration_panel = make_panel(
        declaration_content,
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
            styles["ReportSmallCustom"],
        ),
    ]))

    try:
        document.build(
            story,
            onFirstPage=_draw_report_page,
            onLaterPages=_draw_report_page,
        )
    except Exception as exc:
        print("PDF GENERATION ERROR:", repr(exc))
        try:
            report.pdf_export_status = "Failed"
            db.commit()
        except Exception:
            db.rollback()
        raise HTTPException(
            status_code=500,
            detail="PDF export failed. The report draft remains saved.",
        ) from exc

    try:
        report.pdf_export_status = "Exported"
        db.commit()
    except Exception:
        db.rollback()

    buffer.seek(0)
    safe_report_number = "".join(
        ch if ch.isalnum() or ch in ("-", "_") else "_"
        for ch in report.report_number
    )
    filename = f"HarmLock_Report_{safe_report_number}.pdf"

    return StreamingResponse(
        buffer,
        media_type="application/pdf",
        headers={
            "Content-Disposition": f'attachment; filename="{filename}"',
        },
    )
