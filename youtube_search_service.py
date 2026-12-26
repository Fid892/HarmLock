"""Reusable dynamic YouTube Data API v3 search service for HarmLock (F3).

Uses only Python's standard library modules and preserves default SSL
certificate verification. Designed to be imported later by the shared
FastAPI backend without rewriting search, validation, or redaction logic.
"""

from datetime import datetime, timedelta, timezone
import html
import json
from pathlib import Path
import re
from typing import Any
from urllib.error import HTTPError, URLError
from urllib.parse import quote, urlencode
from urllib.request import Request, urlopen

ENV_FILE = Path(__file__).resolve().parent / ".env.youtube.local"
SEARCH_ENDPOINT = "https://www.googleapis.com/youtube/v3/search"
CHANNELS_ENDPOINT = "https://www.googleapis.com/youtube/v3/channels"

DEFAULT_MAX_RESULTS = 5
MIN_RESULTS = 1
MAX_ALLOWED_RESULTS = 50
DAILY_WINDOW_HOURS = 24
REQUEST_TIMEOUT_SECONDS = 10

VALID_MONITORING_MODES = ("from-date", "daily")
CHANNEL_ID_PATTERN = re.compile(r"^UC[A-Za-z0-9_-]{22}$")
ISO_DATE_PATTERN = re.compile(r"^\d{4}-\d{2}-\d{2}$")


class YouTubeSearchError(Exception):
    """Sanitized error raised when a YouTube API or network request fails."""

    def __init__(self, message: str, status_code: int | None = None, reason: str = "error"):
        super().__init__(message)
        self.message = message
        self.status_code = status_code
        self.reason = reason


def load_api_key(env_path: Path = ENV_FILE) -> str:
    """Read YOUTUBE_API_KEY from a local env file without displaying it."""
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
                raise ValueError(f"YOUTUBE_API_KEY is empty in {env_path.name}")
            return key

    raise ValueError(f"YOUTUBE_API_KEY line not found in {env_path.name}")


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


def _api_get_json(endpoint: str, params: dict[str, Any], api_key: str) -> dict[str, Any]:
    """Perform an HTTPS GET request to YouTube Data API v3 with SSL verified."""
    query_params = {**params, "key": api_key}
    url = f"{endpoint}?{urlencode(query_params)}"
    request = Request(url, headers={"Accept": "application/json"})

    try:
        # No custom SSL context is passed, so strict certificate verification stays ON.
        with urlopen(request, timeout=REQUEST_TIMEOUT_SECONDS) as response:
            return json.loads(response.read().decode("utf-8"))
    except HTTPError as exc:
        reason, message = parse_api_error(exc, api_key)
        if exc.code == 403 and reason == "quotaExceeded":
            friendly = "YouTube Data API daily quota exceeded. Try again after quota reset."
        else:
            friendly = f"YouTube API error ({exc.code} / {reason}): {message}"
        raise YouTubeSearchError(friendly, status_code=exc.code, reason=reason) from None
    except URLError as exc:
        safe_reason = sanitize_message(exc.reason, api_key)
        raise YouTubeSearchError(
            f"Network error while contacting YouTube API: {safe_reason}",
            reason="networkError",
        ) from None
    except json.JSONDecodeError:
        raise YouTubeSearchError(
            "Received invalid JSON response from YouTube API.",
            reason="invalidResponse",
        ) from None
    except Exception as exc:
        raise YouTubeSearchError(
            f"Unexpected error while contacting YouTube API ({type(exc).__name__}).",
            reason="unexpectedError",
        ) from None


def is_channel_id(value: str) -> bool:
    """Return True if value matches YouTube's 24-character UC... channel ID format."""
    return bool(CHANNEL_ID_PATTERN.match(value.strip()))


def _clean_text(value: object) -> str:
    """Convert None to an empty string and trim surrounding whitespace."""
    if value is None:
        return ""
    return str(value).strip()


def validate_search_inputs(
    person_name: str | None = "",
    channel_name: str | None = "",
    keyword: str | None = "",
    monitoring_mode: str | None = "from-date",
    from_date: str | None = "",
    max_results: int = DEFAULT_MAX_RESULTS,
    now_utc: datetime | None = None,
) -> dict[str, Any]:
    """Validate and clean search inputs before making any YouTube API call."""
    clean_person = _clean_text(person_name)
    clean_channel = _clean_text(channel_name)
    clean_keyword = _clean_text(keyword)
    clean_mode = _clean_text(monitoring_mode).lower()
    clean_date = _clean_text(from_date)

    if not clean_person and not clean_channel and not clean_keyword:
        raise ValueError(
            "Please enter at least a person name, channel name, or issue/keyword to search."
        )

    if clean_mode not in VALID_MONITORING_MODES:
        raise ValueError(
            f"Invalid monitoring mode '{clean_mode}'. Use 'from-date' or 'daily'."
        )

    if clean_mode == "daily" and clean_date:
        raise ValueError(
            "from_date cannot be used together with 'daily' mode. "
            "Remove --from-date for daily (last 24 hours) search, or use --mode from-date."
        )

    if clean_mode == "from-date" and clean_date:
        if not ISO_DATE_PATTERN.match(clean_date):
            raise ValueError("Invalid from_date format. Use YYYY-MM-DD (e.g., 2026-10-01).")
        try:
            parsed_date = datetime.strptime(clean_date, "%Y-%m-%d").date()
        except ValueError:
            raise ValueError(f"Invalid calendar date for from_date: '{clean_date}'.") from None

        current_utc = now_utc if now_utc is not None else datetime.now(timezone.utc)
        if current_utc.tzinfo is None:
            current_utc = current_utc.replace(tzinfo=timezone.utc)
        else:
            current_utc = current_utc.astimezone(timezone.utc)

        if parsed_date > current_utc.date():
            raise ValueError(
                f"from_date cannot be in the future ('{clean_date}'). "
                f"Use today ({current_utc.date().isoformat()}) or an earlier date."
            )

    if clean_channel.startswith("@") and (
        len(clean_channel) < 2 or any(ch.isspace() for ch in clean_channel)
    ):
        raise ValueError(
            "Invalid channel handle. Use a handle like '@TEDx' with no spaces."
        )

    if (
        isinstance(max_results, bool)
        or not isinstance(max_results, int)
        or not (MIN_RESULTS <= max_results <= MAX_ALLOWED_RESULTS)
    ):
        raise ValueError(
            f"max_results must be an integer between {MIN_RESULTS} and {MAX_ALLOWED_RESULTS}."
        )

    return {
        "person_name": clean_person,
        "channel_name": clean_channel,
        "keyword": clean_keyword,
        "monitoring_mode": clean_mode,
        "from_date": clean_date if clean_mode == "from-date" else "",
        "max_results": max_results,
    }


def build_search_query(person_name: str, keyword: str) -> str:
    """Combine person name and issue/keyword into YouTube's 'q' parameter."""
    parts = [part.strip() for part in (person_name, keyword) if part and part.strip()]
    return " ".join(parts)


def build_published_after(
    monitoring_mode: str,
    from_date: str = "",
    now_utc: datetime | None = None,
) -> str | None:
    """Convert monitoring mode and date into RFC 3339 UTC for publishedAfter."""
    if monitoring_mode == "daily":
        current = now_utc if now_utc is not None else datetime.now(timezone.utc)
        if current.tzinfo is None:
            current = current.replace(tzinfo=timezone.utc)
        else:
            current = current.astimezone(timezone.utc)
        cutoff = current - timedelta(hours=DAILY_WINDOW_HOURS)
        return cutoff.strftime("%Y-%m-%dT%H:%M:%SZ")

    if monitoring_mode == "from-date" and from_date:
        return f"{from_date}T00:00:00Z"

    return None


def _normalize_channel_from_search(item: dict[str, Any]) -> dict[str, str]:
    """Normalize a channel result returned by search.list (type=channel)."""
    channel_id = item.get("id", {}).get("channelId", "")
    snippet = item.get("snippet", {})
    title = html.unescape(snippet.get("channelTitle") or snippet.get("title") or "Unknown channel")
    description = html.unescape(snippet.get("description", ""))
    return {
        "channelId": channel_id,
        "title": title,
        "handle": "",
        "description": description,
        "url": f"https://www.youtube.com/channel/{channel_id}" if channel_id else "",
    }


def _normalize_channel_from_list(item: dict[str, Any]) -> dict[str, str]:
    """Normalize a channel result returned by channels.list."""
    channel_id = item.get("id", "")
    snippet = item.get("snippet", {})
    title = html.unescape(snippet.get("title", "Unknown channel"))
    handle = snippet.get("customUrl", "")
    description = html.unescape(snippet.get("description", ""))
    return {
        "channelId": channel_id,
        "title": title,
        "handle": handle,
        "description": description,
        "url": f"https://www.youtube.com/channel/{channel_id}" if channel_id else "",
    }


def select_channel_resolution(
    channel_query: str,
    candidates: list[dict[str, str]],
) -> dict[str, Any]:
    """Decide whether channel candidates resolve uniquely or are ambiguous.

    Rules:
    - 0 candidates -> not_found
    - 1 candidate -> resolved
    - Multiple candidates:
        - Exactly 1 exact case-insensitive title match -> resolved
        - 0 exact matches OR 2+ exact matches -> ambiguous (returns all options)
    """
    if not candidates:
        return {"status": "not_found", "channel": None, "options": []}

    if len(candidates) == 1:
        return {"status": "resolved", "channel": candidates[0], "options": []}

    target = channel_query.strip().lower()
    exact_matches = [c for c in candidates if c.get("title", "").strip().lower() == target]
    if len(exact_matches) == 1:
        return {"status": "resolved", "channel": exact_matches[0], "options": []}

    return {"status": "ambiguous", "channel": None, "options": candidates}


def resolve_channel(
    api_key: str,
    channel_input: str,
    max_options: int = DEFAULT_MAX_RESULTS,
) -> dict[str, Any]:
    """Resolve a channel ID, @handle, or channel name into a YouTube channelId.

    Quota cost:
    - Raw UC... channel ID: 0 units
    - @handle (channels.list forHandle): 1 unit
    - Plain channel name (search.list type=channel): 100 units
    """
    clean = channel_input.strip()
    if not clean:
        return {"status": "not_found", "channel": None, "options": []}

    if is_channel_id(clean):
        return {
            "status": "resolved",
            "channel": {
                "channelId": clean,
                "title": "",
                "handle": "",
                "description": "",
                "url": f"https://www.youtube.com/channel/{clean}",
            },
            "options": [],
        }

    if clean.startswith("@"):
        data = _api_get_json(
            CHANNELS_ENDPOINT,
            {
                "part": "id,snippet",
                "forHandle": clean,
            },
            api_key,
        )
        candidates = [_normalize_channel_from_list(item) for item in data.get("items", [])]
        if len(candidates) == 1:
            return {"status": "resolved", "channel": candidates[0], "options": []}
        if not candidates:
            return {"status": "not_found", "channel": None, "options": []}
        return {"status": "ambiguous", "channel": None, "options": candidates}

    data = _api_get_json(
        SEARCH_ENDPOINT,
        {
            "part": "snippet",
            "type": "channel",
            "q": clean,
            "maxResults": max_options,
        },
        api_key,
    )
    candidates = [_normalize_channel_from_search(item) for item in data.get("items", [])]
    return select_channel_resolution(clean, candidates)


def normalize_video_item(item: dict[str, Any]) -> dict[str, Any]:
    """Convert a raw YouTube search.list video item into a HarmLock-ready dict."""
    video_id = item.get("id", {}).get("videoId", "")
    snippet = item.get("snippet", {})
    thumbnails = snippet.get("thumbnails", {})
    thumbnail_url = (
        thumbnails.get("medium", {}).get("url")
        or thumbnails.get("high", {}).get("url")
        or thumbnails.get("default", {}).get("url")
        or ""
    )

    return {
        "videoId": video_id,
        "title": html.unescape(snippet.get("title", "Untitled")),
        "description": html.unescape(snippet.get("description", "")),
        "channelId": snippet.get("channelId", ""),
        "channelName": html.unescape(snippet.get("channelTitle", "Unknown channel")),
        "publishedAt": snippet.get("publishedAt", "Unknown date"),
        "youtubeUrl": f"https://www.youtube.com/watch?v={video_id}" if video_id else "",
        "thumbnailUrl": thumbnail_url,
    }


def search_videos(
    api_key: str,
    person_name: str | None = "",
    channel_name: str | None = "",
    keyword: str | None = "",
    monitoring_mode: str | None = "from-date",
    from_date: str | None = "",
    max_results: int = DEFAULT_MAX_RESULTS,
    now_utc: datetime | None = None,
) -> dict[str, Any]:
    """Validate inputs, resolve any channel filter, and search YouTube videos.

    Returns a normalized result dictionary with status:
    - "ok": search completed (videos may be empty if no matches exist)
    - "ambiguous_channel": multiple channels matched; channelOptions returned
    - "channel_not_found": no YouTube channel matched channel_name
    """
    validated = validate_search_inputs(
        person_name=person_name,
        channel_name=channel_name,
        keyword=keyword,
        monitoring_mode=monitoring_mode,
        from_date=from_date,
        max_results=max_results,
        now_utc=now_utc,
    )

    if not api_key or not api_key.strip():
        raise ValueError("A non-empty YouTube API key is required.")
    clean_api_key = api_key.strip()

    combined_query = build_search_query(validated["person_name"], validated["keyword"])
    published_after = build_published_after(
        validated["monitoring_mode"],
        validated["from_date"],
        now_utc=now_utc,
    )

    query_meta = {
        **validated,
        "combinedQuery": combined_query,
        "publishedAfter": published_after,
    }

    selected_channel: dict[str, str] | None = None
    if validated["channel_name"]:
        resolution = resolve_channel(clean_api_key, validated["channel_name"])
        if resolution["status"] == "not_found":
            return {
                "status": "channel_not_found",
                "query": query_meta,
                "selectedChannel": None,
                "channelOptions": [],
                "totalResults": 0,
                "videos": [],
                "message": f"No YouTube channel found matching '{validated['channel_name']}'.",
            }
        if resolution["status"] == "ambiguous":
            return {
                "status": "ambiguous_channel",
                "query": query_meta,
                "selectedChannel": None,
                "channelOptions": resolution["options"],
                "totalResults": 0,
                "videos": [],
                "message": (
                    f"Multiple YouTube channels matched '{validated['channel_name']}'. "
                    "Please choose a specific channel ID or @handle and search again."
                ),
            }
        selected_channel = resolution["channel"]

    params: dict[str, Any] = {
        "part": "snippet",
        "type": "video",
        "maxResults": validated["max_results"],
    }
    if combined_query:
        params["q"] = combined_query
    if selected_channel and selected_channel.get("channelId"):
        params["channelId"] = selected_channel["channelId"]
    if published_after:
        params["publishedAfter"] = published_after
        params["order"] = "date"

    data = _api_get_json(SEARCH_ENDPOINT, params, clean_api_key)
    videos = [normalize_video_item(item) for item in data.get("items", [])]

    return {
        "status": "ok",
        "query": query_meta,
        "selectedChannel": selected_channel,
        "channelOptions": [],
        "totalResults": len(videos),
        "videos": videos,
        "message": "" if videos else "No matching YouTube videos found.",
    }
