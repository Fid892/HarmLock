"""CLI test script for HarmLock's dynamic YouTube comment service (F3).

Imports and reuses youtube_comment_service.py without duplicating its logic.
Validates all inputs BEFORE loading the API key or making any API call.
Supports UTF-8 output (Malayalam, English, Manglish, emojis, masked words)
and never prints or exposes the API key.
"""

import argparse
import json
import sys
from typing import Any

from youtube_comment_service import (
    DEFAULT_MAX_PAGES,
    DEFAULT_MAX_RESULTS,
    YouTubeSearchError,
    fetch_video_comments,
    load_api_key,
    validate_comment_inputs,
)


def configure_utf8_output() -> None:
    """Enable UTF-8 stdout/stderr when supported so Malayalam/emojis display safely."""
    for stream in (sys.stdout, sys.stderr):
        reconfigure = getattr(stream, "reconfigure", None)
        if callable(reconfigure):
            try:
                reconfigure(encoding="utf-8", errors="replace")
            except Exception:
                pass


def build_parser() -> argparse.ArgumentParser:
    """Define supported command-line arguments for comment fetching tests."""
    parser = argparse.ArgumentParser(
        description=(
            "Test dynamic YouTube Data API v3 top-level comment fetching "
            "using youtube_comment_service.py."
        )
    )
    parser.add_argument(
        "--video-id",
        dest="video_id",
        default="",
        help="11-character YouTube video ID (e.g., --video-id OE1aiGDYRLE).",
    )
    parser.add_argument(
        "--max-results",
        dest="max_results",
        type=int,
        default=DEFAULT_MAX_RESULTS,
        help=f"Comments requested per API page (1-100, default: {DEFAULT_MAX_RESULTS}).",
    )
    parser.add_argument(
        "--max-pages",
        dest="max_pages",
        type=int,
        default=DEFAULT_MAX_PAGES,
        help=f"Maximum API pages to fetch (1-10, default: {DEFAULT_MAX_PAGES}).",
    )
    parser.add_argument(
        "--max-comments",
        dest="max_comments",
        type=int,
        default=None,
        help="Optional total cap on unique comments to fetch (1-1000).",
    )
    parser.add_argument(
        "--order",
        default="relevance",
        help="Comment sort order: 'relevance' (default) or 'time' (newest first).",
    )
    parser.add_argument(
        "--page-token",
        dest="page_token",
        default="",
        help="Optional nextPageToken to resume pagination.",
    )
    parser.add_argument(
        "--json",
        dest="output_json",
        action="store_true",
        help="Print the structured result as UTF-8 JSON (without any API key).",
    )
    return parser


def print_summary(result: dict[str, Any]) -> None:
    """Display clear fetch counts, pagination status, and completeness state."""
    video_id = result.get("videoId", "")
    status = result.get("status", "unknown")
    fetched_count = result.get("fetchedCount", 0)
    page_total = result.get("pageTotalResults")
    pages_fetched = result.get("pagesFetched", 0)
    duplicates_skipped = result.get("duplicatesSkipped", 0)
    has_more = result.get("hasMore", False)
    next_token = result.get("nextPageToken")
    is_partial = result.get("partial", False)
    is_complete = result.get("isComplete", False)
    repeated_token = result.get("repeatedPageTokenDetected", False)

    if is_partial:
        completeness = "Partial (later page failed — earlier comments preserved)"
    elif is_complete:
        completeness = "Complete (no more pages remaining)"
    elif repeated_token:
        completeness = "Incomplete (stopped on repeated page token)"
    elif has_more:
        completeness = "Incomplete (more pages available)"
    else:
        completeness = "Not completed"

    print("Comment Fetch Summary:")
    print(f"  Video ID           : {video_id}")
    if video_id:
        print(f"  Video URL          : https://www.youtube.com/watch?v={video_id}")
    print(f"  Status             : {status}")
    print(f"  Fetched Count      : {fetched_count}")
    if page_total is not None:
        print(
            f"  API Page Total     : {page_total} "
            "(per-page API value, NOT total video comments)"
        )
    print(f"  Pages Fetched      : {pages_fetched}")
    print(f"  Duplicates Skipped : {duplicates_skipped}")
    print(f"  Has More Pages     : {'Yes' if has_more else 'No'}")
    if next_token:
        print(f"  Next Page Token    : {next_token}")
    if repeated_token:
        print("  Repeated Token     : Yes (stopped early to prevent a loop)")
    print(f"  Completeness       : {completeness}\n")


def print_comments(comments: list[dict[str, Any]]) -> None:
    """Display each comment while keeping its original text completely untouched."""
    print(f"Displaying {len(comments)} comment(s):\n")
    for index, comment in enumerate(comments, start=1):
        print(f"{index}. Comment ID : {comment.get('commentId', 'Unavailable')}")
        print(f"   Author     : {comment.get('authorName', 'Unknown author')}")
        print(f"   Published  : {comment.get('publishedAt', 'Unknown date')}")
        print(f"   Likes      : {comment.get('likeCount', 0)}")
        print(f"   Replies    : {comment.get('replyCount', 0)}")
        print(f"   Link       : {comment.get('youtubeCommentUrl', 'Unavailable')}")
        print(f"   Text       : {comment.get('commentText', '')}\n")


def _emit_error(output_json: bool, error_type: str, message: str, extra: dict[str, Any] | None = None) -> None:
    """Print a clean error message in plain text or JSON mode."""
    if output_json:
        payload: dict[str, Any] = {
            "status": "error",
            "errorType": error_type,
            "message": message,
        }
        if extra:
            payload.update(extra)
        print(json.dumps(payload, ensure_ascii=False, indent=2))
    else:
        print(f"{error_type}: {message}")


def main(argv: list[str] | None = None) -> int:
    configure_utf8_output()
    parser = build_parser()
    args = parser.parse_args(argv)

    # 1. Validate inputs FIRST (before loading API key or calling YouTube).
    try:
        validated = validate_comment_inputs(
            video_id=args.video_id,
            max_results=args.max_results,
            order=args.order,
            page_token=args.page_token,
            max_pages=args.max_pages,
            max_comments=args.max_comments,
        )
    except ValueError as exc:
        _emit_error(args.output_json, "Validation error", str(exc))
        return 1

    # 2. Load API key securely from .env.youtube.local (never printed).
    try:
        api_key = load_api_key()
    except (FileNotFoundError, ValueError) as exc:
        _emit_error(args.output_json, "Setup error", str(exc))
        return 1

    # 3. Fetch top-level comments via youtube_comment_service.py.
    try:
        result = fetch_video_comments(
            api_key=api_key,
            video_id=validated["video_id"],
            max_results=validated["max_results"],
            max_comments=validated["max_comments"],
            max_pages=validated["max_pages"],
            order=validated["order"],
            page_token=validated["page_token"] or None,
        )
    except YouTubeSearchError as exc:
        _emit_error(
            args.output_json,
            "YouTube API error",
            exc.message,
            extra={"statusCode": exc.status_code, "reason": exc.reason},
        )
        return 1
    except ValueError as exc:
        _emit_error(args.output_json, "Validation error", str(exc))
        return 1

    if args.output_json:
        print(json.dumps(result, ensure_ascii=False, indent=2))
        return 1 if result.get("status") == "partial" else 0

    status = result.get("status")
    print_summary(result)

    if status == "comments_disabled":
        print(result.get("message", "Comments are disabled for this video."))
        return 0

    if status == "video_not_found":
        print(result.get("message", "Video is unavailable or not found."))
        return 0

    if status == "partial":
        print(result.get("message", "Partial results returned due to a later page failure."))
        err = result.get("error") or {}
        if err.get("reason"):
            print(f"Failure reason: {err.get('reason')}")
        if result.get("nextPageToken"):
            print(
                f'Tip: Retry later using --page-token "{result["nextPageToken"]}" '
                "to continue from the failed page."
            )
        print()
        if result.get("comments"):
            print_comments(result["comments"])
        return 1

    comments = result.get("comments", [])
    if not comments:
        print(result.get("message", "No public top-level comments found on this video."))
        return 0

    print_comments(comments)

    if result.get("hasMore") and result.get("nextPageToken"):
        print(
            f'Tip: Fetch the next page using --page-token "{result["nextPageToken"]}".'
        )

    return 0


if __name__ == "__main__":
    sys.exit(main())
