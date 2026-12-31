"""Integration bridge connecting HarmLock's YouTube detection pipeline to ML inference.

Responsibilities:
- Reliably import the root-level YouTube service modules without moving or
  breaking existing tests (works when run from repo root, ``backend/``, or
  inside Docker ``/app``).
- Resolve ``YOUTUBE_API_KEY`` exclusively on the backend (prefers environment
  variable loaded from ``backend/.env``, with optional fallback to Neha's local
  ``.env.youtube.local`` file).
- Run ``run_detection_pipeline()`` and classify fetched comments (and fetched
  replies, when requested) using the existing ``HarmLockPredictor`` singleton.
- Preserve every original comment/reply field verbatim (including multilingual
  text, emojis, and masked words).
- Isolate empty-comment skips and per-comment prediction failures so one error
  never discards other fetched comments.
- Compute accurate per-video and overall severity summaries with zero fabricated
  counts or mock predictions.
"""

from __future__ import annotations

import logging
import math
import os
import sys
from pathlib import Path
from typing import Any, Callable, Dict, List, Optional, Tuple

logger = logging.getLogger(__name__)

BACKEND_DIR = Path(__file__).resolve().parent
REPO_ROOT = BACKEND_DIR.parent

# Ensure root-level YouTube modules are importable when FastAPI runs from backend/.
# In Docker, the YouTube modules are copied alongside main.py in /app, so this
# path check stays harmless and idempotent.
def _ensure_youtube_modules_importable() -> None:
    try:
        import youtube_detection_pipeline  # noqa: F401
        return
    except ImportError:
        pass

    repo_root_str = str(REPO_ROOT)
    if REPO_ROOT.is_dir() and repo_root_str not in sys.path:
        sys.path.insert(0, repo_root_str)


_ensure_youtube_modules_importable()

if __package__:
    from .ml_service.inference import LABEL_NAMES, ModelLoadError, get_predictor  # noqa: E402
else:
    from ml_service.inference import LABEL_NAMES, ModelLoadError, get_predictor  # noqa: E402
from youtube_detection_pipeline import (  # noqa: E402
    DEFAULT_MAX_COMMENTS_PER_VIDEO,
    DEFAULT_MAX_ESTIMATED_QUOTA_UNITS,
    DEFAULT_MAX_PAGES_PER_VIDEO,
    DEFAULT_MAX_REPLY_PAGES_PER_PARENT,
    DEFAULT_MAX_REPLIES_PER_PARENT,
    DEFAULT_MAX_TOTAL_COMMENT_PAGES,
    DEFAULT_MAX_TOTAL_REPLY_PAGES,
    DEFAULT_MAX_VIDEOS,
    load_api_key as load_youtube_api_key_file,
    run_detection_pipeline,
    validate_pipeline_inputs,
)
from youtube_search_service import DEFAULT_SEARCH_ORDER, sanitize_message  # noqa: E402

SEVERITY_LABELS: Tuple[str, ...] = tuple(LABEL_NAMES)  # ("Neither", "Low", "Moderate", "Severe")
VALID_SEVERITY_SET = frozenset(SEVERITY_LABELS)
HARMFUL_SEVERITIES = frozenset({"Low", "Moderate", "Severe"})
SEVERITY_RANK: Dict[str, int] = {
    "Neither": 1,
    "Low": 2,
    "Moderate": 3,
    "Severe": 4,
}


class YouTubeConfigurationError(RuntimeError):
    """Raised when YOUTUBE_API_KEY is missing or empty on the backend."""


def resolve_youtube_api_key() -> str:
    """Load YOUTUBE_API_KEY exclusively from backend environment or local env file.

    Precedence:
      1. ``YOUTUBE_API_KEY`` environment variable (typically loaded from ``backend/.env``).
      2. Repository-root ``.env.youtube.local`` via ``youtube_search_service.load_api_key()``
         for local backward compatibility.
    """
    env_key = os.getenv("YOUTUBE_API_KEY", "").strip().strip('"').strip("'")
    if env_key:
        return env_key

    try:
        return load_youtube_api_key_file()
    except (FileNotFoundError, ValueError) as exc:
        raise YouTubeConfigurationError(
            "YOUTUBE_API_KEY is not configured on the backend. "
            "Set YOUTUBE_API_KEY in backend/.env (or environment variables)."
        ) from exc


def _empty_severity_counts() -> Dict[str, int]:
    return {label: 0 for label in SEVERITY_LABELS}


def _highest_severity_from_counts(counts: Dict[str, int]) -> Optional[str]:
    best_label: Optional[str] = None
    best_rank = 0
    for label in SEVERITY_LABELS:
        if counts.get(label, 0) > 0 and SEVERITY_RANK[label] > best_rank:
            best_label = label
            best_rank = SEVERITY_RANK[label]
    return best_label


def _is_valid_probability(value: Any) -> bool:
    return (
        isinstance(value, (int, float))
        and not isinstance(value, bool)
        and math.isfinite(float(value))
        and 0.0 <= float(value) <= 1.0
    )


def _extract_validated_prediction(raw_result: Any) -> Tuple[str, Optional[float], Optional[Dict[str, float]]]:
    """Validate predictor output strictly without fabricating missing values."""
    if not isinstance(raw_result, dict):
        raise ValueError("ML predictor returned an invalid non-dict response.")

    severity = raw_result.get("severity")
    if not isinstance(severity, str) or severity not in VALID_SEVERITY_SET:
        raise ValueError("ML predictor returned an unsupported severity label.")

    raw_confidence = raw_result.get("confidence")
    confidence: Optional[float] = None
    if raw_confidence is not None:
        if not _is_valid_probability(raw_confidence):
            raise ValueError("ML predictor returned an invalid confidence score.")
        confidence = round(float(raw_confidence), 4)

    raw_probs = raw_result.get("probabilities")
    probabilities: Optional[Dict[str, float]] = None
    if raw_probs is not None:
        if not isinstance(raw_probs, dict):
            raise ValueError("ML predictor returned invalid probabilities.")
        validated_probs: Dict[str, float] = {}
        for label in SEVERITY_LABELS:
            if label not in raw_probs or not _is_valid_probability(raw_probs[label]):
                raise ValueError("ML predictor probabilities must include all 4 valid severity scores.")
            validated_probs[label] = round(float(raw_probs[label]), 4)
        probabilities = validated_probs

    return severity, confidence, probabilities


def _build_unclassified_fields(status: str, error: Optional[str] = None) -> Dict[str, Any]:
    return {
        "predictedSeverity": None,
        "confidence": None,
        "probabilities": None,
        "mlClassificationStatus": status,
        "mlError": error,
    }


def _classify_single_record(
    record: Dict[str, Any],
    predictor: Any,
    api_key: str,
    *,
    classify_enabled: bool,
    model_unavailable_error: Optional[str],
) -> Tuple[Dict[str, Any], Optional[str]]:
    """Return (enriched_record, new_model_unavailable_error).

    Preserves all original fields verbatim. Never fabricates predictions.
    """
    enriched = dict(record)

    if not classify_enabled:
        enriched.update(_build_unclassified_fields("pending"))
        return enriched, model_unavailable_error

    if model_unavailable_error is not None:
        enriched.update(_build_unclassified_fields("unavailable", model_unavailable_error))
        return enriched, model_unavailable_error

    text = record.get("commentText")
    if not isinstance(text, str) or not text.strip():
        enriched.update(
            _build_unclassified_fields("skipped_empty", "Comment text is empty.")
        )
        return enriched, model_unavailable_error

    try:
        raw_prediction = predictor.predict(text)
    except ValueError as exc:
        safe_err = sanitize_message(str(exc), api_key)
        # Empty after preprocessing (e.g., punctuation/whitespace-only) is a skip,
        # not a hard model failure.
        if "empty" in safe_err.lower():
            enriched.update(_build_unclassified_fields("skipped_empty", safe_err))
        else:
            enriched.update(_build_unclassified_fields("failed", safe_err))
        return enriched, model_unavailable_error
    except ModelLoadError as exc:
        safe_err = sanitize_message(str(exc), api_key)
        enriched.update(_build_unclassified_fields("unavailable", safe_err))
        return enriched, safe_err
    except Exception as exc:
        logger.exception("ML prediction failed for a YouTube comment record.")
        safe_err = sanitize_message(
            f"Prediction failed ({type(exc).__name__}).",
            api_key,
        )
        enriched.update(_build_unclassified_fields("failed", safe_err))
        return enriched, model_unavailable_error

    try:
        severity, confidence, probabilities = _extract_validated_prediction(raw_prediction)
    except ValueError as exc:
        safe_err = sanitize_message(str(exc), api_key)
        enriched.update(_build_unclassified_fields("failed", safe_err))
        return enriched, model_unavailable_error

    enriched.update(
        {
            "predictedSeverity": severity,
            "confidence": confidence,
            "probabilities": probabilities,
            "mlClassificationStatus": "classified",
            "mlError": None,
        }
    )
    return enriched, model_unavailable_error


def _compute_record_severity_summary(
    top_level_comments: List[Dict[str, Any]],
    replies: List[Dict[str, Any]],
) -> Dict[str, Any]:
    """Compute exact severity counts across classified comments (and replies)."""
    all_records = [*top_level_comments, *replies]
    counts = _empty_severity_counts()
    classified_count = 0
    skipped_empty_count = 0
    failed_count = 0
    unavailable_count = 0
    pending_count = 0

    for item in all_records:
        status = item.get("mlClassificationStatus")
        if status == "classified":
            sev = item.get("predictedSeverity")
            if sev in VALID_SEVERITY_SET:
                counts[sev] += 1
                classified_count += 1
            else:
                failed_count += 1
        elif status == "skipped_empty":
            skipped_empty_count += 1
        elif status == "failed":
            failed_count += 1
        elif status == "unavailable":
            unavailable_count += 1
        else:
            pending_count += 1

    harmful_count = sum(counts[label] for label in HARMFUL_SEVERITIES)
    return {
        "totalCommentsEvaluated": len(all_records),
        "topLevelCommentsEvaluated": len(top_level_comments),
        "repliesEvaluated": len(replies),
        "classifiedCount": classified_count,
        "skippedEmptyCount": skipped_empty_count,
        "failedCount": failed_count,
        "unavailableCount": unavailable_count,
        "pendingCount": pending_count,
        "counts": counts,
        "harmfulCount": harmful_count,
        "highestSeverity": _highest_severity_from_counts(counts),
    }


def _derive_ml_status(summary: Dict[str, Any], *, classify_enabled: bool) -> str:
    if not classify_enabled:
        return "pending"

    total = summary["totalCommentsEvaluated"]
    if total == 0:
        return "not_applicable"

    classified = summary["classifiedCount"]
    skipped = summary["skippedEmptyCount"]
    failed = summary["failedCount"]
    unavailable = summary["unavailableCount"]

    if classified == total:
        return "completed"
    if classified > 0:
        return "partial"
    if unavailable == total:
        return "unavailable"
    if skipped == total:
        return "skipped"
    if unavailable > 0:
        return "unavailable"
    return "failed"


def _aggregate_overall_severity_summary(videos: List[Dict[str, Any]]) -> Dict[str, Any]:
    counts = _empty_severity_counts()
    totals = {
        "totalCommentsEvaluated": 0,
        "topLevelCommentsEvaluated": 0,
        "repliesEvaluated": 0,
        "classifiedCount": 0,
        "skippedEmptyCount": 0,
        "failedCount": 0,
        "unavailableCount": 0,
        "pendingCount": 0,
    }

    for video in videos:
        v_sum = video.get("severitySummary") or {}
        for key in totals:
            totals[key] += int(v_sum.get(key, 0) or 0)
        v_counts = v_sum.get("counts") or {}
        for label in SEVERITY_LABELS:
            counts[label] += int(v_counts.get(label, 0) or 0)

    harmful_count = sum(counts[label] for label in HARMFUL_SEVERITIES)
    return {
        **totals,
        "counts": counts,
        "harmfulCount": harmful_count,
        "highestSeverity": _highest_severity_from_counts(counts),
    }


def _sort_videos_by_severity(videos: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
    """Rank videos by actual ML severity, then harmful count, then fetched count."""

    def sort_key(video: Dict[str, Any]) -> Tuple[int, int, int]:
        sev = video.get("highestSeverity")
        rank = SEVERITY_RANK.get(sev, 0) if isinstance(sev, str) else 0
        harmful = int(video.get("harmfulCommentCount", 0) or 0)
        fetched = int(video.get("fetchedCommentCount", 0) or 0)
        return (-rank, -harmful, -fetched)

    return sorted(videos, key=sort_key)


def run_youtube_detection_with_ml(
    *,
    api_key: Optional[str] = None,
    predictor: Optional[Any] = None,
    pipeline_fn: Callable[..., Dict[str, Any]] = run_detection_pipeline,
    person_name: str = "",
    channel_name: str = "",
    keyword: str = "",
    monitoring_mode: str = "from-date",
    from_date: str = "",
    max_videos: int = DEFAULT_MAX_VIDEOS,
    max_comments_per_video: int = DEFAULT_MAX_COMMENTS_PER_VIDEO,
    max_pages_per_video: int = DEFAULT_MAX_PAGES_PER_VIDEO,
    comment_order: str = "relevance",
    max_total_comment_pages: int = DEFAULT_MAX_TOTAL_COMMENT_PAGES,
    max_estimated_quota_units: int = DEFAULT_MAX_ESTIMATED_QUOTA_UNITS,
    search_order: str = DEFAULT_SEARCH_ORDER,
    include_video_comment_counts: bool = True,
    include_replies: bool = False,
    max_replies_per_parent: int = DEFAULT_MAX_REPLIES_PER_PARENT,
    max_reply_pages_per_parent: int = DEFAULT_MAX_REPLY_PAGES_PER_PARENT,
    max_total_reply_pages: int = DEFAULT_MAX_TOTAL_REPLY_PAGES,
    classify_comments: bool = True,
    exclude_irrelevant: bool = True,
    sort_by_severity: bool = False,
) -> Dict[str, Any]:
    """Execute YouTube detection pipeline and classify fetched comments with ML.

    Returns the pipeline payload enriched with per-comment ML fields,
    per-video ``severitySummary``, and overall ``severitySummary``.
    """
    # Validate inputs before loading the API key so bad requests fail with 400
    # even if YOUTUBE_API_KEY is not configured yet.
    if pipeline_fn is run_detection_pipeline:
        validate_pipeline_inputs(
            person_name=person_name,
            channel_name=channel_name,
            keyword=keyword,
            monitoring_mode=monitoring_mode,
            from_date=from_date,
            max_videos=max_videos,
            max_comments_per_video=max_comments_per_video,
            max_pages_per_video=max_pages_per_video,
            comment_order=comment_order,
            max_total_comment_pages=max_total_comment_pages,
            max_estimated_quota_units=max_estimated_quota_units,
            search_order=search_order,
        )

    resolved_api_key = (api_key or "").strip() or resolve_youtube_api_key()
    active_predictor = predictor if predictor is not None else get_predictor()

    pipeline_result = pipeline_fn(
        api_key=resolved_api_key,
        person_name=person_name,
        channel_name=channel_name,
        keyword=keyword,
        monitoring_mode=monitoring_mode,
        from_date=from_date,
        max_videos=max_videos,
        max_comments_per_video=max_comments_per_video,
        max_pages_per_video=max_pages_per_video,
        comment_order=comment_order,
        max_total_comment_pages=max_total_comment_pages,
        max_estimated_quota_units=max_estimated_quota_units,
        search_order=search_order,
        include_video_comment_counts=include_video_comment_counts,
        include_replies=include_replies,
        max_replies_per_parent=max_replies_per_parent,
        max_reply_pages_per_parent=max_reply_pages_per_parent,
        max_total_reply_pages=max_total_reply_pages,
        exclude_irrelevant=exclude_irrelevant,
    )

    result = dict(pipeline_result)
    raw_videos = list(pipeline_result.get("videos") or [])
    enriched_videos: List[Dict[str, Any]] = []
    model_unavailable_error: Optional[str] = None

    for raw_video in raw_videos:
        video = dict(raw_video)
        raw_comments = list(raw_video.get("comments") or [])
        has_replies = isinstance(raw_video.get("replies"), list)
        raw_replies = list(raw_video.get("replies") or []) if has_replies else []

        enriched_comments: List[Dict[str, Any]] = []
        for comment in raw_comments:
            enriched_c, model_unavailable_error = _classify_single_record(
                comment,
                active_predictor,
                resolved_api_key,
                classify_enabled=classify_comments,
                model_unavailable_error=model_unavailable_error,
            )
            enriched_comments.append(enriched_c)

        enriched_replies: List[Dict[str, Any]] = []
        if has_replies:
            for reply in raw_replies:
                enriched_r, model_unavailable_error = _classify_single_record(
                    reply,
                    active_predictor,
                    resolved_api_key,
                    classify_enabled=classify_comments,
                    model_unavailable_error=model_unavailable_error,
                )
                enriched_replies.append(enriched_r)
            video["replies"] = enriched_replies

        video_summary = _compute_record_severity_summary(enriched_comments, enriched_replies)
        video["comments"] = enriched_comments
        video["severitySummary"] = video_summary
        video["harmfulCommentCount"] = video_summary["harmfulCount"]
        video["highestSeverity"] = video_summary["highestSeverity"]
        video["mlClassificationStatus"] = _derive_ml_status(
            video_summary, classify_enabled=classify_comments
        )
        enriched_videos.append(video)

    overall_summary = _aggregate_overall_severity_summary(enriched_videos)
    overall_ml_status = _derive_ml_status(overall_summary, classify_enabled=classify_comments)

    if sort_by_severity and classify_comments:
        enriched_videos = _sort_videos_by_severity(enriched_videos)

    result["videos"] = enriched_videos
    result["severitySummary"] = overall_summary
    result["mlClassificationStatus"] = overall_ml_status
    result["mlError"] = model_unavailable_error
    result["mlLabels"] = list(SEVERITY_LABELS)

    return result
