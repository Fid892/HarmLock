"""Minimal local test script for YouTube Data API v3 search.

Uses only Python's built-in modules and reads YOUTUBE_API_KEY from
.env.youtube.local without ever printing the key or request URL.
"""

import html
import json
import sys
from pathlib import Path
from urllib.error import HTTPError, URLError
from urllib.parse import quote, urlencode
from urllib.request import Request, urlopen

ENV_FILE = Path(__file__).resolve().parent / ".env.youtube.local"
SEARCH_ENDPOINT = "https://www.googleapis.com/youtube/v3/search"
SEARCH_QUERY = "cyberbullying awareness"
MAX_RESULTS = 3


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


def search_youtube(api_key: str, query: str, max_results: int) -> dict:
    """Call YouTube Data API v3 search.list and return the parsed JSON response."""
    params = {
        "part": "snippet",
        "type": "video",
        "q": query,
        "maxResults": max_results,
        "key": api_key,
    }
    url = f"{SEARCH_ENDPOINT}?{urlencode(params)}"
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
    try:
        api_key = load_api_key(ENV_FILE)
    except (FileNotFoundError, ValueError) as exc:
        print(f"Setup error: {exc}")
        return 1

    print(f'Searching YouTube for: "{SEARCH_QUERY}" (max {MAX_RESULTS} videos)...\n')

    try:
        data = search_youtube(api_key, SEARCH_QUERY, MAX_RESULTS)
    except HTTPError as exc:
        reason, message = parse_api_error(exc, api_key)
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
        print("No matching videos found.")
        return 0

    print(f"Found {len(items)} video(s):\n")
    for index, item in enumerate(items, start=1):
        video_id = item.get("id", {}).get("videoId", "")
        snippet = item.get("snippet", {})
        title = html.unescape(snippet.get("title", "Untitled"))
        channel = html.unescape(snippet.get("channelTitle", "Unknown channel"))
        published_at = snippet.get("publishedAt", "Unknown date")
        video_url = (
            f"https://www.youtube.com/watch?v={video_id}"
            if video_id
            else "Unavailable"
        )

        print(f"{index}. {title}")
        print(f"   Channel   : {channel}")
        print(f"   Published : {published_at}")
        print(f"   Link      : {video_url}\n")

    return 0


if __name__ == "__main__":
    sys.exit(main())
