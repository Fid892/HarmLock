"""Offline automated regression tests for HarmLock F3 Step 5 comment completeness.

Tests accurate completeness reporting across youtube_comment_service.py,
youtube_detection_pipeline.py, and test_youtube_detection_pipeline.py.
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
from youtube_search_service import YouTubeSearchError

FAKE_KEY = "FAKE_COMPLETENESS_KEY"
V1, V2, V3 = "vidCMP00001", "vidCMP00002", "vidCMP00003"
CID = "UC" + "f" * 22
ML_TEXT = "ഇത് വളരെ മോശം f*** behavior! 😡🔥"


def _video(video_id: str, title: str = "Video") -> dict:
    return {
        "videoId": video_id,
        "title": title,
        "description": "",
        "channelId": CID,
        "channelName": "Test Channel",
        "publishedAt": "2026-12-20T00:00:00Z",
        "youtubeUrl": f"https://www.youtube.com/watch?v={video_id}",
        "thumbnailUrl": "",
    }


def _thread(cid: str, video_id: str = V1, text: str = ML_TEXT, replies: int = 3) -> dict:
    return {
        "id": cid,
        "snippet": {
            "videoId": video_id,
            "totalReplyCount": replies,
            "topLevelComment": {
                "id": cid,
                "snippet": {
                    "videoId": video_id,
                    "authorDisplayName": "@viewer",
                    "authorChannelId": {"value": CID},
                    "textOriginal": text,
                    "publishedAt": "2026-12-21T00:00:00Z",
                    "updatedAt": "2026-12-21T00:00:00Z",
                    "likeCount": 2,
                },
            },
        },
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


def _comment_dict(cid: str, video_id: str = V1, text: str = ML_TEXT, replies: int = 2) -> dict:
    return {
        "videoId": video_id,
        "commentId": cid,
        "authorName": "@viewer",
        "authorChannelId": CID,
        "commentText": text,
        "publishedAt": "2026-12-21T00:00:00Z",
        "updatedAt": "2026-12-21T00:00:00Z",
        "likeCount": 2,
        "replyCount": replies,
        "youtubeCommentUrl": f"https://www.youtube.com/watch?v={video_id}&lc={cid}",
    }


class TestCommentCompleteness(unittest.TestCase):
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

    def test_complete_top_level_retrieval_distinguishes_replies_not_fetched(self) -> None:
        with patch.object(
            yc, "_api_get_json", return_value={"items": [_thread("c1", V1, ML_TEXT, replies=5)]}
        ):
            c_res = yc.fetch_video_comments(FAKE_KEY, V1)

        self.assertEqual(c_res["retrievalScope"], "top_level_comments")
        self.assertTrue(c_res["startedFromBeginning"])
        self.assertTrue(c_res["allTopLevelCommentsRetrieved"])
        self.assertFalse(c_res["repliesRetrieved"])
        self.assertTrue(c_res["isComplete"])
        self.assertFalse(c_res["hasMore"])
        self.assertEqual(c_res["comments"][0]["replyCount"], 5)
        self.assertEqual(c_res["comments"][0]["commentText"], ML_TEXT)

        with patch.object(pl, "search_videos", return_value=_search_ok([_video(V1)])), patch.object(
            pl, "fetch_video_comments", return_value=c_res
        ):
            p_res = pl.run_detection_pipeline(FAKE_KEY, keyword="test", max_videos=1)

        self.assertEqual(p_res["status"], "ok")
        self.assertEqual(p_res["retrievalScope"], "top_level_comments")
        self.assertTrue(p_res["allTopLevelCommentsRetrieved"])
        self.assertFalse(p_res["repliesRetrieved"])
        self.assertTrue(p_res["allCommentsRetrieved"])  # legacy top-level alias
        self.assertTrue(p_res["videos"][0]["startedFromBeginning"])
        self.assertTrue(p_res["videos"][0]["allTopLevelCommentsRetrieved"])
        self.assertFalse(p_res["videos"][0]["repliesRetrieved"])
        self.assertEqual(p_res["videos"][0]["commentStatus"], "ok")

    def test_genuine_empty_result_vs_incomplete_zero_comment_result(self) -> None:
        # Genuine complete empty result
        with patch.object(
            yc, "_api_get_json", return_value={"items": [], "pageInfo": {"totalResults": 0}}
        ):
            empty_ok = yc.fetch_video_comments(FAKE_KEY, V1)
        self.assertTrue(empty_ok["allTopLevelCommentsRetrieved"])
        self.assertEqual(empty_ok["message"], "No public top-level comments found on this video.")

        # Incomplete empty result (more pages remain)
        with patch.object(
            yc,
            "_api_get_json",
            return_value={"items": [], "pageInfo": {"totalResults": 0}, "nextPageToken": "tok2"},
        ):
            empty_more = yc.fetch_video_comments(FAKE_KEY, V1)
        self.assertFalse(empty_more["allTopLevelCommentsRetrieved"])
        self.assertTrue(empty_more["hasMore"])
        self.assertIn("requested pages", empty_more["message"])

        with patch.object(
            pl, "search_videos", return_value=_search_ok([_video(V1), _video(V2)])
        ), patch.object(
            pl,
            "fetch_video_comments",
            side_effect=lambda api_key, video_id, **k: empty_ok if video_id == V1 else empty_more,
        ):
            p_res = pl.run_detection_pipeline(FAKE_KEY, keyword="test", max_videos=2)

        self.assertEqual(p_res["videos"][0]["commentStatus"], "empty")
        self.assertEqual(p_res["videos"][1]["commentStatus"], "empty_incomplete")
        self.assertEqual(p_res["summary"]["videosEmptyComments"], 1)
        self.assertEqual(p_res["summary"]["videosEmptyIncomplete"], 1)
        self.assertFalse(p_res["allTopLevelCommentsRetrieved"])
        self.assertTrue(p_res["truncated"])

    def test_started_from_beginning_forwarded_without_inventing_missing_value(self) -> None:
        resumed_payload = {
            "status": "ok",
            "videoId": V1,
            "comments": [_comment_dict("c1", V1)],
            "fetchedCount": 1,
            "pageTotalResults": 1,
            "duplicatesSkipped": 0,
            "pagesFetched": 1,
            "pagesAttempted": 1,
            "nextPageToken": None,
            "hasMore": False,
            "partial": False,
            "isComplete": False,
            "allTopLevelCommentsRetrieved": False,
            "startedFromBeginning": False,
            "repliesRetrieved": False,
            "repeatedPageTokenDetected": False,
            "error": None,
            "message": "",
        }
        legacy_payload = {
            k: v for k, v in resumed_payload.items() if k != "startedFromBeginning"
        }
        legacy_payload["isComplete"] = True
        legacy_payload["allTopLevelCommentsRetrieved"] = True

        with patch.object(
            pl, "search_videos", return_value=_search_ok([_video(V1), _video(V2)])
        ), patch.object(
            pl,
            "fetch_video_comments",
            side_effect=lambda api_key, video_id, **k: resumed_payload if video_id == V1 else legacy_payload,
        ):
            p_res = pl.run_detection_pipeline(FAKE_KEY, keyword="test", max_videos=2)

        self.assertIs(p_res["videos"][0]["startedFromBeginning"], False)
        self.assertFalse(p_res["videos"][0]["allTopLevelCommentsRetrieved"])
        # Legacy payload omitted startedFromBeginning -> MUST remain None (never invented).
        self.assertIsNone(p_res["videos"][1]["startedFromBeginning"])
        self.assertTrue(p_res["videos"][1]["allTopLevelCommentsRetrieved"])

    def test_resumed_pagination_never_claims_all_top_level_retrieved(self) -> None:
        with patch.object(
            yc, "_api_get_json", return_value={"items": [_thread("c2", V1)], "nextPageToken": None}
        ):
            c_res = yc.fetch_video_comments(FAKE_KEY, V1, page_token="tok_resume")

        self.assertFalse(c_res["startedFromBeginning"])
        self.assertFalse(c_res["hasMore"])
        self.assertFalse(c_res["allTopLevelCommentsRetrieved"])
        self.assertFalse(c_res["isComplete"])
        self.assertFalse(c_res["repliesRetrieved"])

    def test_repeated_pagination_token_sets_has_more_unknown_and_incomplete(self) -> None:
        def fake_repeat(endpoint, params, api_key):
            return {"items": [_thread("c1", V1)], "nextPageToken": "LOOP_TOK"}

        with patch.object(yc, "_api_get_json", side_effect=fake_repeat):
            c_res = yc.fetch_video_comments(FAKE_KEY, V1, max_results=1, max_pages=3)

        self.assertTrue(c_res["repeatedPageTokenDetected"])
        self.assertIsNone(c_res["hasMore"])
        self.assertFalse(c_res["allTopLevelCommentsRetrieved"])
        self.assertFalse(c_res["isComplete"])
        self.assertEqual(c_res["fetchedCount"], 1)

        with patch.object(pl, "search_videos", return_value=_search_ok([_video(V1)])), patch.object(
            pl, "fetch_video_comments", return_value=c_res
        ):
            p_res = pl.run_detection_pipeline(FAKE_KEY, keyword="loop", max_videos=1)

        self.assertIsNone(p_res["videos"][0]["hasMoreComments"])
        self.assertEqual(p_res["summary"]["videosUnknownAvailability"], 1)
        self.assertTrue(p_res["truncated"])
        self.assertFalse(p_res["allTopLevelCommentsRetrieved"])

    def test_comments_disabled_unavailable_failed_and_skipped_have_unknown_availability(self) -> None:
        def fake_comments(api_key, video_id, **kw):
            if video_id == V1:
                return {
                    "status": "comments_disabled",
                    "videoId": V1,
                    "comments": [],
                    "pagesFetched": 0,
                    "pagesAttempted": 1,
                    "hasMore": None,
                    "startedFromBeginning": True,
                    "message": "Comments are disabled.",
                }
            if video_id == V2:
                return {
                    "status": "video_not_found",
                    "videoId": V2,
                    "comments": [],
                    "pagesFetched": 0,
                    "pagesAttempted": 1,
                    "hasMore": None,
                    "startedFromBeginning": True,
                    "message": "Video not found.",
                }
            raise YouTubeSearchError("Network error", reason="networkError")

        with patch.object(
            pl, "search_videos", return_value=_search_ok([_video(V1), _video(V2), _video(V3)])
        ), patch.object(pl, "fetch_video_comments", side_effect=fake_comments):
            res = pl.run_detection_pipeline(FAKE_KEY, keyword="mix", max_videos=3)

        self.assertEqual(res["status"], "partial")
        self.assertTrue(res["executionCompleted"])
        self.assertFalse(res["allTopLevelCommentsRetrieved"])
        self.assertEqual(res["summary"]["videosCommentsDisabled"], 1)
        self.assertEqual(res["summary"]["videosUnavailable"], 1)
        self.assertEqual(res["summary"]["videosFailed"], 1)
        self.assertEqual(res["summary"]["videosUnknownAvailability"], 3)
        for v in res["videos"]:
            self.assertIsNone(v["hasMoreComments"])
            self.assertFalse(v["isComplete"])

    def test_limited_by_budget_vs_independent_comment_limit(self) -> None:
        # Case A: Local total-page budget cuts V1 from 2 pages -> 1 page with only 4/10 comments => limitedByBudget=True!
        def fake_budget_cut(api_key, video_id, max_pages, **kw):
            self.assertEqual(max_pages, 1)
            return {
                "status": "ok",
                "videoId": video_id,
                "comments": [_comment_dict(f"c{i}", video_id) for i in range(4)],
                "fetchedCount": 4,
                "pageTotalResults": 4,
                "duplicatesSkipped": 0,
                "pagesFetched": 1,
                "pagesAttempted": 1,
                "nextPageToken": "tok_more",
                "hasMore": True,
                "startedFromBeginning": True,
                "allTopLevelCommentsRetrieved": False,
                "repliesRetrieved": False,
                "partial": False,
                "isComplete": False,
                "repeatedPageTokenDetected": False,
                "error": None,
                "message": "",
            }

        with patch.object(pl, "search_videos", return_value=_search_ok([_video(V1)])), patch.object(
            pl, "fetch_video_comments", side_effect=fake_budget_cut
        ):
            res_budget = pl.run_detection_pipeline(
                FAKE_KEY,
                keyword="b",
                max_videos=1,
                max_pages_per_video=2,
                max_comments_per_video=10,
                max_total_comment_pages=1,
            )

        # Intentional local budget cap: status="ok", executionCompleted=True, partial=False, truncated=True!
        self.assertEqual(res_budget["status"], "ok")
        self.assertTrue(res_budget["executionCompleted"])
        self.assertFalse(res_budget["partial"])
        self.assertTrue(res_budget["truncated"])
        self.assertFalse(res_budget["allTopLevelCommentsRetrieved"])
        self.assertTrue(res_budget["videos"][0]["limitedByBudget"])
        self.assertEqual(res_budget["summary"]["videosLimitedByBudget"], 1)
        self.assertTrue(res_budget["summary"]["workSkippedDueToBudget"])

        # Case B: Comment service already hit max_comments_per_video=4 independently => limitedByBudget=False!
        # Even if cross-video dedup leaves fewer unique comments!
        def fake_comment_cap(api_key, video_id, max_pages, **kw):
            return {
                "status": "ok",
                "videoId": video_id,
                "comments": [_comment_dict(f"shared_{i}", video_id) for i in range(4)],
                "fetchedCount": 4,
                "pageTotalResults": 4,
                "duplicatesSkipped": 0,
                "pagesFetched": 1,
                "pagesAttempted": 1,
                "nextPageToken": "tok_more",
                "hasMore": True,
                "startedFromBeginning": True,
                "allTopLevelCommentsRetrieved": False,
                "repliesRetrieved": False,
                "partial": False,
                "isComplete": False,
                "repeatedPageTokenDetected": False,
                "error": None,
                "message": "",
            }

        with patch.object(pl, "search_videos", return_value=_search_ok([_video(V1)])), patch.object(
            pl, "fetch_video_comments", side_effect=fake_comment_cap
        ):
            res_cap = pl.run_detection_pipeline(
                FAKE_KEY,
                keyword="c",
                max_videos=1,
                max_pages_per_video=2,
                max_comments_per_video=4,
                max_total_comment_pages=1,
            )

        self.assertFalse(res_cap["videos"][0]["limitedByBudget"])
        self.assertEqual(res_cap["summary"]["videosLimitedByBudget"], 0)
        self.assertFalse(res_cap["summary"]["workSkippedDueToBudget"])
        self.assertTrue(res_cap["truncated"])
        self.assertFalse(res_cap["allTopLevelCommentsRetrieved"])

    def test_exact_budget_consumption_without_truncation(self) -> None:
        with patch.object(
            pl, "search_videos", return_value=_search_ok([_video(V1), _video(V2)])
        ), patch.object(
            yc, "_api_get_json", side_effect=lambda ep, params, k: {"items": [_thread(f"c_{params['videoId']}", params["videoId"])]}
        ):
            res = pl.run_detection_pipeline(
                FAKE_KEY,
                keyword="exact",
                max_videos=2,
                max_total_comment_pages=2,
                max_estimated_quota_units=103,
            )

        self.assertEqual(res["status"], "ok")
        self.assertTrue(res["executionCompleted"])
        self.assertTrue(res["allTopLevelCommentsRetrieved"])
        self.assertFalse(res["repliesRetrieved"])
        self.assertFalse(res["truncated"])
        self.assertFalse(res["partial"])
        self.assertTrue(res["summary"]["localQuotaBudgetConsumed"])
        self.assertTrue(res["summary"]["localPageBudgetConsumed"])
        self.assertFalse(res["summary"]["workSkippedDueToBudget"])

    def test_partial_results_following_api_error_preserve_earlier_comments(self) -> None:
        def fake_api(endpoint, params, api_key):
            if params.get("pageToken") is None:
                return {"items": [_thread("c1", V1, ML_TEXT)], "nextPageToken": "tok2"}
            raise YouTubeSearchError("Server outage", status_code=503, reason="backendError")

        with patch.object(yc, "_api_get_json", side_effect=fake_api):
            c_res = yc.fetch_video_comments(FAKE_KEY, V1, max_results=1, max_pages=2)
        with patch.object(pl, "search_videos", return_value=_search_ok([_video(V1)])), patch.object(
            pl, "fetch_video_comments", return_value=c_res
        ):
            p_res = pl.run_detection_pipeline(FAKE_KEY, keyword="p", max_videos=1, max_pages_per_video=2)

        self.assertEqual(p_res["status"], "partial")
        self.assertTrue(p_res["partial"])
        self.assertFalse(p_res["allTopLevelCommentsRetrieved"])
        self.assertEqual(p_res["videos"][0]["comments"][0]["commentText"], ML_TEXT)
        self.assertEqual(p_res["videos"][0]["nextPageToken"], "tok2")

    def test_cli_text_and_json_output_reflect_completeness_accurately(self) -> None:
        with patch.object(cli, "load_api_key", return_value=FAKE_KEY), patch.object(
            pl, "search_videos", return_value=_search_ok([_video(V1)])
        ), patch.object(
            yc, "_api_get_json", return_value={"items": [_thread("c1", V1, ML_TEXT, replies=4)]}
        ):
            buf_t = io.StringIO()
            with contextlib.redirect_stdout(buf_t):
                rc_t = cli.main(["--keyword", "test", "--max-videos", "1"])
            out_t = buf_t.getvalue()
            self.assertEqual(rc_t, 0)
            self.assertIn("Retrieval Scope         : top_level_comments (replies NOT fetched)", out_t)
            self.assertIn("Top-Level Complete      : Yes (does NOT include replies)", out_t)
            self.assertIn("Replies Retrieved       : No", out_t)
            self.assertIn("Complete top-level comment retrieval (replies not fetched)", out_t)
            self.assertNotIn("All Comments Retrieved  : Yes", out_t)
            self.assertNotIn(FAKE_KEY, out_t)

            buf_j = io.StringIO()
            with contextlib.redirect_stdout(buf_j):
                rc_j = cli.main(["--keyword", "test", "--max-videos", "1", "--json"])
            parsed = json.loads(buf_j.getvalue())
            self.assertEqual(rc_j, 0)
            self.assertEqual(parsed["retrievalScope"], "top_level_comments")
            self.assertTrue(parsed["allTopLevelCommentsRetrieved"])
            self.assertFalse(parsed["repliesRetrieved"])
            self.assertTrue(parsed["videos"][0]["startedFromBeginning"])
            self.assertEqual(parsed["videos"][0]["comments"][0]["commentText"], ML_TEXT)
            self.assertNotIn(FAKE_KEY, buf_j.getvalue())


if __name__ == "__main__":
    unittest.main()
