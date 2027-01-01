"""Offline regression tests for Step 3.1: concurrent database storage safety.

Uses Python's built-in unittest module and isolated temporary file-backed
SQLite databases with separate connections/sessions and PRAGMA foreign_keys=ON.
Never touches the real PostgreSQL database or consumes live YouTube quota.
"""

from datetime import datetime, timezone
from pathlib import Path
import sys
import tempfile
import threading
import unittest
from unittest.mock import patch

from sqlalchemy import create_engine, event, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import sessionmaker

PROJECT_ROOT = Path(__file__).resolve().parents[1]
BACKEND_DIR = PROJECT_ROOT / "backend"
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from database import Base
from models import User
import monitoring_models  # noqa: F401
import notification_models  # noqa: F401
import notification_service
from search_models import Comment, SearchQuery, SearchVideo, Video
from search_storage import (
    link_search_video,
    save_comment,
    save_video,
    store_detection_result,
)


def _configure_sqlite_engine(engine) -> None:
    @event.listens_for(engine, "connect")
    def _on_connect(dbapi_connection, _connection_record):
        cursor = dbapi_connection.cursor()
        cursor.execute("PRAGMA foreign_keys=ON")
        cursor.execute("PRAGMA busy_timeout=15000")
        cursor.execute("PRAGMA journal_mode=WAL")
        cursor.close()


def _video_payload(
    video_id: str = "vidCS000001",
    *,
    title: str = "Original Video Title",
    description: str | None = "Original description",
    channel_id: str | None = "UC" + "c" * 22,
    channel_name: str | None = "Original Channel",
    thumbnail_url: str | None = "https://img.youtube.com/vi/vidCS000001/0.jpg",
    published_at: str | None = "2026-12-20T00:00:00Z",
    total_comments: int | None = 42,
) -> dict:
    return {
        "videoId": video_id,
        "title": title,
        "description": description,
        "channelId": channel_id,
        "channelName": channel_name,
        "youtubeUrl": f"https://www.youtube.com/watch?v={video_id}",
        "thumbnailUrl": thumbnail_url,
        "publishedAt": published_at,
        "totalVideoComments": total_comments,
    }


def _comment_payload(
    comment_id: str = "cmtCS000001",
    video_id: str = "vidCS000001",
    *,
    parent_id: str | None = None,
    text: str = "Original comment text",
    author_name: str | None = "@alice",
    author_channel_id: str | None = "UC" + "a" * 22,
    like_count: int | None = 5,
    reply_count: int | None = 1,
    published_at: str | None = "2026-12-20T01:00:00Z",
    updated_at: str | None = "2026-12-20T01:00:00Z",
) -> dict:
    return {
        "commentId": comment_id,
        "videoId": video_id,
        "parentCommentId": parent_id,
        "authorName": author_name,
        "authorChannelId": author_channel_id,
        "commentText": text,
        "youtubeCommentUrl": f"https://www.youtube.com/watch?v={video_id}&lc={comment_id}",
        "publishedAt": published_at,
        "updatedAt": updated_at,
        "likeCount": like_count,
        "replyCount": reply_count,
    }


def _detection_result(video_id: str, comment_id: str, reply_id: str, text: str) -> dict:
    return {
        "status": "ok",
        "executionCompleted": True,
        "partial": False,
        "error": None,
        "summary": {
            "quotaExhausted": False,
            "rateLimited": False,
            "workSkippedDueToBudget": False,
            "invalidVideoIdsSkipped": 0,
            "videoStatsStatus": "ok",
        },
        "videos": [
            {
                **_video_payload(video_id=video_id),
                "partial": False,
                "error": None,
                "limitedByBudget": False,
                "repeatedPageTokenDetected": False,
                "commentStatus": "ok",
                "metadataMatch": {"matchLevel": "strong"},
                "comments": [
                    {
                        **_comment_payload(comment_id=comment_id, video_id=video_id, text=text),
                        "severity": "Severe",
                        "classificationStatus": "classified",
                    }
                ],
                "replies": [
                    {
                        **_comment_payload(
                            comment_id=reply_id,
                            video_id=video_id,
                            parent_id=comment_id,
                            text="Reply text",
                            reply_count=0,
                        ),
                        "severity": "Neither",
                        "classificationStatus": "classified",
                    }
                ],
                "replyResults": [
                    {
                        "partial": False,
                        "error": None,
                        "limitedByBudget": False,
                        "quotaExceeded": False,
                        "rateLimited": False,
                        "repeatedPageTokenDetected": False,
                        "allRepliesForParentRetrieved": True,
                    }
                ],
            }
        ],
    }


class ConcurrentStorageSafetyTests(unittest.TestCase):
    def setUp(self) -> None:
        self._tmpdir = tempfile.TemporaryDirectory()
        db_path = Path(self._tmpdir.name) / "harmlock_concurrent_test.db"
        self.engine = create_engine(
            f"sqlite:///{db_path}",
            connect_args={"check_same_thread": False, "timeout": 15},
        )
        _configure_sqlite_engine(self.engine)
        Base.metadata.create_all(bind=self.engine)
        self.Session = sessionmaker(
            autocommit=False,
            autoflush=False,
            bind=self.engine,
        )

        with self.Session() as db:
            self.user_a = User(
                full_name="Alice",
                email="alice.cs@example.com",
                password_hash="not-a-real-hash",
                role="normal",
                is_active=True,
            )
            self.user_b = User(
                full_name="Bob",
                email="bob.cs@example.com",
                password_hash="not-a-real-hash",
                role="normal",
                is_active=True,
            )
            db.add_all([self.user_a, self.user_b])
            db.commit()
            self.user_a_id = self.user_a.id
            self.user_b_id = self.user_b.id

    def tearDown(self) -> None:
        self.engine.dispose()
        self._tmpdir.cleanup()

    def test_insert_and_repeat_save_video_preserves_valid_metadata(self) -> None:
        with self.Session() as db:
            v1 = save_video(db, _video_payload(total_comments=42, description="Full desc"))
            db.commit()
            self.assertEqual(v1.total_comments, 42)
            self.assertEqual(v1.description, "Full desc")

        # Save same video again with missing (None) optional metadata.
        with self.Session() as db:
            v2 = save_video(
                db,
                _video_payload(
                    title="Updated Title",
                    description=None,
                    channel_id=None,
                    channel_name=None,
                    thumbnail_url=None,
                    published_at=None,
                    total_comments=None,
                ),
            )
            db.commit()
            self.assertEqual(v2.title, "Updated Title")
            self.assertEqual(v2.description, "Full desc")
            self.assertEqual(v2.channel_name, "Original Channel")
            self.assertEqual(v2.total_comments, 42)

        with self.Session() as db:
            self.assertEqual(len(db.scalars(select(Video)).all()), 1)

    def test_insert_and_repeat_save_comment_preserves_unicode_and_metadata(self) -> None:
        malayalam_text = "ഇത് ഒരു ടെസ്റ്റ് കമന്റ് ആണ് 😡 M***k @user!"
        with self.Session() as db:
            save_video(db, _video_payload())
            c1 = save_comment(
                db,
                _comment_payload(text=malayalam_text, like_count=9, reply_count=2),
            )
            db.commit()
            self.assertEqual(c1.comment_text, malayalam_text)
            self.assertEqual(c1.like_count, 9)

        with self.Session() as db:
            c2 = save_comment(
                db,
                _comment_payload(
                    text=malayalam_text,
                    author_name=None,
                    like_count=None,
                    reply_count=None,
                ),
            )
            db.commit()
            self.assertEqual(c2.comment_text, malayalam_text)
            self.assertEqual(c2.author_name, "@alice")
            self.assertEqual(c2.like_count, 9)
            self.assertEqual(c2.reply_count, 2)

        with self.Session() as db:
            self.assertEqual(len(db.scalars(select(Comment)).all()), 1)

    def test_rejects_cross_video_comment_reassociation(self) -> None:
        with self.Session() as db:
            save_video(db, _video_payload("vidCS000001"))
            save_video(db, _video_payload("vidCS000002"))
            save_comment(db, _comment_payload("cmtCROSS001", "vidCS000001"))
            db.commit()

        with self.Session() as db:
            with self.assertRaises(ValueError):
                save_comment(db, _comment_payload("cmtCROSS001", "vidCS000002"))
            db.rollback()

        with self.Session() as db:
            stored = db.get(Comment, "cmtCROSS001")
            self.assertEqual(stored.video_id, "vidCS000001")

    def test_preserves_parent_comment_and_reply_relationship(self) -> None:
        with self.Session() as db:
            save_video(db, _video_payload("vidREL00001"))
            save_comment(db, _comment_payload("cmtPARENT01", "vidREL00001", reply_count=1))
            reply = save_comment(
                db,
                _comment_payload(
                    "cmtREPLY001",
                    "vidREL00001",
                    parent_id="cmtPARENT01",
                    text="Nested reply",
                    reply_count=0,
                ),
            )
            db.commit()
            self.assertTrue(reply.is_reply)
            self.assertEqual(reply.parent_comment_id, "cmtPARENT01")

        # Re-saving reply keeps parent relationship intact.
        with self.Session() as db:
            reply_again = save_comment(
                db,
                _comment_payload(
                    "cmtREPLY001",
                    "vidREL00001",
                    parent_id="cmtPARENT01",
                    text="Nested reply updated",
                    reply_count=0,
                ),
            )
            db.commit()
            self.assertTrue(reply_again.is_reply)
            self.assertEqual(reply_again.parent_comment_id, "cmtPARENT01")

        # Reject reply pointing to another reply.
        with self.Session() as db:
            with self.assertRaises(ValueError):
                save_comment(
                    db,
                    _comment_payload(
                        "cmtBADREP01",
                        "vidREL00001",
                        parent_id="cmtREPLY001",
                    ),
                )

    def test_link_search_video_repeated_upsert_is_safe(self) -> None:
        with self.Session() as db:
            save_video(db, _video_payload("vidLINK0001"))
            sq = SearchQuery(
                user_id=self.user_a_id,
                person_name="Alex",
                keyword="test",
                monitoring_mode="daily",
                search_order="relevance",
                search_parameters={"person_name": "Alex", "keyword": "test"},
                cache_key="l" * 64,
                status="pending",
            )
            db.add(sq)
            db.flush()
            link_search_video(db, sq.id, "vidLINK0001", 0, "strong")
            link_search_video(db, sq.id, "vidLINK0001", 2, None)
            db.commit()

            reloaded = db.get(SearchVideo, (sq.id, "vidLINK0001"))
            self.assertEqual(reloaded.result_position, 2)
            self.assertEqual(reloaded.relevance_label, "strong")

    def test_genuine_database_error_propagates(self) -> None:
        with self.Session() as db:
            with self.assertRaises(IntegrityError):
                save_video(db, _video_payload("vidNEG00001", total_comments=-5))
            db.rollback()

    def test_concurrent_saves_with_separate_sessions_succeed(self) -> None:
        barrier = threading.Barrier(2)
        errors: list[Exception] = []
        search_ids: list[int] = []
        lock = threading.Lock()

        def worker(user_id: int, label: str) -> None:
            result = _detection_result(
                video_id="vidCONC0001",
                comment_id="cmtCONC0001",
                reply_id="repCONC0001",
                text=f"Concurrent comment {label} 😊",
            )
            params = {
                "person_name": "Alex",
                "channel_name": "",
                "keyword": label,
                "monitoring_mode": "daily",
                "from_date": "",
                "search_order": "relevance",
            }
            try:
                with self.Session() as db:
                    barrier.wait(timeout=5)
                    sq = store_detection_result(
                        db=db,
                        user_id=user_id,
                        search_parameters=params,
                        result=result,
                        from_date=None,
                        allow_cache=True,
                    )
                    db.flush()
                    notification_service.safely_generate_detection_alerts(
                        db=db,
                        user_id=user_id,
                        result=result,
                    )
                    db.commit()
                    with lock:
                        search_ids.append(sq.id)
            except Exception as exc:  # pragma: no cover - surfaced in assertion
                with lock:
                    errors.append(exc)

        t1 = threading.Thread(target=worker, args=(self.user_a_id, "worker-a"))
        t2 = threading.Thread(target=worker, args=(self.user_b_id, "worker-b"))
        t1.start()
        t2.start()
        t1.join(timeout=15)
        t2.join(timeout=15)

        self.assertEqual(errors, [])
        self.assertEqual(len(set(search_ids)), 2)

        with self.Session() as db:
            self.assertEqual(len(db.scalars(select(Video)).all()), 1)
            self.assertEqual(len(db.scalars(select(Comment)).all()), 2)
            self.assertEqual(len(db.scalars(select(SearchQuery)).all()), 2)
            self.assertEqual(len(db.scalars(select(SearchVideo)).all()), 2)

    def test_notification_failure_isolation_still_works_with_upserts(self) -> None:
        result = _detection_result(
            video_id="vidISOL0001",
            comment_id="cmtISOL0001",
            reply_id="repISOL0001",
            text="Severe test comment",
        )
        params = {
            "person_name": "Alex",
            "channel_name": "",
            "keyword": "iso",
            "monitoring_mode": "daily",
            "from_date": "",
            "search_order": "relevance",
        }
        with (
            self.Session() as db,
            patch.object(
                notification_service,
                "generate_detection_alerts",
                side_effect=RuntimeError("simulated alert error"),
            ),
            self.assertLogs("notification_service", level="WARNING"),
        ):
            sq = store_detection_result(
                db=db,
                user_id=self.user_a_id,
                search_parameters=params,
                result=result,
                allow_cache=True,
            )
            db.flush()
            outcome = notification_service.safely_generate_detection_alerts(
                db=db,
                user_id=self.user_a_id,
                result=result,
            )
            db.commit()
            saved_id = sq.id

        self.assertEqual(outcome["notificationStatus"], "failed")
        with self.Session() as db:
            self.assertIsNotNone(db.get(SearchQuery, saved_id))
            self.assertEqual(len(db.scalars(select(Video)).all()), 1)
            self.assertEqual(len(db.scalars(select(Comment)).all()), 2)


if __name__ == "__main__":
    unittest.main()
