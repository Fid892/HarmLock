"""Authenticated YouTube Search & Detect API."""

import logging
import os
import sys
from pathlib import Path

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from database import get_db
from auth_router import get_current_session_user
from models import User, UserSession
from search_schemas import YouTubeSearchRequest
from search_classification import (
    classify_detection_result,
    get_active_model_fingerprint,
)
from notification_service import safely_generate_detection_alerts

from search_storage import (
    find_cached_search,
    store_detection_result,
    is_cacheable_result,
    update_cached_classification,
)

PROJECT_ROOT = Path(__file__).resolve().parents[1]

if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from youtube_detection_pipeline import (
    run_detection_pipeline,
    validate_pipeline_inputs,
)

logger = logging.getLogger(__name__)

router = APIRouter(
    prefix="/api/search",
    tags=["Search & Detect"],
)

def prepare_search_parameters(payload: YouTubeSearchRequest) -> dict:
    """Validate and normalize search inputs before cache lookup."""

    parameters = payload.model_dump()

    validation_parameters = {
        key: value
        for key, value in parameters.items()
        if key not in {
            "include_video_comment_counts",
            "include_replies",
            "max_replies_per_parent",
            "max_reply_pages_per_parent",
            "max_total_reply_pages",
        }
    }

    try:
        normalized = validate_pipeline_inputs(
            **validation_parameters
        )
    except ValueError as exc:
        raise HTTPException(
            status_code=422,
            detail=str(exc),
        ) from exc

    for key in validation_parameters:
        if key in normalized:
            parameters[key] = normalized[key]

    return parameters

def get_cached_detection_result(
    db: Session,
    user_id: int,
    search_parameters: dict,
) -> dict | None:
    """Return a valid cached result belonging to the current user."""

    cached_search = find_cached_search(
        db=db,
        user_id=user_id,
        search_parameters=search_parameters,
    )

    if cached_search is None:
        return None

    snapshot = cached_search.result_snapshot

    if not isinstance(snapshot, dict):
        return None

    if not is_cacheable_result(snapshot):
        return None

    from copy import deepcopy

    return {
        "searchId": cached_search.id,
        "cacheHit": True,
        "result": deepcopy(snapshot),
    }

def get_youtube_api_key() -> str:
    """Read the YouTube API key from backend configuration."""

    api_key = os.getenv("YOUTUBE_API_KEY", "").strip()

    if not api_key:
        raise HTTPException(
            status_code=503,
            detail="YouTube API is not configured on the server.",
        )

    return api_key


def execute_youtube_search(
    search_parameters: dict,
) -> dict:
    """Execute the existing YouTube detection pipeline."""

    api_key = get_youtube_api_key()

    try:
        result = run_detection_pipeline(
            api_key=api_key,
            **search_parameters,
        )
    except ValueError as exc:
        raise HTTPException(
            status_code=422,
            detail="Invalid YouTube search parameters.",
        ) from exc
    except Exception:
        logger.error("Unexpected YouTube pipeline failure.")

        raise HTTPException(
            status_code=502,
            detail="YouTube search could not be completed.",
        ) from None

    if (
        not isinstance(result, dict)
        or not isinstance(result.get("videos"), list)
    ):
        raise HTTPException(
            status_code=502,
            detail="Invalid response from YouTube detection pipeline.",
        )

    return result

def save_detection_result(
    db: Session,
    user_id: int,
    search_parameters: dict,
    result: dict,
) -> dict:
    """Store detection results using a database transaction."""

    from datetime import datetime, timezone

    try:
        from_date = None

        if search_parameters["monitoring_mode"] == "from-date":
            from_date = datetime.strptime(
                search_parameters["from_date"],
                "%Y-%m-%d",
            ).replace(tzinfo=timezone.utc)

        search = store_detection_result(
            db=db,
            user_id=user_id,
            search_parameters=search_parameters,
            result=result,
            from_date=from_date,
            allow_cache=is_cacheable_result(result),
        )

        # Ensure pending search writes are flushed before entering the alert savepoint.
        db.flush()
        search_id = search.id

        notification_outcome = safely_generate_detection_alerts(
            db=db,
            user_id=user_id,
            result=result,
        )

        db.commit()

    except Exception:
        db.rollback()

        logger.error("Detection result storage failed.")

        raise HTTPException(
            status_code=500,
            detail="Search results could not be saved.",
        ) from None

    return {
        "searchId": search_id,
        "cacheHit": False,
        "result": result,
        **notification_outcome,
    }

@router.post(
    "/youtube",
    summary="Search YouTube videos, comments and replies",
)
def search_youtube(
    payload: YouTubeSearchRequest,
    auth: tuple[User, UserSession] = Depends(
        get_current_session_user
    ),
    db: Session = Depends(get_db),
):
    """Execute an authenticated YouTube search."""

    user, _session = auth
    user_id = user.id

    search_parameters = prepare_search_parameters(payload)

    try:
        cached_response = get_cached_detection_result(
            db=db,
            user_id=user_id,
            search_parameters=search_parameters,
        )

        # Release the read transaction before external API calls.
        db.rollback()

    except Exception:
        db.rollback()

        logger.error("Search cache lookup failed.")

        raise HTTPException(
            status_code=503,
            detail="Search storage is temporarily unavailable.",
        ) from None

    if cached_response is not None:
        cached_result = cached_response["result"]
        cached_status = cached_result.get("mlClassificationStatus")
        cached_fingerprint = cached_result.get("mlModelFingerprint")

        if cached_status == "no_comments":
            return cached_response

        if cached_status == "completed":
            current_fingerprint = get_active_model_fingerprint()
            if (
                current_fingerprint is None
                or cached_fingerprint == current_fingerprint
            ):
                return cached_response

        classify_detection_result(cached_result)

        # Preserve historical completed predictions in DB, but NEVER return stale
        # predictions as current when reclassification with the new model fails.
        if (
            cached_status == "completed"
            and cached_result.get("mlClassificationStatus") == "unavailable"
        ):
            return {
                **cached_response,
                "mlCacheStatus": "stale_model_unavailable",
                "notificationStatus": "skipped",
                "notificationsCreated": 0,
            }

        try:
            updated = update_cached_classification(
                db=db,
                user_id=user_id,
                search_id=cached_response["searchId"],
                search_parameters=search_parameters,
                result=cached_result,
                expected_status=cached_status,
                expected_fingerprint=cached_fingerprint,
                check_expected=True,
            )

            if updated:
                # Ensure cached classification updates are flushed before the alert savepoint.
                db.flush()

                notification_outcome = safely_generate_detection_alerts(
                    db=db,
                    user_id=user_id,
                    result=cached_result,
                )

                db.commit()
                return {
                    **cached_response,
                    **notification_outcome,
                }

            db.rollback()

            latest_cached = get_cached_detection_result(
                db=db,
                user_id=user_id,
                search_parameters=search_parameters,
            )

            db.rollback()

            if latest_cached is not None:
                return latest_cached

        except Exception:
            db.rollback()
            logger.error("Cached classification update failed.")

            raise HTTPException(
                status_code=503,
                detail="Cached search results could not be updated.",
            ) from None

    result = execute_youtube_search(
        search_parameters=search_parameters,
    )

    classify_detection_result(result)

    return save_detection_result(
        db=db,
        user_id=user_id,
        search_parameters=search_parameters,
        result=result,
    )
