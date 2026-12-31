
from sqlalchemy import Column, Integer, String, Text, DateTime, Boolean, Float, ForeignKey, JSON, func
from database import Base


class Evidence(Base):
    __tablename__ = "evidence"

    id = Column(Integer, primary_key=True, index=True)
    incident_id = Column(Integer, ForeignKey("incidents.id"), nullable=False, index=True)
    user_id = Column(Integer, ForeignKey("users.id"), nullable=False, index=True)

    comment_id = Column(String(255), nullable=True)
    comment_text = Column(Text, nullable=False)
    author_name = Column(String(255), nullable=True)
    author_handle = Column(String(255), nullable=True)
    comment_published_at = Column(String(100), nullable=True)

    video_id = Column(String(255), nullable=True)
    video_title = Column(String(500), nullable=True)
    channel_name = Column(String(255), nullable=True)
    video_published_at = Column(String(100), nullable=True)
    video_url = Column(Text, nullable=False)

    classification = Column(String(255), nullable=True)
    severity = Column(String(50), nullable=True)
    confidence_score = Column(Float, nullable=True)
    explanation = Column(Text, nullable=True)
    moderation_state = Column(String(100), nullable=True)
    action_timestamp = Column(String(100), nullable=True)

    screenshot_url = Column(Text, nullable=True)
    source_metadata = Column(JSON, nullable=True)
    missing_fields = Column(JSON, nullable=True)

    captured_at = Column(DateTime(timezone=True), server_default=func.now())
    sha256_hash = Column(String(64), nullable=False)

    is_demo = Column(Boolean, default=False, nullable=False)
