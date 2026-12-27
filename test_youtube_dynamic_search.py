"""CLI test script for HarmLock's dynamic YouTube search service (F3).

Imports youtube_search_service.py and uses only Python standard library modules.
Validates all inputs BEFORE loading the API key or making any network request.
Never prints or exposes the API key.
"""

import argparse
import sys

from youtube_search_service import (
    DEFAULT_MAX_RESULTS,
    YouTubeSearchError,
    load_api_key,
    search_videos,
    validate_search_inputs,
)


def build_parser() -> argparse.ArgumentParser:
    """Define supported command-line search flags."""
    parser = argparse.ArgumentParser(
        description=(
            "Test dynamic YouTube Data API v3 search using person name, "
            "channel (ID, @handle, or name), keyword, and date filters."
        )
    )
    parser.add_argument(
        "--person",
        default="",
        help="Person name to search for (e.g., --person \"Maya Lin\").",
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
        "--max-results",
        dest="max_results",
        type=int,
        default=DEFAULT_MAX_RESULTS,
        help=f"Maximum number of videos to return (1-50, default: {DEFAULT_MAX_RESULTS}).",
    )
    return parser


def print_search_summary(query: dict, selected_channel: dict | None) -> None:
    """Display active search filters without showing any secret values."""
    print("Search Filters:")
    if query.get("person_name"):
        print(f"  Person     : {query['person_name']}")
    if query.get("channel_name"):
        print(f"  Channel In : {query['channel_name']}")
    if selected_channel:
        label = selected_channel.get("title") or selected_channel.get("channelId")
        cid = selected_channel.get("channelId", "")
        print(f"  Resolved   : {label} (ID: {cid})")
    if query.get("keyword"):
        print(f"  Keyword    : {query['keyword']}")
    print(f"  Mode       : {query.get('monitoring_mode')}")
    if query.get("publishedAfter"):
        print(f"  After (UTC): {query['publishedAfter']}")
    print(f"  Max Results: {query.get('max_results')}\n")


def print_channel_options(options: list[dict]) -> None:
    """Display matching channel options when a channel name is ambiguous."""
    print(f"Found {len(options)} matching channel options:\n")
    for index, option in enumerate(options, start=1):
        title = option.get("title", "Unknown channel")
        channel_id = option.get("channelId", "Unavailable")
        handle = option.get("handle", "")
        url = option.get("url", "Unavailable")

        print(f"{index}. {title}")
        print(f"   Channel ID: {channel_id}")
        if handle:
            print(f"   Handle    : {handle}")
        print(f"   Link      : {url}\n")

    print('Tip: Re-run using --channel "<Channel ID>" to search one exact channel.')


def print_videos(videos: list[dict]) -> None:
    """Display normalized YouTube video results clearly in the terminal."""
    print(f"Found {len(videos)} video(s):\n")
    for index, video in enumerate(videos, start=1):
        print(f"{index}. {video.get('title', 'Untitled')}")
        print(f"   Channel   : {video.get('channelName', 'Unknown channel')}")
        print(f"   Published : {video.get('publishedAt', 'Unknown date')}")
        print(f"   Video ID  : {video.get('videoId', 'Unavailable')}")
        print(f"   Link      : {video.get('youtubeUrl', 'Unavailable')}\n")


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)

    # 1. Validate inputs FIRST (before loading API key or calling YouTube).
    try:
        validated = validate_search_inputs(
            person_name=args.person,
            channel_name=args.channel,
            keyword=args.keyword,
            monitoring_mode=args.mode,
            from_date=args.from_date,
            max_results=args.max_results,
        )
    except ValueError as exc:
        print(f"Validation error: {exc}")
        return 1

    # 2. Load API key securely from .env.youtube.local (never printed).
    try:
        api_key = load_api_key()
    except (FileNotFoundError, ValueError) as exc:
        print(f"Setup error: {exc}")
        return 1

    # 3. Execute dynamic YouTube search via youtube_search_service.py.
    try:
        result = search_videos(
            api_key=api_key,
            person_name=validated["person_name"],
            channel_name=validated["channel_name"],
            keyword=validated["keyword"],
            monitoring_mode=validated["monitoring_mode"],
            from_date=validated["from_date"],
            max_results=validated["max_results"],
        )
    except (ValueError, YouTubeSearchError) as exc:
        print(f"Search error: {exc}")
        return 1

    status = result.get("status")
    print_search_summary(result.get("query", {}), result.get("selectedChannel"))

    if status == "channel_not_found":
        print(result.get("message", "No matching YouTube channel found."))
        return 0

    if status == "ambiguous_channel":
        print(result.get("message", "Multiple YouTube channels matched."))
        print()
        print_channel_options(result.get("channelOptions", []))
        return 0

    videos = result.get("videos", [])
    if not videos:
        print(result.get("message", "No matching YouTube videos found."))
        return 0

    print_videos(videos)
    return 0


if __name__ == "__main__":
    sys.exit(main())
