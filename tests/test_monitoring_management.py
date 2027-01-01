"""Offline regression tests for Step 3.3: monitoring management & removal.

Uses Python's built-in unittest module and an isolated in-memory SQLite
database with PRAGMA foreign_keys=ON. Never touches the real PostgreSQL
database, reads backend/.env secrets, or consumes live YouTube API quota.
"""

from datetime import datetime, timedelta, timezone
from pathlib import Path
import sys
import unittest
from unittest.mock import patch

from fastapi import FastAPI, HTTPException
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, event, select
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

PROJECT_ROOT = Path(__file__).resolve().parents[1]
BACKEND_DIR = PROJECT_ROOT / "backend"
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from database import Base, get_db
from models import User, UserSession
from monitoring_models import MonitoredSearch
import monitoring_router
from notification_models import Notification
import search_classification
from search_models import Comment, SearchQuery, SearchVideo, Video
import search_router
from search_schemas import YouTubeSearchRequest
from search_storage import store_detection_result


def _sample_result(video_id: str = "vidDEL00001", comment_id: str = "cmtDEL00001") -> dict:
    return {
        "status": "ok",
        "executionCompleted": True,
        "partial": False,
        "error": None,
        "mlClassificationStatus": "completed",
        "summary": {
            "quotaExhausted": False,
            "rateLimited": False,
            "workSkippedDueToBudget": False,
            "invalidVideoIdsSkipped": 0,
            "videoStatsStatus": "ok",
        },
        "videos": [
            {
                "videoId": video_id,
                "title": "Preserved Video",
                "description": "Preserved description",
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
                "metadataMatch": {"matchLevel": "strong"},
                "comments": [
                    {
                        "videoId": video_id,
                        "commentId": comment_id,
                        "authorName": "@tester",
                        "authorChannelId": "UC" + "t" * 22,
                        "commentText": "Preserved severe comment",
                        "publishedAt": "2026-12-20T00:00:00Z",
                        "updatedAt": "2026-12-20T00:00:00Z",
                        "likeCount": 1,
                        "replyCount": 0,
                        "youtubeCommentUrl": f"https://www.youtube.com/watch?v={video_id}&lc={comment_id}",
                        "severity": "Severe",
                        "confidence": 0.9,
                        "classificationStatus": "classified",
                    }
                ],
                "replies": [],
                "replyResults": [],
            }
        ],
    }


def _sample_params() -> dict:
    payload = YouTubeSearchRequest(
        person_name="Alex",
        channel_name="",
        keyword="monitor",
        monitoring_mode="from-date",
        from_date="2026-12-01",
    )
    return search_router.prepare_search_parameters(payload)


class MonitoringManagementTests(unittest.TestCase):
    def setUp(self) -> None:
        self.engine = create_engine(
            "sqlite:///:memory:",
            connect_args={"check_same_thread": False},
            poolclass=StaticPool,
        )

        @event.listens_for(self.engine, "connect")
        def _set_fk_pragma(dbapi_connection, _connection_record):
            cursor = dbapi_connection.cursor()
            cursor.execute("PRAGMA foreign_keys=ON")
            cursor.close()

        Base.metadata.create_all(bind=self.engine)
        self.Session = sessionmaker(
            autocommit=False,
            autoflush=False,
            bind=self.engine,
        )
        self.db = self.Session()

        self.user_a = User(
            full_name="Alice Owner",
            email="alice.mon@example.com",
            password_hash="not-a-real-hash",
            role="normal",
            is_active=True,
        )
        self.user_b = User(
            full_name="Bob Other",
            email="bob.mon@example.com",
            password_hash="not-a-real-hash",
            role="normal",
            is_active=True,
        )
        self.db.add_all([self.user_a, self.user_b])
        self.db.flush()

        self.session_a = UserSession(
            user_id=self.user_a.id,
            token_hash="1" * 64,
            remember_me=False,
            expires_at=datetime.now(timezone.utc) + timedelta(hours=1),
        )
        self.session_b = UserSession(
            user_id=self.user_b.id,
            token_hash="2" * 64,
            remember_me=False,
            expires_at=datetime.now(timezone.utc) + timedelta(hours=1),
        )
        self.db.add_all([self.session_a, self.session_b])
        self.db.commit()

    def tearDown(self) -> None:
        self.db.close()
        self.engine.dispose()

    def _seed_saved_search_and_monitoring(self) -> tuple[SearchQuery, MonitoredSearch, Notification]:
        params = _sample_params()
        search = store_detection_result(
            db=self.db,
            user_id=self.user_a.id,
            search_parameters=params,
            result=_sample_result(),
            from_date=datetime(2026, 12, 1, tzinfo=timezone.utc),
            allow_cache=True,
        )
        notif = Notification(
            user_id=self.user_a.id,
            video_id="vidDEL00001",
            title="Preserved Alert",
            description="Must stay intact after monitoring removal.",
            category="severe-detection",
            severity="Severe",
            dedup_key="d" * 64,
            is_read=False,
        )
        self.db.add(notif)
        self.db.commit()

        saved = monitoring_router.save_monitoring(
            payload=monitoring_router.SaveMonitoringRequest(search_id=search.id),
            auth=(self.user_a, self.session_a),
            db=self.db,
        )
        mon = self.db.get(MonitoredSearch, saved["monitoring"]["id"])
        return search, mon, notif

    def test_owner_delete_preserves_search_videos_comments_and_notifications(self) -> None:
        search, mon, notif = self._seed_saved_search_and_monitoring()

        res = monitoring_router.delete_monitoring(
            monitoring_id=mon.id,
            auth=(self.user_a, self.session_a),
            db=self.db,
        )
        self.assertEqual(res, {"success": True, "deletedId": mon.id})

        with self.Session() as check_db:
            self.assertIsNone(check_db.get(MonitoredSearch, mon.id))
            self.assertIsNotNone(check_db.get(SearchQuery, search.id))
            self.assertEqual(len(check_db.scalars(select(Video)).all()), 1)
            self.assertEqual(len(check_db.scalars(select(Comment)).all()), 1)
            self.assertEqual(len(check_db.scalars(select(SearchVideo)).all()), 1)
            self.assertIsNotNone(check_db.get(Notification, notif.id))

    def test_repeated_and_nonexistent_deletion_return_404(self) -> None:
        _search, mon, _notif = self._seed_saved_search_and_monitoring()

        monitoring_router.delete_monitoring(
            monitoring_id=mon.id,
            auth=(self.user_a, self.session_a),
            db=self.db,
        )

        with self.assertRaises(HTTPException) as repeat_ctx:
            monitoring_router.delete_monitoring(
                monitoring_id=mon.id,
                auth=(self.user_a, self.session_a),
                db=self.db,
            )
        self.assertEqual(repeat_ctx.exception.status_code, 404)

        with self.assertRaises(HTTPException) as missing_ctx:
            monitoring_router.delete_monitoring(
                monitoring_id=999999,
                auth=(self.user_a, self.session_a),
                db=self.db,
            )
        self.assertEqual(missing_ctx.exception.status_code, 404)

    def test_cross_user_deletion_rejected_with_404(self) -> None:
        _search, mon, _notif = self._seed_saved_search_and_monitoring()

        with self.assertRaises(HTTPException) as ctx:
            monitoring_router.delete_monitoring(
                monitoring_id=mon.id,
                auth=(self.user_b, self.session_b),
                db=self.db,
            )
        self.assertEqual(ctx.exception.status_code, 404)

        with self.Session() as check_db:
            self.assertIsNotNone(check_db.get(MonitoredSearch, mon.id))

    def test_unauthenticated_delete_returns_401(self) -> None:
        _search, mon, _notif = self._seed_saved_search_and_monitoring()

        app = FastAPI()
        app.include_router(monitoring_router.router)

        def _override_db():
            yield self.db

        app.dependency_overrides[get_db] = _override_db
        client = TestClient(app)
        resp = client.delete(f"/api/monitoring/{mon.id}")
        self.assertEqual(resp.status_code, 401)
        self.assertIsNotNone(self.db.get(MonitoredSearch, mon.id))

    def test_save_same_search_again_after_deletion_succeeds(self) -> None:
        search, mon, _notif = self._seed_saved_search_and_monitoring()

        monitoring_router.delete_monitoring(
            monitoring_id=mon.id,
            auth=(self.user_a, self.session_a),
            db=self.db,
        )

        resaved = monitoring_router.save_monitoring(
            payload=monitoring_router.SaveMonitoringRequest(search_id=search.id),
            auth=(self.user_a, self.session_a),
            db=self.db,
        )
        self.assertFalse(resaved["alreadySaved"])
        self.assertEqual(resaved["monitoring"]["sourceSearchId"], search.id)

    def test_database_error_rolls_back_and_returns_503(self) -> None:
        _search, mon, _notif = self._seed_saved_search_and_monitoring()

        with patch.object(self.db, "commit", side_effect=SQLAlchemyError("db failure")):
            with self.assertRaises(HTTPException) as ctx:
                monitoring_router.delete_monitoring(
                    monitoring_id=mon.id,
                    auth=(self.user_a, self.session_a),
                    db=self.db,
                )
        self.assertEqual(ctx.exception.status_code, 503)

        with self.Session() as check_db:
            self.assertIsNotNone(check_db.get(MonitoredSearch, mon.id))

    def test_deletion_during_in_progress_manual_scan_returns_404_and_does_not_recreate(self) -> None:
        _search, mon, _notif = self._seed_saved_search_and_monitoring()
        mon_id = mon.id

        def delete_mid_scan(_params):
            with self.Session() as other_db:
                row = other_db.get(MonitoredSearch, mon_id)
                other_db.delete(row)
                other_db.commit()
            return _sample_result(video_id="vidMID00001", comment_id="cmtMID00001")

        with (
            patch.object(search_router, "execute_youtube_search", side_effect=delete_mid_scan),
            patch.object(search_classification, "classify_detection_result", side_effect=lambda r: r),
        ):
            with self.assertRaises(HTTPException) as ctx:
                monitoring_router.run_monitoring(
                    monitoring_id=mon_id,
                    auth=(self.user_a, self.session_a),
                    db=self.db,
                )

        self.assertEqual(ctx.exception.status_code, 404)
        with self.Session() as check_db:
            self.assertIsNone(check_db.get(MonitoredSearch, mon_id))

    def test_pause_resume_and_manual_scan_still_work(self) -> None:
        _search, mon, _notif = self._seed_saved_search_and_monitoring()

        paused = monitoring_router.update_monitoring(
            monitoring_id=mon.id,
            payload=monitoring_router.UpdateMonitoringRequest(status="paused"),
            auth=(self.user_a, self.session_a),
            db=self.db,
        )
        self.assertEqual(paused["status"], "paused")

        with self.assertRaises(HTTPException) as ctx:
            monitoring_router.run_monitoring(
                monitoring_id=mon.id,
                auth=(self.user_a, self.session_a),
                db=self.db,
            )
        self.assertEqual(ctx.exception.status_code, 409)

        resumed = monitoring_router.update_monitoring(
            monitoring_id=mon.id,
            payload=monitoring_router.UpdateMonitoringRequest(status="active"),
            auth=(self.user_a, self.session_a),
            db=self.db,
        )
        self.assertEqual(resumed["status"], "active")

        with (
            patch.object(
                search_router,
                "execute_youtube_search",
                return_value=_sample_result(video_id="vidOK000001", comment_id="cmtOK000001"),
            ),
            patch.object(search_classification, "classify_detection_result", side_effect=lambda r: r),
        ):
            scanned = monitoring_router.run_monitoring(
                monitoring_id=mon.id,
                auth=(self.user_a, self.session_a),
                db=self.db,
            )
        self.assertEqual(scanned["monitoring"]["matchedVideosCount"], 1)
        self.assertEqual(scanned["notificationStatus"], "ok")


if __name__ == "__main__":
    unittest.main()
