"""Offline regression tests for P0 Fix 2: fresh database initialization.

Uses Python's built-in unittest module and isolated temporary SQLite
databases with PRAGMA foreign_keys=ON. Never connects to or modifies the
real PostgreSQL development database and never reads secret values.
"""

import asyncio
from datetime import datetime, timedelta, timezone
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

from sqlalchemy import create_engine, event, inspect, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import sessionmaker

PROJECT_ROOT = Path(__file__).resolve().parents[1]
BACKEND_DIR = PROJECT_ROOT / "backend"
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

import main
from models import User, UserSession
from monitoring_models import MonitoredSearch
from notification_models import Notification, NotificationPreference
from search_models import Comment, SearchQuery, SearchVideo, Video


EXPECTED_TABLES = {
    "users",
    "user_sessions",
    "videos",
    "comments",
    "search_queries",
    "search_videos",
    "monitored_searches",
    "notifications",
    "notification_preferences",
}


def _enable_sqlite_foreign_keys(engine) -> None:
    @event.listens_for(engine, "connect")
    def _set_fk_pragma(dbapi_connection, _connection_record):
        cursor = dbapi_connection.cursor()
        cursor.execute("PRAGMA foreign_keys=ON")
        cursor.close()


class FreshDatabaseInitializationTests(unittest.TestCase):
    def setUp(self) -> None:
        self._tmpdir = tempfile.TemporaryDirectory()
        db_path = Path(self._tmpdir.name) / "harmlock_test.db"
        self.engine = create_engine(
            f"sqlite:///{db_path}",
            connect_args={"check_same_thread": False},
        )
        _enable_sqlite_foreign_keys(self.engine)
        self.Session = sessionmaker(
            autocommit=False,
            autoflush=False,
            bind=self.engine,
        )

    def tearDown(self) -> None:
        self.engine.dispose()
        self._tmpdir.cleanup()

    def test_empty_database_starts_with_no_tables(self) -> None:
        inspector = inspect(self.engine)
        self.assertEqual(inspector.get_table_names(), [])

    def test_init_database_creates_all_existing_tables(self) -> None:
        table_names = main.init_database(self.engine)
        inspector = inspect(self.engine)
        created = set(inspector.get_table_names())

        self.assertTrue(EXPECTED_TABLES.issubset(created))
        self.assertTrue(EXPECTED_TABLES.issubset(set(table_names)))

    def test_auth_search_monitoring_and_notification_tables_available(self) -> None:
        main.init_database(self.engine)
        inspector = inspect(self.engine)
        created = set(inspector.get_table_names())

        # Auth tables
        self.assertIn("users", created)
        self.assertIn("user_sessions", created)
        # Search tables
        self.assertIn("videos", created)
        self.assertIn("comments", created)
        self.assertIn("search_queries", created)
        self.assertIn("search_videos", created)
        # Monitoring table
        self.assertIn("monitored_searches", created)
        # Notification tables
        self.assertIn("notifications", created)
        self.assertIn("notification_preferences", created)

    def test_foreign_key_constraints_are_defined_and_enforced(self) -> None:
        main.init_database(self.engine)
        inspector = inspect(self.engine)

        fk_targets = {
            table: {fk["referred_table"] for fk in inspector.get_foreign_keys(table)}
            for table in EXPECTED_TABLES
        }
        self.assertIn("users", fk_targets["user_sessions"])
        self.assertIn("videos", fk_targets["comments"])
        self.assertIn("users", fk_targets["search_queries"])
        self.assertIn("search_queries", fk_targets["search_videos"])
        self.assertIn("videos", fk_targets["search_videos"])
        self.assertIn("users", fk_targets["monitored_searches"])
        self.assertIn("search_queries", fk_targets["monitored_searches"])
        self.assertIn("users", fk_targets["notifications"])
        self.assertIn("users", fk_targets["notification_preferences"])

        # Runtime enforcement: inserting a notification for a non-existent user must fail.
        with self.Session() as db:
            db.add(
                Notification(
                    user_id=999999,
                    video_id="vidFK000001",
                    title="Invalid FK test",
                    description="Should be rejected by FK constraint.",
                    category="severe-detection",
                    severity="Severe",
                    dedup_key="f" * 64,
                    is_read=False,
                )
            )
            with self.assertRaises(IntegrityError):
                db.commit()
            db.rollback()

    def test_repeated_initialization_is_idempotent_and_preserves_records(self) -> None:
        main.init_database(self.engine)

        with self.Session() as db:
            user = User(
                full_name="Test Owner",
                email="owner@example.com",
                password_hash="not-a-real-hash",
                role="normal",
                is_active=True,
            )
            db.add(user)
            db.flush()

            session_row = UserSession(
                user_id=user.id,
                token_hash="1" * 64,
                remember_me=False,
                expires_at=datetime.now(timezone.utc) + timedelta(hours=1),
            )
            video = Video(
                video_id="vidINIT0001",
                title="Preserved Video",
                youtube_url="https://www.youtube.com/watch?v=vidINIT0001",
            )
            comment = Comment(
                comment_id="cmtINIT0001",
                video_id=video.video_id,
                comment_text="Preserved comment",
                is_reply=False,
            )
            query = SearchQuery(
                user_id=user.id,
                person_name="Alex",
                keyword="test",
                monitoring_mode="daily",
                search_order="relevance",
                search_parameters={"person_name": "Alex", "keyword": "test"},
                cache_key="c" * 64,
                status="completed",
            )
            db.add_all([session_row, video, query])
            db.flush()
            db.add(comment)
            db.flush()

            link = SearchVideo(
                search_query_id=query.id,
                video_id=video.video_id,
                result_position=0,
                relevance_label="strong",
            )
            mon = MonitoredSearch(
                user_id=user.id,
                source_search_id=query.id,
                person_name="Alex",
                keyword="test",
                monitoring_mode="daily",
                search_parameters={"person_name": "Alex", "keyword": "test"},
                cache_key="m" * 64,
                status="active",
                matched_videos_count=1,
            )
            notif = Notification(
                user_id=user.id,
                video_id=video.video_id,
                title="Preserved Alert",
                description="Must survive repeated init.",
                category="severe-detection",
                severity="Severe",
                dedup_key="n" * 64,
                is_read=False,
            )
            pref = NotificationPreference(
                user_id=user.id,
                severe_instant_alerts=False,
            )
            db.add_all([link, mon, notif, pref])
            db.commit()

        # Re-run initialization multiple times.
        main.init_database(self.engine)
        main.init_database(self.engine)

        with self.Session() as db:
            self.assertEqual(len(db.scalars(select(User)).all()), 1)
            self.assertEqual(len(db.scalars(select(UserSession)).all()), 1)
            self.assertEqual(len(db.scalars(select(Video)).all()), 1)
            self.assertEqual(len(db.scalars(select(Comment)).all()), 1)
            self.assertEqual(len(db.scalars(select(SearchQuery)).all()), 1)
            self.assertEqual(len(db.scalars(select(SearchVideo)).all()), 1)
            self.assertEqual(len(db.scalars(select(MonitoredSearch)).all()), 1)
            self.assertEqual(len(db.scalars(select(Notification)).all()), 1)
            pref_row = db.scalars(select(NotificationPreference)).one()
            self.assertFalse(pref_row.severe_instant_alerts)

    def test_app_lifespan_initializes_isolated_database(self) -> None:
        async def _run_lifespan():
            async with main.lifespan(main.app):
                pass

        with (
            patch.object(main, "engine", self.engine),
            self.assertLogs("main", level="INFO") as logs,
        ):
            asyncio.run(_run_lifespan())

        inspector = inspect(self.engine)
        self.assertTrue(EXPECTED_TABLES.issubset(set(inspector.get_table_names())))
        self.assertIn("Database initialization ready", " ".join(logs.output))

    def test_lifespan_surfaces_initialization_failure_without_leaking_secrets(self) -> None:
        async def _run_lifespan():
            async with main.lifespan(main.app):
                pass

        with (
            patch.object(
                main,
                "init_database",
                side_effect=RuntimeError("postgres://user:SUPER_SECRET_PW@host/db"),
            ),
            self.assertLogs("main", level="ERROR") as logs,
        ):
            with self.assertRaises(RuntimeError):
                asyncio.run(_run_lifespan())

        joined = " ".join(logs.output)
        self.assertIn("RuntimeError", joined)
        self.assertNotIn("SUPER_SECRET_PW", joined)


if __name__ == "__main__":
    unittest.main()
