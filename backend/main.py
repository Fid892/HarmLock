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

from reportlab.lib.enums import TA_CENTER, TA_LEFT
from reportlab.lib.styles import ParagraphStyle
from reportlab.platypus import KeepTogether, KeepInFrame


def _report_value(value, fallback="Not available"):
    """Return a safe display value without inventing missing information."""
    if value is None or str(value).strip() == "":
        return fallback
    return str(value)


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
        18 * mm, page_height - 22 * mm,
        "AI-Powered Cyberbullying Detection and Prevention System"
    )
    canvas.setFillColor(navy)
    canvas.setFont("Helvetica-Oblique", 9)
    canvas.drawRightString(
        page_width - 18 * mm, page_height - 18 * mm,
        "Detect. Prevent. Stay Safe."
    )

    canvas.setStrokeColor(line)
    canvas.setLineWidth(0.7)
    canvas.line(
        18 * mm, page_height - 27 * mm,
        page_width - 18 * mm, page_height - 27 * mm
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
        page_width / 2, 10.5 * mm,
        "Together for a Safer Digital India"
    )
    canvas.drawRightString(
        page_width - 18 * mm, 10.5 * mm,
        f"Page {document.page}"
    )
    canvas.restoreState()


@app.get("/reports/{report_id}/pdf")
def download_report_pdf(
    report_id: int,
    db: Session = Depends(get_db)
):
    report = db.query(Report).filter(
        Report.id == report_id
    ).first()

    if not report:
        raise HTTPException(status_code=404, detail="Report not found")

    incident = db.query(Incident).filter(
        Incident.id == report.incident_id
    ).first()

    user = db.query(User).filter(
        User.id == report.user_id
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

    # A4 alignment grid: 210 mm page width minus 18 mm margins on each side
    # gives 174 mm usable width. Full-width sections use 174 mm.
    # Paired sections use 85 mm + 4 mm gutter + 85 mm = 174 mm.
    document = SimpleDocTemplate(
        buffer,
        pagesize=A4,
        rightMargin=18 * mm,
        leftMargin=18 * mm,
        topMargin=30 * mm,
        bottomMargin=20 * mm,
        title=f"HarmLock Cybercrime Complaint Report {report.report_number}",
        author="HarmLock"
    )

    navy = colors.HexColor("#17264B")
    purple = colors.HexColor("#7652C7")
    pale_purple = colors.HexColor("#F2EFFB")
    pale_gray = colors.HexColor("#F6F7FA")
    border = colors.HexColor("#D9DDE8")
    text_color = colors.HexColor("#202939")
    muted = colors.HexColor("#667085")
    severe_red = colors.HexColor("#B42318")
    severe_bg = colors.HexColor("#FEECEC")

    styles = getSampleStyleSheet()
    styles.add(ParagraphStyle(
        name="ReportMainTitle",
        parent=styles["Title"],
        fontName="Helvetica-Bold",
        fontSize=21,
        leading=25,
        textColor=navy,
        alignment=TA_LEFT,
        spaceAfter=2
    ))
    styles.add(ParagraphStyle(
        name="ReportSubtitle",
        parent=styles["Normal"],
        fontName="Helvetica",
        fontSize=9,
        leading=12,
        textColor=muted,
        spaceAfter=7
    ))
    styles.add(ParagraphStyle(
        name="SectionHeadingCustom",
        parent=styles["Heading2"],
        fontName="Helvetica-Bold",
        fontSize=11,
        leading=14,
        textColor=navy,
        spaceBefore=2,
        spaceAfter=6
    ))
    styles.add(ParagraphStyle(
        name="ReportBodyCustom",
        parent=styles["BodyText"],
        fontName="Helvetica",
        fontSize=8.2,
        leading=10.8,
        textColor=text_color,
        spaceAfter=1
    ))
    styles.add(ParagraphStyle(
        name="ReportSmallCustom",
        parent=styles["BodyText"],
        fontName="Helvetica",
        fontSize=7.2,
        leading=9.5,
        textColor=muted
    ))
    styles.add(ParagraphStyle(
        name="ReportLabelCustom",
        parent=styles["BodyText"],
        fontName="Helvetica-Bold",
        fontSize=8,
        leading=10,
        textColor=navy
    ))
    styles.add(ParagraphStyle(
        name="ReportEvidenceCustom",
        parent=styles["BodyText"],
        fontName="Helvetica",
        fontSize=7.4,
        leading=9.2,
        textColor=text_color
    ))
    styles.add(ParagraphStyle(
        name="ReportCenterCustom",
        parent=styles["BodyText"],
        fontName="Helvetica",
        fontSize=8,
        leading=10,
        textColor=text_color,
        alignment=TA_CENTER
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

    def make_panel(rows, widths, header=None, background=colors.white):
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
                ("BACKGROUND", (0, 0), (-1, 0), pale_purple),
                ("LINEBELOW", (0, 0), (-1, 0), 0.5, border),
            ])
        table.setStyle(TableStyle(commands))
        return table

    story = []

    # Report title and metadata
    story.append(Paragraph("Cybercrime Complaint Report", styles["ReportMainTitle"]))
    story.append(Paragraph(
        "Draft report generated by HarmLock — review all details before submission.",
        styles["ReportSubtitle"]
    ))

    created = _report_value(report.created_at)
    metadata = Table(
        [[
            Paragraph(
                f"<b>Report ID:</b> {escape(_report_value(report.report_number))}",
                body
            ),
            Paragraph(
                f"<b>Generated:</b> {escape(created)}",
                body
            ),
            Paragraph(
                f"<b>{escape(_report_value(report.status, 'Draft'))}</b>",
                body
            )
        ]],
        colWidths=[56 * mm, 72 * mm, 46 * mm]
    )
    metadata.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (-1, -1), pale_gray),
        ("BOX", (0, 0), (-1, -1), 0.6, border),
        ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
        ("LEFTPADDING", (0, 0), (-1, -1), 6),
        ("RIGHTPADDING", (0, 0), (-1, -1), 6),
        ("TOPPADDING", (0, 0), (-1, -1), 7),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 7),
    ]))
    story.append(metadata)
    story.append(Spacer(1, 9))

    # Report and complainant information
    report_info = [
        [cell_label("Platform"), cell_value("YouTube (source platform)")],
        [cell_label("Report Status"), cell_value(report.status or "Draft – Pending Review")]
    ]
    complainant_info = [
        [cell_label("Email Address"), cell_value(user.email if user else None)]
    ]

    info_table = Table(
        [[
            make_panel(report_info, [29 * mm, 56 * mm], "Report Information"),
            "",
            make_panel(complainant_info, [29 * mm, 56 * mm], "Complainant Information")
        ]],
        colWidths=[85 * mm, 4 * mm, 85 * mm]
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

    # Incident details and summary
    incident_title = incident.title if incident else None
    incident_description = (
        report.summary or
        (incident.description if incident else None) or
        report.remarks
    )

    incident_rows = [
        [cell_label("Incident Title"), cell_value(incident_title)],
        [cell_label("Incident Description"), cell_value(incident_description)],
    ]
    incident_table = make_panel(
        incident_rows,
        [42 * mm, 132 * mm],
        "Incident Details",
        background=colors.white
    )
    story.append(incident_table)
    story.append(Spacer(1, 9))

    # AI analysis: show honest unavailable state if not stored in current schema
    ai_rows = [
        [cell_label("Detection Result"), cell_value(None)],
        [cell_label("Severity Level"), cell_value(None)],
        [cell_label("Model Used"), cell_value(None)],
        [cell_label("Confidence Score"), cell_value(None)],
        [cell_label("Explanation"), cell_value(
            "AI analysis details are not stored in the current report record."
        )],
    ]
    ai_table = make_panel(
        ai_rows,
        [38 * mm, 136 * mm],
        "HarmLock AI Analysis",
        background=pale_gray
    )
    story.append(ai_table)
    story.append(Spacer(1, 9))

    # Evidence table
    story.append(section("Cyberbullying Evidence"))
    evidence_rows = [[
        Paragraph("<b>#</b>", styles["ReportCenterCustom"]),
        Paragraph("<b>Preserved Comment / Author</b>", styles["ReportCenterCustom"]),
        Paragraph("<b>Captured At</b>", styles["ReportCenterCustom"]),
        Paragraph("<b>Screenshot</b>", styles["ReportCenterCustom"]),
    ]]

    for index, evidence in enumerate(evidence_records, start=1):
        comment_and_author = (
            f"<b>{escape(_report_value(evidence.author_handle))}</b><br/>"
            f"{escape(_report_value(evidence.comment_text))}"
        )
        evidence_rows.append([
            Paragraph(str(index), styles["ReportCenterCustom"]),
            Paragraph(comment_and_author, evidence_style),
            _report_paragraph(evidence.captured_at, evidence_style),
            Paragraph("Not attached in saved record", evidence_style),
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
        colWidths=[10 * mm, 86 * mm, 39 * mm, 39 * mm],
        repeatRows=1,
        hAlign="LEFT"
    )
    evidence_table.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (-1, 0), pale_purple),
        ("TEXTCOLOR", (0, 0), (-1, 0), navy),
        ("GRID", (0, 0), (-1, -1), 0.45, border),
        ("VALIGN", (0, 0), (-1, -1), "TOP"),
        ("LEFTPADDING", (0, 0), (-1, -1), 5),
        ("RIGHTPADDING", (0, 0), (-1, -1), 5),
        ("TOPPADDING", (0, 0), (-1, -1), 6),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 6),
    ]))
    story.append(evidence_table)
    story.append(Spacer(1, 9))

    # Attachments and verification
    attachment_rows = []
    for index, evidence in enumerate(evidence_records, start=1):
        attachment_rows.append([
            cell_label(f"Evidence {index} – Original URL"),
            cell_value(evidence.video_url)
        ])
        attachment_rows.append([
            cell_label(f"Evidence {index} – SHA-256"),
            cell_value(evidence.sha256_hash)
        ])

    if not attachment_rows:
        attachment_rows = [
            [cell_label("Evidence Files"), cell_value(None)],
            [cell_label("Original URL"), cell_value(None)],
            [cell_label("SHA-256 Hash"), cell_value(None)]
        ]

    # This panel sits in the LEFT half of the closing row.
    # Its internal columns must fit inside that half (not span the full page).
    # Narrow label/value columns allow long URLs and hashes to wrap safely.
    attachments_panel = make_panel(
        attachment_rows,
        [27 * mm, 58 * mm],
        "Attachments & Verification"
    )

    # Declaration and real signature area (left blank until supplied by user)
    declaration_content = [
        [Paragraph(
            "I confirm that this report is based on the information and evidence "
            "available in HarmLock. I understand that this is a system-generated "
            "draft and must be reviewed before official submission.",
            body
        )],
        [Spacer(1, 5)],
        [Paragraph("<b>Name:</b> ______________________________", body)],
        [Spacer(1, 4)],
        [Paragraph("<b>Signature:</b> ___________________________", body)],
        [Spacer(1, 4)],
        [Paragraph(
            f"<b>Date:</b> {escape(datetime.now(timezone.utc).strftime('%d %b %Y'))}",
            body
        )],
    ]
    declaration_panel = make_panel(
        declaration_content,
        [85 * mm],
        "User Declaration"
    )

    closing_table = Table(
        [[attachments_panel, "", declaration_panel]],
        colWidths=[85 * mm, 4 * mm, 85 * mm],
        hAlign="LEFT"
    )
    closing_table.setStyle(TableStyle([
        ("VALIGN", (0, 0), (-1, -1), "TOP"),
        ("LEFTPADDING", (0, 0), (-1, -1), 0),
        ("RIGHTPADDING", (0, 0), (-1, -1), 0),
        ("TOPPADDING", (0, 0), (-1, -1), 0),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 0),
    ]))
    story.append(closing_table)
    story.append(Spacer(1, 8))
    story.append(Paragraph(
        "This document is a system-generated report for review. "
        "It is not an official finding by a law-enforcement authority and "
        "does not independently authenticate the submitted evidence.",
        styles["ReportSmallCustom"]
    ))

    # Keep the complete report on a single A4 page.
    # KeepInFrame proportionally reduces spacing/text only when required.
    one_page_content = KeepInFrame(
        document.width,
        document.height,
        story,
        mode="shrink",
        hAlign="LEFT",
        vAlign="TOP"
    )

    try:
        document.build(
            [one_page_content],
            onFirstPage=_draw_report_page,
            onLaterPages=_draw_report_page
        )
    except Exception as exc:
        print("PDF GENERATION ERROR:", repr(exc))
        raise HTTPException(
            status_code=500,
            detail="PDF export failed. The report draft remains saved."
        ) from exc

    buffer.seek(0)
    filename = f"HarmLock_Report_{report.report_number}.pdf"

    return StreamingResponse(
        buffer,
        media_type="application/pdf",
        headers={
            "Content-Disposition": f'attachment; filename="{filename}"'
        }
    )
