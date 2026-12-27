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
        "--search-order",
        dest="search_order",
        default="relevance",
        help="Video search ordering: 'relevance' (default) or 'date' (newest first).",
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


def _format_tri_state(value: object) -> str:
    """Format True/False/None explicitly so unknown is never shown as No."""
    if value is True:
        return "Yes"
    if value is False:
        return "No"
    return "Unknown"


def _describe_video_completeness(video: dict[str, Any]) -> str:
    """Return an accurate human-readable completeness label for one video."""
    status = video.get("commentStatus", "unknown")
    has_more = video.get("hasMoreComments")
    repeated = bool(video.get("repeatedPageTokenDetected", False))
    limited_by_budget = bool(video.get("limitedByBudget", False))
    started_from_beginning = video.get("startedFromBeginning")
    all_top_level = video.get("allTopLevelCommentsRetrieved")
    if all_top_level is None:
        all_top_level = video.get("isComplete")

    if status == "comments_disabled":
        return "Comments disabled by owner (availability unknown; replies not fetched)"
    if status == "video_not_found":
        return "Video unavailable / not found (availability unknown; replies not fetched)"
    if status == "skipped_budget_limit":
        return "Skipped — restricted by local quota or page budget (not fetched)"
    if status == "skipped_quota_exceeded":
        return "Skipped — YouTube daily quota exhausted (not fetched)"
    if status == "skipped_rate_limited":
        return "Skipped — YouTube temporary rate limit (not fetched)"
    if status == "failed":
        return "Failed following an error (availability unknown; replies not fetched)"
    if status == "partial" or video.get("partial") is True:
        return (
            "Partial top-level retrieval following an error "
            "(earlier comments preserved; replies not fetched)"
        )
    if started_from_beginning is False:
        if has_more is True:
            tail = "more top-level comments remain"
        elif has_more is None or repeated:
            tail = "remaining availability unknown"
        else:
            tail = "reached end from token, earlier pages not fetched"
        return f"Resumed from pagination token ({tail}; replies not fetched)"
    if repeated:
        return (
            "Incomplete — stopped on repeated page token "
            "(remaining availability unknown; replies not fetched)"
        )
    if limited_by_budget:
        return (
            "Limited/truncated by local quota or page budget "
            "(more top-level comments remain; replies not fetched)"
        )
    if has_more is True:
        return (
            "Limited/truncated — more top-level comments remain "
            "(replies not fetched)"
        )
    if has_more is None:
        return "Unknown top-level comment availability (replies not fetched)"
    if status == "empty_incomplete":
        return (
            "Incomplete — 0 unique top-level comments returned, but retrieval was not complete "
            "(replies not fetched)"
        )
    if all_top_level is True and has_more is False:
        if status == "empty":
            return "Complete top-level retrieval — no public top-level comments found (replies not fetched)"
        return "Complete top-level comment retrieval (replies not fetched)"
    return "Incomplete top-level comment retrieval (replies not fetched)"


def _describe_pipeline_completeness(result: dict[str, Any]) -> str:
    """Summarize overall retrieval completeness without claiming replies were fetched."""
    status = result.get("status", "unknown")
    summary = result.get("summary") or {}
    query = result.get("query") or {}
    videos = result.get("videos") or []

    if status in ("search_failed", "quota_exceeded", "rate_limited") and not videos:
        return "Not completed — search stopped before comment retrieval"
    if status in ("channel_confirmation_required", "ambiguous_channel"):
        return "Pending channel confirmation — no videos or comments fetched"
    if status == "channel_not_found":
        return "Channel not found — no videos or comments fetched"
    if not videos:
        if summary.get("invalidVideoIdsSkipped", 0) > 0:
            return "Truncated — no valid videos processed (invalid video IDs skipped)"
        return "No matching videos found (0 comments to retrieve; replies not fetched)"

    resumed_any = bool(query.get("initialPageToken")) or any(
        v.get("startedFromBeginning") is False for v in videos
    )
    all_top_level = result.get("allTopLevelCommentsRetrieved")
    if all_top_level is None:
        all_top_level = result.get("allCommentsRetrieved")

    notes: list[str] = []
    if resumed_any:
        notes.append("resumed from pagination token")
    if summary.get("videosPartial", 0) > 0:
        notes.append(f"{summary['videosPartial']} partial after error")
    if summary.get("videosFailed", 0) > 0:
        notes.append(f"{summary['videosFailed']} failed")
    if summary.get("videosLimitedByBudget", 0) > 0:
        notes.append(f"{summary['videosLimitedByBudget']} limited by local budget")
    if summary.get("videosSkippedBudget", 0) > 0:
        notes.append(f"{summary['videosSkippedBudget']} skipped by local budget")
    if summary.get("videosSkippedQuota", 0) > 0:
        notes.append(f"{summary['videosSkippedQuota']} skipped (quota exhausted)")
    if summary.get("videosSkippedRateLimit", 0) > 0:
        notes.append(f"{summary['videosSkippedRateLimit']} skipped (rate limited)")
    if summary.get("videosEmptyIncomplete", 0) > 0:
        notes.append(f"{summary['videosEmptyIncomplete']} empty (incomplete)")
    if summary.get("videosCommentsDisabled", 0) > 0:
        notes.append(f"{summary['videosCommentsDisabled']} comments disabled")
    if summary.get("videosUnavailable", 0) > 0:
        notes.append(f"{summary['videosUnavailable']} unavailable")
    unknown_avail = sum(1 for v in videos if v.get("hasMoreComments") is None)
    if unknown_avail > 0:
        notes.append(f"{unknown_avail} unknown availability")
    if any(v.get("hasMoreComments") is True for v in videos):
        notes.append("more top-level comments remain")
    if any(v.get("repeatedPageTokenDetected") for v in videos):
        notes.append("stopped on repeated page token")

    if all_top_level is True and not notes:
        return "Complete top-level comment retrieval (replies NOT fetched)"
    if result.get("partial") or status in ("partial", "quota_exceeded", "rate_limited"):
        detail = "; ".join(notes) if notes else "partial/skipped results"
        return f"Partial / incomplete top-level retrieval ({detail}; replies NOT fetched)"
    if result.get("truncated") or notes:
        detail = "; ".join(notes) if notes else "truncated"
        return f"Incomplete / limited top-level retrieval ({detail}; replies NOT fetched)"
    return "Incomplete top-level comment retrieval (replies NOT fetched)"


def print_summary(result: dict[str, Any]) -> None:
    """Display search filters, counts, budget estimates, and completeness status."""
    query = result.get("query") or {}
    summary = result.get("summary") or {}
    selected = result.get("selectedChannel")
    videos = result.get("videos") or []

    all_top_level = result.get("allTopLevelCommentsRetrieved")
    if all_top_level is None:
        all_top_level = result.get("allCommentsRetrieved")
    retrieval_scope = result.get("retrievalScope", "top_level_comments")
    replies_retrieved = result.get("repliesRetrieved", False)
    resumed_from_token = bool(query.get("initialPageToken")) or any(
        v.get("startedFromBeginning") is False for v in videos
    )
    unknown_availability_count = sum(
        1 for v in videos if v.get("hasMoreComments") is None
    )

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
    print(f"  Search Order            : {query.get('searchOrder', 'relevance')}")
    if query.get("publishedAfter"):
        print(f"  Published After (UTC)   : {query['publishedAfter']}")
    print(f"  Comment Order           : {query.get('commentOrder', 'relevance')}")
    print(f"  Pipeline Status         : {result.get('status', 'unknown')}")
    print(
        f"  Execution Completed     : {'Yes' if result.get('executionCompleted') else 'No'}"
    )
    print(f"  Retrieval Scope         : {retrieval_scope} (replies NOT fetched)")
    print(
        f"  Top-Level Complete      : {_format_tri_state(all_top_level)} "
        "(does NOT include replies)"
    )
    print(f"  Replies Retrieved       : {_format_tri_state(replies_retrieved)}")
    print(f"  Resumed From Token      : {'Yes' if resumed_from_token else 'No'}")
    print(f"  Partial Results         : {'Yes' if result.get('partial') else 'No'}")
    print(f"  Truncated               : {'Yes' if result.get('truncated') else 'No'}")
    print(f"  Completeness Detail     : {_describe_pipeline_completeness(result)}")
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
    print(f"  Videos Empty (Incomp.)  : {summary.get('videosEmptyIncomplete', 0)}")
    print(f"  Videos Disabled         : {summary.get('videosCommentsDisabled', 0)}")
    print(f"  Videos Unavailable      : {summary.get('videosUnavailable', 0)}")
    print(f"  Videos Unknown Avail.   : {unknown_availability_count}")
    print(f"  Videos Partial          : {summary.get('videosPartial', 0)}")
    print(f"  Videos Failed           : {summary.get('videosFailed', 0)}")
    print(f"  Videos Limited (Budget) : {summary.get('videosLimitedByBudget', 0)}")
    print(f"  Videos Skipped (Budget) : {summary.get('videosSkippedBudget', 0)}")
    print(f"  Videos Skipped (Quota)  : {summary.get('videosSkippedQuota', 0)}")
    print(f"  Videos Skipped (Rate)   : {summary.get('videosSkippedRateLimit', 0)}")
    print(f"  Total Comments Fetched  : {summary.get('totalCommentsFetched', 0)}")
    print(f"  Total Replies Fetched   : {summary.get('totalRepliesFetched', 0)}")
    print(f"  Reply Pages Attempted  : {summary.get('replyPagesAttempted', 0)}")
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
    if summary.get("videoStatsStatus", "not_requested") != "not_requested":
        print(
            f"  Video Stats (videos.list): {summary.get('videoStatsStatus')} "
            f"(Est. Quota: {summary.get('estimatedVideoStatsQuotaUsed', 0)} unit(s), "
            f"Requests: {summary.get('videoStatsRequestsAttempted', 0)})"
        )
        v_stats_err = summary.get("videoStatsError")
        if isinstance(v_stats_err, dict) and v_stats_err.get("message"):
            print(f"  Video Stats Warning     : {v_stats_err['message']}")
    if summary.get("localQuotaBudgetConsumed"):
        print("  Local Budget Consumed   : Yes")
    if summary.get("localPageBudgetConsumed"):
        print("  Local Page Cap Consumed : Yes")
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
    """Display channel candidates so the user can confirm one exact channel ID."""
    heading = (
        "Candidate channel requiring confirmation:\n"
        if len(options) == 1
        else f"Found {len(options)} matching channel candidates:\n"
    )
    print(heading)
    for index, option in enumerate(options, start=1):
        title = option.get("title") or "(No title returned)"
        print(f"{index}. {title}")
        print(f"   Channel ID : {option.get('channelId', 'Unavailable')}")
        if option.get("handle"):
            print(f"   Handle     : {option['handle']}")
        if option.get("description"):
            print(f"   Description: {option['description']}")
        if option.get("thumbnailUrl"):
            print(f"   Thumbnail  : {option['thumbnailUrl']}")
        print(f"   Link       : {option.get('url', 'Unavailable')}\n")
    print(
        'Tip: Re-run using --channel "<Channel ID>" to verify and search the '
        "selected channel. Matching a name, handle, or ID does not verify "
        "the real-world identity of its owner."
    )


def print_video_results(videos: list[dict[str, Any]]) -> None:
    """Display each video's metadata, comment status, and untouched comments."""
    for v_idx, video in enumerate(videos, start=1):
        print(f"=== Video {v_idx}: {video.get('title', 'Untitled')} ===")
        print(f"  Video ID             : {video.get('videoId', 'Unavailable')}")
        print(f"  Channel              : {video.get('channelName', 'Unknown channel')}")
        print(f"  Published            : {video.get('publishedAt', 'Unknown date')}")
        print(f"  Video URL            : {video.get('youtubeUrl', 'Unavailable')}")
        print(f"  Comment Status       : {video.get('commentStatus', 'unknown')}")
        total_vid_comments = video.get("totalVideoComments")
        if isinstance(total_vid_comments, int) and not isinstance(total_vid_comments, bool):
            total_comments_label = f"{total_vid_comments:,} (YouTube videos.list statistics)"
        else:
            total_comments_label = "Unavailable (null)"
        print(f"  Fetched Comments     : {video.get('fetchedCommentCount', 0)}")
        print(f"  Total Video Comments : {total_comments_label}")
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
            f"  Has More Top-Level   : {_format_tri_state(video.get('hasMoreComments'))}"
        )
        if video.get("nextPageToken"):
            print(f"  Next Page Token      : {video['nextPageToken']}")
        if video.get("repeatedPageTokenDetected"):
            print("  Repeated Token       : Yes (stopped early)")
        if video.get("limitedByBudget"):
            print("  Limited By Budget    : Yes (local quota/page limit reached)")
        if video.get("startedFromBeginning") is False:
            print("  Resumed From Token   : Yes (earlier top-level comments not fetched)")
        print(f"  Partial              : {'Yes' if video.get('partial') else 'No'}")
        all_top_level = video.get("allTopLevelCommentsRetrieved")
        if all_top_level is None:
            all_top_level = video.get("isComplete")
        print(
            f"  Top-Level Complete   : {_format_tri_state(all_top_level)} "
            "(replies NOT fetched)"
        )
        print(f"  Replies Retrieved    : {_format_tri_state(video.get('repliesRetrieved', False))}")
        print(f"  Completeness Status  : {_describe_video_completeness(video)}")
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
            search_order=args.search_order,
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
            search_order=validated["search_order"],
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

    if status in ("ambiguous_channel", "channel_confirmation_required"):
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
