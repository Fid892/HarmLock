
"""Database storage service for HarmLock Search & Detect."""

from datetime import datetime, timedelta, timezone
import hashlib
import json

from sqlalchemy import select
from sqlalchemy.orm import Session

from search_models import Video, Comment, SearchQuery, SearchVideo


CACHE_DURATION_MINUTES = 30


def generate_cache_key(search_parameters: dict) -> str:
    """Generate a consistent cache key for search parameters."""

    normalized_parameters = json.dumps(
        search_parameters,
        sort_keys=True,
        ensure_ascii=False,
        separators=(",", ":"),
        allow_nan=False,
    )

    return hashlib.sha256(
        normalized_parameters.encode("utf-8")
    ).hexdigest()


def calculate_cache_expiry(completed_at: datetime) -> datetime:
    """Calculate cache expiry from search completion time."""

    if completed_at.tzinfo is None or completed_at.utcoffset() is None:
        raise ValueError("Completion time must include a timezone.")

    return completed_at.astimezone(timezone.utc) + timedelta(
        minutes=CACHE_DURATION_MINUTES
    )


def find_cached_search(
    db: Session,
    user_id: int,
    search_parameters: dict,
) -> SearchQuery | None:
    """Find a valid cached search belonging to the current user."""

    cache_key = generate_cache_key(search_parameters)
    now = datetime.now(timezone.utc)

    statement = (
        select(SearchQuery)
        .where(
            SearchQuery.user_id == user_id,
            SearchQuery.cache_key == cache_key,
            SearchQuery.status == "completed",
            SearchQuery.result_snapshot.is_not(None),
            SearchQuery.completed_at.is_not(None),
            SearchQuery.expires_at > now,
        )
        .order_by(
            SearchQuery.completed_at.desc(),
            SearchQuery.id.desc(),
        )
        .limit(1)
    )

    return db.execute(statement).scalar_one_or_none()


def create_search_record(
    db: Session,
    user_id: int,
    search_parameters: dict,
    from_date: datetime | None = None,
) -> SearchQuery:
    """Create a pending search record for the current user."""

    search = SearchQuery(
        user_id=user_id,
        person_name=search_parameters.get("person_name"),
        channel_id=search_parameters.get("channel_id"),
        keyword=search_parameters.get("keyword"),
        monitoring_mode=search_parameters["monitoring_mode"],
        from_date=from_date,
        search_order=search_parameters.get(
            "search_order", "relevance"
        ),
        search_parameters=search_parameters,
        cache_key=generate_cache_key(search_parameters),
        status="pending",
    )

    db.add(search)
    db.flush()

    return search


def parse_youtube_datetime(value: str | None) -> datetime | None:
    """Convert YouTube timestamp into a UTC datetime."""

    if not value or value == "Unknown date":
        return None

    parsed = datetime.fromisoformat(
        value.replace("Z", "+00:00")
    )

    if parsed.tzinfo is None or parsed.utcoffset() is None:
        raise ValueError("YouTube timestamp must include a timezone.")

    return parsed.astimezone(timezone.utc)


def save_video(db: Session, video_data: dict) -> Video:
    """Insert or update a YouTube video."""

    video_id = video_data["videoId"]

    video = db.get(Video, video_id)

    if video is None:
        video = Video(video_id=video_id)
        db.add(video)

    video.title = video_data["title"]
    video.description = video_data.get("description")
    video.channel_id = video_data.get("channelId")
    video.channel_name = video_data.get("channelName")
    video.youtube_url = video_data["youtubeUrl"]
    video.thumbnail_url = video_data.get("thumbnailUrl")
    video.published_at = parse_youtube_datetime(
        video_data.get("publishedAt")
    )
    video.total_comments = video_data.get("totalVideoComments")

    db.flush()

    return video


def save_comment(
    db: Session,
    comment_data: dict,
) -> Comment:
    """Insert or update a YouTube comment or reply."""

    comment_id = comment_data["commentId"]
    video_id = comment_data["videoId"]
    parent_id = comment_data.get("parentCommentId")

    if parent_id:
        parent = db.get(Comment, parent_id)

        if (
            parent is None
            or parent.video_id != video_id
            or parent.is_reply
            or parent_id == comment_id
        ):
            raise ValueError("Invalid parent comment.")

    comment = db.get(Comment, comment_id)

    if comment is None:
        comment = Comment(comment_id=comment_id)
        db.add(comment)
    elif comment.video_id != video_id:
        raise ValueError("Comment belongs to another video.")

    comment.video_id = video_id
    comment.parent_comment_id = parent_id
    comment.is_reply = parent_id is not None
    comment.author_name = comment_data.get("authorName")
    comment.author_channel_id = comment_data.get("authorChannelId")
    comment.comment_text = comment_data["commentText"]
    comment.youtube_comment_url = comment_data.get(
        "youtubeCommentUrl"
    )
    comment.published_at = parse_youtube_datetime(
        comment_data.get("publishedAt")
    )
    comment.updated_at = parse_youtube_datetime(
        comment_data.get("updatedAt")
    )
    comment.like_count = comment_data.get("likeCount")
    comment.reply_count = comment_data.get("replyCount")
    comment.fetched_at = datetime.now(timezone.utc)

    db.flush()

    return comment


def link_search_video(
    db: Session,
    search_query_id: int,
    video_id: str,
    result_position: int,
    relevance_label: str | None = None,
) -> SearchVideo:
    """Link a saved video to a specific search."""

    link = db.get(
        SearchVideo,
        (search_query_id, video_id),
    )

    if link is None:
        link = SearchVideo(
            search_query_id=search_query_id,
            video_id=video_id,
        )
        db.add(link)

    link.result_position = result_position
    link.relevance_label = relevance_label

    db.flush()

    return link


def finalize_search_record(
    db: Session,
    search: SearchQuery,
    result: dict,
    cacheable: bool = False,
) -> SearchQuery:
    """Store the exact search result and finalize its status."""

    completed_at = datetime.now(timezone.utc)

    search.result_snapshot = json.loads(
        json.dumps(result, ensure_ascii=False, allow_nan=False)
    )
    search.completed_at = completed_at

    if (
        result.get("status") == "ok"
        and result.get("executionCompleted") is True
        and result.get("partial") is False
        and result.get("error") is None
    ):
        search.status = "completed"
    elif result.get("partial") is True:
        search.status = "partial"
    else:
        search.status = "failed"

    search.expires_at = (
        calculate_cache_expiry(completed_at)
        if cacheable and search.status == "completed"
        else None
    )

    db.flush()

    return search


def is_cacheable_result(result: dict) -> bool:
    """Reject unsuccessful or unreliable retrieval results."""

    if (
        result.get("status") != "ok"
        or result.get("executionCompleted") is not True
        or result.get("partial") is not False
        or result.get("error") is not None
    ):
        return False

    summary = result.get("summary", {})

    if (
        summary.get("quotaExhausted")
        or summary.get("rateLimited")
        or summary.get("workSkippedDueToBudget")
        or summary.get("invalidVideoIdsSkipped", 0) > 0
        or summary.get("videoStatsStatus") in (
            "failed", "skipped_budget_limit"
        )
    ):
        return False

    for video in result.get("videos", []):

        if (
            video.get("partial")
            or video.get("error") is not None
            or video.get("limitedByBudget")
            or video.get("repeatedPageTokenDetected")
            or video.get("commentStatus") not in (
                "ok", "empty", "comments_disabled"
            )
        ):
            return False

        for reply_result in video.get("replyResults", []):

            if (
                reply_result.get("partial")
                or reply_result.get("error") is not None
                or reply_result.get("limitedByBudget")
                or reply_result.get("quotaExceeded")
                or reply_result.get("rateLimited")
                or reply_result.get("repeatedPageTokenDetected")
                or reply_result.get(
                    "allRepliesForParentRetrieved"
                ) is not True
            ):
                return False

    return True


def store_detection_result(
    db: Session,
    user_id: int,
    search_parameters: dict,
    result: dict,
    from_date: datetime | None = None,
    allow_cache: bool = False,
) -> SearchQuery:
    """Store a complete pipeline response in one transaction.

    The caller must commit on success or roll back on failure.
    """

    if not isinstance(result, dict):
        raise ValueError("Invalid detection result.")

    videos = result.get("videos")

    if not isinstance(videos, list):
        raise ValueError("Detection result must contain a video list.")

    search = create_search_record(
        db=db,
        user_id=user_id,
        search_parameters=search_parameters,
        from_date=from_date,
    )

    seen_video_ids = set()
    seen_comment_ids = set()

    for position, video_data in enumerate(videos):

        video_id = video_data["videoId"]

        if video_id in seen_video_ids:
            raise ValueError("Duplicate video in detection result.")

        seen_video_ids.add(video_id)

        video = save_video(db, video_data)

        metadata_match = video_data.get("metadataMatch") or {}
        relevance_label = metadata_match.get("matchLevel")

        link_search_video(
            db=db,
            search_query_id=search.id,
            video_id=video.video_id,
            result_position=position,
            relevance_label=relevance_label,
        )

        parent_ids = set()

        for comment_data in video_data.get("comments", []):

            comment_id = comment_data["commentId"]

            if comment_data["videoId"] != video_id:
                raise ValueError("Comment video ID mismatch.")

            if comment_data.get("parentCommentId"):
                raise ValueError("Unexpected reply in comment list.")

            if comment_id in seen_comment_ids:
                raise ValueError("Duplicate comment in result.")

            save_comment(db, comment_data)

            parent_ids.add(comment_id)
            seen_comment_ids.add(comment_id)

        for reply_data in video_data.get("replies", []):

            reply_id = reply_data["commentId"]

            if reply_data["videoId"] != video_id:
                raise ValueError("Reply video ID mismatch.")

            if reply_data.get("parentCommentId") not in parent_ids:
                raise ValueError("Reply parent missing from result.")

            if reply_id in seen_comment_ids:
                raise ValueError("Duplicate reply in result.")

            save_comment(db, reply_data)

            seen_comment_ids.add(reply_id)

    return finalize_search_record(
        db=db,
        search=search,
        result=result,
        cacheable=allow_cache and is_cacheable_result(result),
    )


def update_cached_classification(
    db: Session,
    user_id: int,
    search_id: int,
    search_parameters: dict,
    result: dict,
) -> bool:
    """Update cached ML results without extending cache expiry."""

    if not is_cacheable_result(result):
        return False

    statement = (
        select(SearchQuery)
        .where(
            SearchQuery.id == search_id,
            SearchQuery.user_id == user_id,
            SearchQuery.cache_key == generate_cache_key(search_parameters),
            SearchQuery.status == "completed",
            SearchQuery.result_snapshot.is_not(None),
            SearchQuery.expires_at > datetime.now(timezone.utc),
        )
        .with_for_update()
    )

    search = db.execute(statement).scalar_one_or_none()

    if search is None:
        return False

    if not isinstance(search.result_snapshot, dict):
        return False

    if search.result_snapshot.get("mlClassificationStatus") == "completed":
        return False

    search.result_snapshot = json.loads(
        json.dumps(result, ensure_ascii=False, allow_nan=False)
    )

    db.flush()

    return True
