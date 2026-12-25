
from sqlalchemy import Column, Integer, String, Text, DateTime, Boolean, ForeignKey, func
from database import Base


class Evidence(Base):
    __tablename__ = "evidence"

    id = Column(Integer, primary_key=True, index=True)
    incident_id = Column(Integer, ForeignKey("incidents.id"), nullable=False)
    user_id = Column(Integer, ForeignKey("users.id"), nullable=False)

    comment_id = Column(String(255), nullable=True)
    comment_text = Column(Text, nullable=False)
    author_handle = Column(String(255), nullable=True)
    video_url = Column(Text, nullable=False)

    captured_at = Column(DateTime(timezone=True), server_default=func.now())
    sha256_hash = Column(String(64), nullable=False)

    is_demo = Column(Boolean, default=False, nullable=False)
