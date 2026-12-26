"""Reusable YouTube Data API v3 comment fetching service for HarmLock (F3).

Fetches top-level comments only (preserving replyCount for future reply
support) using Python's standard library modules. Reuses the existing API,
SSL verification, and key-redaction helpers from youtube_search_service.py.
"""

import re
from typing import Any

from youtube_search_service import (
    YouTubeSearchError,
    _api_get_json,
    _clean_text,
    load_api_key,
)

COMMENTS_ENDPOINT = "https://www.googleapis.com/youtube/v3/commentThreads"

DEFAULT_MAX_RESULTS = 20
MIN_RESULTS = 1
MAX_COMMENTS_PER_CALL = 100

DEFAULT_MAX_PAGES = 1
MAX_ALLOWED_PAGES = 10
MAX_ALLOWED_TOTAL_COMMENTS = MAX_COMMENTS_PER_CALL * MAX_ALLOWED_PAGES

VALID_ORDERS = ("relevance", "time")
VIDEO_ID_PATTERN = re.compile(r"^[A-Za-z0-9_-]{11}$")

__all__ = [
    "COMMENTS_ENDPOINT",
    "DEFAULT_MAX_PAGES",
    "DEFAULT_MAX_RESULTS",
    "MAX_ALLOWED_PAGES",
    "MAX_ALLOWED_TOTAL_COMMENTS",
    "MAX_COMMENTS_PER_CALL",
    "MIN_RESULTS",
    "VALID_ORDERS",
    "YouTubeSearchError",
    "fetch_comments_page",
    "fetch_video_comments",
    "is_video_id",
    "load_api_key",
    "normalize_comment_item",
    "validate_comment_inputs",
]


def is_video_id(value: str | None) -> bool:
    """Return True if value matches YouTube's 11-character video ID format."""
    return bool(VIDEO_ID_PATTERN.match(_clean_text(value)))


def _validate_positive_int(
    value: object,
    field_name: str,
    min_value: int,
    max_value: int,
) -> int:
    """Validate an integer parameter while rejecting booleans and bad ranges."""
    if (
        isinstance(value, bool)
        or not isinstance(value, int)
        or not (min_value <= value <= max_value)
    ):
        raise ValueError(
            f"{field_name} must be an integer between {min_value} and {max_value}."
        )
    return value


def _safe_int(value: object, default: int = 0) -> int:
    """Convert numeric API fields like likeCount/totalReplyCount safely."""
    if isinstance(value, bool):
        return default
    try:
        return int(value)  # type: ignore[arg-type]
    except (TypeError, ValueError):
        return default


def validate_comment_inputs(
    video_id: str | None,
    max_results: int = DEFAULT_MAX_RESULTS,
    order: str | None = "relevance",
    page_token: str | None = None,
    max_pages: int = DEFAULT_MAX_PAGES,
    max_comments: int | None = None,
) -> dict[str, Any]:
    """Validate and clean comment-fetching inputs before making any API call."""
    clean_video_id = _clean_text(video_id)
    if not clean_video_id:
        raise ValueError("Please provide a YouTube video ID.")
    if not is_video_id(clean_video_id):
        raise ValueError(
            "Invalid YouTube video ID format. Use an 11-character video ID "
            "(letters, numbers, '-' or '_', e.g., OE1aiGDYRLE)."
        )

    valid_max_results = _validate_positive_int(
        max_results, "max_results", MIN_RESULTS, MAX_COMMENTS_PER_CALL
    )
    valid_max_pages = _validate_positive_int(
        max_pages, "max_pages", 1, MAX_ALLOWED_PAGES
    )

    valid_max_comments: int | None = None
    if max_comments is not None:
        valid_max_comments = _validate_positive_int(
            max_comments, "max_comments", MIN_RESULTS, MAX_ALLOWED_TOTAL_COMMENTS
        )

    clean_order = _clean_text(order).lower()
    if clean_order not in VALID_ORDERS:
        raise ValueError(
            f"Invalid order '{clean_order}'. Use 'relevance' or 'time'."
        )

    clean_page_token = _clean_text(page_token)
    if any(ch.isspace() for ch in clean_page_token):
        raise ValueError("Invalid page_token: must not contain whitespace.")

    return {
        "video_id": clean_video_id,
        "max_results": valid_max_results,
        "order": clean_order,
        "page_token": clean_page_token,
        "max_pages": valid_max_pages,
        "max_comments": valid_max_comments,
    }


def normalize_comment_item(
    item: dict[str, Any],
    fallback_video_id: str = "",
) -> dict[str, Any]:
    """Convert a YouTube commentThread item into a HarmLock JSON-ready dict.

    Preserves the author's original UTF-8 text (Malayalam, English, Manglish,
    emojis, masked words, punctuation, and spacing) without modification.
    """
    thread_snippet = item.get("snippet", {}) if isinstance(item.get("snippet"), dict) else {}
    top_comment = (
        thread_snippet.get("topLevelComment", {})
        if isinstance(thread_snippet.get("topLevelComment"), dict)
        else {}
    )
    snippet = (
        top_comment.get("snippet", {})
        if isinstance(top_comment.get("snippet"), dict)
        else {}
    )

    video_id = str(
        snippet.get("videoId")
        or thread_snippet.get("videoId")
        or fallback_video_id
        or ""
    )
    comment_id = str(top_comment.get("id") or item.get("id") or "")

    # Prefer textOriginal so exact characters/spacing/emojis/masked words are preserved.
    raw_text = snippet.get("textOriginal")
    if raw_text is None or raw_text == "":
        raw_text = snippet.get("textDisplay")
    comment_text = "" if raw_text is None else str(raw_text)

    author_channel_obj = snippet.get("authorChannelId")
    author_channel_id = (
        str(author_channel_obj.get("value", ""))
        if isinstance(author_channel_obj, dict)
        else ""
    )

    author_name = snippet.get("authorDisplayName")
    published_at = snippet.get("publishedAt")
    updated_at = snippet.get("updatedAt")

    comment_url = (
        f"https://www.youtube.com/watch?v={video_id}&lc={comment_id}"
        if video_id and comment_id
        else ""
    )

    return {
        "videoId": video_id,
        "commentId": comment_id,
        "authorName": "Unknown author" if not author_name else str(author_name),
        "authorChannelId": author_channel_id,
        "commentText": comment_text,
        "publishedAt": "" if published_at is None else str(published_at),
        "updatedAt": "" if updated_at is None else str(updated_at),
        "likeCount": _safe_int(snippet.get("likeCount"), default=0),
        "replyCount": _safe_int(thread_snippet.get("totalReplyCount"), default=0),
        "youtubeCommentUrl": comment_url,
    }


def _build_query_meta(validated: dict[str, Any]) -> dict[str, Any]:
    """Return a clean summary of active query settings without any secret data."""
    return {
        "videoId": validated["video_id"],
        "maxResults": validated["max_results"],
        "maxPages": validated["max_pages"],
        "maxComments": validated["max_comments"],
        "order": validated["order"],
        "initialPageToken": validated["page_token"] or None,
    }


def fetch_comments_page(
    api_key: str,
    video_id: str | None,
    max_results: int = DEFAULT_MAX_RESULTS,
    order: str | None = "relevance",
    page_token: str | None = None,
) -> dict[str, Any]:
    """Fetch a single page of top-level comments (1 YouTube API quota unit).

    Returns a structured dictionary with status:
    - "ok": page fetched successfully (comments may be empty)
    - "comments_disabled": video owner disabled comments (HTTP 403 commentsDisabled)
    - "video_not_found": video does not exist, is private, or was removed (HTTP 404)

    Raises sanitized YouTubeSearchError for quota, network, or other API failures.
    """
    validated = validate_comment_inputs(
        video_id=video_id,
        max_results=max_results,
        order=order,
        page_token=page_token,
        max_pages=1,
        max_comments=None,
    )

    if not api_key or not api_key.strip():
        raise ValueError("A non-empty YouTube API key is required.")
    clean_api_key = api_key.strip()

    params: dict[str, Any] = {
        "part": "snippet",
        "videoId": validated["video_id"],
        "maxResults": validated["max_results"],
        "order": validated["order"],
        "textFormat": "plainText",
    }
    if validated["page_token"]:
        params["pageToken"] = validated["page_token"]

    try:
        data = _api_get_json(COMMENTS_ENDPOINT, params, clean_api_key)
    except YouTubeSearchError as exc:
        if exc.status_code == 403 and exc.reason == "commentsDisabled":
            return {
                "status": "comments_disabled",
                "videoId": validated["video_id"],
                "comments": [],
                "fetchedCount": 0,
                "pageTotalResults": None,
                "nextPageToken": None,
                "hasMore": False,
                "pagesFetched": 0,
                "pagesAttempted": 1,
                "message": "Comments are disabled for this video by its owner.",
            }
        if exc.status_code == 404 or exc.reason == "videoNotFound":
            return {
                "status": "video_not_found",
                "videoId": validated["video_id"],
                "comments": [],
                "fetchedCount": 0,
                "pageTotalResults": None,
                "nextPageToken": None,
                "hasMore": False,
                "pagesFetched": 0,
                "pagesAttempted": 1,
                "message": (
                    f"Video '{validated['video_id']}' is unavailable. "
                    "It may not exist, may be private, or may have been removed."
                ),
            }
        raise

    raw_items = data.get("items", [])
    comments = [
        normalize_comment_item(item, fallback_video_id=validated["video_id"])
        for item in raw_items
        if isinstance(item, dict)
    ]

    page_info = data.get("pageInfo") if isinstance(data.get("pageInfo"), dict) else {}
    raw_total = page_info.get("totalResults")
    # Note: pageInfo.totalResults is only YouTube's per-page API value, NOT total video comments.
    page_total_results = None if raw_total is None else _safe_int(raw_total, default=0)

    next_page_token = _clean_text(data.get("nextPageToken")) or None

    return {
        "status": "ok",
        "videoId": validated["video_id"],
        "comments": comments,
        "fetchedCount": len(comments),
        "pageTotalResults": page_total_results,
        "nextPageToken": next_page_token,
        "hasMore": bool(next_page_token),
        "pagesFetched": 1,
        "pagesAttempted": 1,
        "message": "" if comments else "No public top-level comments found on this video.",
    }


def fetch_video_comments(
    api_key: str,
    video_id: str | None,
    max_results: int = DEFAULT_MAX_RESULTS,
    max_comments: int | None = None,
    max_pages: int = DEFAULT_MAX_PAGES,
    order: str | None = "relevance",
    page_token: str | None = None,
) -> dict[str, Any]:
    """Fetch one or more pages of top-level comments with safe pagination.

    Protections:
    - Validates all inputs before making any API call.
    - Caps requests using max_pages (1-10) and optional max_comments (1-1000).
    - Adjusts each page's requested size to the remaining comment limit.
    - Deduplicates comments by commentId across pages.
    - Detects and stops on repeated page tokens to prevent infinite loops.
    - Never discards already-fetched comments if a later page fails; returns
      status="partial" with the sanitized error details instead.
    """
    validated = validate_comment_inputs(
        video_id=video_id,
        max_results=max_results,
        order=order,
        page_token=page_token,
        max_pages=max_pages,
        max_comments=max_comments,
    )

    if not api_key or not api_key.strip():
        raise ValueError("A non-empty YouTube API key is required.")
    clean_api_key = api_key.strip()

    query_meta = _build_query_meta(validated)
    comments: list[dict[str, Any]] = []
    seen_comment_ids: set[str] = set()
    seen_page_tokens: set[str] = set()

    current_token: str | None = validated["page_token"] or None
    pages_fetched = 0
    pages_attempted = 0
    duplicates_skipped = 0
    page_total_results: int | None = None
    has_more = False
    repeated_token_detected = False
    limit_reached = False

    while pages_fetched < validated["max_pages"]:
        if validated["max_comments"] is not None:
            remaining = validated["max_comments"] - len(comments)
            if remaining <= 0:
                limit_reached = True
                break
            page_size = min(validated["max_results"], remaining)
        else:
            page_size = validated["max_results"]

        if current_token:
            seen_page_tokens.add(current_token)

        pages_attempted += 1
        try:
            page = fetch_comments_page(
                api_key=clean_api_key,
                video_id=validated["video_id"],
                max_results=page_size,
                order=validated["order"],
                page_token=current_token,
            )
        except YouTubeSearchError as exc:
            if not comments and pages_fetched == 0:
                raise
            # Preserve already-fetched comments and report a sanitized partial failure.
            return {
                "status": "partial",
                "query": query_meta,
                "videoId": validated["video_id"],
                "comments": comments,
                "fetchedCount": len(comments),
                "pageTotalResults": page_total_results,
                "duplicatesSkipped": duplicates_skipped,
                "pagesFetched": pages_fetched,
                "pagesAttempted": pages_attempted,
                "nextPageToken": current_token,
                "hasMore": True,
                "partial": True,
                "isComplete": False,
                "repeatedPageTokenDetected": False,
                "error": {
                    "statusCode": exc.status_code,
                    "reason": exc.reason,
                    "message": exc.message,
                },
                "message": (
                    f"Partial results returned ({len(comments)} comment(s) fetched "
                    f"across {pages_fetched} page(s)). A later page failed: {exc.message}"
                ),
            }

        page_status = page["status"]
        if page_status in ("comments_disabled", "video_not_found"):
            if not comments and pages_fetched == 0:
                return {
                    **page,
                    "query": query_meta,
                    "duplicatesSkipped": 0,
                    "pagesAttempted": pages_attempted,
                    "partial": False,
                    "isComplete": False,
                    "repeatedPageTokenDetected": False,
                    "error": None,
                }
            # Later page reported disabled/unavailable: keep earlier comments.
            return {
                "status": "partial",
                "query": query_meta,
                "videoId": validated["video_id"],
                "comments": comments,
                "fetchedCount": len(comments),
                "pageTotalResults": page_total_results,
                "duplicatesSkipped": duplicates_skipped,
                "pagesFetched": pages_fetched,
                "pagesAttempted": pages_attempted,
                "nextPageToken": None,
                "hasMore": False,
                "partial": True,
                "isComplete": False,
                "repeatedPageTokenDetected": False,
                "error": {
                    "statusCode": 403 if page_status == "comments_disabled" else 404,
                    "reason": page_status,
                    "message": page["message"],
                },
                "message": (
                    f"Partial results returned ({len(comments)} comment(s) fetched). "
                    f"Fetching stopped: {page['message']}"
                ),
            }

        pages_fetched += 1
        if page["pageTotalResults"] is not None:
            page_total_results = page["pageTotalResults"]

        for comment in page["comments"]:
            cid = comment["commentId"]
            if cid and cid in seen_comment_ids:
                duplicates_skipped += 1
                continue
            if cid:
                seen_comment_ids.add(cid)
            comments.append(comment)
            if validated["max_comments"] is not None and len(comments) >= validated["max_comments"]:
                limit_reached = True
                break

        next_token = page["nextPageToken"]

        if limit_reached:
            if next_token and next_token in seen_page_tokens:
                repeated_token_detected = True
                has_more = False
                current_token = None
            elif next_token:
                has_more = True
                current_token = next_token
            else:
                has_more = False
                current_token = None
            break

        if not next_token:
            has_more = False
            current_token = None
            break

        if next_token in seen_page_tokens:
            repeated_token_detected = True
            has_more = False
            current_token = None
            break

        has_more = True
        current_token = next_token

    if repeated_token_detected:
        message = (
            f"Stopped pagination early because YouTube returned a repeated page token "
            f"({len(comments)} unique comment(s) fetched)."
        )
    elif not comments:
        message = "No public top-level comments found on this video."
    else:
        message = ""

    return {
        "status": "ok",
        "query": query_meta,
        "videoId": validated["video_id"],
        "comments": comments,
        "fetchedCount": len(comments),
        "pageTotalResults": page_total_results,
        "duplicatesSkipped": duplicates_skipped,
        "pagesFetched": pages_fetched,
        "pagesAttempted": pages_attempted,
        "nextPageToken": current_token if has_more else None,
        "hasMore": has_more,
        "partial": False,
        "isComplete": not has_more and not repeated_token_detected,
        "repeatedPageTokenDetected": repeated_token_detected,
        "error": None,
        "message": message,
    }
