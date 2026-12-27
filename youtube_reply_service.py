
"""Reusable YouTube reply fetching service for HarmLock."""

import re
from typing import Any
from urllib.parse import urlencode

from youtube_search_service import (
    _api_get_json,
    YouTubeSearchError,
    sanitize_message,
)

REPLIES_ENDPOINT = "https://www.googleapis.com/youtube/v3/comments"
REPLY_PAGE_QUOTA_COST = 1


def validate_reply_inputs(
    video_id,
    parent_comment_id,
    max_results=20,
    page_token=None,
):
    if not isinstance(video_id, str) or not re.fullmatch(
        r"[A-Za-z0-9_-]{11}", video_id
    ):
        raise ValueError("Invalid YouTube video ID.")

    if not isinstance(parent_comment_id, str) or not re.fullmatch(
        r"[A-Za-z0-9_.-]+", parent_comment_id
    ):
        raise ValueError("Invalid parent comment ID.")

    if type(max_results) is not int or not 1 <= max_results <= 100:
        raise ValueError("max_results must be between 1 and 100.")

    if page_token is not None:
        if (
            not isinstance(page_token, str)
            or not page_token
            or any(ch.isspace() for ch in page_token)
        ):
            raise ValueError("Invalid page token.")


def invalid_response():
    return YouTubeSearchError(
        "Malformed YouTube reply response.",
        reason="invalidResponse",
        stage="reply_fetch",
        estimated_quota_attempted=1,
    )


def normalize_reply_item(
    item: dict[str, Any],
    video_id: str,
    parent_comment_id: str,
) -> dict[str, Any]:

    if not isinstance(item, dict):
        raise invalid_response()

    reply_id = item.get("id")
    snippet = item.get("snippet")

    if (
        not isinstance(reply_id, str)
        or not reply_id.strip()
        or not isinstance(snippet, dict)
    ):
        raise invalid_response()

    if snippet.get("parentId") != parent_comment_id:
        raise invalid_response()

    if snippet.get("videoId", video_id) != video_id:
        raise invalid_response()

    text = snippet.get("textOriginal")

    if text is None:
        text = snippet.get("textDisplay")

    if not isinstance(text, str):
        raise invalid_response()

    author_channel = snippet.get("authorChannelId") or {}

    if not isinstance(author_channel, dict):
        raise invalid_response()

    author_name = snippet.get("authorDisplayName") or "Unknown author"
    author_id = author_channel.get("value") or ""
    published = snippet.get("publishedAt") or ""
    updated = snippet.get("updatedAt") or ""

    if not all(
        isinstance(value, str)
        for value in (author_name, author_id, published, updated)
    ):
        raise invalid_response()

    likes = snippet.get("likeCount")

    if type(likes) is not int or likes < 0:
        likes = None

    return {
        "videoId": video_id,
        "commentId": reply_id,
        "parentCommentId": parent_comment_id,
        "commentType": "reply",
        "authorName": author_name,
        "authorChannelId": author_id,
        "commentText": text,
        "publishedAt": published,
        "updatedAt": updated,
        "likeCount": likes,
        "youtubeCommentUrl": (
            "https://www.youtube.com/watch?"
            + urlencode({"v": video_id, "lc": reply_id})
        ),
    }


def fetch_replies_page(
    api_key: str,
    video_id: str,
    parent_comment_id: str,
    max_results: int = 20,
    page_token: str | None = None,
) -> dict[str, Any]:

    validate_reply_inputs(
        video_id,
        parent_comment_id,
        max_results,
        page_token,
    )

    params = {
        "part": "snippet",
        "parentId": parent_comment_id,
        "maxResults": max_results,
        "textFormat": "plainText",
    }

    if page_token:
        params["pageToken"] = page_token

    try:
        payload = _api_get_json(
            REPLIES_ENDPOINT,
            params,
            api_key,
        )

        if not isinstance(payload, dict):
            raise invalid_response()

        items = payload.get("items")

        if not isinstance(items, list) or len(items) > max_results:
            raise invalid_response()

        next_token = payload.get("nextPageToken")

        if next_token is not None and (
            not isinstance(next_token, str)
            or not next_token
            or any(ch.isspace() for ch in next_token)
        ):
            raise invalid_response()

        replies = []
        seen_ids = set()
        duplicates = 0

        for item in items:
            reply = normalize_reply_item(
                item,
                video_id,
                parent_comment_id,
            )

            reply_id = reply["commentId"]

            if reply_id in seen_ids:
                duplicates += 1
                continue

            seen_ids.add(reply_id)
            replies.append(reply)

        repeated_token = (
            next_token is not None
            and next_token == page_token
        )

        return {
            "status": "ok",
            "videoId": video_id,
            "parentCommentId": parent_comment_id,
            "retrievalScope": "replies_for_one_parent",
            "replies": replies,
            "fetchedReplyCount": len(replies),
            "duplicatesSkipped": duplicates,
            "pagesAttempted": 1,
            "pagesFetched": 1,
            "estimatedQuotaUsed": REPLY_PAGE_QUOTA_COST,
            "nextPageToken": None if repeated_token else next_token,
            "hasMore": None if repeated_token else bool(next_token),
            "repeatedPageTokenDetected": repeated_token,
            "startedFromBeginning": page_token is None,
            "allRepliesForParentRetrieved": (
                page_token is None and next_token is None
            ),
            "error": None,
        }

    except YouTubeSearchError as exc:
        reason = sanitize_message(exc.reason, api_key)

        if reason in ("quotaExceeded", "dailyLimitExceeded"):
            status = "quota_exceeded"
        elif reason in (
            "rateLimitExceeded",
            "userRateLimitExceeded",
        ) or exc.status_code == 429:
            status = "rate_limited"
        elif reason == "commentNotFound":
            status = "parent_not_found"
        elif reason == "commentsDisabled":
            status = "comments_disabled"
        else:
            status = "failed"

        return {
            "status": status,
            "videoId": video_id,
            "parentCommentId": parent_comment_id,
            "retrievalScope": "replies_for_one_parent",
            "replies": [],
            "fetchedReplyCount": 0,
            "duplicatesSkipped": 0,
            "pagesAttempted": 1,
            "pagesFetched": 0,
            "estimatedQuotaUsed": REPLY_PAGE_QUOTA_COST,
            "nextPageToken": page_token,
            "hasMore": None,
            "repeatedPageTokenDetected": False,
            "startedFromBeginning": page_token is None,
            "allRepliesForParentRetrieved": False,
            "error": {
                "reason": reason,
                "statusCode": exc.status_code,
                "message": sanitize_message(exc, api_key),
            },
        }

def fetch_parent_replies(
    api_key: str,
    video_id: str,
    parent_comment_id: str,
    max_results: int = 100,
    max_pages: int = 3,
    max_replies: int = 300,
    max_quota_units: int = 3,
    page_token: str | None = None,
) -> dict[str, Any]:
    """Fetch multiple reply pages within explicit limits."""

    validate_reply_inputs(
        video_id, parent_comment_id, max_results, page_token
    )

    limits = [
        ("max_pages", max_pages, 1, 10),
        ("max_replies", max_replies, 1, 1000),
        ("max_quota_units", max_quota_units, 0, 10),
    ]

    for name, value, minimum, maximum in limits:
        if type(value) is not int or not minimum <= value <= maximum:
            raise ValueError(
                f"{name} must be between {minimum} and {maximum}."
            )

    replies = []
    seen_ids = set()
    seen_tokens = set()

    duplicates = 0
    pages_attempted = 0
    pages_fetched = 0
    quota_used = 0

    current_token = page_token
    has_more = None
    repeated_token = False
    complete = False
    limited_by_budget = False
    stop_reason = None
    error = None
    status = "ok"

    while True:

        if len(replies) >= max_replies:
            stop_reason = "reply_limit"
            break

        if pages_attempted >= max_pages:
            stop_reason = "page_limit"
            break

        if quota_used + REPLY_PAGE_QUOTA_COST > max_quota_units:
            limited_by_budget = True
            stop_reason = "quota_budget_limit"
            if pages_fetched == 0:
                status = "skipped_budget_limit"
            break

        if current_token is not None:
            seen_tokens.add(current_token)

        remaining_replies = max_replies - len(replies)

        page = fetch_replies_page(
            api_key=api_key,
            video_id=video_id,
            parent_comment_id=parent_comment_id,
            max_results=min(max_results, remaining_replies),
            page_token=current_token,
        )

        pages_attempted += page["pagesAttempted"]
        pages_fetched += page["pagesFetched"]
        quota_used += page["estimatedQuotaUsed"]

        if page["status"] != "ok":
            error = page["error"]
            stop_reason = page["status"]
            status = "partial" if pages_fetched else page["status"]
            has_more = None
            break

        duplicates += page["duplicatesSkipped"]

        for reply in page["replies"]:
            reply_id = reply["commentId"]

            if reply_id in seen_ids:
                duplicates += 1
                continue

            seen_ids.add(reply_id)
            replies.append(reply)

        next_token = page["nextPageToken"]

        if page["repeatedPageTokenDetected"] or (
            next_token is not None
            and next_token in seen_tokens
        ):
            repeated_token = True
            current_token = None
            has_more = None
            stop_reason = "repeated_page_token"
            status = "partial"
            break

        current_token = next_token
        has_more = page["hasMore"]

        if next_token is None:
            complete = page_token is None
            stop_reason = (
                "all_pages_retrieved"
                if complete
                else "resumed_pages_finished"
            )
            break

    return {
        "status": status,
        "videoId": video_id,
        "parentCommentId": parent_comment_id,
        "retrievalScope": "replies_for_one_parent",
        "replies": replies,
        "fetchedReplyCount": len(replies),
        "duplicatesSkipped": duplicates,
        "pagesAttempted": pages_attempted,
        "pagesFetched": pages_fetched,
        "estimatedQuotaUsed": quota_used,
        "remainingEstimatedQuotaUnits": (
            max_quota_units - quota_used
        ),
        "nextPageToken": current_token,
        "hasMore": has_more,
        "repeatedPageTokenDetected": repeated_token,
        "startedFromBeginning": page_token is None,
        "allRepliesForParentRetrieved": complete,
        "limitedByBudget": limited_by_budget,
        "truncated": not complete,
        "partial": status == "partial",
        "quotaExceeded": stop_reason == "quota_exceeded",
        "rateLimited": stop_reason == "rate_limited",
        "stopReason": stop_reason,
        "error": error,
    }
