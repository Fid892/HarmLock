"""Minimal local test script for YouTube Data API v3 commentThreads.list.

Uses only Python's built-in modules and reads YOUTUBE_API_KEY from
.env.youtube.local without ever printing the key or request URL.
"""

import json
import sys
from pathlib import Path
from urllib.error import HTTPError, URLError
from urllib.parse import quote, urlencode
from urllib.request import Request, urlopen

ENV_FILE = Path(__file__).resolve().parent / ".env.youtube.local"
COMMENTS_ENDPOINT = "https://www.googleapis.com/youtube/v3/commentThreads"
DEFAULT_VIDEO_ID = "OE1aiGDYRLE"
MAX_RESULTS = 10


def load_api_key(env_path: Path) -> str:
    """Read YOUTUBE_API_KEY from the local env file without displaying it."""
    if not env_path.exists():
        raise FileNotFoundError(f"Missing local env file: {env_path.name}")

    for raw_line in env_path.read_text(encoding="utf-8").splitlines():
        line = raw_line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue

        name, value = line.split("=", 1)
        if name.strip() == "YOUTUBE_API_KEY":
            key = value.strip().strip('"').strip("'")
            if not key:
                raise ValueError("YOUTUBE_API_KEY is empty in .env.youtube.local")
            return key

    raise ValueError("YOUTUBE_API_KEY line not found in .env.youtube.local")


def fetch_video_comments(api_key: str, video_id: str, max_results: int) -> dict:
    """Call YouTube Data API v3 commentThreads.list and return parsed JSON."""
    params = {
        "part": "snippet",
        "videoId": video_id,
        "maxResults": max_results,
        "textFormat": "plainText",
        "key": api_key,
    }
    url = f"{COMMENTS_ENDPOINT}?{urlencode(params)}"
    request = Request(url, headers={"Accept": "application/json"})

    with urlopen(request, timeout=10) as response:
        return json.loads(response.read().decode("utf-8"))


def sanitize_message(message: object, api_key: str) -> str:
    """Hide the API key (raw or URL-encoded) if it ever appears in an error."""
    text = str(message)
    if not api_key:
        return text
    return (
        text.replace(api_key, "[REDACTED]")
        .replace(quote(api_key, safe=""), "[REDACTED]")
    )


def parse_api_error(exc: HTTPError, api_key: str) -> tuple[str, str]:
    """Extract sanitized (reason, message) from a YouTube API HTTPError."""
    reason = "unknown"
    message = f"HTTP {exc.code}"
    try:
        body = json.loads(exc.read().decode("utf-8"))
        err = body.get("error", {})
        message = err.get("message", message)
        errors = err.get("errors", [])
        if errors and isinstance(errors, list):
            reason = errors[0].get("reason", reason)
    except Exception:
        pass
    return sanitize_message(reason, api_key), sanitize_message(message, api_key)


def main() -> int:
    video_id = sys.argv[1].strip() if len(sys.argv) > 1 else DEFAULT_VIDEO_ID
    if not video_id or any(ch.isspace() for ch in video_id):
        print("Input error: Please provide a valid YouTube video ID (no spaces).")
        return 1

    try:
        api_key = load_api_key(ENV_FILE)
    except (FileNotFoundError, ValueError) as exc:
        print(f"Setup error: {exc}")
        return 1

    print(
        f"Fetching up to {MAX_RESULTS} top-level comments for video ID: {video_id}\n"
        f"Video URL: https://www.youtube.com/watch?v={video_id}\n"
    )

    try:
        data = fetch_video_comments(api_key, video_id, MAX_RESULTS)
    except HTTPError as exc:
        reason, message = parse_api_error(exc, api_key)
        if exc.code == 403 and reason == "commentsDisabled":
            print("Comments are disabled for this video by its owner.")
        elif exc.code == 403 and reason == "quotaExceeded":
            print("YouTube Data API daily quota exceeded. Try again after quota reset.")
        elif exc.code == 404 or reason == "videoNotFound":
            print(
                f"Invalid or unavailable video ID ({video_id}). "
                "The video may not exist, may be private, or may have been removed."
            )
        elif exc.code == 400:
            print(f"Bad request for video ID '{video_id}' ({reason}): {message}")
        else:
            print(f"YouTube API error ({exc.code} / {reason}): {message}")
        return 1
    except URLError as exc:
        safe_reason = sanitize_message(exc.reason, api_key)
        print(f"Network error while contacting YouTube API: {safe_reason}")
        return 1
    except Exception as exc:
        print(f"Unexpected error ({type(exc).__name__}).")
        return 1

    items = data.get("items", [])
    if not items:
        print("No public top-level comments found on this video.")
        return 0

    print(f"Found {len(items)} comment(s):\n")
    for index, item in enumerate(items, start=1):
        top_comment = item.get("snippet", {}).get("topLevelComment", {})
        comment_id = top_comment.get("id", "Unavailable")
        snippet = top_comment.get("snippet", {})
        author = snippet.get("authorDisplayName", "Unknown author")
        published_at = snippet.get("publishedAt", "Unknown date")
        like_count = snippet.get("likeCount", 0)
        comment_text = snippet.get("textDisplay", "")

        print(f"{index}. Author    : {author}")
        print(f"   Comment ID: {comment_id}")
        print(f"   Published : {published_at}")
        print(f"   Likes     : {like_count}")
        print(f"   Text      : {comment_text}\n")

    return 0


if __name__ == "__main__":
    sys.exit(main())
