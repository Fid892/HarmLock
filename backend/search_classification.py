"""Connect YouTube search results to the existing HarmLock ML predictor."""

import hashlib
import json
import logging
import os
import threading
from pathlib import Path

from ml_service.inference import ModelLoadError, get_predictor

logger = logging.getLogger(__name__)

VALID_LABELS = {"Neither", "Low", "Moderate", "Severe"}

_fingerprint_lock = threading.Lock()
_loaded_model_state: dict[str, object] = {
    "predictor_id": None,
    "load_count": None,
    "fingerprint": None,
    "warned_disk_change": False,
}


def _compute_disk_model_fingerprint(status: dict) -> str | None:
    """Compute a non-sensitive SHA-256 fingerprint from checkpoint stat + metadata."""
    raw_model_path = os.getenv("HARMLOCK_MODEL_PATH", "").strip()
    if not raw_model_path:
        return None

    checkpoint_path = Path(raw_model_path).expanduser()
    try:
        stat = checkpoint_path.stat()
    except OSError:
        return None

    if not checkpoint_path.is_file():
        return None

    payload = {
        "checkpoint_name": checkpoint_path.name,
        "checkpoint_size": stat.st_size,
        "checkpoint_mtime_ns": stat.st_mtime_ns,
        "backbone": status.get("backbone"),
        "head_type": status.get("head_type"),
        "max_length": status.get("max_length"),
        "labels": status.get("labels"),
        "tokenizer_source_type": status.get("tokenizer_source_type"),
    }
    encoded = json.dumps(payload, sort_keys=True, separators=(",", ":")).encode("utf-8")
    return hashlib.sha256(encoded).hexdigest()


def get_active_model_fingerprint() -> str | None:
    """Return the fingerprint of the active ML model without loading weights.

    HarmLockPredictor is a process-wide lazy singleton: once loaded, replacing
    the checkpoint file on disk does NOT reload weights in memory until the
    backend restarts. When loaded, this pins the fingerprint captured for that
    (predictor_id, load_count) so predictions from an older loaded model are
    never mislabeled with a newer on-disk checkpoint's fingerprint.
    """
    predictor = get_predictor()
    # get_status() reads only env vars / path existence / in-memory flags (never calls _load()).
    status = predictor.get_status()
    disk_fp = _compute_disk_model_fingerprint(status)

    if status.get("loaded") is True:
        load_count = status.get("load_count")
        predictor_id = id(predictor)
        with _fingerprint_lock:
            same_instance = (
                _loaded_model_state["predictor_id"] == predictor_id
                and _loaded_model_state["load_count"] == load_count
                and _loaded_model_state["fingerprint"] is not None
            )
            if not same_instance:
                _loaded_model_state["predictor_id"] = predictor_id
                _loaded_model_state["load_count"] = load_count
                _loaded_model_state["fingerprint"] = disk_fp
                _loaded_model_state["warned_disk_change"] = False
            elif (
                disk_fp is not None
                and disk_fp != _loaded_model_state["fingerprint"]
                and not _loaded_model_state["warned_disk_change"]
            ):
                logger.warning(
                    "ML checkpoint changed on disk while predictor singleton is already loaded; "
                    "restart the backend to activate the new model."
                )
                _loaded_model_state["warned_disk_change"] = True
            return _loaded_model_state["fingerprint"]  # type: ignore[return-value]

    return disk_fp


def classify_detection_result(result: dict) -> dict:
    """Classify retrieved comments and replies without changing original text."""

    predictor = get_predictor()

    total = 0
    classified = 0
    unclassified = 0
    model_unavailable = False

    for video in result.get("videos", []):
        video_total = 0
        video_classified = 0

        counts = {
            "Neither": 0,
            "Low": 0,
            "Moderate": 0,
            "Severe": 0,
            "Unclassified": 0,
        }

        items = (
            video.get("comments", [])
            + video.get("replies", [])
        )

        for comment in items:
            total += 1
            video_total += 1

            text = comment.get("commentText")

            comment["severity"] = "Unclassified"
            comment["confidence"] = None
            comment["probabilities"] = None
            comment["classificationStatus"] = "unclassified"

            if (
                not model_unavailable
                and isinstance(text, str)
                and text.strip()
            ):
                try:
                    prediction = predictor.predict(text)

                    severity = prediction.get("severity")

                    if (
                        prediction.get("success") is True
                        and severity in VALID_LABELS
                    ):
                        comment["severity"] = severity
                        comment["confidence"] = prediction.get("confidence")
                        comment["probabilities"] = prediction.get("probabilities")
                        comment["classificationStatus"] = "classified"

                except ModelLoadError:
                    model_unavailable = True
                    logger.warning("ML model unavailable during search.")

                except ValueError:
                    pass

                except Exception:
                    logger.warning("Comment classification failed.")

            severity = comment["severity"]
            counts[severity] += 1

            if comment["classificationStatus"] == "classified":
                classified += 1
                video_classified += 1
            else:
                unclassified += 1

        video["severityCounts"] = counts

        video["classifiedCommentCount"] = video_classified

        video["harmfulCommentCount"] = (
            counts["Low"]
            + counts["Moderate"]
            + counts["Severe"]
        )

        if video_total == 0:
            video["mlClassificationStatus"] = "no_comments"
        elif video_classified == video_total:
            video["mlClassificationStatus"] = "completed"
        elif video_classified == 0:
            video["mlClassificationStatus"] = "unavailable"
        else:
            video["mlClassificationStatus"] = "partial"

    result["classificationSummary"] = {
        "totalItems": total,
        "classifiedItems": classified,
        "unclassifiedItems": unclassified,
        "modelUnavailable": model_unavailable,
    }

    if total == 0:
        result["mlClassificationStatus"] = "no_comments"
    elif classified == total:
        result["mlClassificationStatus"] = "completed"
    elif classified == 0:
        result["mlClassificationStatus"] = "unavailable"
    else:
        result["mlClassificationStatus"] = "partial"

    model_fingerprint = (
        None if model_unavailable else get_active_model_fingerprint()
    )
    if model_fingerprint is not None:
        result["mlModelFingerprint"] = model_fingerprint
    else:
        result.pop("mlModelFingerprint", None)

    return result
