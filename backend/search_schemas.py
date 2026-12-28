"""Request schemas for HarmLock Search & Detect."""

from typing import Literal

from pydantic import BaseModel, ConfigDict, Field


class YouTubeSearchRequest(BaseModel):

    model_config = ConfigDict(
        extra="forbid",
        strict=True,
        str_strip_whitespace=True,
    )

    person_name: str = Field(default="", max_length=200)
    channel_name: str = Field(default="", max_length=200)
    keyword: str = Field(default="", max_length=500)

    monitoring_mode: Literal["daily", "from-date"] = "daily"
    from_date: str = Field(default="", max_length=10)

    search_order: Literal["relevance", "date"] = "relevance"
    comment_order: Literal["relevance", "time"] = "relevance"

    max_videos: int = Field(default=3, ge=1, le=50)

    max_comments_per_video: int = Field(
        default=10, ge=1, le=1000
    )

    max_pages_per_video: int = Field(
        default=1, ge=1, le=10
    )

    max_total_comment_pages: int = Field(
        default=5, ge=1, le=50
    )

    max_estimated_quota_units: int = Field(
        default=250, ge=100, le=10000
    )

    include_video_comment_counts: bool = True
    include_replies: bool = False

    max_replies_per_parent: int = Field(
        default=20, ge=1, le=1000
    )

    max_reply_pages_per_parent: int = Field(
        default=2, ge=1, le=10
    )

    max_total_reply_pages: int = Field(
        default=10, ge=1, le=50
    )
