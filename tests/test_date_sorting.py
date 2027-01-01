"""Offline automated regression tests for HarmLock F3 Phase 1D Step 4.

Tests correct date sorting and search ordering separation across
youtube_search_service.py, youtube_detection_pipeline.py, and CLI.
Uses mocked responses only; makes zero live API calls and never reads secrets.
"""

import contextlib
import io
import json
import unittest
from datetime import datetime, timezone
from unittest.mock import patch

import test_youtube_detection_pipeline as cli
import youtube_detection_pipeline as pl
import youtube_search_service as ys

FAKE_KEY = "FAKE_DATE_SORT_KEY"
FIXED_NOW = datetime(2026, 12, 26, 12, 0, 0, tzinfo=timezone.utc)
CID = "UC" + "e" * 22


def _raw_video(
    video_id: str,
    title: str,
    published_at: str | None = "2026-06-15T10:00:00Z",
    description: str = "",
) -> dict:
    snippet: dict = {
        "title": title,
        "description": description,
        "channelId": CID,
        "channelTitle": "Test Channel",
    }
    if published_at is not None:
        snippet["publishedAt"] = published_at
    return {"id": {"videoId": video_id}, "snippet": snippet}


def _ok_comments(video_id: str) -> dict:
    return {
        "status": "ok",
        "videoId": video_id,
        "comments": [],
        "fetchedCount": 0,
        "pageTotalResults": 0,
        "duplicatesSkipped": 0,
        "pagesFetched": 1,
        "pagesAttempted": 1,
        "nextPageToken": None,
        "hasMore": False,
        "partial": False,
        "isComplete": True,
        "repeatedPageTokenDetected": False,
        "error": None,
        "message": "No public top-level comments found on this video.",
    }


class TestDateSortingAndSearchOrdering(unittest.TestCase):
    def test_default_relevance_ordering_prioritizes_strong_over_newer_weak(self) -> None:
        items = [
            _raw_video("vidDAT00001", "Education summit", "2026-12-20T10:00:00Z", "Mentions Malala"),
            _raw_video("vidDAT00002", "Malala full speech on education", "2026-02-10T10:00:00Z", "Older talk"),
        ]
        with patch.object(ys, "_api_get_json", return_value={"items": items}):
            res = ys.search_videos(FAKE_KEY, person_name="Malala", keyword="education")

        self.assertEqual(res["query"]["searchOrder"], "relevance")
        self.assertEqual([v["videoId"] for v in res["videos"]], ["vidDAT00002", "vidDAT00001"])
        self.assertEqual(res["videos"][0]["metadataMatch"]["matchLevel"], "strong")
        self.assertEqual(res["videos"][1]["metadataMatch"]["matchLevel"], "weak")

    def test_explicit_date_ordering_puts_newer_weak_before_older_strong_and_keeps_labels(self) -> None:
        items = [
            _raw_video("vidDAT00002", "Malala full speech on education", "2026-02-10T10:00:00Z", "Older talk"),
            _raw_video("vidDAT00001", "Education summit", "2026-12-20T10:00:00Z", "Mentions Malala"),
            _raw_video("vidDAT00003", "Campus education news", "2026-12-25T10:00:00Z", "Mentions Malala"),
        ]
        with patch.object(ys, "_api_get_json", return_value={"items": items}):
            res = ys.search_videos(
                FAKE_KEY,
                person_name="Malala",
                keyword="education",
                search_order="date",
            )

        self.assertEqual(res["query"]["searchOrder"], "date")
        self.assertEqual(
            [v["videoId"] for v in res["videos"]],
            ["vidDAT00003", "vidDAT00001", "vidDAT00002"],
        )
        # Relevance labels are preserved even when sorting by date!
        levels = {v["videoId"]: v["metadataMatch"]["matchLevel"] for v in res["videos"]}
        self.assertEqual(levels["vidDAT00003"], "weak")
        self.assertEqual(levels["vidDAT00001"], "weak")
        self.assertEqual(levels["vidDAT00002"], "strong")

    def test_missing_and_invalid_publication_dates_placed_last_without_inventing_dates(self) -> None:
        items = [
            _raw_video("vidDAT00009", "Missing date", published_at=None),
            _raw_video("vidDAT00004", "Invalid date", published_at="not-a-date"),
            _raw_video("vidDAT00002", "Older valid", published_at="2026-03-01T00:00:00Z"),
            _raw_video("vidDAT00001", "Newer valid", published_at="2026-11-01T00:00:00Z"),
        ]
        with patch.object(ys, "_api_get_json", return_value={"items": items}):
            res = ys.search_videos(FAKE_KEY, keyword="news", search_order="date")

        self.assertEqual(
            [v["videoId"] for v in res["videos"]],
            ["vidDAT00001", "vidDAT00002", "vidDAT00004", "vidDAT00009"],
        )
        # Original unavailable/invalid values are NOT replaced with fabricated dates.
        self.assertEqual(res["videos"][2]["publishedAt"], "not-a-date")
        self.assertEqual(res["videos"][3]["publishedAt"], "Unknown date")

    def test_equal_timestamps_use_deterministic_video_id_order(self) -> None:
        same_ts = "2026-10-10T12:00:00Z"
        items_a = [
            _raw_video("vidDAT0000C", "C", same_ts),
            _raw_video("vidDAT0000A", "A", same_ts),
            _raw_video("vidDAT0000B", "B", same_ts),
        ]
        items_b = list(reversed(items_a))
        with patch.object(ys, "_api_get_json", return_value={"items": items_a}):
            res_a = ys.search_videos(FAKE_KEY, keyword="same", search_order="date")
        with patch.object(ys, "_api_get_json", return_value={"items": items_b}):
            res_b = ys.search_videos(FAKE_KEY, keyword="same", search_order="date")

        expected = ["vidDAT0000A", "vidDAT0000B", "vidDAT0000C"]
        self.assertEqual([v["videoId"] for v in res_a["videos"]], expected)
        self.assertEqual([v["videoId"] for v in res_b["videos"]], expected)

    def test_timezone_aware_timestamps_sorted_by_utc_instant(self) -> None:
        # 2026-12-26T12:00:00+05:30 == 2026-12-26T06:30:00Z (EARLIER than 08:00Z!)
        # 2026-12-26T05:00:00-04:00 == 2026-12-26T09:00:00Z (LATEST!)
        items = [
            _raw_video("vidIST00001", "IST noon", "2026-12-26T12:00:00+05:30"),
            _raw_video("vidUTC00002", "UTC 8am", "2026-12-26T08:00:00Z"),
            _raw_video("vidEST00003", "Minus4 5am", "2026-12-26T05:00:00-04:00"),
        ]
        with patch.object(ys, "_api_get_json", return_value={"items": items}):
            res = ys.search_videos(FAKE_KEY, keyword="tz", search_order="date")

        self.assertEqual(
            [v["videoId"] for v in res["videos"]],
            ["vidEST00003", "vidUTC00002", "vidIST00001"],
        )

    def test_from_date_and_daily_with_both_order_options(self) -> None:
        captured = {}

        def fake_api(endpoint, params, api_key):
            captured.clear()
            captured.update(params)
            return {"items": []}

        with patch.object(ys, "_api_get_json", side_effect=fake_api):
            ys.search_videos(
                FAKE_KEY, keyword="safety", from_date="2026-01-01", search_order="relevance", now_utc=FIXED_NOW
            )
            self.assertEqual(captured["publishedAfter"], "2026-01-01T00:00:00Z")
            self.assertEqual(captured["order"], "relevance")

            ys.search_videos(
                FAKE_KEY, keyword="safety", from_date="2026-01-01", search_order="date", now_utc=FIXED_NOW
            )
            self.assertEqual(captured["publishedAfter"], "2026-01-01T00:00:00Z")
            self.assertEqual(captured["order"], "date")

            ys.search_videos(
                FAKE_KEY, keyword="safety", monitoring_mode="daily", search_order="relevance", now_utc=FIXED_NOW
            )
            self.assertEqual(captured["publishedAfter"], "2026-12-25T12:00:00Z")
            self.assertEqual(captured["order"], "relevance")

            ys.search_videos(
                FAKE_KEY, keyword="safety", monitoring_mode="daily", search_order="date", now_utc=FIXED_NOW
            )
            self.assertEqual(captured["publishedAfter"], "2026-12-25T12:00:00Z")
            self.assertEqual(captured["order"], "date")

    def test_pipeline_preserves_date_order_during_comment_fetching_and_no_extra_quota(self) -> None:
        api_calls = []
        items = [
            _raw_video("vidOLD00001", "Malala exact title on education", "2026-01-15T00:00:00Z"),
            _raw_video("vidNEW00002", "Education update", "2026-12-20T00:00:00Z", "Mentions Malala"),
        ]

        def fake_search_api(endpoint, params, api_key):
            api_calls.append(endpoint)
            return {"items": items}

        fetched_order = []

        def fake_comments(api_key, video_id, **kw):
            fetched_order.append(video_id)
            return _ok_comments(video_id)

        with patch.object(ys, "_api_get_json", side_effect=fake_search_api), patch.object(
            pl, "fetch_video_comments", side_effect=fake_comments
        ):
            res = pl.run_detection_pipeline(
                FAKE_KEY,
                person_name="Malala",
                keyword="education",
                from_date="2026-01-01",
                max_videos=2,
                search_order="date",
                now_utc=FIXED_NOW,
                include_video_comment_counts=False,
            )

        # Only ONE search API call; zero extra quota charges when comment counts skipped!
        self.assertEqual(api_calls, [ys.SEARCH_ENDPOINT])
        self.assertEqual(res["summary"]["estimatedSearchQuotaUsed"], 100)
        self.assertEqual(res["summary"]["estimatedQuotaUsed"], 102)
        self.assertEqual(fetched_order, ["vidNEW00002", "vidOLD00001"])
        self.assertEqual([v["videoId"] for v in res["videos"]], ["vidNEW00002", "vidOLD00001"])
        self.assertEqual(res["videos"][0]["metadataMatch"]["matchLevel"], "weak")
        self.assertEqual(res["videos"][1]["metadataMatch"]["matchLevel"], "strong")

    def test_cli_search_order_validation_and_json_output(self) -> None:
        # Unsupported --search-order rejected BEFORE loading API key!
        with patch.object(cli, "load_api_key", side_effect=AssertionError("must not load key")):
            buf_err = io.StringIO()
            with contextlib.redirect_stdout(buf_err):
                rc_err = cli.main(["--keyword", "test", "--search-order", "views", "--json"])
            self.assertEqual(rc_err, 1)
            self.assertEqual(json.loads(buf_err.getvalue())["errorType"], "Validation error")

        items = [
            _raw_video("vidOLD00001", "Malala speech on education", "2026-01-15T00:00:00Z"),
            _raw_video("vidNEW00002", "Education panel", "2026-12-20T00:00:00Z", "Mentions Malala"),
        ]
        def fake_api(endpoint, params, api_key):
            if endpoint == ys.VIDEOS_ENDPOINT:
                return {
                    "items": [
                        {
                            "id": item["id"]["videoId"],
                            "statistics": {"commentCount": "0"},
                        }
                        for item in items
                    ]
                }
            return {"items": items}

        with patch.object(cli, "load_api_key", return_value=FAKE_KEY), patch.object(
            ys, "_api_get_json", side_effect=fake_api
        ), patch.object(pl, "fetch_video_comments", side_effect=lambda api_key, video_id, **k: _ok_comments(video_id)):
            buf_j = io.StringIO()
            with contextlib.redirect_stdout(buf_j):
                rc_j = cli.main(
                    ["--person", "Malala", "--keyword", "education", "--search-order", "date", "--json"]
                )
            parsed = json.loads(buf_j.getvalue())
            self.assertEqual(rc_j, 0)
            self.assertEqual(parsed["query"]["searchOrder"], "date")
            self.assertEqual([v["videoId"] for v in parsed["videos"]], ["vidNEW00002", "vidOLD00001"])
            self.assertNotIn(FAKE_KEY, buf_j.getvalue())


if __name__ == "__main__":
    unittest.main()
