import hashlib
import logging
from datetime import datetime, timedelta, timezone

from sqlalchemy import select
from sqlalchemy.orm import Session

from models import User
from notification_models import (
    Notification,
    NotificationPreference,
)

logger = logging.getLogger(__name__)


def generate_detection_alerts(
    db: Session,
    user_id: int,
    result: dict,
) -> int:
    # Generate user-specific alerts for severe ML predictions.

    if result.get("status") not in ("ok", "partial"):
        return 0

    # Serialize alert generation for the same user.
    user = db.scalar(
        select(User)
        .where(User.id == user_id)
        .with_for_update()
    )

    if user is None or not user.is_active:
        return 0

    preferences = db.get(
        NotificationPreference, user_id
    )

    if (
        preferences is not None
        and not preferences.severe_instant_alerts
    ):
        return 0

    now = datetime.now(timezone.utc)
    cutoff = now - timedelta(hours=24)

    created_count = 0
    processed_videos = set()

    for video in result.get("videos", []):
        video_id = video.get("videoId")

        if (
            not isinstance(video_id, str)
            or not video_id
            or len(video_id) > 32
            or video_id in processed_videos
        ):
            continue

        processed_videos.add(video_id)

        severe_ids = set()

        items = (
            video.get("comments", [])
            + video.get("replies", [])
        )

        for item in items:
            comment_id = item.get("commentId")

            if (
                isinstance(comment_id, str)
                and comment_id
                and item.get("severity") == "Severe"
                and item.get("classificationStatus") == "classified"
            ):
                severe_ids.add(comment_id)

        severe_count = len(severe_ids)

        if severe_count == 0:
            continue

        dedup_key = hashlib.sha256(
            f"severe-detection:{video_id}".encode("utf-8")
        ).hexdigest()

        existing = db.scalar(
            select(Notification.id)
            .where(
                Notification.user_id == user_id,
                Notification.dedup_key == dedup_key,
                Notification.created_at >= cutoff,
            )
            .limit(1)
        )

        if existing is not None:
            continue

        video_title = str(
            video.get("title") or "YouTube video"
        )[:200]

        notification = Notification(
            user_id=user_id,
            video_id=video_id,
            title="Severe cyberbullying prediction detected",
            description=(
                f"{severe_count} retrieved comments or replies "
                f"were classified as Severe in: {video_title}. "
                "Review the original content before taking action."
            ),
            category="severe-detection",
            severity="Severe",
            dedup_key=dedup_key,
            is_read=False,
            created_at=now,
        )

        db.add(notification)
        db.flush()

        created_count += 1

    return created_count


def safely_generate_detection_alerts(
    db: Session,
    user_id: int,
    result: dict,
) -> dict:
    """Run alert generation in a savepoint so failures stay non-fatal.

    Callers must flush pending outer search/monitoring changes before calling
    this helper. If alert generation fails, only the savepoint is rolled back
    (when recoverable) so successful search or monitoring writes can still
    commit. Unrecoverable outer-session failures propagate to the caller.
    """
    try:
        with db.begin_nested():
            created_count = generate_detection_alerts(
                db=db,
                user_id=user_id,
                result=result,
            )
    except Exception as exc:
        logger.warning(
            "Notification alert generation failed for user_id=%s (%s); "
            "preserving saved search or monitoring results.",
            user_id,
            type(exc).__name__,
        )
        return {
            "notificationStatus": "failed",
            "notificationsCreated": 0,
        }

    return {
        "notificationStatus": "ok",
        "notificationsCreated": created_count,
    }
