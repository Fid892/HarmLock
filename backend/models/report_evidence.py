
from sqlalchemy import Column, Integer, ForeignKey, UniqueConstraint
from database import Base


class ReportEvidence(Base):
    __tablename__ = "report_evidence"
    __table_args__ = (
        UniqueConstraint("report_id", "evidence_id", name="uq_report_evidence_pair"),
    )

    id = Column(Integer, primary_key=True, index=True)
    report_id = Column(Integer, ForeignKey("reports.id"), nullable=False, index=True)
    evidence_id = Column(Integer, ForeignKey("evidence.id"), nullable=False, index=True)
