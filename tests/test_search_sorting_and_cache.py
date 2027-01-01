"""Offline regression tests for Group B: sorting propagation, cache keys, and relevance metadata.

Uses Python's built-in unittest module and an isolated in-memory SQLite
database. Zero live YouTube API calls, zero PyTorch loads, zero dev DB writes.
"""

from datetime import datetime, timedelta, timezone
from pathlib import Path
import sys
import unittest

from pydantic import ValidationError
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

PROJECT_ROOT = Path(__file__).resolve().parents[1]
BACKEND_DIR = PROJECT_ROOT / "backend"
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from database import Base
from models import User
import monitoring_models  # noqa: F401
import notification_models  # noqa: F401
from search_models import SearchVideo
import search_router
from search_schemas import YouTubeSearchRequest
from search_storage import (
    calculate_cache_expiry,
    find_cached_search,
    generate_cache_key,
    store_detection_result,
)


def _legacy_snapshot_without_metadata_match() -> dict:
    return {
        "status": "ok",
        "executionCompleted": True,
        "partial": False,
        "error": None,
        "mlClassificationStatus": "no_comments",
        "summary": {
            "quotaExhausted": False,
            "rateLimited": False,
            "workSkippedDueToBudget": False,
            "invalidVideoIdsSkipped": 0,
            "videoStatsStatus": "ok",
        },
        "videos": [
            {
                "videoId": "vidLEG00001",
                "title": "Legacy Cached Video",
                "description": "",
                "channelId": "UC" + "c" * 22,
                "channelName": "Legacy Channel",
                "publishedAt": "2026-12-20T00:00:00Z",
                "youtubeUrl": "https://www.youtube.com/watch?v=vidLEG00001",
                "thumbnailUrl": "",
                "commentStatus": "empty",
                "fetchedCommentCount": 0,
                "totalVideoComments": 0,
                "partial": False,
                "limitedByBudget": False,
                "repeatedPageTokenDetected": False,
                "comments": [],
                "replies": [],
                "replyResults": [],
            }
        ],
    }


class SearchSortingAndCacheTests(unittest.TestCase):
    def setUp(self) -> None:
        self.engine = create_engine(
            "sqlite:///:memory:",
            connect_args={"check_same_thread": False},
            poolclass=StaticPool,
        )
        Base.metadata.create_all(bind=self.engine)
        self.Session = sessionmaker(autocommit=False, autoflush=False, bind=self.engine)
        self.db = self.Session()
        self.user = User(
            full_name="Sort Tester",
            email="sort@example.com",
            password_hash="not-a-real-hash",
            role="normal",
            is_active=True,
        )
        self.db.add(self.user)
        self.db.commit()

    def tearDown(self) -> None:
        self.db.close()
        self.engine.dispose()

    def test_sorting_parameters_propagate_and_defaults_preserved(self) -> None:
        default_params = search_router.prepare_search_parameters(
            YouTubeSearchRequest(person_name="Alex", keyword="issue")
        )
        self.assertEqual(default_params["search_order"], "relevance")
        self.assertEqual(default_params["comment_order"], "relevance")

        explicit_params = search_router.prepare_search_parameters(
            YouTubeSearchRequest(
                person_name="Alex",
                keyword="issue",
                search_order="date",
                comment_order="time",
            )
        )
        self.assertEqual(explicit_params["search_order"], "date")
        self.assertEqual(explicit_params["comment_order"], "time")

    def test_unsupported_sorting_options_rejected(self) -> None:
        with self.assertRaises(ValidationError):
            YouTubeSearchRequest(person_name="Alex", search_order="viewCount")  # type: ignore[arg-type]
        with self.assertRaises(ValidationError):
            YouTubeSearchRequest(person_name="Alex", comment_order="date")  # type: ignore[arg-type]

    def test_cache_keys_separate_search_order_and_comment_order(self) -> None:
        p_rel_rel = search_router.prepare_search_parameters(
            YouTubeSearchRequest(person_name="Alex", keyword="issue", search_order="relevance", comment_order="relevance")
        )
        p_date_rel = search_router.prepare_search_parameters(
            YouTubeSearchRequest(person_name="Alex", keyword="issue", search_order="date", comment_order="relevance")
        )
        p_rel_time = search_router.prepare_search_parameters(
            YouTubeSearchRequest(person_name="Alex", keyword="issue", search_order="relevance", comment_order="time")
        )
        p_date_time = search_router.prepare_search_parameters(
            YouTubeSearchRequest(person_name="Alex", keyword="issue", search_order="date", comment_order="time")
        )

        keys = {
            generate_cache_key(p_rel_rel),
            generate_cache_key(p_date_rel),
            generate_cache_key(p_rel_time),
            generate_cache_key(p_date_time),
        }
        self.assertEqual(len(keys), 4)

    def test_legacy_cached_snapshot_without_metadata_match_loads_safely(self) -> None:
        params = search_router.prepare_search_parameters(
            YouTubeSearchRequest(person_name="Alex", keyword="issue")
        )
        search = store_detection_result(
            db=self.db,
            user_id=self.user.id,
            search_parameters=params,
            result=_legacy_snapshot_without_metadata_match(),
            from_date=None,
            allow_cache=True,
        )
        search.expires_at = calculate_cache_expiry(datetime.now(timezone.utc) + timedelta(seconds=1))
        self.db.commit()

        hit = find_cached_search(self.db, self.user.id, params)
        self.assertIsNotNone(hit)
        self.assertNotIn("metadataMatch", hit.result_snapshot["videos"][0])
        link = self.db.get(SearchVideo, (search.id, "vidLEG00001"))
        self.assertIsNotNone(link)
        self.assertIsNone(link.relevance_label)


if __name__ == "__main__":
    unittest.main()
