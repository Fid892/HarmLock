"""Reusable dynamic YouTube Data API v3 search service for HarmLock (F3).

Uses only Python's standard library modules and preserves default SSL
certificate verification. Designed to be imported later by the shared
FastAPI backend without rewriting search, validation, or redaction logic.
"""

from datetime import datetime, timedelta, timezone
import html
import json
import math
from pathlib import Path
import re
from typing import Any
import unicodedata
from urllib.error import HTTPError, URLError
from urllib.parse import quote, urlencode
from urllib.request import Request, urlopen

ENV_FILE = Path(__file__).resolve().parent / ".env.youtube.local"
SEARCH_ENDPOINT = "https://www.googleapis.com/youtube/v3/search"
CHANNELS_ENDPOINT = "https://www.googleapis.com/youtube/v3/channels"
VIDEOS_ENDPOINT = "https://www.googleapis.com/youtube/v3/videos"

DEFAULT_MAX_RESULTS = 5
MIN_RESULTS = 1
MAX_ALLOWED_RESULTS = 50
DAILY_WINDOW_HOURS = 24
REQUEST_TIMEOUT_SECONDS = 10

DEFAULT_SEARCH_ORDER = "relevance"
VALID_SEARCH_ORDERS = ("relevance", "date")
METADATA_MATCH_DISCLAIMER = (
    "Metadata match reflects returned YouTube snippet text only. "
    "It does not prove person identity or indicate cyberbullying."
)
_MATCH_PRIORITY = {
    "strong": 0,
    "weak": 1,
    "uncertain": 2,
    "not_applicable": 0,
}

# Conservative Malayalam inflectional support (suffix matches stay "weak").
_MALAYALAM_CHILLU_TO_BASE = {
    "\u0d7a": "\u0d23",  # ൺ -> ണ
    "\u0d7b": "\u0d28",  # ൻ -> ന
    "\u0d7c": "\u0d30",  # ർ -> ര
    "\u0d7d": "\u0d32",  # ൽ -> ല
    "\u0d7e": "\u0d33",  # ൾ -> ള
}
_MALAYALAM_SUFFIXES = frozenset(
    {
        # Case, postposition, and copula suffixes commonly attached to names/nouns
        "ിനെ",
        "ിന്റെ",
        "ിന്",
        "ിനോട്",
        "ിൽ",
        "ിലെ",
        "ിലേ",
        "ിലേക്ക്",
        "ിൽനിന്ന്",
        "ുമായി",
        "ാണ്",
        "ിനെതിരെ",
        "ിനെക്കുറിച്ച്",
        "യെ",
        "യുടെ",
        "യ്ക്ക്",
        "ക്ക്",
        "യാണ്",
        "യോട്",
        "യോടെ",
        "യുമായി",
        "യെതിരെ",
        "യെക്കുറിച്ച്",
        "വിനെ",
        "വിന്റെ",
        "വിന്",
        "വാണ്",
        "വുമായി",
        "വോട്",
        "വിനെതിരെ",
        "വിനെക്കുറിച്ച്",
        "ത്തിൽ",
        "ത്തിലെ",
        "ത്തിന്റെ",
        "ത്തിന്",
        "ത്തെ",
        "ത്ത്",
        "ത്തിലേക്ക്",
        "മാണ്",
    }
)
_MIN_MALAYALAM_STEM_LEN = 3

# Conservative English stopwords ignored only when evaluating keyword-term
# relevance (if a keyword has at least one non-stopword term). Prevents false
# matches on words like "the", "on", "in", "for", or "and".
_EN_STOPWORDS = frozenset(
    {
        "a",
        "an",
        "and",
        "are",
        "as",
        "at",
        "be",
        "by",
        "for",
        "from",
        "in",
        "is",
        "it",
        "of",
        "on",
        "or",
        "that",
        "the",
        "this",
        "to",
        "was",
        "were",
        "with",
    }
)

RELEVANCE_POLICY_SUMMARY = (
    "When filtering is enabled, videos must satisfy all supplied constraints: "
    "(1) exact verified channelId match when a channel is selected, "
    "(2) publishedAt on or after the monitoring start timestamp when a date filter is active, "
    "(3) person-name word/phrase or conservative Malayalam-suffix match when person_name is given, and "
    "(4) keyword match (all significant terms for 1-2 term queries; >=60% and at least 2 terms for 3+ term queries) "
    "when keyword is given. Clearly unrelated candidates are excluded before comment fetching and ML classification."
)

VALID_MONITORING_MODES = ("from-date", "daily")
CHANNEL_ID_PATTERN = re.compile(r"^UC[A-Za-z0-9_-]{22}$")
VIDEO_ID_PATTERN = re.compile(r"^[A-Za-z0-9_-]{11}$")
ISO_DATE_PATTERN = re.compile(r"^\d{4}-\d{2}-\d{2}$")


class YouTubeSearchError(Exception):
    """Sanitized error raised when a YouTube API or network request fails."""

    def __init__(
        self,
        message: str,
        status_code: int | None = None,
        reason: str = "error",
        *,
        stage: str = "api_request",
        estimated_quota_attempted: int = 0,
    ):
        super().__init__(message)
        self.message = message
        self.status_code = status_code
        self.reason = reason
        self.stage = stage
        self.estimated_quota_attempted = estimated_quota_attempted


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


_KEY_PARAM_PATTERN = re.compile(r"([?&]key=)[^&\s\"']+", re.IGNORECASE)


def sanitize_message(message: object, api_key: str) -> str:
    """Hide the API key (raw, URL-encoded, or in key= URL params) in errors."""
    text = str(message)
    if api_key:
        text = text.replace(api_key, "[REDACTED]").replace(
            quote(api_key, safe=""), "[REDACTED]"
        )
    return _KEY_PARAM_PATTERN.sub(r"\1[REDACTED]", text)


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
            payload = json.loads(response.read().decode("utf-8"))
        if not isinstance(payload, dict):
            raise YouTubeSearchError(
                "Received malformed JSON response from YouTube API (expected object).",
                reason="invalidResponse",
            )
        return payload
    except YouTubeSearchError:
        raise
    except HTTPError as exc:
        reason, message = parse_api_error(exc, api_key)
        if exc.code == 403 and reason == "quotaExceeded":
            friendly = "YouTube Data API daily quota exceeded. Try again after quota reset."
        elif exc.code == 403 and reason == "dailyLimitExceeded":
            friendly = "YouTube Data API daily limit exceeded. Try again after quota reset."
        elif reason in ("rateLimitExceeded", "userRateLimitExceeded"):
            friendly = "YouTube Data API temporary rate limit reached. Please retry later."
        elif exc.code == 401 or reason in ("keyInvalid", "keyExpired", "accessNotConfigured", "ipRefererBlocked", "authError"):
            friendly = f"YouTube API authorization failed ({exc.code} / {reason}): {message}"
        elif 500 <= exc.code <= 599:
            friendly = f"YouTube API server error ({exc.code} / {reason}): {message}"
        else:
            friendly = f"YouTube API error ({exc.code} / {reason}): {message}"
        raise YouTubeSearchError(friendly, status_code=exc.code, reason=reason) from None
    except TimeoutError:
        raise YouTubeSearchError(
            "YouTube API request timed out. Please try again later.",
            reason="timeout",
        ) from None
    except URLError as exc:
        if isinstance(exc.reason, TimeoutError):
            raise YouTubeSearchError(
                "YouTube API request timed out. Please try again later.",
                reason="timeout",
            ) from None
        safe_reason = sanitize_message(exc.reason, api_key)
        raise YouTubeSearchError(
            f"Network error while contacting YouTube API: {safe_reason}",
            reason="networkError",
        ) from None
    except (json.JSONDecodeError, UnicodeDecodeError):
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
    search_order: str | None = DEFAULT_SEARCH_ORDER,
) -> dict[str, Any]:
    """Validate and clean search inputs before making any YouTube API call."""
    clean_person = _clean_text(person_name)
    clean_channel = _clean_text(channel_name)
    clean_keyword = _clean_text(keyword)
    clean_mode = _clean_text(monitoring_mode).lower()
    clean_date = _clean_text(from_date)
    clean_order = _clean_text(search_order).lower()

    if not clean_person and not clean_channel and not clean_keyword:
        raise ValueError(
            "Please enter at least a person name, channel name, or issue/keyword to search."
        )

    if clean_mode not in VALID_MONITORING_MODES:
        raise ValueError(
            f"Invalid monitoring mode '{clean_mode}'. Use 'from-date' or 'daily'."
        )

    if clean_person and not _has_letter_or_number(clean_person):
        raise ValueError(
            "Invalid person_name: please include at least one letter or number, "
            "not invisible characters, combining marks, or punctuation only."
        )

    if clean_keyword and not _has_letter_or_number(clean_keyword):
        raise ValueError(
            "Invalid keyword: please include at least one letter or number, "
            "not invisible characters, combining marks, or punctuation only."
        )

    if clean_order not in VALID_SEARCH_ORDERS:
        raise ValueError(
            f"Invalid search_order '{clean_order}'. Use 'relevance' or 'date'."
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
        "search_order": clean_order,
    }


def _normalize_for_match(value: object) -> str:
    """Normalize text with Unicode NFC + casefold for matching comparisons only.

    Preserves Malayalam and other non-ASCII scripts and never modifies stored text.
    """
    text = _clean_text(value)
    if not text:
        return ""
    normalized = unicodedata.normalize("NFC", text).casefold()
    return re.sub(r"\s+", " ", normalized)


def _has_letter_or_number(value: object) -> bool:
    """Return True if value contains at least one Unicode letter (L) or number (N)."""
    text = _clean_text(value)
    return any(unicodedata.category(ch)[0] in ("L", "N") for ch in text)


def _is_word_char(ch: str) -> bool:
    """Return True for Unicode letters, combining marks, numbers, and ZWNJ/ZWJ."""
    if ch in ("\u200c", "\u200d"):
        return True
    return unicodedata.category(ch)[0] in ("L", "M", "N")


def _tokenize_words(value: object) -> list[str]:
    """Split text into Unicode-aware word tokens (order and repeats preserved).

    Keeps combining marks (including Malayalam vowel signs/virama) attached to
    their words, while splitting on whitespace, quotes, punctuation, and symbols.
    """
    normalized = _normalize_for_match(value)
    if not normalized:
        return []

    tokens: list[str] = []
    current: list[str] = []
    for ch in normalized:
        if _is_word_char(ch):
            current.append(ch)
        elif current:
            tokens.append("".join(current))
            current = []
    if current:
        tokens.append("".join(current))
    return tokens


def _extract_terms(value: object) -> list[str]:
    """Split text into unique Unicode-aware word tokens (order preserved)."""
    terms: list[str] = []
    seen: set[str] = set()
    for token in _tokenize_words(value):
        if token not in seen:
            seen.add(token)
            terms.append(token)
    return terms


def _contains_exact_phrase(phrase_tokens: list[str], field_tokens: list[str]) -> bool:
    """Return True if phrase_tokens occurs as a contiguous word sequence."""
    phrase_len = len(phrase_tokens)
    if phrase_len == 0 or phrase_len > len(field_tokens):
        return False
    for start in range(len(field_tokens) - phrase_len + 1):
        if field_tokens[start : start + phrase_len] == phrase_tokens:
            return True
    return False


def _is_malayalam_term(term: str) -> bool:
    """Return True if term contains any Malayalam Unicode character."""
    return any("\u0d00" <= ch <= "\u0d7f" for ch in term)


def _malayalam_stem(term: str) -> str:
    """Convert common Malayalam final chillu/anusvara endings to a stem."""
    if not term:
        return ""
    if term.endswith("\u0d4d\u200d"):
        return term[:-2]
    last = term[-1]
    if last in _MALAYALAM_CHILLU_TO_BASE:
        return term[:-1] + _MALAYALAM_CHILLU_TO_BASE[last]
    if last == "\u0d02":  # anusvara ം
        return term[:-1]
    return term


def _matches_malayalam_suffix(query_term: str, candidate_token: str) -> bool:
    """Conservatively check if candidate_token is a known Malayalam inflection."""
    if not _is_malayalam_term(query_term) or not _is_malayalam_term(candidate_token):
        return False
    if candidate_token == query_term:
        return False
    stem = _malayalam_stem(query_term)
    if len(stem) < _MIN_MALAYALAM_STEM_LEN:
        return False
    if not candidate_token.startswith(stem):
        return False
    suffix = candidate_token[len(stem) :]
    return suffix in _MALAYALAM_SUFFIXES


def _term_matches_tokens(
    term: str,
    tokens: list[str],
    *,
    allow_malayalam_suffix: bool = True,
) -> tuple[bool, bool]:
    """Return (matched, is_exact_match) for one Unicode term against word tokens."""
    if term in tokens:
        return True, True
    if allow_malayalam_suffix and _is_malayalam_term(term):
        for token in tokens:
            if _matches_malayalam_suffix(term, token):
                return True, False
    return False, False


def _significant_terms(terms: list[str]) -> list[str]:
    """Filter out common English stopwords only when meaningful terms remain."""
    filtered = [t for t in terms if t not in _EN_STOPWORDS]
    return filtered if filtered else terms


def _evaluate_keyword_match(
    clean_keyword: str,
    title_tokens: list[str],
    channel_tokens: list[str],
    desc_tokens: list[str],
) -> dict[str, Any]:
    """Evaluate Unicode word-boundary keyword matching against snippet metadata."""
    combined_tokens = title_tokens + desc_tokens + channel_tokens
    keyword_phrase_tokens = _tokenize_words(clean_keyword)
    keyword_terms = _extract_terms(clean_keyword)
    sig_terms = _significant_terms(keyword_terms)

    matched_keyword_terms = [
        t for t in keyword_terms if _term_matches_tokens(t, combined_tokens)[0]
    ]
    missing_keyword_terms = [
        t for t in keyword_terms if t not in matched_keyword_terms
    ]
    matched_sig_terms = [
        t for t in sig_terms if _term_matches_tokens(t, combined_tokens)[0]
    ]

    keyword_in_fields: list[str] = []
    if keyword_phrase_tokens:
        if _contains_exact_phrase(keyword_phrase_tokens, title_tokens):
            keyword_in_fields.append("title")
        if _contains_exact_phrase(keyword_phrase_tokens, channel_tokens):
            keyword_in_fields.append("channelName")
        if _contains_exact_phrase(keyword_phrase_tokens, desc_tokens):
            keyword_in_fields.append("description")

    if not sig_terms:
        keyword_satisfied = True
    elif "title" in keyword_in_fields or "channelName" in keyword_in_fields or "description" in keyword_in_fields:
        keyword_satisfied = True
    elif len(sig_terms) <= 2:
        keyword_satisfied = len(matched_sig_terms) == len(sig_terms)
    else:
        required = max(2, math.ceil(len(sig_terms) * 0.6))
        keyword_satisfied = len(matched_sig_terms) >= required

    return {
        "matchedKeywordTerms": matched_keyword_terms,
        "missingKeywordTerms": missing_keyword_terms,
        "keywordMatchedIn": keyword_in_fields,
        "keywordSatisfied": keyword_satisfied,
    }


def evaluate_video_relevance(
    video: dict[str, Any],
    person_name: str | None = "",
    keyword: str | None = "",
) -> dict[str, Any]:
    """Evaluate transparent snippet-metadata match for a returned video.

    Uses zero extra API calls and Unicode-aware word boundaries.
    For person-specific searches, distinguishes:
    - "strong": exact full person-name word sequence in title or channelName
    - "weak": exact phrase in description only, partial name word matches, or
              conservative Malayalam suffix variations (never treated as strong)
    - "uncertain": person name not found in the truncated snippet metadata
    """
    clean_person = _clean_text(person_name)
    clean_keyword = _clean_text(keyword)

    title_tokens = _tokenize_words(video.get("title", ""))
    desc_tokens = _tokenize_words(video.get("description", ""))
    channel_tokens = _tokenize_words(video.get("channelName", ""))
    combined_tokens = title_tokens + desc_tokens + channel_tokens

    kw_info = _evaluate_keyword_match(
        clean_keyword, title_tokens, channel_tokens, desc_tokens
    )
    matched_keyword_terms = kw_info["matchedKeywordTerms"]
    missing_keyword_terms = kw_info["missingKeywordTerms"]
    keyword_in_fields = kw_info["keywordMatchedIn"]
    keyword_satisfied = kw_info["keywordSatisfied"]

    if not clean_person:
        return {
            "matchLevel": "not_applicable",
            "personMatchedIn": [],
            "matchedPersonTerms": [],
            "missingPersonTerms": [],
            "matchedKeywordTerms": matched_keyword_terms,
            "missingKeywordTerms": missing_keyword_terms,
            "keywordMatchedIn": keyword_in_fields,
            "isRelevant": keyword_satisfied if clean_keyword else True,
            "disclaimer": METADATA_MATCH_DISCLAIMER,
        }

    person_phrase_tokens = _tokenize_words(clean_person)
    person_terms = _extract_terms(clean_person)

    phrase_in_fields: list[str] = []
    if _contains_exact_phrase(person_phrase_tokens, title_tokens):
        phrase_in_fields.append("title")
    if _contains_exact_phrase(person_phrase_tokens, channel_tokens):
        phrase_in_fields.append("channelName")
    if _contains_exact_phrase(person_phrase_tokens, desc_tokens):
        phrase_in_fields.append("description")

    matched_person_terms: list[str] = []
    missing_person_terms: list[str] = []
    for term in person_terms:
        matched, _ = _term_matches_tokens(term, combined_tokens)
        if matched:
            matched_person_terms.append(term)
        else:
            missing_person_terms.append(term)

    if "title" in phrase_in_fields or "channelName" in phrase_in_fields:
        match_level = "strong"
    elif "description" in phrase_in_fields or matched_person_terms:
        match_level = "weak"
    else:
        match_level = "uncertain"

    person_satisfied = match_level in ("strong", "weak")
    is_relevant = person_satisfied and (keyword_satisfied if clean_keyword else True)

    return {
        "matchLevel": match_level,
        "personMatchedIn": phrase_in_fields,
        "matchedPersonTerms": matched_person_terms,
        "missingPersonTerms": missing_person_terms,
        "matchedKeywordTerms": matched_keyword_terms,
        "missingKeywordTerms": missing_keyword_terms,
        "keywordMatchedIn": keyword_in_fields,
        "isRelevant": is_relevant,
        "disclaimer": METADATA_MATCH_DISCLAIMER,
    }


def _parse_published_timestamp(value: object) -> float | None:
    """Parse an ISO 8601 / RFC 3339 timestamp into a UTC epoch float.

    Returns None for missing, blank, or invalid values without inventing dates.
    """
    text = _clean_text(value)
    if not text:
        return None
    candidate = text[:-1] + "+00:00" if text.endswith(("Z", "z")) else text
    try:
        dt = datetime.fromisoformat(candidate)
    except ValueError:
        return None
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=timezone.utc)
    else:
        dt = dt.astimezone(timezone.utc)
    return dt.timestamp()


def _sort_videos_by_date(videos: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Sort videos newest-first by publication date, keeping invalid dates last.

    Uses ascending videoId as a deterministic tie-breaker when timestamps match
    or when both dates are unavailable.
    """

    def date_sort_key(video: dict[str, Any]) -> tuple[int, float, str]:
        ts = _parse_published_timestamp(video.get("publishedAt"))
        vid = str(video.get("videoId", ""))
        if ts is None:
            return (1, 0.0, vid)
        return (0, -ts, vid)

    return sorted(videos, key=date_sort_key)


def _rank_videos_by_metadata_match(
    videos: list[dict[str, Any]],
    person_name: str,
    keyword: str,
    search_order: str = DEFAULT_SEARCH_ORDER,
) -> list[dict[str, Any]]:
    """Attach transparent metadataMatch info and order videos as requested.

    - search_order == "date": sort newest-first (missing/invalid dates last)
      regardless of metadata match level, while preserving metadataMatch labels.
    - search_order == "relevance": prioritize Strong -> Weak -> Uncertain when
      person_name is provided (ties preserve YouTube's returned order).
    No video is ever discarded.
    """
    annotated: list[dict[str, Any]] = []
    for video in videos:
        match = evaluate_video_relevance(video, person_name=person_name, keyword=keyword)
        annotated.append({**video, "metadataMatch": match})

    if search_order == "date":
        return _sort_videos_by_date(annotated)

    if not _clean_text(person_name):
        if not _clean_text(keyword):
            return annotated

        def kw_sort_key(video: dict[str, Any]) -> tuple[int, int, int]:
            meta = video.get("metadataMatch", {})
            kw_fields = meta.get("keywordMatchedIn", [])
            title_bonus = 0 if "title" in kw_fields else (1 if kw_fields else 2)
            missing_cnt = len(meta.get("missingKeywordTerms", []))
            matched_cnt = len(meta.get("matchedKeywordTerms", []))
            return (title_bonus, missing_cnt, -matched_cnt)

        return sorted(annotated, key=kw_sort_key)

    def sort_key(video: dict[str, Any]) -> tuple[int, int, int, int, int]:
        meta = video.get("metadataMatch", {})
        level = meta.get("matchLevel", "uncertain")
        in_fields = meta.get("personMatchedIn", [])
        title_bonus = 0 if "title" in in_fields else 1
        kw_fields = meta.get("keywordMatchedIn", [])
        kw_phrase_bonus = 0 if "title" in kw_fields else (1 if kw_fields else 2)
        kw_matches = len(meta.get("matchedKeywordTerms", []))
        person_matches = len(meta.get("matchedPersonTerms", []))
        return (
            _MATCH_PRIORITY.get(level, 2),
            title_bonus,
            kw_phrase_bonus,
            -kw_matches,
            -person_matches,
        )

    return sorted(annotated, key=sort_key)


def build_search_query(person_name: str, keyword: str) -> str:
    """Combine person name and issue/keyword into YouTube's 'q' parameter.

    Multi-word person names combined with keywords are quoted as a phrase so
    YouTube keeps the full name together. Single-word names stay unquoted to
    preserve morphological/multilingual variations (e.g., Malayalam suffixes).
    """
    clean_person = _clean_text(person_name)
    clean_keyword = _clean_text(keyword)

    parts: list[str] = []
    if clean_person:
        already_quoted = (
            len(clean_person) >= 2
            and clean_person.startswith('"')
            and clean_person.endswith('"')
        )
        if clean_keyword and " " in clean_person and not already_quoted:
            parts.append(f'"{clean_person}"')
        else:
            parts.append(clean_person)

    if clean_keyword:
        parts.append(clean_keyword)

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


def _require_optional_str(
    mapping: dict[str, Any],
    key: str,
    context: str,
    default: str = "",
) -> str:
    """Read an optional string field; raise invalidResponse on non-string wrong types."""
    if key not in mapping or mapping[key] is None:
        return default
    value = mapping[key]
    if not isinstance(value, str):
        raise YouTubeSearchError(
            f"Malformed YouTube API response during {context} ('{key}' must be a string).",
            reason="invalidResponse",
            stage=context,
        )
    return value


def _require_dict_field(
    mapping: dict[str, Any],
    key: str,
    context: str,
    *,
    required: bool = False,
) -> dict[str, Any]:
    """Read a nested object field; reject non-dict values cleanly."""
    if key not in mapping or mapping[key] is None:
        if required:
            raise YouTubeSearchError(
                f"Malformed YouTube API response during {context} (missing '{key}' object).",
                reason="invalidResponse",
                stage=context,
            )
        return {}
    value = mapping[key]
    if not isinstance(value, dict):
        raise YouTubeSearchError(
            f"Malformed YouTube API response during {context} ('{key}' must be an object).",
            reason="invalidResponse",
            stage=context,
        )
    return value


CHANNEL_IDENTITY_DISCLAIMER = (
    "Matching a channel name, handle, or ID does not verify the real-world "
    "identity of its owner."
)


def _extract_thumbnail_url(snippet: dict[str, Any], context: str) -> str:
    """Safely extract best available thumbnail URL without inventing missing values."""
    thumbnails = _require_dict_field(snippet, "thumbnails", context, required=False)
    for size_key in ("medium", "high", "default"):
        thumb_obj = _require_dict_field(thumbnails, size_key, context, required=False)
        url_value = _require_optional_str(thumb_obj, "url", context, "")
        if url_value:
            return url_value
    return ""


def _normalize_channel_from_search(item: dict[str, Any]) -> dict[str, str]:
    """Normalize and validate a channel result from search.list (type=channel)."""
    if not isinstance(item, dict):
        raise YouTubeSearchError(
            "Malformed YouTube API response during channel_resolution (expected item object).",
            reason="invalidResponse",
            stage="channel_resolution",
        )
    id_obj = _require_dict_field(item, "id", "channel_resolution", required=True)
    channel_id = _require_optional_str(id_obj, "channelId", "channel_resolution").strip()
    if not is_channel_id(channel_id):
        raise YouTubeSearchError(
            "Malformed YouTube API response during channel_resolution (missing or invalid channelId).",
            reason="invalidResponse",
            stage="channel_resolution",
        )

    snippet = _require_dict_field(item, "snippet", "channel_resolution", required=False)
    raw_title = (
        _require_optional_str(snippet, "channelTitle", "channel_resolution", "")
        or _require_optional_str(snippet, "title", "channel_resolution", "")
    )
    raw_desc = _require_optional_str(snippet, "description", "channel_resolution", "")
    thumbnail_url = _extract_thumbnail_url(snippet, "channel_resolution")
    return {
        "channelId": channel_id,
        "title": html.unescape(raw_title) if raw_title else "",
        "handle": "",
        "description": html.unescape(raw_desc),
        "thumbnailUrl": thumbnail_url,
        "url": f"https://www.youtube.com/channel/{channel_id}",
    }


def _normalize_channel_from_list(item: dict[str, Any]) -> dict[str, str]:
    """Normalize and validate a channel result from channels.list."""
    if not isinstance(item, dict):
        raise YouTubeSearchError(
            "Malformed YouTube API response during channel_resolution (expected item object).",
            reason="invalidResponse",
            stage="channel_resolution",
        )
    channel_id = _require_optional_str(item, "id", "channel_resolution").strip()
    if not is_channel_id(channel_id):
        raise YouTubeSearchError(
            "Malformed YouTube API response during channel_resolution (missing or invalid channel id).",
            reason="invalidResponse",
            stage="channel_resolution",
        )

    snippet = _require_dict_field(item, "snippet", "channel_resolution", required=False)
    raw_title = _require_optional_str(snippet, "title", "channel_resolution", "")
    handle = _require_optional_str(snippet, "customUrl", "channel_resolution", "")
    raw_desc = _require_optional_str(snippet, "description", "channel_resolution", "")
    thumbnail_url = _extract_thumbnail_url(snippet, "channel_resolution")
    return {
        "channelId": channel_id,
        "title": html.unescape(raw_title) if raw_title else "",
        "handle": handle,
        "description": html.unescape(raw_desc),
        "thumbnailUrl": thumbnail_url,
        "url": f"https://www.youtube.com/channel/{channel_id}",
    }


def select_channel_resolution(
    channel_query: str,
    candidates: list[dict[str, str]],
) -> dict[str, Any]:
    """Require explicit user confirmation for plain channel-name candidates.

    Rules:
    - 0 candidates -> not_found
    - 1 candidate  -> confirmation_required (never auto-selects by name)
    - 2+ candidates -> ambiguous (never auto-selects even on unique exact title)
    """
    _ = channel_query
    if not candidates:
        return {"status": "not_found", "channel": None, "options": []}

    if len(candidates) == 1:
        return {"status": "confirmation_required", "channel": None, "options": candidates}

    return {"status": "ambiguous", "channel": None, "options": candidates}


def _extract_items_list(data: object, context: str) -> list[dict[str, Any]]:
    """Validate that an API response payload is a dict with a list of item dicts.

    Distinguishes genuine empty results ("items": []) from malformed responses
    (missing "items", "items": null, non-list "items", or non-dict entries).
    """
    if not isinstance(data, dict):
        raise YouTubeSearchError(
            f"Malformed YouTube API response during {context} (expected JSON object).",
            reason="invalidResponse",
            stage=context,
        )
    if "items" not in data:
        raise YouTubeSearchError(
            f"Malformed YouTube API response during {context} (missing 'items' list).",
            reason="invalidResponse",
            stage=context,
        )
    raw_items = data["items"]
    if not isinstance(raw_items, list):
        raise YouTubeSearchError(
            f"Malformed YouTube API response during {context} (expected 'items' list).",
            reason="invalidResponse",
            stage=context,
        )
    if any(not isinstance(item, dict) for item in raw_items):
        raise YouTubeSearchError(
            f"Malformed YouTube API response during {context} (expected item objects).",
            reason="invalidResponse",
            stage=context,
        )
    return raw_items


def resolve_channel(
    api_key: str,
    channel_input: str,
    max_options: int = DEFAULT_MAX_RESULTS,
) -> dict[str, Any]:
    """Verify/resolve a channel ID, @handle, or plain channel name.

    Estimated quota cost:
    - Explicit UC... channel ID (channels.list id=...): 1 unit
    - Exact @handle (channels.list forHandle=...): 1 unit (no name-based fallback)
    - Plain channel name (search.list type=channel): 100 units (always requires
      explicit user confirmation with a channelId before searching videos)
    """
    clean = channel_input.strip()
    if not clean:
        return {"status": "not_found", "channel": None, "options": []}

    if is_channel_id(clean):
        try:
            data = _api_get_json(
                CHANNELS_ENDPOINT,
                {
                    "part": "id,snippet",
                    "id": clean,
                },
                api_key,
            )
            items = _extract_items_list(data, "channel_resolution")
            candidates = [_normalize_channel_from_list(item) for item in items]
        except YouTubeSearchError as exc:
            raise YouTubeSearchError(
                exc.message,
                status_code=exc.status_code,
                reason=exc.reason,
                stage="channel_resolution",
                estimated_quota_attempted=1,
            ) from None
        if len(candidates) == 1:
            return {"status": "resolved", "channel": candidates[0], "options": []}
        if not candidates:
            return {"status": "not_found", "channel": None, "options": []}
        return {"status": "ambiguous", "channel": None, "options": candidates}

    if clean.startswith("@"):
        try:
            data = _api_get_json(
                CHANNELS_ENDPOINT,
                {
                    "part": "id,snippet",
                    "forHandle": clean,
                },
                api_key,
            )
            items = _extract_items_list(data, "channel_resolution")
            candidates = [_normalize_channel_from_list(item) for item in items]
        except YouTubeSearchError as exc:
            raise YouTubeSearchError(
                exc.message,
                status_code=exc.status_code,
                reason=exc.reason,
                stage="channel_resolution",
                estimated_quota_attempted=1,
            ) from None
        if len(candidates) == 1:
            return {"status": "resolved", "channel": candidates[0], "options": []}
        if not candidates:
            return {"status": "not_found", "channel": None, "options": []}
        return {"status": "ambiguous", "channel": None, "options": candidates}

    try:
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
        items = _extract_items_list(data, "channel_resolution")
        candidates = [_normalize_channel_from_search(item) for item in items]
    except YouTubeSearchError as exc:
        raise YouTubeSearchError(
            exc.message,
            status_code=exc.status_code,
            reason=exc.reason,
            stage="channel_resolution",
            estimated_quota_attempted=100,
        ) from None
    return select_channel_resolution(clean, candidates)


def normalize_video_item(item: dict[str, Any]) -> dict[str, Any]:
    """Convert and validate a raw YouTube search.list video item."""
    if not isinstance(item, dict):
        raise YouTubeSearchError(
            "Malformed YouTube API response during video_search (expected item object).",
            reason="invalidResponse",
            stage="video_search",
        )
    id_obj = _require_dict_field(item, "id", "video_search", required=True)
    video_id = _require_optional_str(id_obj, "videoId", "video_search").strip()
    if not VIDEO_ID_PATTERN.match(video_id):
        raise YouTubeSearchError(
            "Malformed YouTube API response during video_search (missing or invalid videoId).",
            reason="invalidResponse",
            stage="video_search",
        )

    snippet = _require_dict_field(item, "snippet", "video_search", required=False)
    thumbnails = _require_dict_field(snippet, "thumbnails", "video_search", required=False)

    thumbnail_url = ""
    for size_key in ("medium", "high", "default"):
        thumb_obj = _require_dict_field(thumbnails, size_key, "video_search", required=False)
        url_value = _require_optional_str(thumb_obj, "url", "video_search", "")
        if url_value:
            thumbnail_url = url_value
            break

    raw_title = _require_optional_str(snippet, "title", "video_search", "") or "Untitled"
    raw_description = _require_optional_str(snippet, "description", "video_search", "")
    channel_id = _require_optional_str(snippet, "channelId", "video_search", "")
    raw_channel = (
        _require_optional_str(snippet, "channelTitle", "video_search", "")
        or "Unknown channel"
    )
    published_at = (
        _require_optional_str(snippet, "publishedAt", "video_search", "")
        or "Unknown date"
    )

    return {
        "videoId": video_id,
        "title": html.unescape(raw_title),
        "description": html.unescape(raw_description),
        "channelId": channel_id,
        "channelName": html.unescape(raw_channel),
        "publishedAt": published_at,
        "youtubeUrl": f"https://www.youtube.com/watch?v={video_id}",
        "thumbnailUrl": thumbnail_url,
    }


def _parse_optional_non_negative_int(value: object) -> int | None:
    """Parse a non-negative integer statistic; return None if unavailable."""
    if value is None or isinstance(value, bool):
        return None
    if isinstance(value, int):
        return value if value >= 0 else None
    if isinstance(value, str):
        cleaned = value.strip()
        if cleaned.isdigit():
            return int(cleaned)
    return None


def fetch_video_comment_counts(
    api_key: str,
    video_ids: list[str],
) -> dict[str, Any]:
    """Fetch statistics.commentCount for up to 50 videos per batched videos.list call.

    Returns:
    - counts: dict mapping videoId -> int | None (None when unavailable; never invented)
    - requestsAttempted: number of videos.list API calls attempted (1 unit each)
    """
    if not api_key or not api_key.strip():
        raise ValueError("A non-empty YouTube API key is required.")
    clean_api_key = api_key.strip()

    unique_ids: list[str] = []
    seen: set[str] = set()
    for raw_id in video_ids:
        vid = _clean_text(raw_id)
        if VIDEO_ID_PATTERN.match(vid) and vid not in seen:
            seen.add(vid)
            unique_ids.append(vid)

    if not unique_ids:
        return {
            "status": "ok",
            "counts": {},
            "requestsAttempted": 0,
            "error": None,
        }

    counts: dict[str, int | None] = {vid: None for vid in unique_ids}
    requests_attempted = 0

    for start in range(0, len(unique_ids), MAX_ALLOWED_RESULTS):
        batch = unique_ids[start : start + MAX_ALLOWED_RESULTS]
        requests_attempted += 1
        try:
            data = _api_get_json(
                VIDEOS_ENDPOINT,
                {
                    "part": "statistics",
                    "id": ",".join(batch),
                },
                clean_api_key,
            )
            items = _extract_items_list(data, "video_statistics")
            for item in items:
                if not isinstance(item, dict):
                    raise YouTubeSearchError(
                        "Malformed YouTube API response during video_statistics (expected item object).",
                        reason="invalidResponse",
                        stage="video_statistics",
                    )
                vid = _require_optional_str(item, "id", "video_statistics").strip()
                if not VIDEO_ID_PATTERN.match(vid):
                    raise YouTubeSearchError(
                        "Malformed YouTube API response during video_statistics (invalid video id).",
                        reason="invalidResponse",
                        stage="video_statistics",
                    )
                stats = _require_dict_field(item, "statistics", "video_statistics", required=False)
                counts[vid] = _parse_optional_non_negative_int(stats.get("commentCount"))
        except YouTubeSearchError as exc:
            raise YouTubeSearchError(
                exc.message,
                status_code=exc.status_code,
                reason=exc.reason,
                stage="video_statistics",
                estimated_quota_attempted=requests_attempted,
            ) from None

    return {
        "status": "ok",
        "counts": counts,
        "requestsAttempted": requests_attempted,
        "error": None,
    }


def _filter_videos(
    videos: list[dict[str, Any]],
    *,
    selected_channel_id: str | None = None,
    published_after: str | None = None,
    exclude_irrelevant: bool = False,
) -> tuple[list[dict[str, Any]], dict[str, int]]:
    """Apply strict channel, date-cutoff, and optional metadata-relevance filters."""
    cutoff_ts = _parse_published_timestamp(published_after) if published_after else None
    kept: list[dict[str, Any]] = []
    excluded_wrong_channel = 0
    excluded_before_date = 0
    excluded_irrelevant = 0

    for video in videos:
        if selected_channel_id:
            video_channel_id = _clean_text(video.get("channelId"))
            if video_channel_id != selected_channel_id:
                excluded_wrong_channel += 1
                continue

        if cutoff_ts is not None:
            pub_ts = _parse_published_timestamp(video.get("publishedAt"))
            if pub_ts is None or pub_ts < cutoff_ts:
                excluded_before_date += 1
                continue

        if exclude_irrelevant:
            meta = video.get("metadataMatch") or {}
            if meta.get("isRelevant") is False:
                excluded_irrelevant += 1
                continue

        kept.append(video)

    return kept, {
        "rawCandidatesCount": len(videos),
        "excludedWrongChannelCount": excluded_wrong_channel,
        "excludedBeforeDateCount": excluded_before_date,
        "excludedIrrelevantCount": excluded_irrelevant,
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
    search_order: str | None = DEFAULT_SEARCH_ORDER,
    exclude_irrelevant: bool = False,
) -> dict[str, Any]:
    """Validate inputs, resolve any channel filter, and search YouTube videos.

    Date filtering (publishedAfter) and search ordering (relevance vs. date)
    are independent. Defaults to relevance ordering so date-filtered searches
    do not return unrelated recent uploads ahead of relevant videos.

    When ``exclude_irrelevant=True``, requests a larger candidate pool in the
    same single 100-unit ``search.list`` call, drops wrong-channel, pre-cutoff,
    and clearly unrelated videos based on snippet metadata, then returns up to
    ``max_results`` relevant videos.

    Returns a normalized result dictionary with status:
    - "ok": search completed (videos may be empty if no matches exist)
    - "channel_confirmation_required": single plain-name candidate needs user confirmation
    - "ambiguous_channel": multiple candidates need explicit user selection by channel ID
    - "channel_not_found": explicit channel ID, @handle, or name returned no matches
    """
    validated = validate_search_inputs(
        person_name=person_name,
        channel_name=channel_name,
        keyword=keyword,
        monitoring_mode=monitoring_mode,
        from_date=from_date,
        max_results=max_results,
        now_utc=now_utc,
        search_order=search_order,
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
        "searchOrder": validated["search_order"],
        "excludeIrrelevant": bool(exclude_irrelevant),
    }

    selected_channel: dict[str, str] | None = None
    channel_lookup_quota = 0
    if validated["channel_name"]:
        if validated["channel_name"].startswith("@") or is_channel_id(validated["channel_name"]):
            channel_lookup_quota = 1
        else:
            channel_lookup_quota = 100
        resolution = resolve_channel(clean_api_key, validated["channel_name"])
        if resolution["status"] == "not_found":
            return {
                "status": "channel_not_found",
                "query": query_meta,
                "selectedChannel": None,
                "channelOptions": [],
                "requiresChannelConfirmation": False,
                "totalResults": 0,
                "videos": [],
                "message": (
                    f"No YouTube channel found matching '{validated['channel_name']}'. "
                    "No videos from unrelated channels were substituted."
                ),
            }
        if resolution["status"] == "confirmation_required":
            return {
                "status": "channel_confirmation_required",
                "query": query_meta,
                "selectedChannel": None,
                "channelOptions": resolution["options"],
                "requiresChannelConfirmation": True,
                "totalResults": 0,
                "videos": [],
                "message": (
                    f"Found one candidate channel matching '{validated['channel_name']}'. "
                    "Please confirm by re-running with its explicit channelId before searching videos. "
                    f"{CHANNEL_IDENTITY_DISCLAIMER}"
                ),
            }
        if resolution["status"] == "ambiguous":
            return {
                "status": "ambiguous_channel",
                "query": query_meta,
                "selectedChannel": None,
                "channelOptions": resolution["options"],
                "requiresChannelConfirmation": True,
                "totalResults": 0,
                "videos": [],
                "message": (
                    f"Multiple YouTube channels matched '{validated['channel_name']}'. "
                    "Please select a channel by re-running with its explicit channelId. "
                    f"{CHANNEL_IDENTITY_DISCLAIMER}"
                ),
            }
        selected_channel = resolution["channel"]

    # Fetching up to 50 items in a single search.list call still costs 100 units.
    # When strict relevance filtering is enabled, inspect a wider pool so
    # dropping irrelevant items does not needlessly leave empty results.
    api_max_results = (
        min(max(validated["max_results"] * 3, 15), MAX_ALLOWED_RESULTS)
        if exclude_irrelevant
        else validated["max_results"]
    )

    params: dict[str, Any] = {
        "part": "snippet",
        "type": "video",
        "maxResults": api_max_results,
        "order": validated["search_order"],
    }
    if combined_query:
        params["q"] = combined_query
    selected_channel_id = selected_channel.get("channelId") if selected_channel else None
    if selected_channel_id:
        params["channelId"] = selected_channel_id
    if published_after:
        params["publishedAfter"] = published_after

    try:
        data = _api_get_json(SEARCH_ENDPOINT, params, clean_api_key)
        items = _extract_items_list(data, "video_search")
        raw_videos = [normalize_video_item(item) for item in items]
    except YouTubeSearchError as exc:
        raise YouTubeSearchError(
            exc.message,
            status_code=exc.status_code,
            reason=exc.reason,
            stage="video_search",
            estimated_quota_attempted=channel_lookup_quota + 100,
        ) from None
    ranked_videos = _rank_videos_by_metadata_match(
        raw_videos,
        person_name=validated["person_name"],
        keyword=validated["keyword"],
        search_order=validated["search_order"],
    )
    filtered_videos, filter_stats = _filter_videos(
        ranked_videos,
        selected_channel_id=selected_channel_id,
        published_after=published_after,
        exclude_irrelevant=exclude_irrelevant,
    )
    videos = filtered_videos[: validated["max_results"]]

    total_excluded = (
        filter_stats["excludedWrongChannelCount"]
        + filter_stats["excludedBeforeDateCount"]
        + filter_stats["excludedIrrelevantCount"]
    )
    if videos:
        empty_or_info_message = ""
    elif filter_stats["rawCandidatesCount"] > 0 and total_excluded > 0:
        empty_or_info_message = (
            f"YouTube returned {filter_stats['rawCandidatesCount']} candidate video(s), "
            f"but none matched your search criteria "
            f"({filter_stats['excludedIrrelevantCount']} irrelevant, "
            f"{filter_stats['excludedBeforeDateCount']} before start date, "
            f"{filter_stats['excludedWrongChannelCount']} from another channel). "
            "Try broadening your query or adjusting the monitoring start date."
        )
    else:
        empty_or_info_message = "No matching YouTube videos found."

    return {
        "status": "ok",
        "query": query_meta,
        "selectedChannel": selected_channel,
        "channelOptions": [],
        "totalResults": len(videos),
        "videos": videos,
        "filterStats": filter_stats,
        "relevanceFilterEnabled": bool(exclude_irrelevant),
        "relevancePolicy": RELEVANCE_POLICY_SUMMARY,
        "message": empty_or_info_message,
    }
