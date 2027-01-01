from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, ConfigDict, StrictBool
from sqlalchemy import select, update, func
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

from database import get_db
from auth_router import get_current_session_user
from models import User, UserSession
from notification_models import (
    Notification,
    NotificationPreference,
)

router = APIRouter(
    prefix="/api/notifications",
    tags=["Notifications"],
)


class UpdatePreferencesRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    severeInstantAlerts: StrictBool | None = None
    emailAlerts: StrictBool | None = None
    channelCommentAlerts: StrictBool | None = None
    reportStatusAlerts: StrictBool | None = None


def serialize_notification(row: Notification) -> dict:
    return {
        "id": str(row.id),
        "videoId": row.video_id,
        "title": row.title,
        "description": row.description,
        "category": row.category,
        "severity": row.severity,
        "timestamp": row.created_at,
        "read": row.is_read,
        "roleScope": "both",
        "targetRoute": "search",
    }


def serialize_preferences(row) -> dict:
    return {
        "severeInstantAlerts": (
            row.severe_instant_alerts if row else True
        ),
        "emailAlerts": (
            row.email_alerts if row else False
        ),
        "channelCommentAlerts": (
            row.channel_comment_alerts if row else True
        ),
        "reportStatusAlerts": (
            row.report_status_alerts if row else True
        ),
        "emailDeliveryEnabled": False,
    }


@router.get("")
def get_notifications(
    auth: tuple[User, UserSession] = Depends(
        get_current_session_user
    ),
    db: Session = Depends(get_db),
):
    user_id = auth[0].id

    rows = db.scalars(
        select(Notification)
        .where(Notification.user_id == user_id)
        .order_by(
            Notification.created_at.desc(),
            Notification.id.desc(),
        )
        .limit(100)
    ).all()

    unread_count = db.scalar(
        select(func.count(Notification.id)).where(
            Notification.user_id == user_id,
            Notification.is_read.is_(False),
        )
    )

    return {
        "items": [
            serialize_notification(row) for row in rows
        ],
        "unreadCount": unread_count or 0,
    }


@router.patch("/read-all")
def mark_all_as_read(
    auth: tuple[User, UserSession] = Depends(
        get_current_session_user
    ),
    db: Session = Depends(get_db),
):
    try:
        result = db.execute(
            update(Notification)
            .where(
                Notification.user_id == auth[0].id,
                Notification.is_read.is_(False),
            )
            .values(is_read=True)
        )

        updated_count = result.rowcount
        db.commit()

        return {
            "success": True,
            "updatedCount": updated_count,
        }

    except SQLAlchemyError as exc:
        db.rollback()
        raise HTTPException(
            status_code=503,
            detail="Unable to update notifications.",
        ) from exc


@router.get("/preferences")
def get_preferences(
    auth: tuple[User, UserSession] = Depends(
        get_current_session_user
    ),
    db: Session = Depends(get_db),
):
    row = db.get(
        NotificationPreference, auth[0].id
    )

    return serialize_preferences(row)


@router.patch("/preferences")
def update_preferences(
    payload: UpdatePreferencesRequest,
    auth: tuple[User, UserSession] = Depends(
        get_current_session_user
    ),
    db: Session = Depends(get_db),
):
    user_id = auth[0].id

    field_map = {
        "severeInstantAlerts": "severe_instant_alerts",
        "emailAlerts": "email_alerts",
        "channelCommentAlerts": "channel_comment_alerts",
        "reportStatusAlerts": "report_status_alerts",
    }

    try:
        db.scalar(
            select(User)
            .where(User.id == user_id)
            .with_for_update()
        )

        row = db.get(
            NotificationPreference, user_id
        )

        if row is None:
            row = NotificationPreference(
                user_id=user_id
            )
            db.add(row)

        for key, value in payload.model_dump(
            exclude_none=True
        ).items():
            setattr(row, field_map[key], value)

        db.flush()
        db.refresh(row)

        response = serialize_preferences(row)

        db.commit()

        return response

    except SQLAlchemyError as exc:
        db.rollback()
        raise HTTPException(
            status_code=503,
            detail="Unable to save alert preferences.",
        ) from exc


@router.patch("/{notification_id}/read")
def mark_notification_as_read(
    notification_id: int,
    auth: tuple[User, UserSession] = Depends(
        get_current_session_user
    ),
    db: Session = Depends(get_db),
):
    row = db.scalar(
        select(Notification).where(
            Notification.id == notification_id,
            Notification.user_id == auth[0].id,
        )
    )

    if row is None:
        raise HTTPException(
            status_code=404,
            detail="Notification not found.",
        )

    try:
        row.is_read = True

        db.flush()
        db.refresh(row)

        response = serialize_notification(row)

        db.commit()

        return {
            "success": True,
            "notification": response,
        }

    except SQLAlchemyError as exc:
        db.rollback()
        raise HTTPException(
            status_code=503,
            detail="Unable to update notification.",
        ) from exc
