from datetime import datetime, timezone

from sqlalchemy import (
    Boolean,
    DateTime,
    ForeignKey,
    Integer,
    String,
    Text,
    Index,
    CheckConstraint,
)
from sqlalchemy.orm import Mapped, mapped_column

if __package__:
    from .database import Base
else:
    from database import Base


def utc_now() -> datetime:
    return datetime.now(timezone.utc)


class Notification(Base):
    __tablename__ = "notifications"

    __table_args__ = (
        CheckConstraint(
            "severity IN ('Neither', 'Low', 'Moderate', 'Severe')",
            name="ck_notification_severity",
        ),
        Index(
            "ix_notification_dedup",
            "user_id",
            "dedup_key",
            "created_at",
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

    video_id: Mapped[str | None] = mapped_column(
        String(32), nullable=True
    )

    title: Mapped[str] = mapped_column(
        String(250), nullable=False
    )

    description: Mapped[str] = mapped_column(
        Text, nullable=False
    )

    category: Mapped[str] = mapped_column(
        String(40), nullable=False
    )

    severity: Mapped[str] = mapped_column(
        String(20), nullable=False
    )

    dedup_key: Mapped[str] = mapped_column(
        String(64), nullable=False
    )

    is_read: Mapped[bool] = mapped_column(
        Boolean, default=False, nullable=False
    )

    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        default=utc_now,
        nullable=False,
    )


class NotificationPreference(Base):
    __tablename__ = "notification_preferences"

    user_id: Mapped[int] = mapped_column(
        Integer,
        ForeignKey("users.id", ondelete="CASCADE"),
        primary_key=True,
    )

    severe_instant_alerts: Mapped[bool] = mapped_column(
        Boolean, default=True, nullable=False
    )

    email_alerts: Mapped[bool] = mapped_column(
        Boolean, default=False, nullable=False
    )

    channel_comment_alerts: Mapped[bool] = mapped_column(
        Boolean, default=True, nullable=False
    )

    report_status_alerts: Mapped[bool] = mapped_column(
        Boolean, default=True, nullable=False
    )

    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        default=utc_now,
        onupdate=utc_now,
        nullable=False,
    )
