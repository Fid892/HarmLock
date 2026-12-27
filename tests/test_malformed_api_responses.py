"""Offline automated regression tests for HarmLock F3 Phase 1D Step 2.

Tests robust handling of malformed nested YouTube Data API v3 responses
across video search, channel resolution, comment fetching, pipeline, and CLI.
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

FAKE_KEY = "FAKE_MALFORMED_TEST_KEY"
VID = "OE1aiGDYRLE"
CID = "UC" + "d" * 22
ML_TEXT = "ഇത് വളരെ മോശം f*** behavior! enthada scene 😡🔥  id**t"


def _valid_raw_video(video_id: str = VID) -> dict:
    return {
        "id": {"videoId": video_id},
        "snippet": {
            "title": "Valid Video",
            "description": "Valid description",
            "channelId": CID,
            "channelTitle": "Valid Channel",
            "publishedAt": "2026-12-20T00:00:00Z",
            "thumbnails": {"medium": {"url": "https://img.example/m.jpg"}},
        },
    }


def _valid_comment_thread(
    comment_id: str = "cmt_001",
    video_id: str = VID,
    text: str = ML_TEXT,
) -> dict:
    return {
        "id": comment_id,
        "snippet": {
            "videoId": video_id,
            "totalReplyCount": 2,
            "topLevelComment": {
                "id": comment_id,
                "snippet": {
                    "videoId": video_id,
                    "authorDisplayName": "@viewer",
                    "authorChannelId": {"value": CID},
                    "textOriginal": text,
                    "publishedAt": "2026-12-21T00:00:00Z",
                    "updatedAt": "2026-12-21T00:05:00Z",
                    "likeCount": 4,
                },
            },
        },
    }


class TestMalformedApiResponses(unittest.TestCase):
    def test_null_missing_and_invalid_items_collections(self) -> None:
        bad_payloads = [
            ("missing items", {}),
            ("null items", {"items": None}),
            ("string items", {"items": "oops"}),
            ("dict items", {"items": {"a": 1}}),
            ("non-dict entry", {"items": [123]}),
        ]
        for label, payload in bad_payloads:
            with self.subTest(layer="search", label=label):
                with patch.object(ys, "_api_get_json", return_value=payload):
                    with self.assertRaises(YouTubeSearchError) as ctx:
                        ys.search_videos(FAKE_KEY, keyword="test")
                self.assertEqual(ctx.exception.reason, "invalidResponse")
                self.assertEqual(ctx.exception.stage, "video_search")
                self.assertEqual(ctx.exception.estimated_quota_attempted, 100)

            with self.subTest(layer="comments", label=label):
                with patch.object(yc, "_api_get_json", return_value=payload):
                    with self.assertRaises(YouTubeSearchError) as ctx:
                        yc.fetch_comments_page(FAKE_KEY, VID)
                self.assertEqual(ctx.exception.reason, "invalidResponse")
                self.assertEqual(ctx.exception.stage, "comment_fetch")
                self.assertEqual(ctx.exception.estimated_quota_attempted, 1)

    def test_malformed_nested_video_metadata(self) -> None:
        cases = [
            ("id is None", {"id": None, "snippet": {}}),
            ("id is string", {"id": "not-a-dict", "snippet": {}}),
            ("snippet is list", {"id": {"videoId": VID}, "snippet": []}),
            ("thumbnails is string", {"id": {"videoId": VID}, "snippet": {"thumbnails": "bad"}}),
            ("medium thumb is list", {"id": {"videoId": VID}, "snippet": {"thumbnails": {"medium": []}}}),
            ("title is int", {"id": {"videoId": VID}, "snippet": {"title": 123}}),
            ("description is dict", {"id": {"videoId": VID}, "snippet": {"description": {}}}),
            ("channelTitle is list", {"id": {"videoId": VID}, "snippet": {"channelTitle": ["x"]}}),
            ("publishedAt is int", {"id": {"videoId": VID}, "snippet": {"publishedAt": 2026}}),
        ]
        for label, item in cases:
            with self.subTest(label=label):
                with patch.object(ys, "_api_get_json", return_value={"items": [item]}):
                    with self.assertRaises(YouTubeSearchError) as ctx:
                        ys.search_videos(FAKE_KEY, keyword="test")
                self.assertEqual(ctx.exception.reason, "invalidResponse")
                self.assertEqual(ctx.exception.estimated_quota_attempted, 100)

    def test_missing_or_invalid_required_video_identifiers(self) -> None:
        cases = [
            ("missing videoId", {"id": {}, "snippet": {}}),
            ("null videoId", {"id": {"videoId": None}, "snippet": {}}),
            ("empty videoId", {"id": {"videoId": "   "}, "snippet": {}}),
            ("short videoId", {"id": {"videoId": "abc"}, "snippet": {}}),
            ("int videoId", {"id": {"videoId": 12345678901}, "snippet": {}}),
        ]
        for label, item in cases:
            with self.subTest(label=label):
                with patch.object(ys, "_api_get_json", return_value={"items": [item]}):
                    res = pl.run_detection_pipeline(FAKE_KEY, keyword="test")
                self.assertEqual(res["status"], "search_failed")
                self.assertEqual(res["error"]["category"], "malformed_response")
                self.assertEqual(res["summary"]["estimatedSearchQuotaUsed"], 100)
                self.assertEqual(res["summary"]["estimatedCommentPagesAttempted"], 0)
                self.assertFalse(res["executionCompleted"])
                self.assertFalse(res["allCommentsRetrieved"])

    def test_malformed_channel_metadata_for_name_and_handle(self) -> None:
        # Plain channel name lookup (100 units, video search never runs)
        bad_search_channels = [
            {"id": None, "snippet": {"channelTitle": "Test"}},
            {"id": {"channelId": "not_a_uc_id"}, "snippet": {"channelTitle": "Test"}},
            {"id": {"channelId": CID}, "snippet": "bad_snippet"},
            {"id": {"channelId": CID}, "snippet": {"channelTitle": 99}},
        ]
        for item in bad_search_channels:
            with patch.object(ys, "_api_get_json", return_value={"items": [item]}):
                res = pl.run_detection_pipeline(FAKE_KEY, channel_name="Test")
            self.assertEqual(res["status"], "search_failed")
            self.assertEqual(res["failureStage"], "channel_resolution")
            self.assertEqual(res["error"]["category"], "malformed_response")
            self.assertEqual(res["summary"]["estimatedSearchQuotaUsed"], 100)
            self.assertEqual(res["summary"]["estimatedQuotaUsed"], 100)

        # @handle lookup (1 unit, video search never runs)
        bad_handle_channels = [
            {"id": "bad", "snippet": {"title": "Test"}},
            {"id": CID, "snippet": {"customUrl": ["bad"]}},
        ]
        for item in bad_handle_channels:
            with patch.object(ys, "_api_get_json", return_value={"items": [item]}):
                res_h = pl.run_detection_pipeline(FAKE_KEY, channel_name="@Test")
            self.assertEqual(res_h["status"], "search_failed")
            self.assertEqual(res_h["failureStage"], "channel_resolution")
            self.assertEqual(res_h["error"]["category"], "malformed_response")
            self.assertEqual(res_h["summary"]["estimatedSearchQuotaUsed"], 1)
            self.assertEqual(res_h["summary"]["estimatedQuotaUsed"], 1)

    def test_missing_optional_fields_in_valid_items_handled_gracefully(self) -> None:
        minimal_video = {"id": {"videoId": VID}}
        with patch.object(ys, "_api_get_json", return_value={"items": [minimal_video]}):
            v_res = ys.search_videos(FAKE_KEY, keyword="test")
        v = v_res["videos"][0]
        self.assertEqual(v["videoId"], VID)
        self.assertEqual(v["title"], "Untitled")
        self.assertEqual(v["channelName"], "Unknown channel")
        self.assertEqual(v["description"], "")
        self.assertEqual(v["thumbnailUrl"], "")

        minimal_comment = {
            "snippet": {
                "topLevelComment": {
                    "id": "cmt_min",
                    "snippet": {"textOriginal": ML_TEXT},
                }
            }
        }
        with patch.object(yc, "_api_get_json", return_value={"items": [minimal_comment]}):
            c_res = yc.fetch_comments_page(FAKE_KEY, VID)
        c = c_res["comments"][0]
        self.assertEqual(c["commentId"], "cmt_min")
        self.assertEqual(c["videoId"], VID)
        self.assertEqual(c["authorName"], "Unknown author")
        self.assertEqual(c["authorChannelId"], "")
        self.assertEqual(c["commentText"], ML_TEXT)
        self.assertEqual(c["likeCount"], 0)
        self.assertEqual(c["replyCount"], 0)

    def test_malformed_comment_structures(self) -> None:
        bad_threads = [
            {},
            {"id": "c1", "snippet": "bad"},
            {"id": "c1", "snippet": {}},
            {"id": "c1", "snippet": {"topLevelComment": []}},
            {"id": "c1", "snippet": {"topLevelComment": {"id": "c1", "snippet": "bad"}}},
            {"snippet": {"topLevelComment": {"snippet": {"textOriginal": "hi"}}}},  # missing id
            {"snippet": {"topLevelComment": {"id": "c1", "snippet": {"videoId": "bad", "textOriginal": "hi"}}}},
            {"snippet": {"topLevelComment": {"id": "c1", "snippet": {"textOriginal": 123}}}},
            {"snippet": {"topLevelComment": {"id": "c1", "snippet": {"authorDisplayName": ["x"]}}}},
            {"snippet": {"topLevelComment": {"id": "c1", "snippet": {"authorChannelId": "bad"}}}},
        ]
        for thread in bad_threads:
            with self.subTest(thread=thread):
                with patch.object(yc, "_api_get_json", return_value={"items": [thread]}):
                    with self.assertRaises(YouTubeSearchError) as ctx:
                        yc.fetch_comments_page(FAKE_KEY, VID)
                self.assertEqual(ctx.exception.reason, "invalidResponse")
                self.assertEqual(ctx.exception.estimated_quota_attempted, 1)

    def test_invalid_pagination_metadata(self) -> None:
        bad_pages = [
            {"items": [], "pageInfo": "bad"},
            {"items": [], "pageInfo": {"totalResults": "abc"}},
            {"items": [], "pageInfo": {"totalResults": True}},
            {"items": [], "pageInfo": {"totalResults": -5}},
            {"items": [], "nextPageToken": 123},
            {"items": [], "nextPageToken": "tok with spaces"},
        ]
        for payload in bad_pages:
            with self.subTest(payload=payload):
                with patch.object(yc, "_api_get_json", return_value=payload):
                    with self.assertRaises(YouTubeSearchError) as ctx:
                        yc.fetch_comments_page(FAKE_KEY, VID)
                self.assertEqual(ctx.exception.reason, "invalidResponse")
                self.assertEqual(ctx.exception.estimated_quota_attempted, 1)

    def test_malformed_later_page_preserves_previous_comments_and_quota(self) -> None:
        def fake_api(endpoint, params, api_key):
            if params.get("pageToken") is None:
                return {
                    "items": [_valid_comment_thread("c1", VID, ML_TEXT)],
                    "pageInfo": {"totalResults": 1},
                    "nextPageToken": "tok2",
                }
            # Page 2 returns malformed items=null!
            return {"items": None, "pageInfo": {"totalResults": 0}}

        with patch.object(yc, "_api_get_json", side_effect=fake_api):
            c_res = yc.fetch_video_comments(FAKE_KEY, VID, max_results=1, max_pages=3)

        self.assertEqual(c_res["status"], "partial")
        self.assertTrue(c_res["partial"])
        self.assertFalse(c_res["isComplete"])
        self.assertEqual(c_res["pagesFetched"], 1)
        self.assertEqual(c_res["pagesAttempted"], 2)
        self.assertEqual(c_res["nextPageToken"], "tok2")
        self.assertEqual(c_res["comments"][0]["commentText"], ML_TEXT)
        self.assertEqual(c_res["error"]["reason"], "invalidResponse")

        # Pipeline keeps page 1 comments, counts exact 2 attempted comment units + 1 video stats unit.
        with patch.object(ys, "_api_get_json", return_value={"items": [_valid_raw_video(VID)]}), patch.object(
            yc, "_api_get_json", side_effect=fake_api
        ):
            p_res = pl.run_detection_pipeline(
                FAKE_KEY, keyword="test", max_videos=1, max_pages_per_video=3
            )
        self.assertEqual(p_res["status"], "partial")
        self.assertFalse(p_res["allCommentsRetrieved"])
        self.assertFalse(p_res["isComplete"])
        self.assertEqual(p_res["summary"]["totalCommentsFetched"], 1)
        self.assertEqual(p_res["summary"]["totalCommentPagesFetched"], 1)
        self.assertEqual(p_res["summary"]["estimatedCommentPagesAttempted"], 2)
        self.assertEqual(p_res["summary"]["estimatedQuotaUsed"], 103)
        self.assertEqual(p_res["videos"][0]["comments"][0]["commentText"], ML_TEXT)

    def test_malformed_first_comment_page_in_pipeline_and_cli(self) -> None:
        with patch.object(ys, "_api_get_json", return_value={"items": [_valid_raw_video(VID)]}), patch.object(
            yc, "_api_get_json", return_value={"items": "broken"}
        ):
            res = pl.run_detection_pipeline(FAKE_KEY, keyword="test", max_videos=1)

        self.assertEqual(res["status"], "partial")
        self.assertFalse(res["allCommentsRetrieved"])
        self.assertEqual(res["videos"][0]["commentStatus"], "failed")
        self.assertEqual(res["videos"][0]["error"]["reason"], "invalidResponse")
        self.assertEqual(res["summary"]["estimatedCommentPagesAttempted"], 1)
        self.assertEqual(res["summary"]["estimatedQuotaUsed"], 102)
        self.assertNotIn(FAKE_KEY, json.dumps(res))

        buf = io.StringIO()
        with patch.object(cli, "load_api_key", return_value=FAKE_KEY), patch.object(
            ys, "_api_get_json", return_value={"items": None}
        ), contextlib.redirect_stdout(buf):
            rc = cli.main(["--keyword", "test", "--json"])
        parsed = json.loads(buf.getvalue())
        self.assertEqual(rc, 1)
        self.assertEqual(parsed["status"], "search_failed")
        self.assertEqual(parsed["error"]["category"], "malformed_response")
        self.assertNotIn(FAKE_KEY, buf.getvalue())

    def test_genuine_empty_responses_remain_valid(self) -> None:
        with patch.object(ys, "_api_get_json", return_value={"items": []}):
            s_res = ys.search_videos(FAKE_KEY, keyword="nothing")
        self.assertEqual(s_res["status"], "ok")
        self.assertEqual(s_res["videos"], [])

        with patch.object(
            yc, "_api_get_json", return_value={"items": [], "pageInfo": {"totalResults": 0}}
        ):
            c_res = yc.fetch_video_comments(FAKE_KEY, VID)
        self.assertEqual(c_res["status"], "ok")
        self.assertEqual(c_res["fetchedCount"], 0)
        self.assertTrue(c_res["isComplete"])


if __name__ == "__main__":
    unittest.main()
