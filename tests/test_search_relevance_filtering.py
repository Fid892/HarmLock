"""Mocked regression tests for strict YouTube search relevance filtering,
channel/date post-validation, empty results, API errors, and severity ranking.

Zero live YouTube API calls and zero real API keys or model weights are used.
"""

from __future__ import annotations

import io
import json
import sys
import unittest
from datetime import datetime, timezone
from pathlib import Path
from unittest.mock import patch
from urllib.error import HTTPError, URLError

REPO_ROOT = Path(__file__).resolve().parent.parent
BACKEND_DIR = REPO_ROOT / "backend"
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

import youtube_detection_pipeline as pl  # noqa: E402
import youtube_integration as yi  # noqa: E402
import youtube_search_service as ys  # noqa: E402

FAKE_KEY = "FAKE_REL_FILTER_KEY_123"
FIXED_NOW = datetime(2026, 12, 29, 12, 0, 0, tzinfo=timezone.utc)
CID_OK = "UC" + "A" * 22
CID_WRONG = "UC" + "B" * 22


def _video_item(
    video_id: str,
    title: str,
    description: str = "",
    channel_id: str = CID_OK,
    channel_name: str = "Civic Channel",
    published_at: str = "2026-11-15T10:00:00Z",
) -> dict:
    return {
        "id": {"videoId": video_id},
        "snippet": {
            "title": title,
            "description": description,
            "channelId": channel_id,
            "channelTitle": channel_name,
            "publishedAt": published_at,
            "thumbnails": {"medium": {"url": f"https://img.example/{video_id}.jpg"}},
        },
    }


def _http_error(code: int, reason: str, message: str) -> HTTPError:
    body = json.dumps(
        {
            "error": {
                "code": code,
                "message": message,
                "errors": [{"reason": reason, "message": message}],
            }
        }
    ).encode("utf-8")
    return HTTPError(
        url=f"https://www.googleapis.com/youtube/v3/search?key={FAKE_KEY}",
        code=code,
        msg=reason,
        hdrs=None,  # type: ignore[arg-type]
        fp=io.BytesIO(body),
    )


def _comment_result(video_id: str, text: str) -> dict:
    return {
        "status": "ok",
        "videoId": video_id,
        "comments": [
            {
                "videoId": video_id,
                "commentId": f"c_{video_id}",
                "authorName": "Viewer",
                "authorChannelId": "UCx",
                "commentText": text,
                "publishedAt": "2026-11-16T00:00:00Z",
                "updatedAt": "2026-11-16T00:00:00Z",
                "likeCount": 0,
                "replyCount": 0,
                "youtubeCommentUrl": f"https://www.youtube.com/watch?v={video_id}&lc=c_{video_id}",
            }
        ],
        "fetchedCount": 1,
        "pageTotalResults": 1,
        "duplicatesSkipped": 0,
        "pagesFetched": 1,
        "pagesAttempted": 1,
        "nextPageToken": None,
        "hasMore": False,
        "partial": False,
        "isComplete": True,
        "repeatedPageTokenDetected": False,
        "error": None,
        "message": "",
    }


def _fake_probs(selected: str, confidence: float = 0.9) -> dict[str, float]:
    rem = round((1.0 - confidence) / 3.0, 4)
    return {lbl: (confidence if lbl == selected else rem) for lbl in ("Neither", "Low", "Moderate", "Severe")}


class TestStrictSearchRelevanceFiltering(unittest.TestCase):
    def test_exact_keyword_search_excludes_partial_and_unrelated_videos(self) -> None:
        captured: dict = {}
        items = [
            _video_item("vidKW000001", "Early morning yoga routine", "Healthy habits"),
            _video_item("vidKW000002", "Viral funny cats compilation", "Top trending clips"),
            _video_item("vidKW000003", "Early Money Scam Exposed", "Full investigation"),
            _video_item("vidKW000004", "Discussion", "Debating early money issues online"),
        ]

        def fake_api(endpoint, params, api_key):
            captured.update(params)
            return {"items": items}

        with patch.object(ys, "_api_get_json", side_effect=fake_api):
            res = ys.search_videos(
                FAKE_KEY,
                keyword="Early Money",
                max_results=3,
                exclude_irrelevant=True,
                now_utc=FIXED_NOW,
            )

        self.assertEqual(captured["type"], "video")
        self.assertEqual(captured["q"], "Early Money")
        self.assertGreaterEqual(captured["maxResults"], 15)
        self.assertEqual([v["videoId"] for v in res["videos"]], ["vidKW000003", "vidKW000004"])
        self.assertEqual(res["filterStats"]["excludedIrrelevantCount"], 2)
        self.assertEqual(res["filterStats"]["rawCandidatesCount"], 4)
        self.assertTrue(res["relevanceFilterEnabled"])

    def test_keyword_stopwords_do_not_create_false_matches(self) -> None:
        items = [
            _video_item("vidSW000001", "Notes on the day", "A guide to living in peace"),
            _video_item("vidSW000002", "Cyberbullying on Instagram", "Safety guide"),
        ]
        with patch.object(ys, "_api_get_json", return_value={"items": items}):
            res = ys.search_videos(
                FAKE_KEY,
                keyword="cyberbullying on Instagram",
                exclude_irrelevant=True,
            )
        self.assertEqual([v["videoId"] for v in res["videos"]], ["vidSW000002"])
        self.assertEqual(res["filterStats"]["excludedIrrelevantCount"], 1)

    def test_punctuation_only_keyword_rejected_before_api_call(self) -> None:
        with patch.object(ys, "_api_get_json", side_effect=AssertionError("must not call API")):
            with self.assertRaises(ValueError):
                ys.search_videos(FAKE_KEY, keyword="!!!")

    def test_person_name_search_excludes_unrelated_videos_before_ml(self) -> None:
        items = [
            _video_item("vidPER00001", "Random Gaming Stream", "Playing all night"),
            _video_item("vidPER00002", "Maya Lin Interview", "Speaking on campus bullying"),
        ]
        fetched_videos: list[str] = []
        predicted_texts: list[str] = []

        def fake_comments(api_key, video_id, **kwargs):
            fetched_videos.append(video_id)
            return _comment_result(video_id, f"comment for {video_id}")

        class _FakePred:
            def predict(self, text: str):
                predicted_texts.append(text)
                return {
                    "success": True,
                    "severity": "Low",
                    "confidence": 0.81,
                    "probabilities": _fake_probs("Low", 0.81),
                }

        with patch.object(ys, "_api_get_json", return_value={"items": items}), patch.object(
            pl, "fetch_video_comments", side_effect=fake_comments
        ):
            res = yi.run_youtube_detection_with_ml(
                api_key=FAKE_KEY,
                predictor=_FakePred(),
                person_name="Maya Lin",
                max_videos=3,
                include_video_comment_counts=False,
                exclude_irrelevant=True,
                sort_by_severity=True,
            )

        self.assertEqual(fetched_videos, ["vidPER00002"])
        self.assertEqual(predicted_texts, ["comment for vidPER00002"])
        self.assertEqual([v["videoId"] for v in res["videos"]], ["vidPER00002"])
        self.assertEqual(res["summary"]["excludedIrrelevantCount"], 1)

    def test_channel_specific_search_rejects_wrong_channel_items(self) -> None:
        calls = []

        def fake_api(endpoint, params, api_key):
            calls.append((endpoint, dict(params)))
            if endpoint == ys.CHANNELS_ENDPOINT:
                return {"items": [{"id": CID_OK, "snippet": {"title": "Verified Channel", "customUrl": "@verified"}}]}
            return {
                "items": [
                    _video_item("vidCH000001", "Topic video", channel_id=CID_WRONG, channel_name="Other Channel"),
                    _video_item("vidCH000002", "Topic video", channel_id=CID_OK, channel_name="Verified Channel"),
                ]
            }

        with patch.object(ys, "_api_get_json", side_effect=fake_api):
            res = ys.search_videos(
                FAKE_KEY,
                channel_name=CID_OK,
                keyword="Topic",
                exclude_irrelevant=True,
            )

        self.assertEqual(calls[0][0], ys.CHANNELS_ENDPOINT)
        self.assertEqual(calls[1][1]["channelId"], CID_OK)
        self.assertEqual([v["videoId"] for v in res["videos"]], ["vidCH000002"])
        self.assertEqual(res["filterStats"]["excludedWrongChannelCount"], 1)

    def test_combined_search_requires_both_person_and_keyword_and_channel(self) -> None:
        def fake_api(endpoint, params, api_key):
            if endpoint == ys.CHANNELS_ENDPOINT:
                return {"items": [{"id": CID_OK, "snippet": {"title": "Civic Channel"}}]}
            return {
                "items": [
                    # Matches person only (missing keyword) -> excluded
                    _video_item("vidCMB00001", "Maya Lin Cooking Vlog", "Recipes", channel_id=CID_OK),
                    # Matches keyword only (missing person) -> excluded
                    _video_item("vidCMB00002", "Online Harassment Report", "Discussion", channel_id=CID_OK),
                    # Matches person + keyword, wrong channel -> excluded
                    _video_item("vidCMB00003", "Maya Lin Online Harassment", "News", channel_id=CID_WRONG),
                    # Matches all three -> kept
                    _video_item("vidCMB00004", "Maya Lin Online Harassment Case", "Full report", channel_id=CID_OK),
                ]
            }

        with patch.object(ys, "_api_get_json", side_effect=fake_api):
            res = ys.search_videos(
                FAKE_KEY,
                person_name="Maya Lin",
                channel_name=CID_OK,
                keyword="online harassment",
                exclude_irrelevant=True,
            )

        self.assertEqual([v["videoId"] for v in res["videos"]], ["vidCMB00004"])
        self.assertEqual(res["filterStats"]["excludedWrongChannelCount"], 1)
        self.assertEqual(res["filterStats"]["excludedIrrelevantCount"], 2)

    def test_date_filtering_excludes_videos_before_start_date_and_missing_dates(self) -> None:
        items = [
            _video_item("vidDT000001", "Cyberbullying 2025", published_at="2025-12-31T23:59:59Z"),
            _video_item("vidDT000002", "Cyberbullying Unknown", published_at=""),
            _video_item("vidDT000003", "Cyberbullying 2026", published_at="2026-10-01T00:00:00Z"),
        ]
        with patch.object(ys, "_api_get_json", return_value={"items": items}):
            res = ys.search_videos(
                FAKE_KEY,
                keyword="cyberbullying",
                monitoring_mode="from-date",
                from_date="2026-10-01",
                exclude_irrelevant=True,
                now_utc=FIXED_NOW,
            )
        self.assertEqual([v["videoId"] for v in res["videos"]], ["vidDT000003"])
        self.assertEqual(res["filterStats"]["excludedBeforeDateCount"], 2)

    def test_all_candidates_excluded_returns_genuine_empty_result(self) -> None:
        items = [
            _video_item("vidEM000001", "Unrelated Music Video", "Trending hit"),
            _video_item("vidEM000002", "Travel Vlog", "Weekend trip"),
        ]
        with patch.object(ys, "_api_get_json", return_value={"items": items}), patch.object(
            pl, "fetch_video_comments", side_effect=AssertionError("must not fetch comments")
        ):
            res = pl.run_detection_pipeline(
                FAKE_KEY,
                keyword="cyberbullying",
                exclude_irrelevant=True,
            )

        self.assertEqual(res["status"], "ok")
        self.assertEqual(res["videos"], [])
        self.assertEqual(res["summary"]["excludedIrrelevantCount"], 2)
        self.assertIn("none matched your search criteria", res["message"].lower())

    def test_api_errors_and_quota_exhaustion_distinct_and_redacted(self) -> None:
        cases = [
            (_http_error(400, "keyInvalid", f"Invalid key {FAKE_KEY}"), "search_failed", "auth_error"),
            (_http_error(403, "quotaExceeded", "Quota exceeded"), "quota_exceeded", "quota_exhausted"),
            (_http_error(403, "rateLimitExceeded", "Rate limited"), "rate_limited", "rate_limited"),
            (URLError("DNS lookup failed"), "search_failed", "network_error"),
        ]
        for exc, expected_status, expected_cat in cases:
            with self.subTest(expected_cat=expected_cat):
                with patch.object(ys, "urlopen", side_effect=exc):
                    res = pl.run_detection_pipeline(FAKE_KEY, keyword="cyberbullying", exclude_irrelevant=True)
                self.assertEqual(res["status"], expected_status)
                self.assertEqual(res["error"]["category"], expected_cat)
                self.assertEqual(res["videos"], [])
                self.assertNotIn(FAKE_KEY, json.dumps(res))

    def test_severity_ranking_from_actual_ml_predictions(self) -> None:
        payload = {
            "status": "ok",
            "query": {"keyword": "harassment"},
            "selectedChannel": None,
            "channelOptions": [],
            "summary": {"videosFound": 3, "uniqueVideos": 3, "totalCommentsFetched": 3},
            "executionCompleted": True,
            "allCommentsRetrieved": True,
            "allTopLevelCommentsRetrieved": True,
            "retrievalScope": "top_level_comments",
            "repliesRetrieved": False,
            "allRepliesRetrieved": None,
            "partial": False,
            "truncated": False,
            "isComplete": True,
            "mlClassificationStatus": "pending",
            "videos": [
                {"videoId": "vidRK000001", "title": "Neither Vid", "fetchedCommentCount": 1, "comments": _comment_result("vidRK000001", "nice")["comments"]},
                {"videoId": "vidRK000002", "title": "Moderate Vid", "fetchedCommentCount": 1, "comments": _comment_result("vidRK000002", "insult")["comments"]},
                {"videoId": "vidRK000003", "title": "Severe Vid", "fetchedCommentCount": 1, "comments": _comment_result("vidRK000003", "threat")["comments"]},
            ],
            "error": None,
            "message": "",
        }
        mapping = {"nice": ("Neither", 0.96), "insult": ("Moderate", 0.85), "threat": ("Severe", 0.98)}

        class _Pred:
            def predict(self, text: str):
                sev, conf = mapping[text]
                return {"success": True, "severity": sev, "confidence": conf, "probabilities": _fake_probs(sev, conf)}

        res = yi.run_youtube_detection_with_ml(
            api_key=FAKE_KEY,
            predictor=_Pred(),
            pipeline_fn=lambda **_: payload,
            keyword="harassment",
            sort_by_severity=True,
        )
        self.assertEqual(
            [v["videoId"] for v in res["videos"]],
            ["vidRK000003", "vidRK000002", "vidRK000001"],
        )
        self.assertEqual(
            [v["highestSeverity"] for v in res["videos"]],
            ["Severe", "Moderate", "Neither"],
        )

    def test_frontend_clears_stale_results_and_handles_channel_confirmation(self) -> None:
        search_page = (REPO_ROOT / "src" / "pages" / "normal" / "SearchDetectPage.tsx").read_text(encoding="utf-8")
        self.assertIn("clearLiveDetectionResults()", search_page)
        self.assertIn("searchRequestIdRef", search_page)
        self.assertIn("useState<DetectedYouTubeVideo[]>([])", search_page)
        self.assertIn("channel_confirmation_required", search_page)
        self.assertIn("ambiguous_channel", search_page)
        self.assertIn("channel_not_found", search_page)
        self.assertIn("Use This Channel &amp; Search", search_page)
        self.assertIn("exclude_irrelevant: true", search_page)


if __name__ == "__main__":
    unittest.main()
