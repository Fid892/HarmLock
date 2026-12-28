"""Offline automated regression tests for HarmLock F3 Phase 1B quota accounting.

Uses Python's built-in unittest module and mocked API responses only.
Makes zero live API calls and never reads .env.youtube.local.
"""

import contextlib
import io
import json
import unittest
from unittest.mock import patch

import test_youtube_detection_pipeline as cli
import youtube_comment_service as yc
import youtube_detection_pipeline as pl
from youtube_search_service import YouTubeSearchError

FAKE_KEY = "FAKE_QUOTA_TEST_KEY"
V1, V2, V3 = "vidQTA00001", "vidQTA00002", "vidQTA00003"


def _video(video_id: str, title: str = "Video") -> dict:
    return {
        "videoId": video_id,
        "title": title,
        "description": "",
        "channelId": "UC" + "a" * 22,
        "channelName": "Test Channel",
        "publishedAt": "2026-12-20T00:00:00Z",
        "youtubeUrl": f"https://www.youtube.com/watch?v={video_id}",
        "thumbnailUrl": "",
    }


def _comment(cid: str, video_id: str, text: str = "hello") -> dict:
    return {
        "videoId": video_id,
        "commentId": cid,
        "authorName": "@tester",
        "authorChannelId": "UCx",
        "commentText": text,
        "publishedAt": "2026-12-21T00:00:00Z",
        "updatedAt": "2026-12-21T00:00:00Z",
        "likeCount": 1,
        "replyCount": 0,
        "youtubeCommentUrl": f"https://www.youtube.com/watch?v={video_id}&lc={cid}",
    }


def _search_ok(videos: list[dict]) -> dict:
    return {
        "status": "ok",
        "query": {"combinedQuery": "test"},
        "selectedChannel": None,
        "channelOptions": [],
        "totalResults": len(videos),
        "videos": videos,
        "message": "",
    }


def _ok_comment_res(
    video_id: str,
    comments: list[dict],
    *,
    pages_fetched: int = 1,
    pages_attempted: int | None = 1,
    has_more: bool = False,
    next_token: str | None = None,
) -> dict:
    payload = {
        "status": "ok",
        "videoId": video_id,
        "comments": comments,
        "fetchedCount": len(comments),
        "pageTotalResults": len(comments),
        "duplicatesSkipped": 0,
        "pagesFetched": pages_fetched,
        "nextPageToken": next_token,
        "hasMore": has_more,
        "partial": False,
        "isComplete": not has_more,
        "repeatedPageTokenDetected": False,
        "error": None,
        "message": "" if comments else "No public top-level comments found on this video.",
    }
    if pages_attempted is not None:
        payload["pagesAttempted"] = pages_attempted
    return payload


class TestQuotaAccounting(unittest.TestCase):
    def setUp(self):
        def fake_statistics(api_key, video_ids):
            return {
                "counts": {
                    video_id: None
                    for video_id in video_ids
                },
                "requestsAttempted": 1,
            }

        stats_patch = patch.object(
            pl,
            "fetch_video_comment_counts",
            side_effect=fake_statistics,
        )
        stats_patch.start()
        self.addCleanup(stats_patch.stop)

    def test_exact_budget_consumption_is_complete_when_no_work_skipped(self) -> None:
        with patch.object(pl, "search_videos", return_value=_search_ok([_video(V1), _video(V2)])), patch.object(
            pl,
            "fetch_video_comments",
            side_effect=lambda api_key, video_id, **kw: _ok_comment_res(
                video_id, [_comment(f"c_{video_id}", video_id)]
            ),
        ):
            res = pl.run_detection_pipeline(
                FAKE_KEY,
                keyword="test",
                max_videos=2,
                max_estimated_quota_units=103,
            )

        s = res["summary"]
        self.assertEqual(res["status"], "ok")
        self.assertTrue(res["executionCompleted"])
        self.assertTrue(res["allCommentsRetrieved"])
        self.assertTrue(res["isComplete"])
        self.assertFalse(res["truncated"])
        self.assertEqual(s["estimatedSearchQuotaUsed"], 100)
        self.assertEqual(s["estimatedVideoStatsQuotaUsed"], 1)
        self.assertEqual(s["estimatedCommentPagesAttempted"], 2)
        self.assertEqual(s["estimatedQuotaUsed"], 103)
        self.assertEqual(s["remainingEstimatedQuotaUnits"], 0)
        self.assertTrue(s["localQuotaBudgetConsumed"])
        self.assertFalse(s["workSkippedDueToBudget"])
        self.assertFalse(s["quotaBudgetReached"])
        self.assertFalse(s["quotaExhausted"])
        self.assertFalse(s["rateLimited"])
        self.assertEqual(s["videosSkippedBudget"], 0)
        self.assertEqual(s["quotaAccountingMode"], "conservative_estimate")

    def test_insufficient_remaining_budget_skips_extra_video(self) -> None:
        with patch.object(
            pl, "search_videos", return_value=_search_ok([_video(V1), _video(V2), _video(V3)])
        ), patch.object(
            pl,
            "fetch_video_comments",
            side_effect=lambda api_key, video_id, **kw: _ok_comment_res(
                video_id, [_comment(f"c_{video_id}", video_id)]
            ),
        ):
            res = pl.run_detection_pipeline(
                FAKE_KEY,
                keyword="test",
                max_videos=3,
                max_estimated_quota_units=103,
            )

        s = res["summary"]
        self.assertEqual(res["status"], "partial")
        self.assertTrue(res["executionCompleted"])
        self.assertFalse(res["allCommentsRetrieved"])
        self.assertFalse(res["isComplete"])
        self.assertTrue(res["truncated"])
        self.assertTrue(s["localQuotaBudgetConsumed"])
        self.assertTrue(s["workSkippedDueToBudget"])
        self.assertTrue(s["quotaBudgetReached"])
        self.assertFalse(s["quotaExhausted"])
        self.assertFalse(s["rateLimited"])
        self.assertEqual(s["videosProcessed"], 2)
        self.assertEqual(s["videosSkippedBudget"], 1)
        self.assertEqual(s["estimatedQuotaUsed"], 103)
        self.assertEqual(s["remainingEstimatedQuotaUnits"], 0)

    def test_failed_first_comment_request_counts_one_attempt_and_continues(self) -> None:
        def fake_comments(api_key, video_id, **kw):
            if video_id == V1:
                raise YouTubeSearchError("Network error", status_code=None, reason="networkError")
            return _ok_comment_res(video_id, [_comment("c2", V2)])

        with patch.object(pl, "search_videos", return_value=_search_ok([_video(V1), _video(V2)])), patch.object(
            pl, "fetch_video_comments", side_effect=fake_comments
        ):
            res = pl.run_detection_pipeline(FAKE_KEY, keyword="test", max_videos=2)

        s = res["summary"]
        self.assertEqual(res["status"], "partial")
        self.assertTrue(res["executionCompleted"])
        self.assertFalse(res["allCommentsRetrieved"])
        self.assertEqual(res["videos"][0]["commentStatus"], "failed")
        self.assertEqual(res["videos"][0]["pagesFetched"], 0)
        self.assertEqual(res["videos"][0]["estimatedCommentPagesAttempted"], 1)
        self.assertEqual(res["videos"][1]["fetchedCommentCount"], 1)
        self.assertEqual(s["totalCommentPagesFetched"], 1)
        self.assertEqual(s["estimatedCommentPagesAttempted"], 2)
        self.assertEqual(s["estimatedQuotaUsed"], 103)

    def test_failure_after_successful_pagination_tracks_exact_pages_attempted(self) -> None:
        def fake_page(api_key, video_id, max_results, order, page_token):
            if page_token is None:
                return {
                    "status": "ok",
                    "videoId": video_id,
                    "comments": [_comment("c1", video_id, "മലയാളം f*** ok")],
                    "fetchedCount": 1,
                    "pageTotalResults": 1,
                    "nextPageToken": "tok2",
                    "hasMore": True,
                    "pagesFetched": 1,
                    "pagesAttempted": 1,
                    "message": "",
                }
            raise YouTubeSearchError("Temporary outage", status_code=503, reason="backendError")

        with patch.object(yc, "fetch_comments_page", side_effect=fake_page):
            c_res = yc.fetch_video_comments(FAKE_KEY, V1, max_results=1, max_pages=3)

        self.assertEqual(c_res["status"], "partial")
        self.assertEqual(c_res["pagesFetched"], 1)
        self.assertEqual(c_res["pagesAttempted"], 2)
        self.assertEqual(c_res["fetchedCount"], 1)
        self.assertEqual(c_res["nextPageToken"], "tok2")

        with patch.object(pl, "search_videos", return_value=_search_ok([_video(V1)])), patch.object(
            pl, "fetch_video_comments", return_value=c_res
        ):
            p_res = pl.run_detection_pipeline(
                FAKE_KEY,
                keyword="test",
                max_videos=1,
                max_pages_per_video=3,
                max_estimated_quota_units=110,
            )

        s = p_res["summary"]
        self.assertEqual(p_res["status"], "partial")
        self.assertFalse(p_res["allCommentsRetrieved"])
        self.assertEqual(s["totalCommentPagesFetched"], 1)
        self.assertEqual(s["estimatedCommentPagesAttempted"], 2)
        self.assertEqual(s["estimatedQuotaUsed"], 103)
        self.assertEqual(s["remainingEstimatedQuotaUnits"], 7)
        self.assertEqual(p_res["videos"][0]["comments"][0]["commentText"], "മലയാളം f*** ok")

    def test_quota_exhaustion_stops_immediately_and_is_distinct_from_rate_limit(self) -> None:
        calls = []

        def fake_comments(api_key, video_id, **kw):
            calls.append(video_id)
            if video_id == V1:
                return _ok_comment_res(video_id, [_comment("c1", V1)])
            return {
                "status": "partial",
                "videoId": V2,
                "comments": [_comment("c2", V2)],
                "pagesFetched": 1,
                "pagesAttempted": 2,
                "duplicatesSkipped": 0,
                "nextPageToken": "tok_retry",
                "hasMore": True,
                "partial": True,
                "isComplete": False,
                "repeatedPageTokenDetected": False,
                "error": {"statusCode": 403, "reason": "dailyLimitExceeded", "message": "Daily limit"},
                "message": "Partial due to daily quota limit.",
            }

        with patch.object(
            pl, "search_videos", return_value=_search_ok([_video(V1), _video(V2), _video(V3)])
        ), patch.object(pl, "fetch_video_comments", side_effect=fake_comments):
            res = pl.run_detection_pipeline(FAKE_KEY, keyword="q", max_videos=3, max_pages_per_video=2)

        self.assertEqual(calls, [V1, V2])
        self.assertEqual(res["status"], "quota_exceeded")
        self.assertFalse(res["executionCompleted"])
        self.assertFalse(res["allCommentsRetrieved"])
        self.assertTrue(res["summary"]["quotaExhausted"])
        self.assertFalse(res["summary"]["rateLimited"])
        self.assertFalse(res["summary"]["workSkippedDueToBudget"])
        self.assertEqual(res["summary"]["videosSkippedQuota"], 1)
        self.assertEqual(res["summary"]["videosSkippedRateLimit"], 0)
        self.assertEqual(res["summary"]["totalCommentsFetched"], 2)
        self.assertEqual(res["summary"]["estimatedCommentPagesAttempted"], 3)
        self.assertEqual(res["summary"]["estimatedQuotaUsed"], 104)
        self.assertEqual(res["videos"][2]["commentStatus"], "skipped_quota_exceeded")

    def test_temporary_rate_limiting_stops_without_marking_daily_quota_exhausted(self) -> None:
        calls = []

        def fake_comments(api_key, video_id, **kw):
            calls.append(video_id)
            if video_id == V1:
                return _ok_comment_res(video_id, [_comment("c1", V1)])
            raise YouTubeSearchError("Rate limit", status_code=403, reason="userRateLimitExceeded")

        with patch.object(
            pl, "search_videos", return_value=_search_ok([_video(V1), _video(V2), _video(V3)])
        ), patch.object(pl, "fetch_video_comments", side_effect=fake_comments):
            res = pl.run_detection_pipeline(FAKE_KEY, keyword="rl", max_videos=3)

        self.assertEqual(calls, [V1, V2])
        self.assertEqual(res["status"], "rate_limited")
        self.assertFalse(res["executionCompleted"])
        self.assertFalse(res["allCommentsRetrieved"])
        self.assertTrue(res["partial"])
        self.assertTrue(res["truncated"])
        self.assertTrue(res["summary"]["rateLimited"])
        self.assertFalse(res["summary"]["quotaExhausted"])
        self.assertEqual(res["summary"]["videosSkippedRateLimit"], 1)
        self.assertEqual(res["summary"]["videosSkippedQuota"], 0)
        self.assertEqual(res["summary"]["totalCommentsFetched"], 1)
        self.assertEqual(res["summary"]["estimatedCommentPagesAttempted"], 2)
        self.assertEqual(res["summary"]["estimatedQuotaUsed"], 103)
        self.assertEqual(res["videos"][2]["commentStatus"], "skipped_rate_limited")

        buf = io.StringIO()
        with patch.object(cli, "load_api_key", return_value=FAKE_KEY), patch.object(
            cli, "run_detection_pipeline", return_value=res
        ), contextlib.redirect_stdout(buf):
            rc = cli.main(["--keyword", "rl"])
        self.assertEqual(rc, 1)
        self.assertIn("Rate Limited", buf.getvalue())
        self.assertNotIn(FAKE_KEY, buf.getvalue())

    def test_multiple_videos_with_partial_and_disabled_results(self) -> None:
        def fake_comments(api_key, video_id, **kw):
            if video_id == V1:
                return _ok_comment_res(video_id, [_comment("c1", V1)], pages_fetched=1, pages_attempted=1)
            if video_id == V2:
                return {
                    "status": "partial",
                    "videoId": V2,
                    "comments": [_comment("c2", V2)],
                    "pagesFetched": 1,
                    "pagesAttempted": 2,
                    "duplicatesSkipped": 0,
                    "nextPageToken": "tok_v2",
                    "hasMore": True,
                    "partial": True,
                    "isComplete": False,
                    "repeatedPageTokenDetected": False,
                    "error": {"statusCode": 500, "reason": "backendError", "message": "Server error"},
                    "message": "Partial",
                }
            return {
                "status": "comments_disabled",
                "videoId": V3,
                "comments": [],
                "pagesFetched": 0,
                "pagesAttempted": 1,
                "message": "Disabled",
            }

        with patch.object(
            pl, "search_videos", return_value=_search_ok([_video(V1), _video(V2), _video(V3)])
        ), patch.object(pl, "fetch_video_comments", side_effect=fake_comments):
            res = pl.run_detection_pipeline(
                FAKE_KEY,
                keyword="mix",
                max_videos=3,
                max_pages_per_video=2,
                max_total_comment_pages=5,
            )

        s = res["summary"]
        self.assertEqual(res["status"], "partial")
        self.assertTrue(res["executionCompleted"])
        self.assertFalse(res["allCommentsRetrieved"])
        self.assertEqual(s["totalCommentsFetched"], 2)
        self.assertEqual(s["totalCommentPagesFetched"], 2)
        self.assertEqual(s["estimatedCommentPagesAttempted"], 4)  # 1 + 2 + 1
        self.assertEqual(s["estimatedQuotaUsed"], 105)
        self.assertEqual(s["remainingCommentPages"], 1)
        self.assertEqual(res["videos"][0]["totalVideoComments"], None)

    def test_prevents_quota_budget_overrun_by_capping_max_pages(self) -> None:
        observed_max_pages = []

        def fake_comments(api_key, video_id, max_pages, **kw):
            observed_max_pages.append(max_pages)
            return _ok_comment_res(
                video_id,
                [_comment(f"c_{video_id}", video_id)],
                pages_fetched=max_pages,
                pages_attempted=max_pages,
                has_more=True,
                next_token="more",
            )

        with patch.object(pl, "search_videos", return_value=_search_ok([_video(V1), _video(V2)])), patch.object(
            pl, "fetch_video_comments", side_effect=fake_comments
        ):
            res = pl.run_detection_pipeline(
                FAKE_KEY,
                keyword="cap",
                max_videos=2,
                max_pages_per_video=4,
                max_total_comment_pages=10,
                max_estimated_quota_units=103,
            )

        # Only 2 comment units remained after search(100) + videos.list(1), so V1 gets max_pages=2 and V2 is skipped.
        self.assertEqual(observed_max_pages, [2])
        self.assertEqual(res["summary"]["estimatedQuotaUsed"], 103)
        self.assertLessEqual(res["summary"]["estimatedQuotaUsed"], res["summary"]["estimatedQuotaBudget"])
        self.assertEqual(res["summary"]["videosSkippedBudget"], 1)
        self.assertTrue(res["summary"]["workSkippedDueToBudget"])

    def test_no_double_counting_including_legacy_payload_without_pages_attempted(self) -> None:
        def fake_comments(api_key, video_id, **kw):
            if video_id == V1:
                return _ok_comment_res(
                    video_id, [_comment("c1", V1)], pages_fetched=2, pages_attempted=2
                )
            if video_id == V2:
                # Legacy payload omitting pagesAttempted -> fallback must not double count.
                return _ok_comment_res(
                    video_id, [_comment("c2", V2)], pages_fetched=1, pages_attempted=None
                )
            return {
                "status": "video_not_found",
                "videoId": V3,
                "comments": [],
                "pagesFetched": 0,
                "pagesAttempted": 1,
                "message": "Not found",
            }

        with patch.object(
            pl, "search_videos", return_value=_search_ok([_video(V1), _video(V2), _video(V3)])
        ), patch.object(pl, "fetch_video_comments", side_effect=fake_comments):
            res = pl.run_detection_pipeline(
                FAKE_KEY,
                keyword="nodup",
                max_videos=3,
                max_pages_per_video=2,
                max_total_comment_pages=5,
            )

        s = res["summary"]
        per_video_sum = sum(v["estimatedCommentPagesAttempted"] for v in res["videos"])
        self.assertEqual(per_video_sum, 4)  # 2 + 1 + 1
        self.assertEqual(s["estimatedCommentPagesAttempted"], per_video_sum)
        self.assertEqual(
            s["estimatedQuotaUsed"],
            s["estimatedSearchQuotaUsed"] + s["estimatedVideoStatsQuotaUsed"] + per_video_sum,
        )
        self.assertEqual(s["estimatedQuotaUsed"], 105)
        self.assertFalse(res["allCommentsRetrieved"])
        self.assertEqual(json.loads(json.dumps(res))["summary"]["estimatedQuotaUsed"], 105)


if __name__ == "__main__":
    unittest.main()
