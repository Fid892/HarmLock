"""Reusable Search-to-Comments pipeline for HarmLock (F3).

Connects youtube_search_service.py and youtube_comment_service.py without
modifying either service. Independent of FastAPI, databases, frontend UI,
and ML inference.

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

MAX_ALLOWED_TOTAL_COMMENT_PAGES = 50
MAX_ALLOWED_ESTIMATED_QUOTA_UNITS = 10000

SEARCH_LIST_QUOTA_COST = 100
CHANNELS_LIST_QUOTA_COST = 1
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
        if clean_channel.startswith("@"):
            return CHANNELS_LIST_QUOTA_COST
        if clean_channel and not is_channel_id(clean_channel):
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
    """Estimate worst-case YouTube API quota units for the search step.

    - Person/keyword only or raw UC... channel ID: 100 units (1 search.list)
    - Channel @handle: 101 units (1 channels.list + 1 search.list)
    - Plain channel name: 200 units (channel search.list + video search.list)
    """
    clean_channel = _clean_text(channel_name)
    if not clean_channel or is_channel_id(clean_channel):
        return SEARCH_LIST_QUOTA_COST
    if clean_channel.startswith("@"):
        return CHANNELS_LIST_QUOTA_COST + SEARCH_LIST_QUOTA_COST
    return SEARCH_LIST_QUOTA_COST * 2


def _estimate_actual_search_quota(channel_name: str, search_status: str) -> int:
    """Conservatively estimate search quota spent based on returned status."""
    clean_channel = _clean_text(channel_name)
    if search_status in ("ambiguous_channel", "channel_not_found"):
        if clean_channel.startswith("@"):
            return CHANNELS_LIST_QUOTA_COST
        if clean_channel and not is_channel_id(clean_channel):
            return SEARCH_LIST_QUOTA_COST
        return SEARCH_LIST_QUOTA_COST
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
    page_total_results: int | None = None,
    pages_fetched: int = 0,
    estimated_pages_attempted: int = 0,
    duplicates_skipped: int = 0,
    has_more_comments: bool = False,
    next_page_token: str | None = None,
    partial: bool = False,
    is_complete: bool = False,
    repeated_page_token_detected: bool = False,
    error: dict[str, Any] | None = None,
    message: str = "",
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
        # commentThreads.list does not provide true total video comment counts.
        "totalVideoComments": None,
        "pagesFetched": pages_fetched,
        "estimatedCommentPagesAttempted": estimated_pages_attempted,
        "duplicatesSkipped": duplicates_skipped,
        "hasMoreComments": has_more_comments,
        "nextPageToken": next_page_token,
        "partial": partial,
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
    estimated_quota_budget: int,
    max_total_comment_pages: int,
    quota_budget_reached: bool,
    total_page_budget_reached: bool,
    quota_exhausted: bool,
    rate_limited: bool,
) -> dict[str, Any]:
    """Compute summary counts directly from the actual returned video entries.

    Single source of truth prevents double counting:
    - estimatedCommentPagesAttempted = sum(entry["estimatedCommentPagesAttempted"])
    - estimatedQuotaUsed = estimatedSearchQuotaUsed + estimatedCommentPagesAttempted * 1
    All quota figures are estimates, not live Google Cloud quota measurements.
    """
    processed_statuses = {"ok", "empty", "comments_disabled", "video_not_found", "partial", "failed"}
    videos_processed = sum(1 for v in video_entries if v["commentStatus"] in processed_statuses)
    videos_with_comments = sum(1 for v in video_entries if v["fetchedCommentCount"] > 0)
    videos_empty_comments = sum(1 for v in video_entries if v["commentStatus"] == "empty")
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

    total_comments_fetched = sum(v["fetchedCommentCount"] for v in video_entries)
    duplicate_comments_skipped = sum(v["duplicatesSkipped"] for v in video_entries)
    total_comment_pages_fetched = sum(v["pagesFetched"] for v in video_entries)
    estimated_comment_pages_attempted = sum(
        v["estimatedCommentPagesAttempted"] for v in video_entries
    )
    estimated_quota_used = (
        estimated_search_quota_used
        + estimated_comment_pages_attempted * COMMENT_THREAD_PAGE_QUOTA_COST
    )
    remaining_estimated_quota = max(0, estimated_quota_budget - estimated_quota_used)
    remaining_comment_pages = max(0, max_total_comment_pages - estimated_comment_pages_attempted)
    local_quota_budget_consumed = estimated_quota_used >= estimated_quota_budget
    local_page_budget_consumed = estimated_comment_pages_attempted >= max_total_comment_pages
    work_skipped_due_to_budget = videos_skipped_budget > 0

    return {
        "videosFound": videos_found,
        "uniqueVideos": unique_videos,
        "duplicateVideosSkipped": duplicate_videos_skipped,
        "invalidVideoIdsSkipped": invalid_video_ids_skipped,
        "videosProcessed": videos_processed,
        "videosWithComments": videos_with_comments,
        "videosEmptyComments": videos_empty_comments,
        "videosCommentsDisabled": videos_comments_disabled,
        "videosUnavailable": videos_unavailable,
        "videosPartial": videos_partial,
        "videosFailed": videos_failed,
        "videosSkippedBudget": videos_skipped_budget,
        "videosSkippedQuota": videos_skipped_quota,
        "videosSkippedRateLimit": videos_skipped_rate_limit,
        "totalCommentsFetched": total_comments_fetched,
        "duplicateCommentsSkipped": duplicate_comments_skipped,
        "totalCommentPagesFetched": total_comment_pages_fetched,
        "estimatedCommentPagesAttempted": estimated_comment_pages_attempted,
        "maxTotalCommentPages": max_total_comment_pages,
        "remainingCommentPages": remaining_comment_pages,
        "estimatedSearchQuotaUsed": estimated_search_quota_used,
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
        search_result = search_videos(
            api_key=clean_api_key,
            person_name=validated["person_name"],
            channel_name=validated["channel_name"],
            keyword=validated["keyword"],
            monitoring_mode=validated["monitoring_mode"],
            from_date=validated["from_date"],
            max_results=validated["max_videos"],
            now_utc=now_utc,
            search_order=search_order,
        )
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

    if search_status in ("ambiguous_channel", "channel_not_found"):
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
            "summary": summary,
            "executionCompleted": True,
            "allCommentsRetrieved": False,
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
        all_retrieved = invalid_video_ids_skipped == 0
        return {
            "status": "ok",
            "query": query_meta,
            "selectedChannel": search_result.get("selectedChannel"),
            "channelOptions": [],
            "summary": summary,
            "executionCompleted": True,
            "allCommentsRetrieved": all_retrieved,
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

    # Step 3: Fetch top-level comments for each unique video within budget.
    video_entries: list[dict[str, Any]] = []
    seen_comment_ids: set[str] = set()
    estimated_comment_pages_attempted = 0
    quota_exhausted = False
    rate_limited = False
    quota_budget_reached = False
    total_page_budget_reached = False
    stop_error_info: dict[str, Any] | None = None

    for video in unique_video_list:
        if quota_exhausted:
            video_entries.append(
                _build_video_entry(
                    video,
                    comment_status="skipped_quota_exceeded",
                    message="Skipped because YouTube Data API quota was exhausted.",
                )
            )
            continue

        if rate_limited:
            video_entries.append(
                _build_video_entry(
                    video,
                    comment_status="skipped_rate_limited",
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
                    page_total_results=comment_result.get("pageTotalResults"),
                    pages_fetched=c_pages_fetched,
                    estimated_pages_attempted=pages_attempted,
                    has_more_comments=False,
                    next_page_token=None,
                    partial=False,
                    is_complete=False,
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
                    page_total_results=comment_result.get("pageTotalResults"),
                    pages_fetched=c_pages_fetched,
                    estimated_pages_attempted=pages_attempted,
                    duplicates_skipped=total_dups,
                    has_more_comments=bool(comment_result.get("hasMore", True)),
                    next_page_token=comment_result.get("nextPageToken"),
                    partial=True,
                    is_complete=False,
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
        unique_comments, cross_dups = _deduplicate_comments(
            comment_result.get("comments", []), seen_comment_ids
        )
        total_dups = int(comment_result.get("duplicatesSkipped", 0) or 0) + cross_dups
        v_comment_status = "ok" if unique_comments else "empty"

        has_more = bool(comment_result.get("hasMore", False))
        repeated_tok = bool(comment_result.get("repeatedPageTokenDetected", False))
        v_complete = bool(comment_result.get("isComplete", False)) and not has_more and not repeated_tok

        video_entries.append(
            _build_video_entry(
                video,
                comment_status=v_comment_status,
                comments=unique_comments,
                page_total_results=comment_result.get("pageTotalResults"),
                pages_fetched=c_pages_fetched,
                estimated_pages_attempted=pages_attempted,
                duplicates_skipped=total_dups,
                has_more_comments=has_more,
                next_page_token=comment_result.get("nextPageToken"),
                partial=False,
                is_complete=v_complete,
                repeated_page_token_detected=repeated_tok,
                message=comment_result.get("message", ""),
            )
        )

    summary = _compute_summary(
        videos_found=videos_found,
        unique_videos=len(unique_video_list),
        duplicate_videos_skipped=duplicate_videos_skipped,
        invalid_video_ids_skipped=invalid_video_ids_skipped,
        video_entries=video_entries,
        estimated_search_quota_used=estimated_search_quota_used,
        estimated_quota_budget=validated["max_estimated_quota_units"],
        max_total_comment_pages=validated["max_total_comment_pages"],
        quota_budget_reached=quota_budget_reached,
        total_page_budget_reached=total_page_budget_reached,
        quota_exhausted=quota_exhausted,
        rate_limited=rate_limited,
    )

    any_problem = (
        summary["videosPartial"] > 0
        or summary["videosFailed"] > 0
        or summary["videosSkippedBudget"] > 0
        or summary["videosSkippedQuota"] > 0
        or summary["videosSkippedRateLimit"] > 0
        or quota_exhausted
        or rate_limited
    )
    truncated = (
        quota_exhausted
        or rate_limited
        or summary["videosSkippedBudget"] > 0
        or summary["videosSkippedQuota"] > 0
        or summary["videosSkippedRateLimit"] > 0
        or invalid_video_ids_skipped > 0
        or any(v["hasMoreComments"] or v["repeatedPageTokenDetected"] for v in video_entries)
    )
    execution_completed = not quota_exhausted and not rate_limited
    all_comments_retrieved = (
        execution_completed
        and invalid_video_ids_skipped == 0
        and summary["videosPartial"] == 0
        and summary["videosFailed"] == 0
        and summary["videosSkippedBudget"] == 0
        and summary["videosSkippedQuota"] == 0
        and summary["videosSkippedRateLimit"] == 0
        and summary["videosCommentsDisabled"] == 0
        and summary["videosUnavailable"] == 0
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
        message = (
            "Pipeline execution completed, though some videos have additional "
            "unfetched comments, disabled comments, or unavailable threads."
        )
    else:
        pipeline_status = "ok"
        message = ""

    return {
        "status": pipeline_status,
        "query": query_meta,
        "selectedChannel": search_result.get("selectedChannel"),
        "channelOptions": [],
        "summary": summary,
        "executionCompleted": execution_completed,
        "allCommentsRetrieved": all_comments_retrieved,
        "partial": any_problem,
        "truncated": truncated,
        "isComplete": all_comments_retrieved,
        "mlClassificationStatus": "pending",
        "videos": video_entries,
        "error": stop_error_info,
        "message": message,
    }
