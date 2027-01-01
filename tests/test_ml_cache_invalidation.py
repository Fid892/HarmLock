"""Offline regression tests for Step 3.2: ML model-aware cache invalidation.

Uses Python's built-in unittest module, a temporary dummy checkpoint file, and
an isolated in-memory SQLite database. Never loads PyTorch weights, touches
the real PostgreSQL database, or consumes live YouTube API quota.
"""

from datetime import datetime, timedelta, timezone
import os
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

from sqlalchemy import create_engine, select
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

PROJECT_ROOT = Path(__file__).resolve().parents[1]
BACKEND_DIR = PROJECT_ROOT / "backend"
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from database import Base
from models import User, UserSession
import monitoring_models  # noqa: F401
from notification_models import Notification
import notification_service
import search_classification
from search_models import SearchQuery
import search_router
from search_schemas import YouTubeSearchRequest
from search_storage import (
    calculate_cache_expiry,
    store_detection_result,
    update_cached_classification,
)


def _cached_result(
    *,
    video_id: str = "vidMC000001",
    comment_id: str = "cmtMC000001",
    severity: str = "Low",
    ml_status: str = "completed",
    fingerprint: str | None = None,
    with_comments: bool = True,
) -> dict:
    comments = []
    if with_comments:
        comments.append(
            {
                "videoId": video_id,
                "commentId": comment_id,
                "authorName": "@tester",
                "authorChannelId": "UC" + "t" * 22,
                "commentText": "Sample cached comment",
                "publishedAt": "2026-12-20T00:00:00Z",
                "updatedAt": "2026-12-20T00:00:00Z",
                "likeCount": 1,
                "replyCount": 0,
                "youtubeCommentUrl": f"https://www.youtube.com/watch?v={video_id}&lc={comment_id}",
                "severity": severity,
                "confidence": 0.85,
                "classificationStatus": "classified",
            }
        )

    res = {
        "status": "ok",
        "executionCompleted": True,
        "partial": False,
        "error": None,
        "mlClassificationStatus": ml_status,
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
                "title": "Cached Video",
                "description": "Cached description",
                "channelId": "UC" + "c" * 22,
                "channelName": "Test Channel",
                "publishedAt": "2026-12-20T00:00:00Z",
                "youtubeUrl": f"https://www.youtube.com/watch?v={video_id}",
                "thumbnailUrl": "",
                "commentStatus": "ok" if with_comments else "empty",
                "fetchedCommentCount": len(comments),
                "totalVideoComments": len(comments),
                "partial": False,
                "limitedByBudget": False,
                "repeatedPageTokenDetected": False,
                "comments": comments,
                "replies": [],
                "replyResults": [],
                "metadataMatch": {"matchLevel": "strong"},
            }
        ],
    }
    if fingerprint is not None:
        res["mlModelFingerprint"] = fingerprint
    return res


def _payload() -> YouTubeSearchRequest:
    return YouTubeSearchRequest(
        person_name="Alex",
        channel_name="",
        keyword="cache",
        monitoring_mode="from-date",
        from_date="2026-12-01",
    )


class ModelAwareCacheInvalidationTests(unittest.TestCase):
    def setUp(self) -> None:
        self._tmpdir = tempfile.TemporaryDirectory()
        self.ckpt_path = Path(self._tmpdir.name) / "dummy_model.pt"
        self.ckpt_path.write_bytes(b"v1-model-bytes")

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

        self.user = User(
            full_name="Cache Tester",
            email="cache@example.com",
            password_hash="not-a-real-hash",
            role="normal",
            is_active=True,
        )
        self.db.add(self.user)
        self.db.flush()

        self.session = UserSession(
            user_id=self.user.id,
            token_hash="z" * 64,
            remember_me=False,
            expires_at=datetime.now(timezone.utc) + timedelta(hours=1),
        )
        self.db.add(self.session)
        self.db.commit()

    def tearDown(self) -> None:
        self.db.close()
        self.engine.dispose()
        self._tmpdir.cleanup()

    def _seed_cache(self, result: dict) -> tuple[SearchQuery, datetime]:
        params = search_router.prepare_search_parameters(_payload())
        search = store_detection_result(
            db=self.db,
            user_id=self.user.id,
            search_parameters=params,
            result=result,
            from_date=datetime(2026, 12, 1, tzinfo=timezone.utc),
            allow_cache=True,
        )
        original_expiry = calculate_cache_expiry(datetime.now(timezone.utc))
        search.expires_at = original_expiry
        self.db.commit()
        return search, original_expiry

    def test_fingerprint_changes_when_checkpoint_or_config_changes(self) -> None:
        fake_status = {
            "backbone": "xlm-roberta-base",
            "head_type": "bilstm",
            "max_length": 128,
            "labels": ["Neither", "Low", "Moderate", "Severe"],
            "tokenizer_source_type": "checkpoint_sibling",
        }
        with (
            patch.dict(os.environ, {"HARMLOCK_MODEL_PATH": str(self.ckpt_path)}),
            patch.object(search_classification, "get_predictor") as mock_pred,
        ):
            mock_pred.return_value.get_status.return_value = fake_status
            fp1 = search_classification.get_active_model_fingerprint()
            self.assertIsNotNone(fp1)
            self.assertEqual(len(fp1), 64)
            self.assertNotIn(str(self.ckpt_path), fp1)

            # Change file size / bytes -> fingerprint changes.
            self.ckpt_path.write_bytes(b"v2-longer-model-bytes")
            fp2 = search_classification.get_active_model_fingerprint()
            self.assertNotEqual(fp1, fp2)

            # Change max_length config -> fingerprint changes.
            mock_pred.return_value.get_status.return_value = {
                **fake_status,
                "max_length": 256,
            }
            fp3 = search_classification.get_active_model_fingerprint()
            self.assertNotEqual(fp2, fp3)

        with patch.dict(os.environ, {"HARMLOCK_MODEL_PATH": ""}):
            self.assertIsNone(search_classification.get_active_model_fingerprint())

    def test_matching_fingerprint_returns_cache_without_reclassifying(self) -> None:
        search, _ = self._seed_cache(_cached_result(fingerprint="f" * 64))

        with (
            patch.object(search_router, "get_active_model_fingerprint", return_value="f" * 64),
            patch.object(search_router, "classify_detection_result") as mock_classify,
            patch.object(search_router, "execute_youtube_search") as mock_yt,
        ):
            response = search_router.search_youtube(
                payload=_payload(),
                auth=(self.user, self.session),
                db=self.db,
            )

        self.assertTrue(response["cacheHit"])
        self.assertEqual(response["searchId"], search.id)
        mock_classify.assert_not_called()
        mock_yt.assert_not_called()

    def test_changed_fingerprint_reclassifies_without_youtube_call_or_ttl_extension(self) -> None:
        search, original_expiry = self._seed_cache(
            _cached_result(severity="Low", fingerprint="1" * 64)
        )

        def fake_classify(res: dict) -> dict:
            res["videos"][0]["comments"][0]["severity"] = "Severe"
            res["videos"][0]["comments"][0]["classificationStatus"] = "classified"
            res["mlClassificationStatus"] = "completed"
            res["mlModelFingerprint"] = "2" * 64
            return res

        with (
            patch.object(search_router, "get_active_model_fingerprint", return_value="2" * 64),
            patch.object(search_router, "classify_detection_result", side_effect=fake_classify) as mock_classify,
            patch.object(search_router, "execute_youtube_search") as mock_yt,
        ):
            response = search_router.search_youtube(
                payload=_payload(),
                auth=(self.user, self.session),
                db=self.db,
            )

        self.assertTrue(response["cacheHit"])
        self.assertEqual(response["notificationStatus"], "ok")
        self.assertEqual(response["notificationsCreated"], 1)
        mock_classify.assert_called_once()
        mock_yt.assert_not_called()

        with self.Session() as check_db:
            reloaded = check_db.get(SearchQuery, search.id)
            self.assertEqual(reloaded.result_snapshot["mlModelFingerprint"], "2" * 64)
            self.assertEqual(
                reloaded.result_snapshot["videos"][0]["comments"][0]["severity"],
                "Severe",
            )
            self.assertEqual(
                reloaded.expires_at.replace(tzinfo=None),
                original_expiry.replace(tzinfo=None),
            )
            self.assertEqual(len(check_db.scalars(select(Notification)).all()), 1)

    def test_legacy_snapshot_without_fingerprint_reclassifies_when_model_active(self) -> None:
        self._seed_cache(_cached_result(severity="Neither", fingerprint=None))

        def fake_classify(res: dict) -> dict:
            res["videos"][0]["comments"][0]["severity"] = "Moderate"
            res["mlClassificationStatus"] = "completed"
            res["mlModelFingerprint"] = "3" * 64
            return res

        with (
            patch.object(search_router, "get_active_model_fingerprint", return_value="3" * 64),
            patch.object(search_router, "classify_detection_result", side_effect=fake_classify) as mock_classify,
            patch.object(search_router, "execute_youtube_search") as mock_yt,
        ):
            response = search_router.search_youtube(
                payload=_payload(),
                auth=(self.user, self.session),
                db=self.db,
            )

        self.assertTrue(response["cacheHit"])
        self.assertEqual(response["result"]["mlModelFingerprint"], "3" * 64)
        mock_classify.assert_called_once()
        mock_yt.assert_not_called()

    def test_unavailable_new_model_preserves_previous_completed_cache(self) -> None:
        search, _ = self._seed_cache(
            _cached_result(severity="Moderate", fingerprint="1" * 64)
        )

        def fake_unavailable(res: dict) -> dict:
            res["videos"][0]["comments"][0]["severity"] = "Unclassified"
            res["videos"][0]["comments"][0]["classificationStatus"] = "unclassified"
            res["mlClassificationStatus"] = "unavailable"
            res.pop("mlModelFingerprint", None)
            return res

        with (
            patch.object(search_router, "get_active_model_fingerprint", return_value="2" * 64),
            patch.object(search_router, "classify_detection_result", side_effect=fake_unavailable),
            patch.object(search_router, "execute_youtube_search") as mock_yt,
        ):
            response = search_router.search_youtube(
                payload=_payload(),
                auth=(self.user, self.session),
                db=self.db,
            )

        self.assertTrue(response["cacheHit"])
        self.assertEqual(response["mlCacheStatus"], "stale_model_unavailable")
        self.assertEqual(response["notificationStatus"], "skipped")
        self.assertEqual(response["notificationsCreated"], 0)
        self.assertEqual(response["result"]["mlClassificationStatus"], "unavailable")
        self.assertEqual(
            response["result"]["videos"][0]["comments"][0]["severity"],
            "Unclassified",
        )
        self.assertNotIn("mlModelFingerprint", response["result"])
        mock_yt.assert_not_called()

        # Historical completed predictions remain preserved in storage.
        with self.Session() as check_db:
            reloaded = check_db.get(SearchQuery, search.id)
            self.assertEqual(reloaded.result_snapshot["mlModelFingerprint"], "1" * 64)
            self.assertEqual(
                reloaded.result_snapshot["videos"][0]["comments"][0]["severity"],
                "Moderate",
            )

    def test_no_comments_cache_hit_skips_reclassification(self) -> None:
        self._seed_cache(_cached_result(ml_status="no_comments", with_comments=False))

        with (
            patch.object(search_router, "classify_detection_result") as mock_classify,
            patch.object(search_router, "execute_youtube_search") as mock_yt,
        ):
            response = search_router.search_youtube(
                payload=_payload(),
                auth=(self.user, self.session),
                db=self.db,
            )

        self.assertTrue(response["cacheHit"])
        mock_classify.assert_not_called()
        mock_yt.assert_not_called()

    def test_update_cached_classification_rejects_same_or_missing_fingerprint(self) -> None:
        params = search_router.prepare_search_parameters(_payload())
        search, _ = self._seed_cache(_cached_result(fingerprint="a" * 64))

        same_fp = update_cached_classification(
            self.db, self.user.id, search.id, params, _cached_result(fingerprint="a" * 64)
        )
        missing_fp = update_cached_classification(
            self.db, self.user.id, search.id, params, _cached_result(fingerprint=None)
        )
        self.assertFalse(same_fp)
        self.assertFalse(missing_fp)


    def test_loaded_singleton_pins_fingerprint_until_reload(self) -> None:
        loaded_status = {
            "loaded": True,
            "load_count": 1,
            "backbone": "xlm-roberta-base",
            "head_type": "bilstm",
            "max_length": 128,
            "labels": ["Neither", "Low", "Moderate", "Severe"],
            "tokenizer_source_type": "checkpoint_sibling",
        }
        # Reset module cache cleanly for this unit test.
        search_classification._loaded_model_state.update(
            {
                "predictor_id": None,
                "load_count": None,
                "fingerprint": None,
                "warned_disk_change": False,
            }
        )

        with (
            patch.dict(os.environ, {"HARMLOCK_MODEL_PATH": str(self.ckpt_path)}),
            patch.object(search_classification, "get_predictor") as mock_pred,
        ):
            mock_pred.return_value.get_status.return_value = loaded_status
            fp_loaded = search_classification.get_active_model_fingerprint()

            # Replace checkpoint bytes on disk without restarting singleton (same load_count).
            self.ckpt_path.write_bytes(b"v2-new-disk-checkpoint-bytes")
            with self.assertLogs("search_classification", level="WARNING") as logs:
                fp_after_disk_change = search_classification.get_active_model_fingerprint()

            # Must still report loaded model's fingerprint, not new disk file.
            self.assertEqual(fp_loaded, fp_after_disk_change)
            self.assertIn("restart the backend", " ".join(logs.output))

            # If load_count increments (reloaded), a new fingerprint is captured.
            mock_pred.return_value.get_status.return_value = {
                **loaded_status,
                "load_count": 2,
            }
            fp_reloaded = search_classification.get_active_model_fingerprint()
            self.assertNotEqual(fp_loaded, fp_reloaded)

    def test_compare_and_set_blocks_stale_concurrent_overwrite(self) -> None:
        params = search_router.prepare_search_parameters(_payload())
        # Initially completed with v1.
        search, _ = self._seed_cache(_cached_result(severity="Low", fingerprint="1" * 64))

        # Newer concurrent request (v3) commits first.
        won = update_cached_classification(
            self.db,
            self.user.id,
            search.id,
            params,
            _cached_result(severity="Severe", fingerprint="3" * 64),
            expected_status="completed",
            expected_fingerprint="1" * 64,
            check_expected=True,
        )
        self.db.commit()
        self.assertTrue(won)

        # Older concurrent request (v2) still expected v1 -> must NOT overwrite v3.
        stale_write = update_cached_classification(
            self.db,
            self.user.id,
            search.id,
            params,
            _cached_result(severity="Moderate", fingerprint="2" * 64),
            expected_status="completed",
            expected_fingerprint="1" * 64,
            check_expected=True,
        )
        self.db.rollback()
        self.assertFalse(stale_write)

        with self.Session() as check_db:
            reloaded = check_db.get(SearchQuery, search.id)
            self.assertEqual(reloaded.result_snapshot["mlModelFingerprint"], "3" * 64)
            self.assertEqual(
                reloaded.result_snapshot["videos"][0]["comments"][0]["severity"],
                "Severe",
            )


if __name__ == "__main__":
    unittest.main()
