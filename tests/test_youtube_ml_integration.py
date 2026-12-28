"""Mocked unit and integration tests for YouTube -> FastAPI ML integration.

All external YouTube API calls and ML model inferences are mocked.
No real API keys, network calls, or model weights are required.
"""

from __future__ import annotations

import os
import py_compile
import sys
import unittest
from pathlib import Path
from unittest.mock import patch

REPO_ROOT = Path(__file__).resolve().parent.parent
BACKEND_DIR = REPO_ROOT / "backend"
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

import youtube_integration as yi  # noqa: E402
from ml_service.inference import ModelNotConfiguredError  # noqa: E402


def _fake_probs(selected: str, confidence: float = 0.91) -> dict[str, float]:
    remaining = round((1.0 - confidence) / 3.0, 4)
    return {
        label: (confidence if label == selected else remaining)
        for label in ("Neither", "Low", "Moderate", "Severe")
    }


def _make_sample_comment(
    comment_id: str,
    text: str,
    video_id: str = "vid12345678",
    *,
    author: str = "Test Author",
) -> dict:
    return {
        "videoId": video_id,
        "commentId": comment_id,
        "authorName": author,
        "authorChannelId": "UC1234567890123456789012",
        "commentText": text,
        "publishedAt": "2026-12-01T10:00:00Z",
        "updatedAt": "2026-12-01T10:00:00Z",
        "likeCount": 4,
        "replyCount": 0,
        "youtubeCommentUrl": f"https://www.youtube.com/watch?v={video_id}&lc={comment_id}",
    }


def _make_pipeline_payload(videos: list[dict], *, status: str = "ok") -> dict:
    return {
        "status": status,
        "query": {"person_name": "Test Person", "keyword": "test"},
        "selectedChannel": None,
        "channelOptions": [],
        "summary": {
            "videosFound": len(videos),
            "uniqueVideos": len(videos),
            "totalCommentsFetched": sum(len(v.get("comments", [])) for v in videos),
            "estimatedQuotaUsed": 101,
        },
        "executionCompleted": True,
        "allCommentsRetrieved": True,
        "allTopLevelCommentsRetrieved": True,
        "retrievalScope": "top_level_comments",
        "repliesRetrieved": any(bool(v.get("replies")) for v in videos),
        "allRepliesRetrieved": None,
        "partial": False,
        "truncated": False,
        "isComplete": True,
        "mlClassificationStatus": "pending",
        "videos": videos,
        "error": None,
        "message": "",
    }


class _FakePredictor:
    def __init__(self, handler):
        self._handler = handler
        self.calls: list[str] = []

    def predict(self, text: str) -> dict:
        self.calls.append(text)
        return self._handler(text)


class TestYouTubeMLIntegration(unittest.TestCase):
    def test_successful_classification_and_summaries(self) -> None:
        v1_comments = [
            _make_sample_comment("c1", "Great video, really helpful!"),
            _make_sample_comment("c2", "നീ ഒരു വിഡ്ഢിയാണ് 😡", author="ML User"),
            _make_sample_comment("c3", "Go away loser", video_id="vid12345678"),
        ]
        v2_comments = [
            _make_sample_comment("c4", "I will hurt you seriously", video_id="vid87654321"),
            _make_sample_comment("c5", "Nice explanation", video_id="vid87654321"),
        ]
        payload = _make_pipeline_payload(
            [
                {"videoId": "vid12345678", "title": "Video 1", "comments": v1_comments},
                {"videoId": "vid87654321", "title": "Video 2", "comments": v2_comments},
            ]
        )

        mapping = {
            "Great video, really helpful!": ("Neither", 0.94),
            "നീ ഒരു വിഡ്ഢിയാണ് 😡": ("Moderate", 0.82),
            "Go away loser": ("Low", 0.76),
            "I will hurt you seriously": ("Severe", 0.97),
            "Nice explanation": ("Neither", 0.90),
        }

        def handler(text: str) -> dict:
            sev, conf = mapping[text]
            return {
                "success": True,
                "severity": sev,
                "confidence": conf,
                "probabilities": _fake_probs(sev, conf),
            }

        predictor = _FakePredictor(handler)
        result = yi.run_youtube_detection_with_ml(
            api_key="dummy-test-key",
            predictor=predictor,
            pipeline_fn=lambda **_: payload,
            keyword="test",
        )

        self.assertEqual(result["mlClassificationStatus"], "completed")
        self.assertIsNone(result["mlError"])
        self.assertEqual(result["mlLabels"], ["Neither", "Low", "Moderate", "Severe"])
        self.assertEqual(len(predictor.calls), 5)

        # Verify original fields preserved + ML fields attached
        v1 = result["videos"][0]
        self.assertEqual(v1["comments"][1]["commentText"], "നീ ഒരു വിഡ്ഢിയാണ് 😡")
        self.assertEqual(v1["comments"][1]["authorName"], "ML User")
        self.assertEqual(v1["comments"][1]["predictedSeverity"], "Moderate")
        self.assertEqual(v1["comments"][1]["confidence"], 0.82)
        self.assertIn("Severe", v1["comments"][1]["probabilities"])
        self.assertEqual(v1["comments"][1]["mlClassificationStatus"], "classified")
        self.assertIsNone(v1["comments"][1]["mlError"])

        # Per-video summary 1
        self.assertEqual(v1["mlClassificationStatus"], "completed")
        self.assertEqual(v1["harmfulCommentCount"], 2)
        self.assertEqual(v1["highestSeverity"], "Moderate")
        self.assertEqual(
            v1["severitySummary"]["counts"],
            {"Neither": 1, "Low": 1, "Moderate": 1, "Severe": 0},
        )

        # Per-video summary 2
        v2 = result["videos"][1]
        self.assertEqual(v2["harmfulCommentCount"], 1)
        self.assertEqual(v2["highestSeverity"], "Severe")
        self.assertEqual(
            v2["severitySummary"]["counts"],
            {"Neither": 1, "Low": 0, "Moderate": 0, "Severe": 1},
        )

        # Overall summary
        overall = result["severitySummary"]
        self.assertEqual(overall["totalCommentsEvaluated"], 5)
        self.assertEqual(overall["classifiedCount"], 5)
        self.assertEqual(overall["skippedEmptyCount"], 0)
        self.assertEqual(overall["failedCount"], 0)
        self.assertEqual(overall["unavailableCount"], 0)
        self.assertEqual(overall["harmfulCount"], 3)
        self.assertEqual(overall["highestSeverity"], "Severe")
        self.assertEqual(
            overall["counts"],
            {"Neither": 2, "Low": 1, "Moderate": 1, "Severe": 1},
        )

    def test_empty_comments_and_preprocessing_empty_are_skipped_safely(self) -> None:
        comments = [
            _make_sample_comment("c1", ""),
            _make_sample_comment("c2", "   \n\t  "),
            _make_sample_comment("c3", "https://example.com"),
            _make_sample_comment("c4", "Real comment to score"),
        ]
        payload = _make_pipeline_payload(
            [{"videoId": "vid12345678", "title": "Video 1", "comments": comments}]
        )

        def handler(text: str) -> dict:
            if text == "https://example.com":
                raise ValueError("Comment text is empty after preprocessing.")
            return {
                "success": True,
                "severity": "Neither",
                "confidence": 0.88,
                "probabilities": _fake_probs("Neither", 0.88),
            }

        predictor = _FakePredictor(handler)
        result = yi.run_youtube_detection_with_ml(
            api_key="dummy-test-key",
            predictor=predictor,
            pipeline_fn=lambda **_: payload,
            keyword="test",
        )

        # Whitespace-only comments should not even invoke the predictor
        self.assertEqual(predictor.calls, ["https://example.com", "Real comment to score"])
        v1 = result["videos"][0]
        self.assertEqual(v1["mlClassificationStatus"], "partial")
        self.assertEqual(v1["severitySummary"]["classifiedCount"], 1)
        self.assertEqual(v1["severitySummary"]["skippedEmptyCount"], 3)
        self.assertEqual(v1["severitySummary"]["failedCount"], 0)
        self.assertEqual(v1["severitySummary"]["highestSeverity"], "Neither")
        self.assertEqual(v1["comments"][0]["mlClassificationStatus"], "skipped_empty")
        self.assertIsNone(v1["comments"][0]["predictedSeverity"])
        self.assertEqual(v1["comments"][2]["mlClassificationStatus"], "skipped_empty")
        self.assertEqual(v1["comments"][3]["mlClassificationStatus"], "classified")

    def test_prediction_failures_do_not_discard_other_comments(self) -> None:
        comments = [
            _make_sample_comment("c1", "first ok"),
            _make_sample_comment("c2", "boom runtime"),
            _make_sample_comment("c3", "bad label"),
            _make_sample_comment("c4", "bad confidence"),
            _make_sample_comment("c5", "second ok"),
        ]
        payload = _make_pipeline_payload(
            [{"videoId": "vid12345678", "title": "Video 1", "comments": comments}]
        )

        secret_key = "SUPER-SECRET-TEST-KEY"

        def handler(text: str) -> dict:
            if text == "boom runtime":
                raise RuntimeError(f"Inference crashed with key={secret_key}")
            if text == "bad label":
                return {"success": True, "severity": "UnknownLabel", "confidence": 0.5}
            if text == "bad confidence":
                return {"success": True, "severity": "Low", "confidence": 1.8}
            sev = "Severe" if text == "second ok" else "Low"
            return {
                "success": True,
                "severity": sev,
                "confidence": 0.85,
                "probabilities": _fake_probs(sev, 0.85),
            }

        predictor = _FakePredictor(handler)
        with self.assertLogs(yi.logger, level="ERROR"):
            result = yi.run_youtube_detection_with_ml(
                api_key=secret_key,
                predictor=predictor,
                pipeline_fn=lambda **_: payload,
                keyword="test",
            )

        v1 = result["videos"][0]
        self.assertEqual(len(v1["comments"]), 5)  # Nothing discarded
        self.assertEqual(v1["mlClassificationStatus"], "partial")
        self.assertEqual(v1["severitySummary"]["classifiedCount"], 2)
        self.assertEqual(v1["severitySummary"]["failedCount"], 3)
        self.assertEqual(v1["severitySummary"]["harmfulCount"], 2)
        self.assertEqual(v1["severitySummary"]["highestSeverity"], "Severe")

        # Failed comment has no fabricated prediction and never leaks API key
        self.assertEqual(v1["comments"][1]["mlClassificationStatus"], "failed")
        self.assertIsNone(v1["comments"][1]["predictedSeverity"])
        self.assertIsNone(v1["comments"][1]["confidence"])
        self.assertNotIn(secret_key, str(result))

    def test_model_load_error_preserves_comments_and_stops_retrying(self) -> None:
        comments = [
            _make_sample_comment("c1", "first comment"),
            _make_sample_comment("c2", "second comment"),
            _make_sample_comment("c3", "third comment"),
        ]
        payload = _make_pipeline_payload(
            [{"videoId": "vid12345678", "title": "Video 1", "comments": comments}]
        )

        def handler(_text: str) -> dict:
            raise ModelNotConfiguredError("HARMLOCK_MODEL_PATH is not configured.")

        predictor = _FakePredictor(handler)
        result = yi.run_youtube_detection_with_ml(
            api_key="dummy-test-key",
            predictor=predictor,
            pipeline_fn=lambda **_: payload,
            keyword="test",
        )

        # Stops hitting _load() after first ModelLoadError
        self.assertEqual(len(predictor.calls), 1)
        self.assertEqual(result["mlClassificationStatus"], "unavailable")
        self.assertIn("HARMLOCK_MODEL_PATH", result["mlError"])
        v1 = result["videos"][0]
        self.assertEqual(len(v1["comments"]), 3)
        self.assertEqual(v1["severitySummary"]["unavailableCount"], 3)
        self.assertEqual(v1["severitySummary"]["classifiedCount"], 0)
        self.assertIsNone(v1["severitySummary"]["highestSeverity"])

    def test_replies_classified_when_present(self) -> None:
        reply = {
            **_make_sample_comment("r1", "Stop harassing her"),
            "parentCommentId": "c1",
            "commentType": "reply",
        }
        payload = _make_pipeline_payload(
            [
                {
                    "videoId": "vid12345678",
                    "title": "Video 1",
                    "comments": [_make_sample_comment("c1", "Mean comment")],
                    "replies": [reply],
                }
            ]
        )

        def handler(text: str) -> dict:
            sev = "Moderate" if "Mean" in text else "Neither"
            return {
                "success": True,
                "severity": sev,
                "confidence": 0.80,
                "probabilities": _fake_probs(sev, 0.80),
            }

        result = yi.run_youtube_detection_with_ml(
            api_key="dummy-test-key",
            predictor=_FakePredictor(handler),
            pipeline_fn=lambda **_: payload,
            keyword="test",
            include_replies=True,
        )

        summary = result["videos"][0]["severitySummary"]
        self.assertEqual(summary["totalCommentsEvaluated"], 2)
        self.assertEqual(summary["topLevelCommentsEvaluated"], 1)
        self.assertEqual(summary["repliesEvaluated"], 1)
        self.assertEqual(summary["harmfulCount"], 1)
        self.assertEqual(result["videos"][0]["replies"][0]["predictedSeverity"], "Neither")

    def test_classify_comments_false_keeps_pending_and_skips_predictor(self) -> None:
        payload = _make_pipeline_payload(
            [
                {
                    "videoId": "vid12345678",
                    "title": "Video 1",
                    "comments": [_make_sample_comment("c1", "Hello world")],
                }
            ]
        )
        predictor = _FakePredictor(lambda _t: (_ for _ in ()).throw(AssertionError("Should not run")))
        result = yi.run_youtube_detection_with_ml(
            api_key="dummy-test-key",
            predictor=predictor,
            pipeline_fn=lambda **_: payload,
            keyword="test",
            classify_comments=False,
        )

        self.assertEqual(predictor.calls, [])
        self.assertEqual(result["mlClassificationStatus"], "pending")
        self.assertEqual(result["severitySummary"]["pendingCount"], 1)
        self.assertEqual(result["severitySummary"]["classifiedCount"], 0)
        self.assertIsNone(result["severitySummary"]["highestSeverity"])

    def test_zero_videos_channel_confirmation_returns_empty_summary(self) -> None:
        payload = _make_pipeline_payload([], status="channel_confirmation_required")
        predictor = _FakePredictor(lambda _t: (_ for _ in ()).throw(AssertionError("Should not run")))
        result = yi.run_youtube_detection_with_ml(
            api_key="dummy-test-key",
            predictor=predictor,
            pipeline_fn=lambda **_: payload,
            channel_name="TEDx",
        )

        self.assertEqual(result["status"], "channel_confirmation_required")
        self.assertEqual(result["mlClassificationStatus"], "not_applicable")
        self.assertEqual(result["severitySummary"]["totalCommentsEvaluated"], 0)
        self.assertIsNone(result["severitySummary"]["highestSeverity"])

    def test_resolve_api_key_prefers_env_then_fallback_then_error(self) -> None:
        with patch.dict(os.environ, {"YOUTUBE_API_KEY": "env-test-key"}, clear=False):
            with patch.object(yi, "load_youtube_api_key_file") as mock_file_loader:
                self.assertEqual(yi.resolve_youtube_api_key(), "env-test-key")
                mock_file_loader.assert_not_called()

        with patch.dict(os.environ, {"YOUTUBE_API_KEY": ""}, clear=False):
            with patch.object(yi, "load_youtube_api_key_file", return_value="file-test-key"):
                self.assertEqual(yi.resolve_youtube_api_key(), "file-test-key")

        with patch.dict(os.environ, {"YOUTUBE_API_KEY": ""}, clear=False):
            with patch.object(
                yi,
                "load_youtube_api_key_file",
                side_effect=FileNotFoundError("Missing local env file"),
            ):
                with self.assertRaises(yi.YouTubeConfigurationError):
                    yi.resolve_youtube_api_key()

    def test_invalid_inputs_rejected_before_loading_api_key(self) -> None:
        with patch.object(
            yi,
            "resolve_youtube_api_key",
            side_effect=AssertionError("API key should not be loaded for invalid inputs"),
        ):
            with self.assertRaises(ValueError):
                yi.run_youtube_detection_with_ml(
                    person_name="",
                    channel_name="",
                    keyword="",
                )

    def test_backend_main_compiles_cleanly(self) -> None:
        compiled = py_compile.compile(str(BACKEND_DIR / "main.py"), doraise=True)
        self.assertTrue(compiled)

    def test_fastapi_detect_endpoint_if_installed(self) -> None:
        try:
            from fastapi.testclient import TestClient
        except ImportError:
            self.skipTest("fastapi/httpx not installed in this environment")

        import main  # type: ignore[import-not-found]

        client = TestClient(main.app)

        mock_response = {
            "status": "ok",
            "mlClassificationStatus": "completed",
            "mlError": None,
            "mlLabels": ["Neither", "Low", "Moderate", "Severe"],
            "severitySummary": {
                "totalCommentsEvaluated": 1,
                "classifiedCount": 1,
                "harmfulCount": 1,
                "highestSeverity": "Moderate",
                "counts": {"Neither": 0, "Low": 0, "Moderate": 1, "Severe": 0},
            },
            "videos": [],
        }

        with patch.object(main, "run_youtube_detection_with_ml", return_value=mock_response) as mock_fn:
            resp = client.post("/api/youtube/detect", json={"keyword": "cyberbullying"})
            self.assertEqual(resp.status_code, 200)
            self.assertEqual(resp.json()["mlClassificationStatus"], "completed")
            mock_fn.assert_called_once()

        with patch.object(main, "run_youtube_detection_with_ml", side_effect=ValueError("bad input")):
            resp = client.post("/api/youtube/detect", json={"keyword": ""})
            self.assertEqual(resp.status_code, 400)

        with patch.object(
            main,
            "run_youtube_detection_with_ml",
            side_effect=yi.YouTubeConfigurationError("YOUTUBE_API_KEY missing"),
        ):
            resp = client.post("/api/youtube/detect", json={"keyword": "test"})
            self.assertEqual(resp.status_code, 503)


if __name__ == "__main__":
    unittest.main()
