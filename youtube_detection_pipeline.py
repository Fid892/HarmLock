"""Reusable Search-to-Comments pipeline for HarmLock (F3).

Connects youtube_search_service.py and youtube_comment_service.py without
modifying either service. Independent of FastAPI, databases, frontend UI,
and ML inference.

Completeness semantics:
- retrievalScope describes whether optional replies were requested.
- allRepliesRetrieved refers only to replies of fetched top-level comments.
- Use allTopLevelCommentsRetrieved (and per-video allTopLevelCommentsRetrieved /
  startedFromBeginning / limitedByBudget / hasMoreComments) for explicit
  completeness checks.
- Legacy fields allCommentsRetrieved and isComplete are retained for backward
  compatibility and strictly represent TOP-LEVEL comment retrieval completeness
  only (they do NOT mean replies were fetched).

Important:
- Produces raw, untouched multilingual comment records ready for future ML
  classification (mlClassificationStatus="pending").
- Never generates fake predictions, harmful counts, confidence scores, or
  severity labels.
- Tracks conservative quota estimates (since YouTube Data API v3 responses
  do not return actual remaining daily quota).
"""

from datetime import datetime
from typing import Any

from youtube_reply_service import fetch_parent_replies

from youtube_comment_service import (
    MAX_ALLOWED_PAGES,
    MAX_ALLOWED_TOTAL_COMMENTS,
    MAX_COMMENTS_PER_CALL,
    VALID_ORDERS,
    fetch_video_comments,
    is_video_id,
    load_api_key,
)
from youtube_search_service import (
    DEFAULT_SEARCH_ORDER,
    MAX_ALLOWED_RESULTS as MAX_ALLOWED_VIDEOS,
    MIN_RESULTS,
    YouTubeSearchError,
    _clean_text,
    build_published_after,
    build_search_query,
    fetch_video_comment_counts,
    is_channel_id,
    sanitize_message,
    search_videos,
    validate_search_inputs,
)

DEFAULT_MAX_VIDEOS = 3
DEFAULT_MAX_COMMENTS_PER_VIDEO = 10
DEFAULT_MAX_PAGES_PER_VIDEO = 1
DEFAULT_MAX_TOTAL_COMMENT_PAGES = 5
DEFAULT_MAX_ESTIMATED_QUOTA_UNITS = 250
DEFAULT_MAX_REPLIES_PER_PARENT = 20
DEFAULT_MAX_REPLY_PAGES_PER_PARENT = 2
DEFAULT_MAX_TOTAL_REPLY_PAGES = 10

MAX_ALLOWED_TOTAL_COMMENT_PAGES = 50
MAX_ALLOWED_ESTIMATED_QUOTA_UNITS = 10000

SEARCH_LIST_QUOTA_COST = 100
CHANNELS_LIST_QUOTA_COST = 1
VIDEOS_LIST_QUOTA_COST = 1
COMMENT_THREAD_PAGE_QUOTA_COST = 1

DAILY_QUOTA_ERROR_REASONS = frozenset(
    {
        "quotaexceeded",
        "dailylimitexceeded",
    }
)
RATE_LIMIT_ERROR_REASONS = frozenset(
    {
        "ratelimitexceeded",
        "userratelimitexceeded",
    }
)
QUOTA_ERROR_REASONS = DAILY_QUOTA_ERROR_REASONS | RATE_LIMIT_ERROR_REASONS

__all__ = [
    "DEFAULT_MAX_COMMENTS_PER_VIDEO",
    "DEFAULT_MAX_ESTIMATED_QUOTA_UNITS",
    "DEFAULT_MAX_PAGES_PER_VIDEO",
    "DEFAULT_MAX_TOTAL_COMMENT_PAGES",
    "DEFAULT_MAX_VIDEOS",
    "YouTubeSearchError",
    "estimate_search_quota_units",
    "load_api_key",
    "run_detection_pipeline",
    "validate_pipeline_inputs",
]


def _validate_int_range(
    value: object,
    field_name: str,
    min_value: int,
    max_value: int,
) -> int:
    """Validate whole-number configuration fields while rejecting booleans."""
    if (
        isinstance(value, bool)
        or not isinstance(value, int)
        or not (min_value <= value <= max_value)
    ):
        raise ValueError(
            f"{field_name} must be an integer between {min_value} and {max_value}."
        )
    return value


AUTH_ERROR_REASONS = frozenset(
    {
        "keyinvalid",
        "keyexpired",
        "accessnotconfigured",
        "iprefererblocked",
        "forbidden",
        "autherror",
        "unauthorized",
    }
)
SERVER_ERROR_REASONS = frozenset(
    {
        "backenderror",
        "internalerror",
        "serviceunavailable",
    }
)
MALFORMED_RESPONSE_REASONS = frozenset(
    {
        "invalidresponse",
        "unexpectederror",
    }
)


def _classify_search_error(exc: YouTubeSearchError) -> tuple[str, str]:
    """Map a YouTubeSearchError to (error_category, pipeline_status)."""
    reason_norm = _clean_text(exc.reason).lower()
    code = exc.status_code

    if reason_norm in DAILY_QUOTA_ERROR_REASONS:
        return "quota_exhausted", "quota_exceeded"
    if reason_norm in RATE_LIMIT_ERROR_REASONS:
        return "rate_limited", "rate_limited"
    if reason_norm == "timeout":
        return "timeout", "search_failed"
    if reason_norm == "networkerror":
        return "network_error", "search_failed"
    if code == 401 or reason_norm in AUTH_ERROR_REASONS or (code == 403 and reason_norm not in QUOTA_ERROR_REASONS):
        return "auth_error", "search_failed"
    if (code is not None and 500 <= code <= 599) or reason_norm in SERVER_ERROR_REASONS:
        return "server_error", "search_failed"
    if reason_norm in MALFORMED_RESPONSE_REASONS:
        return "malformed_response", "search_failed"
    return "api_error", "search_failed"


def _estimate_failed_search_quota(exc: YouTubeSearchError, channel_name: str) -> int:
    """Estimate attempted search units on failure without charging unattempted calls."""
    if isinstance(exc.estimated_quota_attempted, int) and exc.estimated_quota_attempted > 0:
        return exc.estimated_quota_attempted

    clean_channel = _clean_text(channel_name)
    if exc.stage == "channel_resolution":
        if clean_channel.startswith("@") or is_channel_id(clean_channel):
            return CHANNELS_LIST_QUOTA_COST
        if clean_channel:
            return SEARCH_LIST_QUOTA_COST
        return 0
    return estimate_search_quota_units(clean_channel)


def _is_daily_quota_error(reason: object) -> bool:
    """Return True for actual YouTube quota exhaustion errors."""
    return _clean_text(reason).lower() in DAILY_QUOTA_ERROR_REASONS


def _is_rate_limit_error(reason: object) -> bool:
    """Return True for temporary YouTube API rate-limit errors."""
    return _clean_text(reason).lower() in RATE_LIMIT_ERROR_REASONS


def _is_quota_error(reason: object) -> bool:
    """Return True if an API error reason is quota exhaustion or rate limiting."""
    return _clean_text(reason).lower() in QUOTA_ERROR_REASONS


def _resolve_attempted_pages(
    comment_result: dict[str, Any],
    *,
    allowed_pages: int,
    status: str,
) -> int:
    """Return attempted comment API pages without double counting.

    Prefers the exact integer pagesAttempted returned by youtube_comment_service.
    Falls back to a conservative estimate only when older/mocked payloads omit it.
    """
    raw_attempted = comment_result.get("pagesAttempted")
    if isinstance(raw_attempted, int) and not isinstance(raw_attempted, bool) and raw_attempted >= 0:
        return raw_attempted

    pages_fetched = int(comment_result.get("pagesFetched", 0) or 0)
    if status == "partial":
        return min(allowed_pages, max(1, pages_fetched + 1))
    return max(1, pages_fetched)


def estimate_search_quota_units(channel_name: str | None = "") -> int:
    """Estimate YouTube API quota units for the search step of a single request.

    - Person/keyword only (no channel filter): 100 units (1 search.list)
    - Explicit UC... channel ID: 101 units (1 channels.list verification + 1 search.list)
    - Exact @handle: 101 units (1 channels.list lookup + 1 search.list)
    - Plain channel name: 100 units (candidate search.list only; confirmation is
      required before video search runs in a subsequent request)
    """
    clean_channel = _clean_text(channel_name)
    if not clean_channel:
        return SEARCH_LIST_QUOTA_COST
    if is_channel_id(clean_channel) or clean_channel.startswith("@"):
        return CHANNELS_LIST_QUOTA_COST + SEARCH_LIST_QUOTA_COST
    return SEARCH_LIST_QUOTA_COST


def _estimate_actual_search_quota(channel_name: str, search_status: str) -> int:
    """Estimate search quota spent based on returned status (no unattempted charges)."""
    clean_channel = _clean_text(channel_name)
    if search_status in (
        "ambiguous_channel",
        "channel_confirmation_required",
        "channel_not_found",
    ):
        if clean_channel.startswith("@") or is_channel_id(clean_channel):
            return CHANNELS_LIST_QUOTA_COST
        if clean_channel:
            return SEARCH_LIST_QUOTA_COST
        return 0
    return estimate_search_quota_units(clean_channel)


def validate_pipeline_inputs(
    person_name: str | None = "",
    channel_name: str | None = "",
    keyword: str | None = "",
    monitoring_mode: str | None = "from-date",
    from_date: str | None = "",
    max_videos: int = DEFAULT_MAX_VIDEOS,
    max_comments_per_video: int = DEFAULT_MAX_COMMENTS_PER_VIDEO,
    max_pages_per_video: int = DEFAULT_MAX_PAGES_PER_VIDEO,
    comment_order: str | None = "relevance",
    max_total_comment_pages: int = DEFAULT_MAX_TOTAL_COMMENT_PAGES,
    max_estimated_quota_units: int = DEFAULT_MAX_ESTIMATED_QUOTA_UNITS,
    now_utc: datetime | None = None,
    search_order: str | None = DEFAULT_SEARCH_ORDER,
) -> dict[str, Any]:
    """Validate all pipeline inputs before loading the API key or calling YouTube."""
    search_validated = validate_search_inputs(
        person_name=person_name,
        channel_name=channel_name,
        keyword=keyword,
        monitoring_mode=monitoring_mode,
        from_date=from_date,
        max_results=max_videos,
        now_utc=now_utc,
        search_order=search_order,
    )

    valid_max_comments = _validate_int_range(
        max_comments_per_video,
        "max_comments_per_video",
        MIN_RESULTS,
        MAX_ALLOWED_TOTAL_COMMENTS,
    )
    valid_max_pages = _validate_int_range(
        max_pages_per_video,
        "max_pages_per_video",
        1,
        MAX_ALLOWED_PAGES,
    )
    valid_total_pages = _validate_int_range(
        max_total_comment_pages,
        "max_total_comment_pages",
        1,
        MAX_ALLOWED_TOTAL_COMMENT_PAGES,
    )
    valid_quota_budget = _validate_int_range(
        max_estimated_quota_units,
        "max_estimated_quota_units",
        SEARCH_LIST_QUOTA_COST,
        MAX_ALLOWED_ESTIMATED_QUOTA_UNITS,
    )

    clean_order = _clean_text(comment_order).lower()
    if clean_order not in VALID_ORDERS:
        raise ValueError(
            f"Invalid comment_order '{clean_order}'. Use 'relevance' or 'time'."
        )

    min_search_quota = estimate_search_quota_units(search_validated["channel_name"])
    if valid_quota_budget < min_search_quota:
        raise ValueError(
            f"max_estimated_quota_units ({valid_quota_budget}) is too low for this search "
            f"(estimated search cost: {min_search_quota} units)."
        )

    return {
        "person_name": search_validated["person_name"],
        "channel_name": search_validated["channel_name"],
        "keyword": search_validated["keyword"],
        "monitoring_mode": search_validated["monitoring_mode"],
        "from_date": search_validated["from_date"],
        "max_videos": search_validated["max_results"],
        "max_comments_per_video": valid_max_comments,
        "max_pages_per_video": valid_max_pages,
        "comment_order": clean_order,
        "max_total_comment_pages": valid_total_pages,
        "max_estimated_quota_units": valid_quota_budget,
        "estimated_search_quota_units": min_search_quota,
        "search_order": search_validated["search_order"],
    }


def _build_video_entry(
    video: dict[str, Any],
    *,
    comment_status: str,
    comments: list[dict[str, Any]] | None = None,
    total_video_comments: int | None = None,
    page_total_results: int | None = None,
    pages_fetched: int = 0,
    estimated_pages_attempted: int = 0,
    duplicates_skipped: int = 0,
    has_more_comments: bool | None = None,
    next_page_token: str | None = None,
    partial: bool = False,
    is_complete: bool = False,
    repeated_page_token_detected: bool = False,
    error: dict[str, Any] | None = None,
    message: str = "",
    limited_by_budget: bool = False,
    started_from_beginning: bool | None = None,
) -> dict[str, Any]:
    """Assemble one JSON-compatible video+comments entry with no fake ML labels."""
    comment_list = list(comments) if comments is not None else []
    entry: dict[str, Any] = {
        "videoId": video.get("videoId", ""),
        "title": video.get("title", "Untitled"),
        "description": video.get("description", ""),
        "channelId": video.get("channelId", ""),
        "channelName": video.get("channelName", "Unknown channel"),
        "publishedAt": video.get("publishedAt", "Unknown date"),
        "youtubeUrl": video.get("youtubeUrl", ""),
        "thumbnailUrl": video.get("thumbnailUrl", ""),
        "commentStatus": comment_status,
        "fetchedCommentCount": len(comment_list),
        "pageTotalResults": page_total_results,
        # Populated from videos.list statistics.commentCount; None if unavailable.
        "totalVideoComments": total_video_comments,
        "pagesFetched": pages_fetched,
        "estimatedCommentPagesAttempted": estimated_pages_attempted,
        "duplicatesSkipped": duplicates_skipped,
        "hasMoreComments": has_more_comments,
        "retrievalScope": "top_level_comments",
        "startedFromBeginning": started_from_beginning,
        "allTopLevelCommentsRetrieved": is_complete,
        "repliesRetrieved": False,
        "limitedByBudget": limited_by_budget,
        "nextPageToken": next_page_token,
        "partial": partial,
        # Legacy alias: top-level completeness only (reply completeness is separate).
        "isComplete": is_complete,
        "repeatedPageTokenDetected": repeated_page_token_detected,
        "mlClassificationStatus": "pending",
        "error": error,
        "message": message,
        "comments": comment_list,
    }
    if "metadataMatch" in video:
        entry["metadataMatch"] = video["metadataMatch"]
    return entry


def _deduplicate_comments(
    new_comments: list[dict[str, Any]],
    seen_comment_ids: set[str],
) -> tuple[list[dict[str, Any]], int]:
    """Keep unique comments across the pipeline without altering comment text."""
    unique: list[dict[str, Any]] = []
    skipped = 0
    for comment in new_comments:
        cid = comment.get("commentId", "")
        if cid and cid in seen_comment_ids:
            skipped += 1
            continue
        if cid:
            seen_comment_ids.add(cid)
        unique.append(comment)
    return unique, skipped


def _compute_summary(
    *,
    videos_found: int,
    unique_videos: int,
    duplicate_videos_skipped: int,
    invalid_video_ids_skipped: int,
    video_entries: list[dict[str, Any]],
    estimated_search_quota_used: int,
    estimated_video_stats_quota_used: int = 0,
    video_stats_requests_attempted: int = 0,
    video_stats_status: str = "not_requested",
    video_stats_error: dict[str, Any] | None = None,
    estimated_quota_budget: int,
    max_total_comment_pages: int,
    quota_budget_reached: bool,
    total_page_budget_reached: bool,
    quota_exhausted: bool,
    rate_limited: bool,
    estimated_reply_quota_used: int = 0,
) -> dict[str, Any]:
    """Compute summary counts directly from the actual returned video entries.

    Single source of truth prevents double counting:
    - estimatedCommentPagesAttempted = sum(entry["estimatedCommentPagesAttempted"])
    - estimatedQuotaUsed = (
        estimatedSearchQuotaUsed
        + estimatedVideoStatsQuotaUsed
        + estimatedCommentPagesAttempted * 1
      )
    All quota figures are estimates, not live Google Cloud quota measurements.
    """
    processed_statuses = {
        "ok",
        "empty",
        "empty_incomplete",
        "comments_disabled",
        "video_not_found",
        "partial",
        "failed",
    }
    videos_processed = sum(1 for v in video_entries if v["commentStatus"] in processed_statuses)
    videos_with_comments = sum(1 for v in video_entries if v["fetchedCommentCount"] > 0)
    videos_empty_comments = sum(1 for v in video_entries if v["commentStatus"] == "empty")
    videos_empty_incomplete = sum(
        1 for v in video_entries if v["commentStatus"] == "empty_incomplete"
    )
    videos_comments_disabled = sum(
        1 for v in video_entries if v["commentStatus"] == "comments_disabled"
    )
    videos_unavailable = sum(1 for v in video_entries if v["commentStatus"] == "video_not_found")
    videos_failed = sum(1 for v in video_entries if v["commentStatus"] == "failed")
    videos_partial = sum(1 for v in video_entries if v["commentStatus"] == "partial")
    videos_skipped_budget = sum(
        1 for v in video_entries if v["commentStatus"] == "skipped_budget_limit"
    )
    videos_skipped_quota = sum(
        1 for v in video_entries if v["commentStatus"] == "skipped_quota_exceeded"
    )
    videos_skipped_rate_limit = sum(
        1 for v in video_entries if v["commentStatus"] == "skipped_rate_limited"
    )
    videos_unknown_availability = sum(
        1 for v in video_entries if v["hasMoreComments"] is None
    )

    total_comments_fetched = sum(v["fetchedCommentCount"] for v in video_entries)
    duplicate_comments_skipped = sum(v["duplicatesSkipped"] for v in video_entries)
    total_comment_pages_fetched = sum(v["pagesFetched"] for v in video_entries)
    estimated_comment_pages_attempted = sum(
        v["estimatedCommentPagesAttempted"] for v in video_entries
    )
    estimated_quota_used = (
        estimated_search_quota_used
        + estimated_video_stats_quota_used
        + estimated_comment_pages_attempted * COMMENT_THREAD_PAGE_QUOTA_COST
        + estimated_reply_quota_used
    )
    remaining_estimated_quota = max(0, estimated_quota_budget - estimated_quota_used)
    remaining_comment_pages = max(0, max_total_comment_pages - estimated_comment_pages_attempted)
    local_quota_budget_consumed = estimated_quota_used >= estimated_quota_budget
    local_page_budget_consumed = estimated_comment_pages_attempted >= max_total_comment_pages
    videos_limited_budget = sum(1 for v in video_entries if v["limitedByBudget"])
    work_skipped_due_to_budget = videos_skipped_budget > 0 or videos_limited_budget > 0

    return {
        "videosFound": videos_found,
        "uniqueVideos": unique_videos,
        "duplicateVideosSkipped": duplicate_videos_skipped,
        "invalidVideoIdsSkipped": invalid_video_ids_skipped,
        "videosProcessed": videos_processed,
        "videosWithComments": videos_with_comments,
        "videosEmptyComments": videos_empty_comments,
        "videosEmptyIncomplete": videos_empty_incomplete,
        "videosCommentsDisabled": videos_comments_disabled,
        "videosUnavailable": videos_unavailable,
        "videosUnknownAvailability": videos_unknown_availability,
        "videosPartial": videos_partial,
        "videosFailed": videos_failed,
        "videosSkippedBudget": videos_skipped_budget,
        "videosLimitedByBudget": videos_limited_budget,
        "videosSkippedQuota": videos_skipped_quota,
        "videosSkippedRateLimit": videos_skipped_rate_limit,
        "totalCommentsFetched": total_comments_fetched,
        "totalRepliesFetched": sum(
    v.get("fetchedReplyCount", 0) for v in video_entries
),
"replyPagesAttempted": sum(
    r.get("pagesAttempted", 0)
    for v in video_entries
    for r in v.get("replyResults", [])
),
        "duplicateCommentsSkipped": duplicate_comments_skipped,
        "totalCommentPagesFetched": total_comment_pages_fetched,
        "estimatedCommentPagesAttempted": estimated_comment_pages_attempted,
        "maxTotalCommentPages": max_total_comment_pages,
        "remainingCommentPages": remaining_comment_pages,
        "estimatedSearchQuotaUsed": estimated_search_quota_used,
        "estimatedVideoStatsQuotaUsed": estimated_video_stats_quota_used,
        "videoStatsRequestsAttempted": video_stats_requests_attempted,
        "videoStatsStatus": video_stats_status,
        "videoStatsError": video_stats_error,
        "estimatedQuotaUsed": estimated_quota_used,
        "estimatedQuotaBudget": estimated_quota_budget,
        "remainingEstimatedQuotaUnits": remaining_estimated_quota,
        "quotaAccountingMode": "conservative_estimate",
        "localQuotaBudgetConsumed": local_quota_budget_consumed,
        "localPageBudgetConsumed": local_page_budget_consumed,
        "workSkippedDueToBudget": work_skipped_due_to_budget,
        "quotaBudgetReached": quota_budget_reached,
        "totalPageBudgetReached": total_page_budget_reached,
        "quotaExhausted": quota_exhausted,
        "rateLimited": rate_limited,
    }
def _fetch_replies_with_budget(
    api_key,
    video_id,
    parent_comment_id,
    max_replies,
    max_pages,
    remaining_reply_pages,
    remaining_quota,
):
    allowed_pages = min(
        max_pages,
        max(0, remaining_reply_pages),
        max(0, remaining_quota),
    )

    if allowed_pages <= 0:
        return {
            "status": "skipped_budget_limit",
            "videoId": video_id,
            "parentCommentId": parent_comment_id,
            "retrievalScope": "replies_for_one_parent",
            "replies": [],
            "fetchedReplyCount": 0,
            "duplicatesSkipped": 0,
            "pagesAttempted": 0,
            "pagesFetched": 0,
            "estimatedQuotaUsed": 0,
            "remainingEstimatedQuotaUnits": 0,
            "nextPageToken": None,
            "hasMore": None,
            "repeatedPageTokenDetected": False,
            "startedFromBeginning": True,
            "allRepliesForParentRetrieved": False,
            "limitedByBudget": True,
            "truncated": True,
            "partial": False,
            "quotaExceeded": False,
            "rateLimited": False,
            "stopReason": "quota_budget_limit",
            "error": None,
        }

    result = fetch_parent_replies(
        api_key=api_key,
        video_id=video_id,
        parent_comment_id=parent_comment_id,
        max_results=min(100, max_replies),
        max_pages=allowed_pages,
        max_replies=max_replies,
        max_quota_units=allowed_pages,
    )
    if (allowed_pages < max_pages
        and result.get("stopReason") == "page_limit"
        and result.get("allRepliesForParentRetrieved") is not True):
        result["limitedByBudget"] = True
    return result
def _collect_video_replies(
    api_key,
    video_entries,
    max_replies_per_parent,
    max_reply_pages_per_parent,
    max_total_reply_pages,
    remaining_quota,
    quota_exhausted=False,
    rate_limited=False,
):
    pages_attempted = 0
    total_replies = 0
    seen_reply_ids = set()

    for video in video_entries:
        video["replies"] = []
        video["replyResults"] = []
        video["fetchedReplyCount"] = 0

        for comment in video["comments"]:
            reply_count = comment.get("replyCount", 0)

            if not isinstance(reply_count, int) or reply_count <= 0:
                continue

            parent_id = comment["commentId"]

            if quota_exhausted or rate_limited:
                video["replyResults"].append({
                    "parentCommentId": parent_id,
                    "status": "skipped_api_limit",
                    "allRepliesForParentRetrieved": False,
                })
                continue

            result = _fetch_replies_with_budget(
                api_key=api_key,
                video_id=video["videoId"],
                parent_comment_id=parent_id,
                max_replies=max_replies_per_parent,
                max_pages=max_reply_pages_per_parent,
                remaining_reply_pages=(
                    max_total_reply_pages - pages_attempted
                ),
                remaining_quota=remaining_quota,
            )

            pages_attempted += result["pagesAttempted"]
            remaining_quota -= result["estimatedQuotaUsed"]

            video["replyResults"].append(result)

            for reply in result["replies"]:
                reply_id = reply["commentId"]

                if reply_id in seen_reply_ids:
                    continue

                seen_reply_ids.add(reply_id)
                video["replies"].append(reply)
                total_replies += 1

            if result.get("quotaExceeded"):
                quota_exhausted = True

            if result.get("rateLimited"):
                rate_limited = True

        video["fetchedReplyCount"] = len(video["replies"])
        video["repliesRetrieved"] = bool(video["replies"])

    return {
        "totalRepliesFetched": total_replies,
        "replyPagesAttempted": pages_attempted,
        "remainingEstimatedQuotaUnits": remaining_quota,
        "quotaExhausted": quota_exhausted,
        "rateLimited": rate_limited,
    }
def run_detection_pipeline(
    api_key: str,
    person_name: str | None = "",
    channel_name: str | None = "",
    keyword: str | None = "",
    monitoring_mode: str | None = "from-date",
    from_date: str | None = "",
    max_videos: int = DEFAULT_MAX_VIDEOS,
    max_comments_per_video: int = DEFAULT_MAX_COMMENTS_PER_VIDEO,
    max_pages_per_video: int = DEFAULT_MAX_PAGES_PER_VIDEO,
    comment_order: str | None = "relevance",
    max_total_comment_pages: int = DEFAULT_MAX_TOTAL_COMMENT_PAGES,
    max_estimated_quota_units: int = DEFAULT_MAX_ESTIMATED_QUOTA_UNITS,
    now_utc: datetime | None = None,
    search_order: str | None = DEFAULT_SEARCH_ORDER,
    include_video_comment_counts: bool = True,
    include_replies: bool = False,
    max_replies_per_parent: int = DEFAULT_MAX_REPLIES_PER_PARENT,
    max_reply_pages_per_parent: int = DEFAULT_MAX_REPLY_PAGES_PER_PARENT,
    max_total_reply_pages: int = DEFAULT_MAX_TOTAL_REPLY_PAGES,
    exclude_irrelevant: bool = False,
) -> dict[str, Any]:
    """Run the full Search -> Comments pipeline with conservative quota protection."""
    validated = validate_pipeline_inputs(
        person_name=person_name,
        channel_name=channel_name,
        keyword=keyword,
        monitoring_mode=monitoring_mode,
        from_date=from_date,
        max_videos=max_videos,
        max_comments_per_video=max_comments_per_video,
        max_pages_per_video=max_pages_per_video,
        comment_order=comment_order,
        max_total_comment_pages=max_total_comment_pages,
        max_estimated_quota_units=max_estimated_quota_units,
        now_utc=now_utc,
        search_order=search_order,
        )
    if type(include_replies) is not bool:
        raise ValueError("include_replies must be a boolean.")

    _validate_int_range(
        max_replies_per_parent,
        "max_replies_per_parent",
        1,
        1000,
    )

    _validate_int_range(
        max_reply_pages_per_parent,
        "max_reply_pages_per_parent",
        1,
        10,
    )

    _validate_int_range(
        max_total_reply_pages,
        "max_total_reply_pages",
        1,
        50,
    )

    if not api_key or not api_key.strip():
        raise ValueError("A non-empty YouTube API key is required.")
    clean_api_key = api_key.strip()

    query_meta_fallback = {
        **validated,
        "combinedQuery": build_search_query(validated["person_name"], validated["keyword"]),
        "publishedAfter": build_published_after(
            validated["monitoring_mode"],
            validated["from_date"],
            now_utc=now_utc,
        ),
        "searchOrder": validated["search_order"],
        "maxVideos": validated["max_videos"],
        "maxCommentsPerVideo": validated["max_comments_per_video"],
        "maxPagesPerVideo": validated["max_pages_per_video"],
        "commentOrder": validated["comment_order"],
        "maxTotalCommentPages": validated["max_total_comment_pages"],
        "maxEstimatedQuotaUnits": validated["max_estimated_quota_units"],
    }

    # Step 1: Search videos using youtube_search_service.py.
    try:
        search_kwargs: dict[str, Any] = {
            "api_key": clean_api_key,
            "person_name": validated["person_name"],
            "channel_name": validated["channel_name"],
            "keyword": validated["keyword"],
            "monitoring_mode": validated["monitoring_mode"],
            "from_date": validated["from_date"],
            "max_results": validated["max_videos"],
            "now_utc": now_utc,
            "search_order": search_order,
        }
        if exclude_irrelevant:
            search_kwargs["exclude_irrelevant"] = True
        search_result = search_videos(**search_kwargs)
    except YouTubeSearchError as exc:
        error_category, pipeline_status = _classify_search_error(exc)
        safe_message = sanitize_message(exc.message, clean_api_key)
        safe_reason = sanitize_message(exc.reason, clean_api_key)
        failure_stage = exc.stage if exc.stage in ("channel_resolution", "video_search") else "search"
        estimated_search_quota_used = _estimate_failed_search_quota(
            exc, validated["channel_name"]
        )
        quota_exhausted_flag = error_category == "quota_exhausted"
        rate_limited_flag = error_category == "rate_limited"

        summary = _compute_summary(
            videos_found=0,
            unique_videos=0,
            duplicate_videos_skipped=0,
            invalid_video_ids_skipped=0,
            video_entries=[],
            estimated_search_quota_used=estimated_search_quota_used,
            estimated_quota_budget=validated["max_estimated_quota_units"],
            max_total_comment_pages=validated["max_total_comment_pages"],
            quota_budget_reached=False,
            total_page_budget_reached=False,
            quota_exhausted=quota_exhausted_flag,
            rate_limited=rate_limited_flag,
        )
        return {
            "status": pipeline_status,
            "failureStage": failure_stage,
            "query": query_meta_fallback,
            "selectedChannel": None,
            "channelOptions": [],
            "summary": summary,
            "executionCompleted": False,
            "allCommentsRetrieved": False,
            "allTopLevelCommentsRetrieved": False,
            "retrievalScope": ("top_level_comments_and_replies" if include_replies else "top_level_comments"),
            "allRepliesRetrieved": None,
            "repliesRetrieved": False,
            "partial": False,
            "truncated": False,
            "isComplete": False,
            "mlClassificationStatus": "pending",
            "videos": [],
            "error": {
                "stage": failure_stage,
                "category": error_category,
                "statusCode": exc.status_code,
                "reason": safe_reason,
                "message": safe_message,
            },
            "message": f"Search stage failed at '{failure_stage}': {safe_message}",
        }

    search_status = search_result.get("status", "ok")
    estimated_search_quota_used = _estimate_actual_search_quota(
        validated["channel_name"], search_status
    )
    estimated_quota_used = estimated_search_quota_used

    query_meta = {
        **search_result.get("query", {}),
        "maxVideos": validated["max_videos"],
        "maxCommentsPerVideo": validated["max_comments_per_video"],
        "maxPagesPerVideo": validated["max_pages_per_video"],
        "commentOrder": validated["comment_order"],
        "maxTotalCommentPages": validated["max_total_comment_pages"],
        "maxEstimatedQuotaUnits": validated["max_estimated_quota_units"],
    }

    if search_status in (
        "ambiguous_channel",
        "channel_confirmation_required",
        "channel_not_found",
    ):
        summary = _compute_summary(
            videos_found=0,
            unique_videos=0,
            duplicate_videos_skipped=0,
            invalid_video_ids_skipped=0,
            video_entries=[],
            estimated_search_quota_used=estimated_search_quota_used,
            estimated_quota_budget=validated["max_estimated_quota_units"],
            max_total_comment_pages=validated["max_total_comment_pages"],
            quota_budget_reached=False,
            total_page_budget_reached=False,
            quota_exhausted=False,
            rate_limited=False,
        )
        return {
            "status": search_status,
            "query": query_meta,
            "selectedChannel": None,
            "channelOptions": search_result.get("channelOptions", []),
            "requiresChannelConfirmation": bool(
                search_result.get(
                    "requiresChannelConfirmation",
                    search_status in ("ambiguous_channel", "channel_confirmation_required"),
                )
            ),
            "summary": summary,
            "executionCompleted": True,
            "allCommentsRetrieved": False,
            "allTopLevelCommentsRetrieved": False,
            "retrievalScope": ("top_level_comments_and_replies" if include_replies else "top_level_comments"),
            "allRepliesRetrieved": None,
            "repliesRetrieved": False,
            "partial": False,
            "truncated": False,
            "isComplete": False,
            "mlClassificationStatus": "pending",
            "videos": [],
            "error": None,
            "message": search_result.get("message", ""),
        }

    raw_videos = search_result.get("videos", [])
    videos_found = len(raw_videos)
    filter_stats = search_result.get("filterStats") or {}
    relevance_filter_enabled = bool(search_result.get("relevanceFilterEnabled", exclude_irrelevant))
    relevance_policy = search_result.get("relevancePolicy")

    # Step 2: Validate & deduplicate extracted video IDs.
    unique_video_list: list[dict[str, Any]] = []
    seen_video_ids: set[str] = set()
    duplicate_videos_skipped = 0
    invalid_video_ids_skipped = 0

    for video in raw_videos:
        vid = _clean_text(video.get("videoId"))
        if not is_video_id(vid):
            invalid_video_ids_skipped += 1
            continue
        if vid in seen_video_ids:
            duplicate_videos_skipped += 1
            continue
        seen_video_ids.add(vid)
        unique_video_list.append({**video, "videoId": vid})

    if not unique_video_list:
        summary = _compute_summary(
            videos_found=videos_found,
            unique_videos=0,
            duplicate_videos_skipped=duplicate_videos_skipped,
            invalid_video_ids_skipped=invalid_video_ids_skipped,
            video_entries=[],
            estimated_search_quota_used=estimated_search_quota_used,
            estimated_quota_budget=validated["max_estimated_quota_units"],
            max_total_comment_pages=validated["max_total_comment_pages"],
            quota_budget_reached=False,
            total_page_budget_reached=False,
            quota_exhausted=False,
            rate_limited=False,
        )
        summary["rawCandidatesCount"] = filter_stats.get("rawCandidatesCount", videos_found)
        summary["excludedWrongChannelCount"] = filter_stats.get("excludedWrongChannelCount", 0)
        summary["excludedBeforeDateCount"] = filter_stats.get("excludedBeforeDateCount", 0)
        summary["excludedIrrelevantCount"] = filter_stats.get("excludedIrrelevantCount", 0)
        summary["relevanceFilterEnabled"] = relevance_filter_enabled
        all_retrieved = invalid_video_ids_skipped == 0
        return {
            "status": "ok",
            "query": query_meta,
            "selectedChannel": search_result.get("selectedChannel"),
            "channelOptions": [],
            "summary": summary,
            "relevanceFilterEnabled": relevance_filter_enabled,
            "relevancePolicy": relevance_policy,
            "executionCompleted": True,
            "allCommentsRetrieved": all_retrieved,
            "allTopLevelCommentsRetrieved": all_retrieved,
            "retrievalScope": ("top_level_comments_and_replies" if include_replies else "top_level_comments"),
            "allRepliesRetrieved": all_retrieved if include_replies else None,
            "repliesRetrieved": False,
            "partial": False,
            "truncated": invalid_video_ids_skipped > 0,
            "isComplete": all_retrieved,
            "mlClassificationStatus": "pending",
            "videos": [],
            "error": None,
            "message": (
                "No valid YouTube videos found after skipping invalid video IDs."
                if invalid_video_ids_skipped
                else search_result.get("message") or "No matching YouTube videos found."
            ),
        }

    # Step 2.5: Optionally fetch batched statistics.commentCount via videos.list (1 unit).
    video_comment_counts: dict[str, int | None] = {}
    estimated_video_stats_quota_used = 0
    video_stats_requests_attempted = 0
    video_stats_status = "not_requested"
    video_stats_error: dict[str, Any] | None = None

    # Step 3: Fetch top-level comments for each unique video within budget.
    video_entries: list[dict[str, Any]] = []
    seen_comment_ids: set[str] = set()
    estimated_comment_pages_attempted = 0
    quota_exhausted = False
    rate_limited = False
    quota_budget_reached = False
    total_page_budget_reached = False
    stop_error_info: dict[str, Any] | None = None

    if include_video_comment_counts:
        remaining_for_stats = validated["max_estimated_quota_units"] - estimated_quota_used
        if remaining_for_stats < VIDEOS_LIST_QUOTA_COST:
            video_stats_status = "skipped_budget_limit"
            quota_budget_reached = True
        else:
            try:
                stats_res = fetch_video_comment_counts(
                    clean_api_key,
                    [v["videoId"] for v in unique_video_list],
                )
                video_stats_requests_attempted = int(stats_res.get("requestsAttempted", 0) or 0)
                estimated_video_stats_quota_used = (
                    video_stats_requests_attempted * VIDEOS_LIST_QUOTA_COST
                )
                estimated_quota_used += estimated_video_stats_quota_used
                video_comment_counts = stats_res.get("counts", {})
                video_stats_status = "ok"
            except YouTubeSearchError as exc:
                video_stats_requests_attempted = max(
                    1, int(exc.estimated_quota_attempted or 1)
                )
                estimated_video_stats_quota_used = (
                    video_stats_requests_attempted * VIDEOS_LIST_QUOTA_COST
                )
                estimated_quota_used += estimated_video_stats_quota_used
                video_stats_status = "failed"
                video_stats_error = {
                    "stage": "video_statistics",
                    "statusCode": exc.status_code,
                    "reason": sanitize_message(exc.reason, clean_api_key),
                    "message": sanitize_message(exc.message, clean_api_key),
                }
                if _is_daily_quota_error(exc.reason):
                    quota_exhausted = True
                    stop_error_info = video_stats_error
                elif _is_rate_limit_error(exc.reason):
                    rate_limited = True
                    stop_error_info = video_stats_error

    for video in unique_video_list:
        reported_total_comments = video_comment_counts.get(video["videoId"])
        if quota_exhausted:
            video_entries.append(
                _build_video_entry(
                    video,
                    comment_status="skipped_quota_exceeded",
                    total_video_comments=reported_total_comments,
                    message="Skipped because YouTube Data API quota was exhausted.",
                )
            )
            continue

        if rate_limited:
            video_entries.append(
                _build_video_entry(
                    video,
                    comment_status="skipped_rate_limited",
                    total_video_comments=reported_total_comments,
                    message="Skipped because YouTube Data API returned a temporary rate limit.",
                )
            )
            continue

        remaining_pages = validated["max_total_comment_pages"] - estimated_comment_pages_attempted
        remaining_quota = validated["max_estimated_quota_units"] - estimated_quota_used

        if remaining_pages <= 0:
            total_page_budget_reached = True
        if remaining_quota < COMMENT_THREAD_PAGE_QUOTA_COST:
            quota_budget_reached = True

        allowed_pages = min(
            validated["max_pages_per_video"],
            max(0, remaining_pages),
            max(0, remaining_quota // COMMENT_THREAD_PAGE_QUOTA_COST),
        )
        if allowed_pages <= 0:
            video_entries.append(
                _build_video_entry(
                    video,
                    comment_status="skipped_budget_limit",
                    total_video_comments=reported_total_comments,
                    message=(
                        "Skipped because the configured comment page or estimated "
                        "quota budget was reached."
                    ),
                )
            )
            continue

        page_size = min(validated["max_comments_per_video"], MAX_COMMENTS_PER_CALL)

        try:
            comment_result = fetch_video_comments(
                api_key=clean_api_key,
                video_id=video["videoId"],
                max_results=page_size,
                max_comments=validated["max_comments_per_video"],
                max_pages=allowed_pages,
                order=validated["comment_order"],
            )
        except YouTubeSearchError as exc:
            # Failed first-page request still counts as 1 attempted page/unit.
            estimated_comment_pages_attempted += 1
            estimated_quota_used += COMMENT_THREAD_PAGE_QUOTA_COST
            err_payload = {
                "statusCode": exc.status_code,
                "reason": exc.reason,
                "message": exc.message,
            }
            video_entries.append(
                _build_video_entry(
                    video,
                    comment_status="failed",
                    total_video_comments=reported_total_comments,
                    estimated_pages_attempted=1,
                    partial=False,
                    is_complete=False,
                    error=err_payload,
                    message=exc.message,
                )
            )
            if _is_daily_quota_error(exc.reason):
                quota_exhausted = True
                stop_error_info = err_payload
            elif _is_rate_limit_error(exc.reason):
                rate_limited = True
                stop_error_info = err_payload
            continue

        c_status = comment_result.get("status", "ok")
        c_pages_fetched = int(comment_result.get("pagesFetched", 0) or 0)
        c_error = comment_result.get("error")
        raw_sfb = comment_result.get("startedFromBeginning")
        started_from_beginning = raw_sfb if isinstance(raw_sfb, bool) else None
        pages_attempted = _resolve_attempted_pages(
            comment_result,
            allowed_pages=allowed_pages,
            status=c_status,
        )
        estimated_comment_pages_attempted += pages_attempted
        estimated_quota_used += pages_attempted * COMMENT_THREAD_PAGE_QUOTA_COST

        if c_status in ("comments_disabled", "video_not_found"):
            video_entries.append(
                _build_video_entry(
                    video,
                    comment_status=c_status,
                    total_video_comments=reported_total_comments,
                    page_total_results=comment_result.get("pageTotalResults"),
                    pages_fetched=c_pages_fetched,
                    estimated_pages_attempted=pages_attempted,
                    has_more_comments=None,
                    next_page_token=None,
                    partial=False,
                    is_complete=False,
                    started_from_beginning=started_from_beginning,
                    message=comment_result.get("message", ""),
                )
            )
            continue

        if c_status == "partial":
            unique_comments, cross_dups = _deduplicate_comments(
                comment_result.get("comments", []), seen_comment_ids
            )
            total_dups = int(comment_result.get("duplicatesSkipped", 0) or 0) + cross_dups

            video_entries.append(
                _build_video_entry(
                    video,
                    comment_status="partial",
                    comments=unique_comments,
                    total_video_comments=reported_total_comments,
                    page_total_results=comment_result.get("pageTotalResults"),
                    pages_fetched=c_pages_fetched,
                    estimated_pages_attempted=pages_attempted,
                    duplicates_skipped=total_dups,
                    has_more_comments=comment_result.get("hasMore"),
                    next_page_token=comment_result.get("nextPageToken"),
                    partial=True,
                    is_complete=False,
                    started_from_beginning=started_from_beginning,
                    repeated_page_token_detected=bool(
                        comment_result.get("repeatedPageTokenDetected", False)
                    ),
                    error=c_error,
                    message=comment_result.get("message", ""),
                )
            )

            if isinstance(c_error, dict):
                if _is_daily_quota_error(c_error.get("reason")):
                    quota_exhausted = True
                    stop_error_info = c_error
                elif _is_rate_limit_error(c_error.get("reason")):
                    rate_limited = True
                    stop_error_info = c_error
            continue

        # c_status == "ok"
        raw_comment_list = comment_result.get("comments", [])
        raw_fetched_count = comment_result.get("fetchedCount")
        if (
            isinstance(raw_fetched_count, int)
            and not isinstance(raw_fetched_count, bool)
            and raw_fetched_count >= 0
        ):
            service_fetched_count = raw_fetched_count
        else:
            service_fetched_count = len(raw_comment_list)

        unique_comments, cross_dups = _deduplicate_comments(
            raw_comment_list, seen_comment_ids
        )
        total_dups = int(comment_result.get("duplicatesSkipped", 0) or 0) + cross_dups

        has_more = comment_result.get("hasMore")
        repeated_tok = bool(comment_result.get("repeatedPageTokenDetected", False))
        raw_complete = comment_result.get(
            "allTopLevelCommentsRetrieved",
            comment_result.get("isComplete", False),
        )
        v_complete = (
            bool(raw_complete)
            and has_more is False
            and not repeated_tok
            and started_from_beginning is not False
        )

        if unique_comments:
            v_comment_status = "ok"
        elif v_complete:
            v_comment_status = "empty"
        else:
            v_comment_status = "empty_incomplete"

        # Mark limited_by_budget ONLY when local budget reduced allowed_pages below
        # max_pages_per_video and prevented fetching further pages before max_comments_per_video
        # was independently reached.
        limited_by_budget = (
            has_more is True
            and not repeated_tok
            and allowed_pages < validated["max_pages_per_video"]
            and pages_attempted >= allowed_pages
            and service_fetched_count < validated["max_comments_per_video"]
        )

        video_entries.append(
            _build_video_entry(
                video,
                comment_status=v_comment_status,
                comments=unique_comments,
                total_video_comments=reported_total_comments,
                page_total_results=comment_result.get("pageTotalResults"),
                pages_fetched=c_pages_fetched,
                estimated_pages_attempted=pages_attempted,
                duplicates_skipped=total_dups,
                has_more_comments=has_more,
                next_page_token=comment_result.get("nextPageToken"),
                partial=False,
                is_complete=v_complete,
                limited_by_budget=limited_by_budget,
                started_from_beginning=started_from_beginning,
                repeated_page_token_detected=repeated_tok,
                message=comment_result.get("message", ""),
            )
        )
    reply_collection_summary = {
        "totalRepliesFetched": 0,
        "replyPagesAttempted": 0,
        "remainingEstimatedQuotaUnits": max(
            0,
            validated["max_estimated_quota_units"] - estimated_quota_used,
        ),
        "quotaExhausted": quota_exhausted,
        "rateLimited": rate_limited,
    }

    estimated_reply_quota_used = 0

    if include_replies:
        remaining_reply_quota = max(
            0,
            validated["max_estimated_quota_units"] - estimated_quota_used,
        )

        reply_collection_summary = _collect_video_replies(
            api_key=clean_api_key,
            video_entries=video_entries,
            max_replies_per_parent=max_replies_per_parent,
            max_reply_pages_per_parent=max_reply_pages_per_parent,
            max_total_reply_pages=max_total_reply_pages,
            remaining_quota=remaining_reply_quota,
            quota_exhausted=quota_exhausted,
            rate_limited=rate_limited,
        )

        estimated_reply_quota_used = sum(
            result.get("estimatedQuotaUsed", 0)
            for video in video_entries
            for result in video.get("replyResults", [])
        )

        quota_exhausted = reply_collection_summary["quotaExhausted"]
        rate_limited = reply_collection_summary["rateLimited"]
    summary = _compute_summary(
        videos_found=videos_found,
        unique_videos=len(unique_video_list),
        duplicate_videos_skipped=duplicate_videos_skipped,
        invalid_video_ids_skipped=invalid_video_ids_skipped,
        video_entries=video_entries,
        estimated_search_quota_used=estimated_search_quota_used,
        estimated_video_stats_quota_used=estimated_video_stats_quota_used,
        estimated_reply_quota_used=estimated_reply_quota_used,
        video_stats_requests_attempted=video_stats_requests_attempted,
        video_stats_status=video_stats_status,
        video_stats_error=video_stats_error,
        estimated_quota_budget=validated["max_estimated_quota_units"],
        max_total_comment_pages=validated["max_total_comment_pages"],
        quota_budget_reached=quota_budget_reached,
        total_page_budget_reached=total_page_budget_reached,
        quota_exhausted=quota_exhausted,
        rate_limited=rate_limited,
    )

    reply_results = [
        result for video in video_entries
        for result in video.get("replyResults", [])
    ]
    reply_problem = any(
        result.get("status") != "ok"
        or result.get("partial")
        or result.get("error") is not None
        or result.get("limitedByBudget")
        or result.get("repeatedPageTokenDetected")
        for result in reply_results
    )
    replies_incomplete = any(
        result.get("allRepliesForParentRetrieved") is not True
        for result in reply_results
    )
    summary["replyParentsIncomplete"] = sum(
        result.get("allRepliesForParentRetrieved") is not True
        for result in reply_results
    )
    summary["rawCandidatesCount"] = filter_stats.get("rawCandidatesCount", videos_found)
    summary["excludedWrongChannelCount"] = filter_stats.get("excludedWrongChannelCount", 0)
    summary["excludedBeforeDateCount"] = filter_stats.get("excludedBeforeDateCount", 0)
    summary["excludedIrrelevantCount"] = filter_stats.get("excludedIrrelevantCount", 0)
    summary["relevanceFilterEnabled"] = relevance_filter_enabled
    summary["workSkippedDueToBudget"] = (
        summary["workSkippedDueToBudget"]
        or video_stats_status == "skipped_budget_limit"
        or any(result.get("limitedByBudget") for result in reply_results)
    )
    if stop_error_info is None:
        stop_error_info = next(
            (result.get("error") for result in reply_results
             if result.get("quotaExceeded") or result.get("rateLimited")),
            None,
        )
    any_problem = (
        reply_problem
        or video_stats_status in ("failed", "skipped_budget_limit")
        or
        summary["videosPartial"] > 0
        or summary["videosFailed"] > 0
        or summary["videosSkippedBudget"] > 0
        or summary["videosSkippedQuota"] > 0
        or summary["videosSkippedRateLimit"] > 0
        or quota_exhausted
        or rate_limited
    )
    truncated = (
        replies_incomplete
        or quota_exhausted
        or rate_limited
        or summary["videosSkippedBudget"] > 0
        or summary["videosLimitedByBudget"] > 0
        or summary["videosSkippedQuota"] > 0
        or summary["videosSkippedRateLimit"] > 0
        or invalid_video_ids_skipped > 0
        or any(v["hasMoreComments"] is True or v["repeatedPageTokenDetected"] for v in video_entries)
    )
    execution_completed = not quota_exhausted and not rate_limited
    all_comments_retrieved = (
        invalid_video_ids_skipped == 0
        and summary["videosPartial"] == 0
        and summary["videosFailed"] == 0
        and summary["videosSkippedBudget"] == 0
        and summary["videosSkippedQuota"] == 0
        and summary["videosSkippedRateLimit"] == 0
        and summary["videosCommentsDisabled"] == 0
        and summary["videosUnavailable"] == 0
        and summary["videosEmptyIncomplete"] == 0
        and all(v["isComplete"] for v in video_entries)
    )

    if quota_exhausted:
        pipeline_status = "quota_exceeded"
        message = (
            "Pipeline stopped early because YouTube Data API quota was exhausted. "
            f"Preserved {summary['totalCommentsFetched']} comment(s) across "
            f"{summary['videosProcessed']} processed video(s)."
        )
    elif rate_limited:
        pipeline_status = "rate_limited"
        message = (
            "Pipeline stopped early because YouTube Data API returned a temporary rate limit. "
            f"Preserved {summary['totalCommentsFetched']} comment(s) across "
            f"{summary['videosProcessed']} processed video(s)."
        )
    elif any_problem:
        pipeline_status = "partial"
        message = (
            f"Pipeline finished with partial/skipped results "
            f"({summary['totalCommentsFetched']} comment(s) fetched across "
            f"{summary['videosProcessed']} processed video(s))."
        )
    elif not all_comments_retrieved:
        pipeline_status = "ok"
        if summary["videosLimitedByBudget"] > 0:
            message = (
                "Pipeline execution completed; some videos were intentionally limited "
                "by the configured local page/quota budget."
            )
        else:
            message = (
                "Pipeline execution completed, though some videos have additional "
                "unfetched top-level comments, disabled comments, unavailable threads, "
                "or unknown availability."
            )
    else:
        pipeline_status = "ok"
        message = ""

    if include_replies:
        if replies_incomplete:
            message = (message + " Some replies of fetched comments were not retrieved.").strip()
        elif reply_results:
            message = (message + " Replies of fetched comments were retrieved.").strip()
    elif message:
        message += " Replies were not requested."
    if video_stats_status == "failed":
        message = (message + " Video statistics retrieval failed.").strip()

    return {
        "status": pipeline_status,
        "query": query_meta,
        "selectedChannel": search_result.get("selectedChannel"),
        "channelOptions": [],
        "summary": summary,
        "relevanceFilterEnabled": relevance_filter_enabled,
        "relevancePolicy": relevance_policy,
        "executionCompleted": execution_completed,
        # Legacy aliases: top-level comment completeness only (reply completeness is separate).
        "allCommentsRetrieved": all_comments_retrieved,
        "allTopLevelCommentsRetrieved": all_comments_retrieved,
        "retrievalScope": (
            "top_level_comments_and_replies"
            if include_replies
            else "top_level_comments"
        ),
        "repliesRetrieved": any(
            v.get("fetchedReplyCount", 0) > 0
            for v in video_entries
        ),
        "allRepliesRetrieved": (
            all(
                result.get("allRepliesForParentRetrieved") is True
                for video in video_entries
                for result in video.get("replyResults", [])
            )
            if include_replies
            else None
        ),
        "partial": any_problem,
        "truncated": truncated,
        "isComplete": all_comments_retrieved,
        "mlClassificationStatus": "pending",
        "videos": video_entries,
        "error": stop_error_info,
        "message": message,
    }
