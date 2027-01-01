"""Offline regression tests for P0 Fix 1: notification transaction isolation.

Uses Python's built-in unittest module and an isolated in-memory SQLite
database only. Never touches the real PostgreSQL database, reads backend/.env
secrets, or consumes live YouTube API quota.
"""

from datetime import datetime, timedelta, timezone
import sys
import unittest
from pathlib import Path
from unittest.mock import patch

from fastapi import HTTPException
from sqlalchemy import create_engine, select
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

PROJECT_ROOT = Path(__file__).resolve().parents[1]
BACKEND_DIR = PROJECT_ROOT / "backend"
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from database import Base
from models import User, UserSession
from monitoring_models import MonitoredSearch
import monitoring_router
from notification_models import Notification, NotificationPreference
import notification_service
from search_models import Comment, SearchQuery, SearchVideo, Video
import search_classification
import search_router
from search_schemas import YouTubeSearchRequest
from search_storage import (
    calculate_cache_expiry,
    generate_cache_key,
    store_detection_result,
)


def _sample_result(
    video_id: str = "vidTX000001",
    comment_id: str = "cmtTX000001",
    *,
    classified: bool = True,
    severity: str = "Severe",
    ml_status: str = "completed",
) -> dict:
    comment = {
        "videoId": video_id,
        "commentId": comment_id,
        "authorName": "@tester",
        "authorChannelId": "UC" + "t" * 22,
        "commentText": "Sample severe comment for offline isolation test",
        "publishedAt": "2026-12-20T00:00:00Z",
        "updatedAt": "2026-12-20T00:00:00Z",
        "likeCount": 1,
        "replyCount": 0,
        "youtubeCommentUrl": f"https://www.youtube.com/watch?v={video_id}&lc={comment_id}",
    }
    if classified:
        comment["severity"] = severity
        comment["confidence"] = 0.95
        comment["probabilities"] = {
            "Neither": 0.01,
            "Low": 0.01,
            "Moderate": 0.03,
            "Severe": 0.95,
        }
        comment["classificationStatus"] = "classified"

    return {
        "status": "ok",
        "executionCompleted": True,
        "partial": False,
        "truncated": False,
        "isComplete": True,
        "error": None,
        "message": "",
        "mlClassificationStatus": ml_status,
        "classificationSummary": {
            "totalItems": 1,
            "classifiedItems": 1 if classified else 0,
            "unclassifiedItems": 0 if classified else 1,
            "modelUnavailable": not classified,
        },
        "summary": {
            "videosFound": 1,
            "uniqueVideos": 1,
            "duplicateVideosSkipped": 0,
            "invalidVideoIdsSkipped": 0,
            "videosProcessed": 1,
            "videosWithComments": 1,
            "videosEmptyComments": 0,
            "videosEmptyIncomplete": 0,
            "videosCommentsDisabled": 0,
            "videosUnavailable": 0,
            "videosUnknownAvailability": 0,
            "videosPartial": 0,
            "videosFailed": 0,
            "videosSkippedBudget": 0,
            "videosLimitedByBudget": 0,
            "videosSkippedQuota": 0,
            "videosSkippedRateLimit": 0,
            "totalCommentsFetched": 1,
            "totalRepliesFetched": 0,
            "quotaExhausted": False,
            "rateLimited": False,
            "workSkippedDueToBudget": False,
            "videoStatsStatus": "ok",
        },
        "videos": [
            {
                "videoId": video_id,
                "title": "Test Video Title",
                "description": "Test description",
                "channelId": "UC" + "c" * 22,
                "channelName": "Test Channel",
                "publishedAt": "2026-12-20T00:00:00Z",
                "youtubeUrl": f"https://www.youtube.com/watch?v={video_id}",
                "thumbnailUrl": "",
                "commentStatus": "ok",
                "fetchedCommentCount": 1,
                "totalVideoComments": 1,
                "partial": False,
                "limitedByBudget": False,
                "repeatedPageTokenDetected": False,
                "comments": [comment],
                "replies": [],
                "replyResults": [],
                "metadataMatch": {"matchLevel": "strong"},
            }
        ],
    }


def _sample_params() -> dict:
    payload = YouTubeSearchRequest(
        person_name="Alex",
        channel_name="",
        keyword="test",
        monitoring_mode="from-date",
        from_date="2026-12-01",
    )
    return search_router.prepare_search_parameters(payload)


def _insert_partial_alert_and_fail(db, user_id: int, result: dict):
    """Write a notification row inside the savepoint, then fail."""
    partial = Notification(
        user_id=user_id,
        video_id="vidPARTIAL",
        title="Should be rolled back",
        description="Partial notification created before failure.",
        category="severe-detection",
        severity="Severe",
        dedup_key="0" * 64,
        is_read=False,
    )
    db.add(partial)
    db.flush()
    raise RuntimeError("Simulated notification failure with secret=SHOULD_NOT_LOG")


class NotificationTransactionIsolationTests(unittest.TestCase):
    def setUp(self) -> None:
        self.engine = create_engine(
            "sqlite:///:memory:",
            connect_args={"check_same_thread": False},
            poolclass=StaticPool,
        )
        Base.metadata.create_all(bind=self.engine)
        self.Session = sessionmaker(
            autocommit=False,
            autoflush=False,
            bind=self.engine,
        )
        self.db = self.Session()

        self.user_a = User(
            full_name="Alice Tester",
            email="alice@example.com",
            password_hash="not-a-real-hash",
            role="normal",
            is_active=True,
        )
        self.user_b = User(
            full_name="Bob Tester",
            email="bob@example.com",
            password_hash="not-a-real-hash",
            role="normal",
            is_active=True,
        )
        self.db.add_all([self.user_a, self.user_b])
        self.db.flush()

        self.session_a = UserSession(
            user_id=self.user_a.id,
            token_hash="a" * 64,
            remember_me=False,
            expires_at=datetime.now(timezone.utc) + timedelta(hours=1),
        )
        self.db.add(self.session_a)
        self.db.commit()

    def tearDown(self) -> None:
        self.db.close()
        self.engine.dispose()

    def _fresh_db(self):
        return self.Session()

    def test_fresh_search_success_saves_search_and_notification(self) -> None:
        params = _sample_params()
        result = _sample_result()

        response = search_router.save_detection_result(
            db=self.db,
            user_id=self.user_a.id,
            search_parameters=params,
            result=result,
        )

        self.assertEqual(response["notificationStatus"], "ok")
        self.assertEqual(response["notificationsCreated"], 1)

        with self._fresh_db() as check_db:
            self.assertEqual(len(check_db.scalars(select(SearchQuery)).all()), 1)
            self.assertEqual(len(check_db.scalars(select(Video)).all()), 1)
            self.assertEqual(len(check_db.scalars(select(Comment)).all()), 1)
            self.assertEqual(len(check_db.scalars(select(SearchVideo)).all()), 1)
            notifs = check_db.scalars(select(Notification)).all()
            self.assertEqual(len(notifs), 1)
            self.assertEqual(notifs[0].user_id, self.user_a.id)
            self.assertEqual(notifs[0].severity, "Severe")

    def test_fresh_search_notification_failure_preserves_saved_results(self) -> None:
        params = _sample_params()
        result = _sample_result()

        with (
            patch.object(
                notification_service,
                "generate_detection_alerts",
                side_effect=_insert_partial_alert_and_fail,
            ),
            self.assertLogs("notification_service", level="WARNING") as logs,
        ):
            response = search_router.save_detection_result(
                db=self.db,
                user_id=self.user_a.id,
                search_parameters=params,
                result=result,
            )

        self.assertEqual(response["notificationStatus"], "failed")
        self.assertEqual(response["notificationsCreated"], 0)
        self.assertFalse(response["cacheHit"])
        joined_logs = " ".join(logs.output)
        self.assertNotIn("SHOULD_NOT_LOG", joined_logs)
        self.assertIn("RuntimeError", joined_logs)

        with self._fresh_db() as check_db:
            self.assertEqual(len(check_db.scalars(select(SearchQuery)).all()), 1)
            self.assertEqual(len(check_db.scalars(select(Video)).all()), 1)
            self.assertEqual(len(check_db.scalars(select(Comment)).all()), 1)
            self.assertEqual(len(check_db.scalars(select(SearchVideo)).all()), 1)
            self.assertEqual(len(check_db.scalars(select(Notification)).all()), 0)

    def test_fresh_search_outer_storage_failure_is_not_swallowed(self) -> None:
        params = _sample_params()
        result = _sample_result()

        with patch.object(
            search_router,
            "store_detection_result",
            side_effect=RuntimeError("outer storage failure"),
        ):
            with self.assertRaises(HTTPException) as ctx:
                search_router.save_detection_result(
                    db=self.db,
                    user_id=self.user_a.id,
                    search_parameters=params,
                    result=result,
                )

        self.assertEqual(ctx.exception.status_code, 500)
        with self._fresh_db() as check_db:
            self.assertEqual(len(check_db.scalars(select(SearchQuery)).all()), 0)
            self.assertEqual(len(check_db.scalars(select(Notification)).all()), 0)

    def _seed_cached_unclassified_search(self, params: dict) -> SearchQuery:
        raw_result = _sample_result(classified=False, ml_status="unavailable")
        search = store_detection_result(
            db=self.db,
            user_id=self.user_a.id,
            search_parameters=params,
            result=raw_result,
            from_date=datetime(2026, 12, 1, tzinfo=timezone.utc),
            allow_cache=True,
        )
        search.expires_at = calculate_cache_expiry(datetime.now(timezone.utc))
        self.db.commit()
        return search

    def test_cached_classification_update_success(self) -> None:
        payload = YouTubeSearchRequest(
            person_name="Alex",
            channel_name="",
            keyword="test",
            monitoring_mode="from-date",
            from_date="2026-12-01",
        )
        params = search_router.prepare_search_parameters(payload)
        search = self._seed_cached_unclassified_search(params)

        def fake_classify(res: dict) -> dict:
            c = res["videos"][0]["comments"][0]
            c["severity"] = "Severe"
            c["classificationStatus"] = "classified"
            res["mlClassificationStatus"] = "completed"
            return res

        with patch.object(search_router, "classify_detection_result", side_effect=fake_classify):
            response = search_router.search_youtube(
                payload=payload,
                auth=(self.user_a, self.session_a),
                db=self.db,
            )

        self.assertTrue(response["cacheHit"])
        self.assertEqual(response["searchId"], search.id)
        self.assertEqual(response["notificationStatus"], "ok")
        self.assertEqual(response["notificationsCreated"], 1)

        with self._fresh_db() as check_db:
            reloaded = check_db.get(SearchQuery, search.id)
            self.assertEqual(reloaded.result_snapshot["mlClassificationStatus"], "completed")
            self.assertEqual(len(check_db.scalars(select(Notification)).all()), 1)

    def test_cached_classification_update_notification_failure_preserves_cache(self) -> None:
        payload = YouTubeSearchRequest(
            person_name="Alex",
            channel_name="",
            keyword="test",
            monitoring_mode="from-date",
            from_date="2026-12-01",
        )
        params = search_router.prepare_search_parameters(payload)
        search = self._seed_cached_unclassified_search(params)

        def fake_classify(res: dict) -> dict:
            c = res["videos"][0]["comments"][0]
            c["severity"] = "Severe"
            c["classificationStatus"] = "classified"
            res["mlClassificationStatus"] = "completed"
            return res

        with (
            patch.object(search_router, "classify_detection_result", side_effect=fake_classify),
            patch.object(
                notification_service,
                "generate_detection_alerts",
                side_effect=_insert_partial_alert_and_fail,
            ),
            self.assertLogs("notification_service", level="WARNING"),
        ):
            response = search_router.search_youtube(
                payload=payload,
                auth=(self.user_a, self.session_a),
                db=self.db,
            )

        self.assertTrue(response["cacheHit"])
        self.assertEqual(response["searchId"], search.id)
        self.assertEqual(response["notificationStatus"], "failed")
        self.assertEqual(response["notificationsCreated"], 0)

        with self._fresh_db() as check_db:
            reloaded = check_db.get(SearchQuery, search.id)
            self.assertEqual(reloaded.result_snapshot["mlClassificationStatus"], "completed")
            self.assertEqual(len(check_db.scalars(select(Notification)).all()), 0)

    def _seed_monitoring(self, params: dict) -> MonitoredSearch:
        mon = MonitoredSearch(
            user_id=self.user_a.id,
            source_search_id=None,
            person_name=params["person_name"],
            channel_name=params["channel_name"],
            keyword=params["keyword"],
            monitoring_mode=params["monitoring_mode"],
            from_date=datetime(2026, 12, 1, tzinfo=timezone.utc),
            search_parameters=dict(params),
            cache_key=generate_cache_key(params),
            status="active",
            matched_videos_count=0,
            last_checked_at=None,
        )
        self.db.add(mon)
        self.db.commit()
        return mon

    def test_manual_monitoring_scan_success(self) -> None:
        params = _sample_params()
        mon = self._seed_monitoring(params)
        scan_result = _sample_result(video_id="vidMON00001", comment_id="cmtMON00001")

        with (
            patch.object(search_router, "execute_youtube_search", return_value=scan_result),
            patch.object(search_classification, "classify_detection_result", side_effect=lambda r: r),
        ):
            response = monitoring_router.run_monitoring(
                monitoring_id=mon.id,
                auth=(self.user_a, self.session_a),
                db=self.db,
            )

        self.assertEqual(response["notificationStatus"], "ok")
        self.assertEqual(response["notificationsCreated"], 1)
        self.assertEqual(response["monitoring"]["matchedVideosCount"], 1)

        with self._fresh_db() as check_db:
            reloaded_mon = check_db.get(MonitoredSearch, mon.id)
            self.assertEqual(reloaded_mon.source_search_id, response["searchId"])
            self.assertEqual(reloaded_mon.matched_videos_count, 1)
            self.assertIsNotNone(reloaded_mon.last_checked_at)
            self.assertEqual(len(check_db.scalars(select(Notification)).all()), 1)

    def test_manual_monitoring_scan_notification_failure_preserves_scan(self) -> None:
        params = _sample_params()
        mon = self._seed_monitoring(params)
        scan_result = _sample_result(video_id="vidMON00002", comment_id="cmtMON00002")

        with (
            patch.object(search_router, "execute_youtube_search", return_value=scan_result),
            patch.object(search_classification, "classify_detection_result", side_effect=lambda r: r),
            patch.object(
                notification_service,
                "generate_detection_alerts",
                side_effect=_insert_partial_alert_and_fail,
            ),
            self.assertLogs("notification_service", level="WARNING"),
        ):
            response = monitoring_router.run_monitoring(
                monitoring_id=mon.id,
                auth=(self.user_a, self.session_a),
                db=self.db,
            )

        self.assertEqual(response["notificationStatus"], "failed")
        self.assertEqual(response["notificationsCreated"], 0)
        self.assertEqual(response["monitoring"]["matchedVideosCount"], 1)

        with self._fresh_db() as check_db:
            reloaded_mon = check_db.get(MonitoredSearch, mon.id)
            self.assertEqual(reloaded_mon.source_search_id, response["searchId"])
            self.assertEqual(reloaded_mon.matched_videos_count, 1)
            self.assertIsNotNone(reloaded_mon.last_checked_at)
            self.assertEqual(len(check_db.scalars(select(SearchQuery)).all()), 1)
            self.assertEqual(len(check_db.scalars(select(Notification)).all()), 0)

    def test_preferences_dedup_and_user_isolation_preserved(self) -> None:
        result = _sample_result(video_id="vidISO00001", comment_id="cmtISO00001")

        # First alert for User A succeeds.
        out1 = notification_service.safely_generate_detection_alerts(
            self.db, self.user_a.id, result
        )
        self.db.commit()
        self.assertEqual(out1, {"notificationStatus": "ok", "notificationsCreated": 1})

        # Second alert for User A within 24h is deduplicated.
        out2 = notification_service.safely_generate_detection_alerts(
            self.db, self.user_a.id, result
        )
        self.db.commit()
        self.assertEqual(out2, {"notificationStatus": "ok", "notificationsCreated": 0})

        # User B is isolated and still receives an alert.
        out_b = notification_service.safely_generate_detection_alerts(
            self.db, self.user_b.id, result
        )
        self.db.commit()
        self.assertEqual(out_b, {"notificationStatus": "ok", "notificationsCreated": 1})

        # Opt-out preference prevents alert creation for User A on a new video.
        self.db.add(
            NotificationPreference(
                user_id=self.user_a.id,
                severe_instant_alerts=False,
            )
        )
        self.db.commit()
        new_result = _sample_result(video_id="vidOPT00001", comment_id="cmtOPT00001")
        out_opt = notification_service.safely_generate_detection_alerts(
            self.db, self.user_a.id, new_result
        )
        self.db.commit()
        self.assertEqual(out_opt, {"notificationStatus": "ok", "notificationsCreated": 0})


if __name__ == "__main__":
    unittest.main()
