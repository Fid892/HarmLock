from datetime import datetime

from sqlalchemy import (
    Integer,
    String,
    Text,
    DateTime,
    ForeignKey,
    CheckConstraint,
    UniqueConstraint,
    JSON,
    func,
)
from sqlalchemy.orm import Mapped, mapped_column

from database import Base


class MonitoredSearch(Base):
    __tablename__ = "monitored_searches"

    __table_args__ = (
        CheckConstraint(
            "status IN ('active', 'paused')",
            name="ck_monitoring_status",
        ),
        CheckConstraint(
            "monitoring_mode IN ('daily', 'from-date')",
            name="ck_monitoring_mode",
        ),
        CheckConstraint(
            "matched_videos_count >= 0",
            name="ck_monitoring_video_count",
        ),
        UniqueConstraint(
            "user_id",
            "cache_key",
            name="uq_monitoring_user_search",
        ),
    )

    id: Mapped[int] = mapped_column(
        Integer, primary_key=True
    )

    user_id: Mapped[int] = mapped_column(
        Integer,
        ForeignKey("users.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )

    source_search_id: Mapped[int | None] = mapped_column(
        Integer,
        ForeignKey("search_queries.id", ondelete="SET NULL"),
    )

    person_name: Mapped[str | None] = mapped_column(Text)

    channel_name: Mapped[str | None] = mapped_column(Text)

    keyword: Mapped[str | None] = mapped_column(Text)

    monitoring_mode: Mapped[str] = mapped_column(
        String(20), nullable=False
    )

    from_date: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True)
    )

    search_parameters: Mapped[dict] = mapped_column(
        JSON, nullable=False
    )

    cache_key: Mapped[str] = mapped_column(
        String(64), nullable=False
    )

    status: Mapped[str] = mapped_column(
        String(20), default="active", nullable=False
    )

    matched_videos_count: Mapped[int] = mapped_column(
        Integer, default=0, nullable=False
    )

    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
        nullable=False,
    )

    last_checked_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True)
    )

    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
        onupdate=func.now(),
        nullable=False,
    )
