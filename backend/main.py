from io import BytesIO
from fastapi.responses import StreamingResponse
from xml.sax.saxutils import escape

from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import getSampleStyleSheet
from reportlab.lib.units import mm
from reportlab.platypus import (
    SimpleDocTemplate,
    Paragraph,
    Spacer,
    Table,
    TableStyle
)

import hashlib
from datetime import datetime, timezone

from fastapi import Depends, FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel, Field
from sqlalchemy import text
from sqlalchemy.orm import Session

from database import Base, engine, get_db
from models import User, Incident, Evidence, Report, ReportEvidence


# Create database tables
Base.metadata.create_all(bind=engine)


app = FastAPI(
    title="HarmLock API",
    description="Backend API for HarmLock Cyberbullying Detection System",
    version="1.0.0"
)


# Allow React frontend to communicate with backend
app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:5173"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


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
            "database_name": db_name
        }

    except Exception as exc:
        print("DATABASE HEALTH CHECK ERROR:", repr(exc))
        raise HTTPException(
            status_code=503,
            detail="Database connection failed. Check the backend terminal."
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
    comment_id: str = Field(min_length=1, max_length=255)
    comment_text: str = Field(min_length=1)
    author_handle: str = Field(min_length=1, max_length=255)
    video_url: str = Field(min_length=1)
    is_demo: bool = False


# ---------------- USER API ----------------

@app.post("/users")
def create_user(data: UserCreate, db: Session = Depends(get_db)):

    existing_user = db.query(User).filter(
        User.email == data.email
    ).first()

    if existing_user:
        return {
            "id": existing_user.id,
            "email": existing_user.email
        }

    user = User(email=data.email)

    db.add(user)
    db.commit()
    db.refresh(user)

    return {
        "message": "User created successfully",
        "id": user.id,
        "email": user.email
    }


# ---------------- INCIDENT API ----------------

@app.post("/incidents")
def create_incident(data: IncidentCreate, db: Session = Depends(get_db)):

    user = db.query(User).filter(
        User.id == data.user_id
    ).first()

    if not user:
        raise HTTPException(
            status_code=404,
            detail="User not found"
        )

    incident = Incident(
        user_id=data.user_id,
        title=data.title,
        description=data.description
    )

    db.add(incident)
    db.commit()
    db.refresh(incident)

    return {
        "message": "Incident created successfully",
        "id": incident.id,
        "title": incident.title
    }


# ---------------- EVIDENCE API (F8) ----------------

@app.post("/evidence")
def save_evidence(data: EvidenceCreate, db: Session = Depends(get_db)):

    # Reject sample or demonstration evidence
    if data.is_demo:
        raise HTTPException(
            status_code=400,
            detail="Demo evidence cannot be saved as genuine evidence"
        )

    # Validate user
    user = db.query(User).filter(
        User.id == data.user_id
    ).first()

    if not user:
        raise HTTPException(
            status_code=404,
            detail="User not found"
        )

    # Validate incident
    incident = db.query(Incident).filter(
        Incident.id == data.incident_id
    ).first()

    if not incident:
        raise HTTPException(
            status_code=404,
            detail="Incident not found"
        )

    if incident.user_id != data.user_id:
        raise HTTPException(
            status_code=403,
            detail="Incident does not belong to this user"
        )

    # Generate SHA-256 hash of original comment text
    original_text = data.comment_text.encode("utf-8")
    evidence_hash = hashlib.sha256(original_text).hexdigest()

    # Create evidence record
    evidence = Evidence(
        incident_id=data.incident_id,
        user_id=data.user_id,
        comment_id=data.comment_id,
        comment_text=data.comment_text,
        author_handle=data.author_handle,
        video_url=data.video_url,
        captured_at=datetime.now(timezone.utc),
        sha256_hash=evidence_hash,
        is_demo=False
    )

    db.add(evidence)
    db.commit()
    db.refresh(evidence)

    return {
        "message": "Evidence saved successfully",
        "evidence_id": evidence.id,
        "sha256_hash": evidence.sha256_hash,
        "captured_at": evidence.captured_at
    }


# =====================================================
# F9, F10, F11 - CYBERCRIME REPORT MANAGEMENT
# =====================================================

class ReportCreate(BaseModel):
    user_id: int
    incident_id: int
    title: str
    summary: str = ""
    remarks: str = ""
    evidence_ids: list[int] | None = None


class ReportUpdate(BaseModel):
    title: str | None = None
    summary: str | None = None
    remarks: str | None = None


# ---------------- F9: GENERATE REPORT ----------------

@app.post("/reports")
def generate_report(data: ReportCreate, db: Session = Depends(get_db)):

    user = db.query(User).filter(
        User.id == data.user_id
    ).first()

    if not user:
        raise HTTPException(status_code=404, detail="User not found")

    incident = db.query(Incident).filter(
        Incident.id == data.incident_id,
        Incident.user_id == data.user_id
    ).first()

    if not incident:
        raise HTTPException(
            status_code=404,
            detail="Incident not found for this user"
        )

    if data.evidence_ids is None:
        evidence_records = db.query(Evidence).filter(
            Evidence.incident_id == data.incident_id,
            Evidence.user_id == data.user_id,
            Evidence.is_demo.is_(False)
        ).all()
    else:
        if not data.evidence_ids:
            raise HTTPException(
                status_code=400,
                detail="Select at least one evidence record"
            )

        if len(set(data.evidence_ids)) != len(data.evidence_ids):
            raise HTTPException(
                status_code=400,
                detail="Duplicate evidence IDs are not allowed"
            )

        evidence_records = db.query(Evidence).filter(
            Evidence.id.in_(data.evidence_ids),
            Evidence.incident_id == data.incident_id,
            Evidence.user_id == data.user_id,
            Evidence.is_demo.is_(False)
        ).all()

        if len(evidence_records) != len(data.evidence_ids):
            raise HTTPException(
                status_code=400,
                detail="One or more evidence records are invalid"
            )

    if not evidence_records:
        raise HTTPException(
            status_code=400,
            detail="No genuine saved evidence available for this report"
        )

    report_number = (
        "HL-" + datetime.now(timezone.utc).strftime("%Y%m%d%H%M%S%f")
    )

    report = Report(
        user_id=data.user_id,
        incident_id=data.incident_id,
        report_number=report_number,
        title=data.title,
        summary=data.summary,
        remarks=data.remarks,
        status="Generated"
    )

    try:
        db.add(report)
        db.flush()

        for evidence in evidence_records:
            link = ReportEvidence(
                report_id=report.id,
                evidence_id=evidence.id
            )
            db.add(link)

        db.commit()
        db.refresh(report)

    except Exception:
        db.rollback()
        raise HTTPException(
            status_code=500,
            detail="Could not generate report"
        )

    return {
        "message": "Report generated successfully",
        "report_id": report.id,
        "report_number": report.report_number,
        "title": report.title,
        "status": report.status,
        "evidence_count": len(evidence_records)
    }


# ---------------- F10: VIEW REPORT ----------------

@app.get("/reports/{report_id}")
def get_report(report_id: int, db: Session = Depends(get_db)):

    report = db.query(Report).filter(
        Report.id == report_id
    ).first()

    if not report:
        raise HTTPException(
            status_code=404,
            detail="Report not found"
        )

    links = db.query(ReportEvidence).filter(
        ReportEvidence.report_id == report_id
    ).all()

    evidence_details = []

    for link in links:
        evidence = db.query(Evidence).filter(
            Evidence.id == link.evidence_id
        ).first()

        if evidence:
            evidence_details.append({
                "evidence_id": evidence.id,
                "comment_id": evidence.comment_id,
                "comment_text": evidence.comment_text,
                "author_handle": evidence.author_handle,
                "video_url": evidence.video_url,
                "captured_at": evidence.captured_at,
                "sha256_hash": evidence.sha256_hash
            })

    return {
        "report_id": report.id,
        "report_number": report.report_number,
        "user_id": report.user_id,
        "incident_id": report.incident_id,
        "title": report.title,
        "summary": report.summary,
        "remarks": report.remarks,
        "status": report.status,
        "created_at": report.created_at,
        "updated_at": report.updated_at,
        "evidence": evidence_details
    }


# ---------------- F10: EDIT REPORT ----------------

@app.put("/reports/{report_id}")
def update_report(
    report_id: int,
    data: ReportUpdate,
    db: Session = Depends(get_db)
):

    report = db.query(Report).filter(
        Report.id == report_id
    ).first()

    if not report:
        raise HTTPException(
            status_code=404,
            detail="Report not found"
        )

    changes = data.model_dump(exclude_unset=True)

    if not changes:
        raise HTTPException(
            status_code=400,
            detail="No changes provided"
        )

    for field, value in changes.items():
        if value is not None:
            setattr(report, field, value)

    db.commit()
    db.refresh(report)

    return {
        "message": "Report updated successfully",
        "report_id": report.id,
        "title": report.title,
        "summary": report.summary,
        "remarks": report.remarks,
        "status": report.status
    }


# ---------------- F11: DOWNLOAD REPORT AS PDF ----------------

@app.get("/reports/{report_id}/pdf")
def download_report_pdf(
    report_id: int,
    db: Session = Depends(get_db)
):

    report = db.query(Report).filter(
        Report.id == report_id
    ).first()

    if not report:
        raise HTTPException(
            status_code=404,
            detail="Report not found"
        )

    incident = db.query(Incident).filter(
        Incident.id == report.incident_id
    ).first()

    links = db.query(ReportEvidence).filter(
        ReportEvidence.report_id == report_id
    ).all()

    evidence_records = []

    for link in links:
        evidence = db.query(Evidence).filter(
            Evidence.id == link.evidence_id
        ).first()

        if evidence:
            evidence_records.append(evidence)

    buffer = BytesIO()

    document = SimpleDocTemplate(
        buffer,
        pagesize=A4,
        rightMargin=20 * mm,
        leftMargin=20 * mm,
        topMargin=20 * mm,
        bottomMargin=20 * mm
    )

    styles = getSampleStyleSheet()
    story = []

    story.append(
        Paragraph("HARMLOCK - CYBERCRIME REPORT", styles["Title"])
    )
    story.append(Spacer(1, 12))

    story.append(
        Paragraph(
            f"<b>Report Number:</b> {escape(report.report_number)}",
            styles["Normal"]
        )
    )

    story.append(
        Paragraph(
            f"<b>Report Status:</b> {escape(report.status or 'Draft')}",
            styles["Normal"]
        )
    )

    story.append(
        Paragraph(
            f"<b>Created:</b> {report.created_at or 'N/A'}",
            styles["Normal"]
        )
    )

    story.append(Spacer(1, 12))

    story.append(Paragraph("Incident Details", styles["Heading2"]))

    story.append(
        Paragraph(
            f"<b>Incident:</b> {escape(incident.title if incident else 'N/A')}",
            styles["Normal"]
        )
    )

    if incident and incident.description:
        story.append(
            Paragraph(
                f"<b>Description:</b> {escape(incident.description)}",
                styles["Normal"]
            )
        )

    story.append(Spacer(1, 12))

    story.append(Paragraph("Report Summary", styles["Heading2"]))
    story.append(
        Paragraph(
            escape(report.summary or "No summary provided."),
            styles["Normal"]
        )
    )

    story.append(Spacer(1, 12))

    story.append(Paragraph("User Remarks", styles["Heading2"]))
    story.append(
        Paragraph(
            escape(report.remarks or "No remarks provided."),
            styles["Normal"]
        )
    )

    story.append(Spacer(1, 12))

    story.append(
        Paragraph("Saved Digital Evidence", styles["Heading2"])
    )

    for index, evidence in enumerate(evidence_records, start=1):

        story.append(
            Paragraph(
                f"<b>Evidence {index}</b>",
                styles["Heading3"]
            )
        )

        details = [
            ["Comment ID", evidence.comment_id or "N/A"],
            ["Author", evidence.author_handle or "N/A"],
            ["Comment", evidence.comment_text],
            ["Video URL", evidence.video_url],
            ["Captured At", str(evidence.captured_at)],
            ["SHA-256", evidence.sha256_hash]
        ]

        table = Table(
            [
                [
                    Paragraph(escape(str(row[0])), styles["Normal"]),
                    Paragraph(escape(str(row[1])), styles["Normal"])
                ]
                for row in details
            ],
            colWidths=[35 * mm, 125 * mm]
        )

        table.setStyle(TableStyle([
            ("GRID", (0, 0), (-1, -1), 0.5, colors.grey),
            ("BACKGROUND", (0, 0), (0, -1), colors.lightgrey),
            ("VALIGN", (0, 0), (-1, -1), "TOP"),
            ("PADDING", (0, 0), (-1, -1), 6)
        ]))

        story.append(table)
        story.append(Spacer(1, 12))

    story.append(Spacer(1, 20))

    story.append(
        Paragraph(
            "Generated by HarmLock. This is a system-generated "
            "incident report for review; it is not an official "
            "finding by a law-enforcement authority.",
            styles["Italic"]
        )
    )

    document.build(story)

    buffer.seek(0)

    filename = f"HarmLock_Report_{report.report_number}.pdf"

    return StreamingResponse(
        buffer,
        media_type="application/pdf",
        headers={
            "Content-Disposition": f'attachment; filename="{filename}"'
        }
    )
