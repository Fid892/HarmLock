from typing import Literal
import hashlib
import json

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError, SQLAlchemyError
from sqlalchemy.orm import Session

from database import get_db
from auth_router import get_current_session_user
from models import User, UserSession
from search_models import SearchQuery
from monitoring_models import MonitoredSearch

router = APIRouter(
    prefix="/api/monitoring",
    tags=["Monitoring"],
)


class SaveMonitoringRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    search_id: int = Field(gt=0)


class UpdateMonitoringRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    status: Literal["active", "paused"]


def serialize_monitoring(row: MonitoredSearch) -> dict:
    return {
        "id": row.id,
        "sourceSearchId": row.source_search_id,
        "personName": row.person_name,
        "channelName": row.channel_name,
        "keyword": row.keyword,
        "monitoringMode": row.monitoring_mode,
        "fromDate": row.from_date,
        "status": row.status,
        "matchedVideosCount": row.matched_videos_count,
        "createdAt": row.created_at,
        "lastCheckedAt": row.last_checked_at,
        "automaticMonitoringEnabled": False,
    }


@router.post("")
def save_monitoring(
    payload: SaveMonitoringRequest,
    auth: tuple[User, UserSession] = Depends(
        get_current_session_user
    ),
    db: Session = Depends(get_db),
):
    user_id = auth[0].id

    source = db.scalar(
        select(SearchQuery).where(
            SearchQuery.id == payload.search_id,
            SearchQuery.user_id == user_id,
        )
    )

    if source is None:
        raise HTTPException(
            status_code=404,
            detail="Search not found.",
        )

    if source.status not in ("completed", "partial"):
        raise HTTPException(
            status_code=409,
            detail="Only completed or partial searches can be saved.",
        )

    snapshot = source.result_snapshot

    if not isinstance(snapshot, dict):
        raise HTTPException(
            status_code=409,
            detail="Search results are unavailable.",
        )

    if not isinstance(snapshot.get("videos"), list):
        raise HTTPException(
            status_code=409,
            detail="Invalid saved search results.",
        )

    params = source.search_parameters
    # Monitoring identity must remain independent of cache versions.
    normalized_parameters = json.dumps(
        params,
        sort_keys=True,
        ensure_ascii=False,
        separators=(",", ":"),
        allow_nan=False,
    )

    cache_key = hashlib.sha256(
        normalized_parameters.encode("utf-8")
    ).hexdigest()

    existing_query = select(MonitoredSearch).where(
        MonitoredSearch.user_id == user_id,
        MonitoredSearch.cache_key == cache_key,
    )

    existing = db.scalar(existing_query)

    if existing is not None:
        return {
            "alreadySaved": True,
            "monitoring": serialize_monitoring(existing),
        }

    row = MonitoredSearch(
        user_id=user_id,
        source_search_id=source.id,
        person_name=source.person_name,
        channel_name=params.get("channel_name") or source.channel_id,
        keyword=source.keyword,
        monitoring_mode=source.monitoring_mode,
        from_date=source.from_date,
        search_parameters=dict(params),
        cache_key=cache_key,
        status="active",
        matched_videos_count=len(snapshot["videos"]),
        last_checked_at=source.completed_at,
    )

    try:
        db.add(row)
        db.flush()
        db.refresh(row)
        response = serialize_monitoring(row)
        db.commit()

    except IntegrityError:
        db.rollback()

        existing = db.scalar(existing_query)

        if existing is not None:
            return {
                "alreadySaved": True,
                "monitoring": serialize_monitoring(existing),
            }

        raise HTTPException(
            status_code=409,
            detail="Monitoring record could not be saved.",
        ) from None

    except SQLAlchemyError:
        db.rollback()

        raise HTTPException(
            status_code=503,
            detail="Monitoring storage is unavailable.",
        ) from None

    return {
        "alreadySaved": False,
        "monitoring": response,
    }


@router.get("")
def list_monitoring(
    auth: tuple[User, UserSession] = Depends(
        get_current_session_user
    ),
    db: Session = Depends(get_db),
):
    rows = db.scalars(
        select(MonitoredSearch)
        .where(MonitoredSearch.user_id == auth[0].id)
        .order_by(MonitoredSearch.created_at.desc())
    ).all()

    return {
        "items": [serialize_monitoring(row) for row in rows]
    }


@router.patch("/{monitoring_id}")
def update_monitoring(
    monitoring_id: int,
    payload: UpdateMonitoringRequest,
    auth: tuple[User, UserSession] = Depends(
        get_current_session_user
    ),
    db: Session = Depends(get_db),
):
    row = db.scalar(
        select(MonitoredSearch).where(
            MonitoredSearch.id == monitoring_id,
            MonitoredSearch.user_id == auth[0].id,
        )
    )

    if row is None:
        raise HTTPException(
            status_code=404,
            detail="Monitoring record not found.",
        )

    try:
        row.status = payload.status
        db.flush()
        db.refresh(row)
        response = serialize_monitoring(row)
        db.commit()

    except SQLAlchemyError:
        db.rollback()

        raise HTTPException(
            status_code=503,
            detail="Monitoring update failed.",
        ) from None

    return response


@router.post("/{monitoring_id}/run")
def run_monitoring(
    monitoring_id: int,
    auth: tuple[User, UserSession] = Depends(
        get_current_session_user
    ),
    db: Session = Depends(get_db),
):
    """Run a fresh scan for an active saved search."""

    from datetime import datetime, timezone
    from search_router import (
        execute_youtube_search,
        prepare_search_parameters,
    )
    from search_schemas import YouTubeSearchRequest
    from search_classification import classify_detection_result
    from notification_service import safely_generate_detection_alerts
    from search_storage import (
        store_detection_result,
        is_cacheable_result,
    )

    user_id = auth[0].id

    query = select(MonitoredSearch).where(
        MonitoredSearch.id == monitoring_id,
        MonitoredSearch.user_id == user_id,
    )

    row = db.scalar(query)

    if row is None:
        raise HTTPException(
            status_code=404,
            detail="Monitoring record not found.",
        )

    if row.status != "active":
        raise HTTPException(
            status_code=409,
            detail="Resume monitoring before running a scan.",
        )

    parameters = dict(row.search_parameters)
    previous_checked_at = row.last_checked_at

    # Release the database transaction before external calls.
    db.rollback()

    payload = YouTubeSearchRequest(**parameters)
    parameters = prepare_search_parameters(payload)

    result = execute_youtube_search(parameters)

    usable = (
        result.get("status") == "ok"
        and result.get("executionCompleted") is True
    ) or (
        result.get("status") == "partial"
        and bool(result.get("videos"))
    )

    if not usable:
        raise HTTPException(
            status_code=502,
            detail="Monitoring scan failed or returned no usable results.",
        )

    classify_detection_result(result)

    try:
        row = db.scalar(query.with_for_update())

        if row is None:
            raise HTTPException(
                status_code=404,
                detail="Monitoring record not found.",
            )

        if row.status != "active":
            raise HTTPException(
                status_code=409,
                detail="Monitoring was paused during the scan.",
            )

        if row.last_checked_at != previous_checked_at:
            raise HTTPException(
                status_code=409,
                detail="Another monitoring scan has already completed.",
            )

        from_date = None

        if parameters["monitoring_mode"] == "from-date":
            from_date = datetime.strptime(
                parameters["from_date"],
                "%Y-%m-%d",
            ).replace(tzinfo=timezone.utc)

        search = store_detection_result(
            db=db,
            user_id=user_id,
            search_parameters=parameters,
            result=result,
            from_date=from_date,
            allow_cache=is_cacheable_result(result),
        )

        db.flush()

        row.source_search_id = search.id
        row.matched_videos_count = len({
            video["videoId"]
            for video in result["videos"]
        })
        row.last_checked_at = datetime.now(timezone.utc)

        # Flush monitoring updates before entering the alert savepoint.
        db.flush()

        notification_outcome = safely_generate_detection_alerts(
            db=db,
            user_id=user_id,
            result=result,
        )

        db.flush()
        db.refresh(row)

        response = {
            "monitoring": serialize_monitoring(row),
            "searchId": search.id,
            "cacheHit": False,
            "scanStatus": result.get("status"),
            "mlClassificationStatus": result.get(
                "mlClassificationStatus"
            ),
            "classificationSummary": result.get(
                "classificationSummary"
            ),
            "summary": result.get("summary"),
            **notification_outcome,
        }

        db.commit()

    except HTTPException:
        db.rollback()
        raise

    except Exception:
        db.rollback()
        raise HTTPException(
            status_code=500,
            detail="Monitoring results could not be saved.",
        ) from None

    return response


@router.delete("/{monitoring_id}")
def delete_monitoring(
    monitoring_id: int,
    auth: tuple[User, UserSession] = Depends(
        get_current_session_user
    ),
    db: Session = Depends(get_db),
):
    """Remove only the current user's saved monitoring search entry."""
    row = db.scalar(
        select(MonitoredSearch)
        .where(
            MonitoredSearch.id == monitoring_id,
            MonitoredSearch.user_id == auth[0].id,
        )
        .with_for_update()
    )

    if row is None:
        raise HTTPException(
            status_code=404,
            detail="Monitoring record not found.",
        )

    try:
        db.delete(row)
        db.commit()
    except SQLAlchemyError:
        db.rollback()
        raise HTTPException(
            status_code=503,
            detail="Monitoring record could not be removed.",
        ) from None

    return {
        "success": True,
        "deletedId": monitoring_id,
    }
