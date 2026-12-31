
from sqlalchemy import Column, Integer, String, Text, DateTime, ForeignKey, JSON, func
from database import Base


class Report(Base):
    __tablename__ = "reports"

    id = Column(Integer, primary_key=True, index=True)
    user_id = Column(Integer, ForeignKey("users.id"), nullable=False, index=True)
    incident_id = Column(Integer, ForeignKey("incidents.id"), nullable=False, index=True)

    report_number = Column(String(100), unique=True, nullable=False)
    title = Column(String(255), nullable=False)
    summary = Column(Text, nullable=True)
    remarks = Column(Text, nullable=True)
    status = Column(String(50), default="Draft")

    video_id = Column(String(255), nullable=True)
    video_title = Column(String(500), nullable=True)
    video_url = Column(Text, nullable=True)
    channel_name = Column(String(255), nullable=True)
    video_published_at = Column(String(100), nullable=True)
    highest_severity = Column(String(50), nullable=True)
    owner_role = Column(String(50), nullable=True)
    missing_fields = Column(JSON, nullable=True)
    pdf_export_status = Column(String(50), nullable=True)

    created_at = Column(DateTime(timezone=True), server_default=func.now())
    updated_at = Column(DateTime(timezone=True), onupdate=func.now())
    generated_at = Column(DateTime(timezone=True), nullable=True)
