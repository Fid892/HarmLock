"""CLI test script for HarmLock's Search-to-Comments pipeline (F3).

Imports and reuses youtube_detection_pipeline.py without duplicating its logic.
Validates all inputs BEFORE loading the API key or making any API call.
Supports UTF-8 terminal output and clean --json output (no mixed messages).
Never prints or exposes the API key.
"""

import argparse
import json
import sys
from typing import Any

from youtube_detection_pipeline import (
    DEFAULT_MAX_COMMENTS_PER_VIDEO,
    DEFAULT_MAX_ESTIMATED_QUOTA_UNITS,
    DEFAULT_MAX_PAGES_PER_VIDEO,
    DEFAULT_MAX_TOTAL_COMMENT_PAGES,
    DEFAULT_MAX_VIDEOS,
    YouTubeSearchError,
    load_api_key,
    run_detection_pipeline,
    validate_pipeline_inputs,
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
    """Define all command-line flags for testing the Search-to-Comments pipeline."""
    parser = argparse.ArgumentParser(
        description=(
            "Test HarmLock's dynamic YouTube Search-to-Comments pipeline "
            "using youtube_detection_pipeline.py."
        )
    )
    parser.add_argument(
        "--person",
        default="",
        help="Person name to search for (e.g., --person \"Malala Yousafzai\").",
    )
    parser.add_argument(
        "--channel",
        default="",
        help="YouTube channel ID (UC...), @handle, or channel name.",
    )
    parser.add_argument(
        "--keyword",
        default="",
        help="Issue or keyword to search for (e.g., --keyword \"cyberbullying awareness\").",
    )
    parser.add_argument(
        "--mode",
        default="from-date",
        help="Monitoring mode: 'from-date' (default) or 'daily' (last 24 hours UTC).",
    )
    parser.add_argument(
        "--from-date",
        dest="from_date",
        default="",
        help="Start date in YYYY-MM-DD format when --mode is 'from-date'.",
    )
    parser.add_argument(
        "--max-videos",
        dest="max_videos",
        type=int,
        default=DEFAULT_MAX_VIDEOS,
        help=f"Maximum videos to fetch from search (1-50, default: {DEFAULT_MAX_VIDEOS}).",
    )
    parser.add_argument(
        "--max-comments-per-video",
        dest="max_comments_per_video",
        type=int,
        default=DEFAULT_MAX_COMMENTS_PER_VIDEO,
        help=(
            "Maximum unique top-level comments to fetch per video "
            f"(1-1000, default: {DEFAULT_MAX_COMMENTS_PER_VIDEO})."
        ),
    )
    parser.add_argument(
        "--max-pages-per-video",
        dest="max_pages_per_video",
        type=int,
        default=DEFAULT_MAX_PAGES_PER_VIDEO,
        help=(
            "Maximum comment API pages per video "
            f"(1-10, default: {DEFAULT_MAX_PAGES_PER_VIDEO})."
        ),
    )
    parser.add_argument(
        "--comment-order",
        dest="comment_order",
        default="relevance",
        help="Comment sort order: 'relevance' (default) or 'time' (newest first).",
    )
    parser.add_argument(
        "--max-total-comment-pages",
        dest="max_total_comment_pages",
        type=int,
        default=DEFAULT_MAX_TOTAL_COMMENT_PAGES,
        help=(
            "Maximum total comment API pages across the entire run "
            f"(1-50, default: {DEFAULT_MAX_TOTAL_COMMENT_PAGES})."
        ),
    )
    parser.add_argument(
        "--max-estimated-quota-units",
        dest="max_estimated_quota_units",
        type=int,
        default=DEFAULT_MAX_ESTIMATED_QUOTA_UNITS,
        help=(
            "Conservative estimated YouTube API quota cap for this run "
            f"(100-10000, default: {DEFAULT_MAX_ESTIMATED_QUOTA_UNITS})."
        ),
    )
    parser.add_argument(
        "--json",
        dest="output_json",
        action="store_true",
        help="Print only valid UTF-8 JSON (no extra terminal text, no API key).",
    )
    return parser


def _emit_error(
    output_json: bool,
    error_type: str,
    message: str,
    extra: dict[str, Any] | None = None,
) -> None:
    """Print an error cleanly in plain text or valid UTF-8 JSON mode."""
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


def print_summary(result: dict[str, Any]) -> None:
    """Display search filters, counts, budget estimates, and completeness status."""
    query = result.get("query") or {}
    summary = result.get("summary") or {}
    selected = result.get("selectedChannel")

    print("Detection Pipeline Summary:")
    if query.get("person_name"):
        print(f"  Person Input            : {query['person_name']}")
    if query.get("channel_name"):
        print(f"  Channel Input           : {query['channel_name']}")
    if selected:
        label = selected.get("title") or selected.get("channelId")
        print(f"  Selected Channel        : {label} (ID: {selected.get('channelId', '')})")
    if query.get("keyword"):
        print(f"  Keyword Input           : {query['keyword']}")
    print(f"  Monitoring Mode         : {query.get('monitoring_mode', 'from-date')}")
    if query.get("publishedAfter"):
        print(f"  Published After (UTC)   : {query['publishedAfter']}")
    print(f"  Comment Order           : {query.get('commentOrder', 'relevance')}")
    print(f"  Pipeline Status         : {result.get('status', 'unknown')}")
    print(
        f"  Execution Completed     : {'Yes' if result.get('executionCompleted') else 'No'}"
    )
    print(
        f"  All Comments Retrieved  : {'Yes' if result.get('allCommentsRetrieved') else 'No'}"
    )
    print(f"  Partial Results         : {'Yes' if result.get('partial') else 'No'}")
    print(f"  Truncated               : {'Yes' if result.get('truncated') else 'No'}")
    print(
        f"  ML Classification       : {result.get('mlClassificationStatus', 'pending')} "
        "(no predictions generated)"
    )
    print(f"  Videos Found            : {summary.get('videosFound', 0)}")
    print(f"  Unique Videos           : {summary.get('uniqueVideos', 0)}")
    print(f"  Videos Processed        : {summary.get('videosProcessed', 0)}")
    print(f"  Duplicate Videos Skipped: {summary.get('duplicateVideosSkipped', 0)}")
    print(f"  Invalid Video IDs Skip. : {summary.get('invalidVideoIdsSkipped', 0)}")
    print(f"  Videos w/ Comments      : {summary.get('videosWithComments', 0)}")
    print(f"  Videos Empty Comments   : {summary.get('videosEmptyComments', 0)}")
    print(f"  Videos Disabled         : {summary.get('videosCommentsDisabled', 0)}")
    print(f"  Videos Unavailable      : {summary.get('videosUnavailable', 0)}")
    print(f"  Videos Partial          : {summary.get('videosPartial', 0)}")
    print(f"  Videos Failed           : {summary.get('videosFailed', 0)}")
    print(f"  Videos Skipped (Budget) : {summary.get('videosSkippedBudget', 0)}")
    print(f"  Videos Skipped (Quota)  : {summary.get('videosSkippedQuota', 0)}")
    print(f"  Videos Skipped (Rate)   : {summary.get('videosSkippedRateLimit', 0)}")
    print(f"  Total Comments Fetched  : {summary.get('totalCommentsFetched', 0)}")
    print(f"  Dup. Comments Skipped   : {summary.get('duplicateCommentsSkipped', 0)}")
    print(
        f"  Comment Pages Fetched   : {summary.get('totalCommentPagesFetched', 0)} "
        f"(Est. Attempted: {summary.get('estimatedCommentPagesAttempted', 0)} / "
        f"{summary.get('maxTotalCommentPages', 0)})"
    )
    print(
        f"  Estimated Quota Used    : {summary.get('estimatedQuotaUsed', 0)} / "
        f"{summary.get('estimatedQuotaBudget', 0)} units "
        f"(Remaining Est.: {summary.get('remainingEstimatedQuotaUnits', 0)}, "
        f"{summary.get('quotaAccountingMode', 'conservative_estimate')})"
    )
    if summary.get("localQuotaBudgetConsumed"):
        print("  Local Budget Consumed   : Yes")
    if summary.get("workSkippedDueToBudget"):
        print("  Work Skipped (Budget)   : Yes")
    if summary.get("quotaBudgetReached"):
        print("  Quota Budget Reached    : Yes")
    if summary.get("totalPageBudgetReached"):
        print("  Page Budget Reached     : Yes")
    if summary.get("quotaExhausted"):
        print("  Quota Exhausted         : Yes (stopped further API calls)")
    if summary.get("rateLimited"):
        print("  Rate Limited            : Yes (temporary limit; stopped further API calls)")

    error = result.get("error")
    if result.get("failureStage"):
        print(f"  Failure Stage           : {result['failureStage']}")
    if isinstance(error, dict) and error.get("message"):
        cat = error.get("category")
        label = f"{cat} / {error.get('reason', 'error')}" if cat else str(error.get("reason", "error"))
        print(f"  Error ({label}): {error['message']}")
    if result.get("message"):
        print(f"  Note                    : {result['message']}")
    print()


def print_channel_options(options: list[dict[str, Any]]) -> None:
    """Display ambiguous channel options so the user can pick one exact ID."""
    print(f"Found {len(options)} matching channel options:\n")
    for index, option in enumerate(options, start=1):
        print(f"{index}. {option.get('title', 'Unknown channel')}")
        print(f"   Channel ID: {option.get('channelId', 'Unavailable')}")
        if option.get("handle"):
            print(f"   Handle    : {option['handle']}")
        print(f"   Link      : {option.get('url', 'Unavailable')}\n")
    print('Tip: Re-run using --channel "<Channel ID>" to select one exact channel.')


def print_video_results(videos: list[dict[str, Any]]) -> None:
    """Display each video's metadata, comment status, and untouched comments."""
    for v_idx, video in enumerate(videos, start=1):
        print(f"=== Video {v_idx}: {video.get('title', 'Untitled')} ===")
        print(f"  Video ID             : {video.get('videoId', 'Unavailable')}")
        print(f"  Channel              : {video.get('channelName', 'Unknown channel')}")
        print(f"  Published            : {video.get('publishedAt', 'Unknown date')}")
        print(f"  Video URL            : {video.get('youtubeUrl', 'Unavailable')}")
        print(f"  Comment Status       : {video.get('commentStatus', 'unknown')}")
        print(
            f"  Fetched Comments     : {video.get('fetchedCommentCount', 0)} "
            "(actual total video comments: unavailable / null)"
        )
        if video.get("pageTotalResults") is not None:
            print(
                f"  API Page Total       : {video['pageTotalResults']} "
                "(per-page API value, NOT total video comments)"
            )
        print(
            f"  Pages Fetched        : {video.get('pagesFetched', 0)} "
            f"(Est. Attempted: {video.get('estimatedCommentPagesAttempted', 0)})"
        )
        print(f"  Duplicates Skipped   : {video.get('duplicatesSkipped', 0)}")
        print(
            f"  Has More Comments    : {'Yes' if video.get('hasMoreComments') else 'No'}"
        )
        if video.get("nextPageToken"):
            print(f"  Next Page Token      : {video['nextPageToken']}")
        if video.get("repeatedPageTokenDetected"):
            print("  Repeated Token       : Yes (stopped early)")
        print(f"  Partial              : {'Yes' if video.get('partial') else 'No'}")
        print(f"  Comments Complete    : {'Yes' if video.get('isComplete') else 'No'}")
        print(
            f"  ML Classification    : {video.get('mlClassificationStatus', 'pending')}"
        )

        v_err = video.get("error")
        if isinstance(v_err, dict) and v_err.get("message"):
            print(
                f"  Error ({v_err.get('reason', 'error')}): {v_err['message']}"
            )
        if video.get("message"):
            print(f"  Note                 : {video['message']}")

        comments = video.get("comments", [])
        if comments:
            print()
            for c_idx, comment in enumerate(comments, start=1):
                print(f"  [{c_idx}] Comment ID : {comment.get('commentId', 'Unavailable')}")
                print(f"      Author     : {comment.get('authorName', 'Unknown author')}")
                print(f"      Published  : {comment.get('publishedAt', 'Unknown date')}")
                print(f"      Likes      : {comment.get('likeCount', 0)}")
                print(f"      Replies    : {comment.get('replyCount', 0)}")
                print(f"      Link       : {comment.get('youtubeCommentUrl', 'Unavailable')}")
                print(f"      Text       : {comment.get('commentText', '')}")
        print()


def main(argv: list[str] | None = None) -> int:
    configure_utf8_output()
    parser = build_parser()
    args = parser.parse_args(argv)

    # 1. Validate inputs FIRST (before loading API key or calling YouTube).
    try:
        validated = validate_pipeline_inputs(
            person_name=args.person,
            channel_name=args.channel,
            keyword=args.keyword,
            monitoring_mode=args.mode,
            from_date=args.from_date,
            max_videos=args.max_videos,
            max_comments_per_video=args.max_comments_per_video,
            max_pages_per_video=args.max_pages_per_video,
            comment_order=args.comment_order,
            max_total_comment_pages=args.max_total_comment_pages,
            max_estimated_quota_units=args.max_estimated_quota_units,
        )
    except ValueError as exc:
        _emit_error(args.output_json, "Validation error", str(exc))
        return 1

    # 2. Load API key privately from .env.youtube.local (never printed).
    try:
        api_key = load_api_key()
    except (FileNotFoundError, ValueError) as exc:
        _emit_error(args.output_json, "Setup error", str(exc))
        return 1

    # 3. Run the Search-to-Comments pipeline.
    try:
        result = run_detection_pipeline(
            api_key=api_key,
            person_name=validated["person_name"],
            channel_name=validated["channel_name"],
            keyword=validated["keyword"],
            monitoring_mode=validated["monitoring_mode"],
            from_date=validated["from_date"],
            max_videos=validated["max_videos"],
            max_comments_per_video=validated["max_comments_per_video"],
            max_pages_per_video=validated["max_pages_per_video"],
            comment_order=validated["comment_order"],
            max_total_comment_pages=validated["max_total_comment_pages"],
            max_estimated_quota_units=validated["max_estimated_quota_units"],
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
    except Exception as exc:
        _emit_error(
            args.output_json,
            "Unexpected error",
            f"Pipeline failed ({type(exc).__name__}).",
        )
        return 1

    status = result.get("status")

    failure_statuses = ("partial", "quota_exceeded", "rate_limited", "search_failed")

    if args.output_json:
        print(json.dumps(result, ensure_ascii=False, indent=2))
        return 1 if status in failure_statuses else 0

    print_summary(result)

    if status == "ambiguous_channel":
        print_channel_options(result.get("channelOptions", []))
        return 0

    if status == "channel_not_found":
        return 0

    if status in ("search_failed", "quota_exceeded", "rate_limited") and not result.get("videos"):
        return 1

    videos = result.get("videos", [])
    if not videos:
        print("No matching YouTube videos found.")
        return 0

    print_video_results(videos)
    return 1 if status in failure_statuses else 0


if __name__ == "__main__":
    sys.exit(main())
