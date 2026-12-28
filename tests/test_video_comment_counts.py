"""Offline automated regression tests for HarmLock F3 Phase 2A.

Tests retrieving actual YouTube video comment counts via batched videos.list
(statistics.commentCount), populating totalVideoComments separately from
fetchedCommentCount, quota accounting, budget limits, failure resilience,
and CLI text/JSON output.

Uses mocked responses only; makes zero live API calls and never reads secrets.
"""

import contextlib
import io
import json
import unittest
from unittest.mock import patch

import test_youtube_detection_pipeline as cli
import youtube_comment_service as yc
import youtube_detection_pipeline as pl
import youtube_search_service as ys
from youtube_search_service import YouTubeSearchError

FAKE_KEY = "FAKE_STATS_TEST_KEY"
V1, V2, V3 = "vidSTS00001", "vidSTS00002", "vidSTS00003"
CID = "UC" + "g" * 22


def _raw_video(video_id: str, title: str = "Video", published_at: str = "2026-12-20T00:00:00Z") -> dict:
    return {
        "id": {"videoId": video_id},
        "snippet": {
            "title": title,
            "description": "desc",
            "channelId": CID,
            "channelTitle": "Channel",
            "publishedAt": published_at,
        },
    }


def _ok_comments(video_id: str, count: int = 2) -> dict:
    cmts = [
        {
            "videoId": video_id,
            "commentId": f"c_{video_id}_{i}",
            "authorName": "@u",
            "authorChannelId": CID,
            "commentText": f"Comment {i}",
            "publishedAt": "2026-12-21T00:00:00Z",
            "updatedAt": "2026-12-21T00:00:00Z",
            "likeCount": 1,
            "replyCount": 0,
            "youtubeCommentUrl": f"https://www.youtube.com/watch?v={video_id}&lc=c_{video_id}_{i}",
        }
        for i in range(count)
    ]
    return {
        "status": "ok",
        "videoId": video_id,
        "comments": cmts,
        "fetchedCount": len(cmts),
        "pageTotalResults": len(cmts),
        "duplicatesSkipped": 0,
        "pagesFetched": 1,
        "pagesAttempted": 1,
        "nextPageToken": None,
        "hasMore": False,
        "startedFromBeginning": True,
        "allTopLevelCommentsRetrieved": True,
        "repliesRetrieved": False,
        "partial": False,
        "isComplete": True,
        "repeatedPageTokenDetected": False,
        "error": None,
        "message": "",
    }


class TestVideoCommentCounts(unittest.TestCase):
    def test_batched_videos_list_populates_total_video_comments_separately(self) -> None:
        stats_calls = []

        def fake_api(endpoint, params, api_key):
            if endpoint == ys.SEARCH_ENDPOINT:
                return {"items": [_raw_video(V1, "First"), _raw_video(V2, "Second"), _raw_video(V3, "Third")]}
            if endpoint == ys.VIDEOS_ENDPOINT:
                stats_calls.append(params)
                return {
                    "items": [
                        {"id": V1, "statistics": {"commentCount": "1256"}},
                        {"id": V2, "statistics": {"commentCount": 42}},
                        # V3 omits commentCount (e.g., hidden/disabled by owner) -> must stay None
                        {"id": V3, "statistics": {}},
                    ]
                }
            raise AssertionError(f"Unexpected endpoint: {endpoint}")

        with patch.object(ys, "_api_get_json", side_effect=fake_api), patch.object(
            pl, "fetch_video_comments", side_effect=lambda api_key, video_id, **k: _ok_comments(video_id, 2)
        ):
            res = pl.run_detection_pipeline(FAKE_KEY, keyword="test", max_videos=3)

        # Batched into ONE videos.list call!
        self.assertEqual(len(stats_calls), 1)
        self.assertEqual(stats_calls[0]["part"], "statistics")
        self.assertEqual(stats_calls[0]["id"], f"{V1},{V2},{V3}")

        self.assertEqual(res["videos"][0]["fetchedCommentCount"], 2)
        self.assertEqual(res["videos"][0]["totalVideoComments"], 1256)
        self.assertEqual(res["videos"][1]["fetchedCommentCount"], 2)
        self.assertEqual(res["videos"][1]["totalVideoComments"], 42)
        self.assertEqual(res["videos"][2]["fetchedCommentCount"], 2)
        self.assertIsNone(res["videos"][2]["totalVideoComments"])

        s = res["summary"]
        self.assertEqual(s["videoStatsStatus"], "ok")
        self.assertEqual(s["videoStatsRequestsAttempted"], 1)
        self.assertEqual(s["estimatedSearchQuotaUsed"], 100)
        self.assertEqual(s["estimatedVideoStatsQuotaUsed"], 1)
        self.assertEqual(s["estimatedCommentPagesAttempted"], 3)
        self.assertEqual(s["estimatedQuotaUsed"], 104)

    def test_unavailable_invalid_and_missing_statistics_return_none_never_invented(self) -> None:
        with patch.object(
            ys,
            "_api_get_json",
            return_value={
                "items": [
                    {"id": V1, "statistics": None},
                    {"id": V2, "statistics": {"commentCount": "not-a-number"}},
                    {"id": V3, "statistics": {"commentCount": True}},
                    # Extra missing ID in input list stays None
                ]
            },
        ):
            res = ys.fetch_video_comment_counts(FAKE_KEY, [V1, V2, V3, "vidMISSING1"])

        self.assertEqual(res["requestsAttempted"], 1)
        self.assertIsNone(res["counts"][V1])
        self.assertIsNone(res["counts"][V2])
        self.assertIsNone(res["counts"][V3])
        self.assertIsNone(res["counts"]["vidMISSING1"])

    def test_preserves_date_search_order_with_comment_counts(self) -> None:
        def fake_api(endpoint, params, api_key):
            if endpoint == ys.SEARCH_ENDPOINT:
                return {
                    "items": [
                        _raw_video(V1, "Older", "2026-01-01T00:00:00Z"),
                        _raw_video(V2, "Newer", "2026-12-20T00:00:00Z"),
                    ]
                }
            return {
                "items": [
                    {"id": V1, "statistics": {"commentCount": "10"}},
                    {"id": V2, "statistics": {"commentCount": "200"}},
                ]
            }

        with patch.object(ys, "_api_get_json", side_effect=fake_api), patch.object(
            pl, "fetch_video_comments", side_effect=lambda api_key, video_id, **k: _ok_comments(video_id, 1)
        ):
            res = pl.run_detection_pipeline(FAKE_KEY, keyword="tz", max_videos=2, search_order="date")

        self.assertEqual([v["videoId"] for v in res["videos"]], [V2, V1])
        self.assertEqual(res["videos"][0]["totalVideoComments"], 200)
        self.assertEqual(res["videos"][1]["totalVideoComments"], 10)

    def test_budget_skips_videos_list_when_zero_remaining_after_search(self) -> None:
        def fake_api(endpoint, params, api_key):
            if endpoint == ys.SEARCH_ENDPOINT:
                return {"items": [_raw_video(V1)]}
            raise AssertionError("Must NOT call videos.list when remaining budget is 0")

        with patch.object(ys, "_api_get_json", side_effect=fake_api), patch.object(
            pl, "fetch_video_comments", side_effect=AssertionError("Must NOT fetch comments")
        ):
            res = pl.run_detection_pipeline(
                FAKE_KEY, keyword="tight", max_videos=1, max_estimated_quota_units=100
            )

        self.assertEqual(res["summary"]["videoStatsStatus"], "skipped_budget_limit")
        self.assertEqual(res["summary"]["estimatedVideoStatsQuotaUsed"], 0)
        self.assertEqual(res["summary"]["estimatedQuotaUsed"], 100)
        self.assertTrue(res["summary"]["quotaBudgetReached"])
        self.assertEqual(res["videos"][0]["commentStatus"], "skipped_budget_limit")
        self.assertIsNone(res["videos"][0]["totalVideoComments"])

    def test_videos_list_failure_preserves_valid_search_and_continues_comments(self) -> None:
        def fake_api(endpoint, params, api_key):
            if endpoint == ys.SEARCH_ENDPOINT:
                return {"items": [_raw_video(V1)]}
            raise YouTubeSearchError("Server outage", status_code=503, reason="backendError")

        with patch.object(ys, "_api_get_json", side_effect=fake_api), patch.object(
            pl, "fetch_video_comments", return_value=_ok_comments(V1, 2)
        ):
            res = pl.run_detection_pipeline(FAKE_KEY, keyword="statsfail", max_videos=1)

        self.assertEqual(res["status"], "partial")
        self.assertTrue(res["partial"])
        self.assertTrue(res["allTopLevelCommentsRetrieved"])
        self.assertTrue(res["executionCompleted"])
        self.assertEqual(res["summary"]["videoStatsStatus"], "failed")
        self.assertEqual(res["summary"]["estimatedVideoStatsQuotaUsed"], 1)
        self.assertEqual(res["summary"]["estimatedCommentPagesAttempted"], 1)
        self.assertEqual(res["summary"]["estimatedQuotaUsed"], 102)
        self.assertEqual(res["summary"]["videoStatsError"]["reason"], "backendError")
        self.assertEqual(res["videos"][0]["fetchedCommentCount"], 2)
        self.assertIsNone(res["videos"][0]["totalVideoComments"])

    def test_videos_list_quota_exhaustion_preserves_search_and_stops_comments(self) -> None:
        def fake_api(endpoint, params, api_key):
            if endpoint == ys.SEARCH_ENDPOINT:
                return {"items": [_raw_video(V1)]}
            raise YouTubeSearchError("Quota exceeded", status_code=403, reason="quotaExceeded")

        with patch.object(ys, "_api_get_json", side_effect=fake_api), patch.object(
            pl, "fetch_video_comments", side_effect=AssertionError("Must stop on quotaExceeded")
        ):
            res = pl.run_detection_pipeline(FAKE_KEY, keyword="qstats", max_videos=1)

        self.assertEqual(res["status"], "quota_exceeded")
        self.assertFalse(res["executionCompleted"])
        self.assertEqual(res["summary"]["videoStatsStatus"], "failed")
        self.assertEqual(res["summary"]["estimatedVideoStatsQuotaUsed"], 1)
        self.assertEqual(res["summary"]["estimatedQuotaUsed"], 101)
        self.assertEqual(res["videos"][0]["commentStatus"], "skipped_quota_exceeded")
        self.assertIsNone(res["videos"][0]["totalVideoComments"])

    def test_cli_text_and_json_display_total_video_comments(self) -> None:
        def fake_api(endpoint, params, api_key):
            if endpoint == ys.SEARCH_ENDPOINT:
                return {"items": [_raw_video(V1, "Talk"), _raw_video(V2, "Hidden Stats")]}
            return {"items": [{"id": V1, "statistics": {"commentCount": "1256"}}, {"id": V2, "statistics": {}}]}

        with patch.object(cli, "load_api_key", return_value=FAKE_KEY), patch.object(
            ys, "_api_get_json", side_effect=fake_api
        ), patch.object(
            pl, "fetch_video_comments", side_effect=lambda api_key, video_id, **k: _ok_comments(video_id, 2)
        ):
            buf_t = io.StringIO()
            with contextlib.redirect_stdout(buf_t):
                rc_t = cli.main(["--keyword", "test", "--max-videos", "2"])
            out_t = buf_t.getvalue()
            self.assertEqual(rc_t, 0)
            self.assertIn("Video Stats (videos.list): ok (Est. Quota: 1 unit(s), Requests: 1)", out_t)
            self.assertIn("Fetched Comments     : 2", out_t)
            self.assertIn("Total Video Comments : 1,256 (YouTube videos.list statistics)", out_t)
            self.assertIn("Total Video Comments : Unavailable (null)", out_t)
            self.assertNotIn(FAKE_KEY, out_t)

            buf_j = io.StringIO()
            with contextlib.redirect_stdout(buf_j):
                rc_j = cli.main(["--keyword", "test", "--max-videos", "2", "--json"])
            parsed = json.loads(buf_j.getvalue())
            self.assertEqual(rc_j, 0)
            self.assertEqual(parsed["videos"][0]["totalVideoComments"], 1256)
            self.assertIsNone(parsed["videos"][1]["totalVideoComments"])
            self.assertEqual(parsed["summary"]["estimatedVideoStatsQuotaUsed"], 1)
            self.assertNotIn(FAKE_KEY, buf_j.getvalue())


if __name__ == "__main__":
    unittest.main()
