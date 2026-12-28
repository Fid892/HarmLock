from datetime import datetime

from sqlalchemy import (
    String,
    Text,
    Integer,
    DateTime,
    CheckConstraint,
    func,
)
from sqlalchemy.orm import Mapped, mapped_column

from database import Base


class Video(Base):
    __tablename__ = "videos"

    __table_args__ = (
        CheckConstraint(
            "total_comments >= 0",
            name="ck_videos_total_comments_nonnegative",
        ),
    )

    video_id: Mapped[str] = mapped_column(
        String(32), primary_key=True
    )

    title: Mapped[str] = mapped_column(Text, nullable=False)

    description: Mapped[str | None] = mapped_column(Text)

    channel_id: Mapped[str | None] = mapped_column(String(64))

    channel_name: Mapped[str | None] = mapped_column(Text)

    youtube_url: Mapped[str] = mapped_column(Text, nullable=False)

    thumbnail_url: Mapped[str | None] = mapped_column(Text)

    published_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True)
    )

    total_comments: Mapped[int | None] = mapped_column(Integer)

    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
        nullable=False,
    )

    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
        onupdate=func.now(),
        nullable=False,
    )
from sqlalchemy import ForeignKey, Boolean


class Comment(Base):
    __tablename__ = "comments"

    __table_args__ = (
        CheckConstraint(
            "like_count >= 0",
            name="ck_comments_like_count_nonnegative",
        ),
        CheckConstraint(
            "reply_count >= 0",
            name="ck_comments_reply_count_nonnegative",
        ),
    )

    comment_id: Mapped[str] = mapped_column(
        String(128), primary_key=True
    )

    video_id: Mapped[str] = mapped_column(
        String(32),
        ForeignKey("videos.video_id"),
        nullable=False,
        index=True,
    )

    parent_comment_id: Mapped[str | None] = mapped_column(
        String(128),
        ForeignKey("comments.comment_id"),
        index=True,
    )

    is_reply: Mapped[bool] = mapped_column(
        Boolean, default=False, nullable=False
    )

    author_name: Mapped[str | None] = mapped_column(Text)

    author_channel_id: Mapped[str | None] = mapped_column(
        String(64)
    )

    comment_text: Mapped[str] = mapped_column(
        Text, nullable=False
    )

    youtube_comment_url: Mapped[str | None] = mapped_column(Text)

    published_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True)
    )

    updated_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True)
    )

    like_count: Mapped[int | None] = mapped_column(Integer)

    reply_count: Mapped[int | None] = mapped_column(Integer)

    fetched_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
        nullable=False,
    )
from sqlalchemy import JSON


class SearchQuery(Base):
    __tablename__ = "search_queries"

    __table_args__ = (
        CheckConstraint(
            "monitoring_mode IN ('daily', 'from-date')",
            name="ck_search_monitoring_mode",
        ),
        CheckConstraint(
            "search_order IN ('relevance', 'date')",
            name="ck_search_order",
        ),
    )

    id: Mapped[int] = mapped_column(
        Integer, primary_key=True, autoincrement=True
    )
    user_id: Mapped[int] = mapped_column(
        Integer,
        ForeignKey("users.id"),
        nullable=False,
        index=True,
    )

    person_name: Mapped[str | None] = mapped_column(Text)

    channel_id: Mapped[str | None] = mapped_column(String(64))

    keyword: Mapped[str | None] = mapped_column(Text)

    monitoring_mode: Mapped[str] = mapped_column(
        String(20), nullable=False
    )

    from_date: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True)
    )

    search_order: Mapped[str] = mapped_column(
        String(20), default="relevance", nullable=False
    )

    search_parameters: Mapped[dict] = mapped_column(
        JSON, nullable=False
    )
    result_snapshot: Mapped[dict | None] = mapped_column(
        JSON(none_as_null=True), nullable=True
    )

    cache_key: Mapped[str] = mapped_column(
        String(64), nullable=False, index=True
    )

    status: Mapped[str] = mapped_column(
        String(32), default="pending", nullable=False
    )

    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
        nullable=False,
    )

    completed_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True)
    )

    expires_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), index=True
    )
class SearchVideo(Base):
    __tablename__ = "search_videos"

    __table_args__ = (
        CheckConstraint(
            "result_position >= 0",
            name="ck_search_videos_position_nonnegative",
        ),
    )

    search_query_id: Mapped[int] = mapped_column(
        Integer,
        ForeignKey("search_queries.id", ondelete="CASCADE"),
        primary_key=True,
    )

    video_id: Mapped[str] = mapped_column(
        String(32),
        ForeignKey("videos.video_id"),
        primary_key=True,
        index=True,
    )

    result_position: Mapped[int] = mapped_column(
        Integer, nullable=False
    )

    relevance_label: Mapped[str | None] = mapped_column(
        String(20)
    )

    added_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
        nullable=False,
    )
