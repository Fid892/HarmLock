"""Offline automated regression tests for HarmLock F3 Phase 1D Step 3.

Tests safe and reliable YouTube channel selection:
- Explicit channel ID verification via channels.list
- Exact @handle resolution without name-based fallback
- Mandatory user confirmation for plain channel name candidates
- Quota accounting, malformed responses, multilingual names, and CLI output

Uses mocked responses only; makes zero live API calls and never reads secrets.
"""

import contextlib
import io
import json
import unittest
from unittest.mock import patch

import test_youtube_detection_pipeline as cli
import youtube_detection_pipeline as pl
import youtube_search_service as ys
from youtube_search_service import YouTubeSearchError

FAKE_KEY = "FAKE_CHANNEL_TEST_KEY"
CID_1 = "UC" + "1" * 22
CID_2 = "UC" + "2" * 22
VID_1 = "vidCHN00001"


def _channel_list_item(
    channel_id: str,
    title: str = "Verified Channel",
    handle: str = "@verified",
    description: str = "Channel description",
    thumb: str = "https://img.example/ch.jpg",
) -> dict:
    snippet: dict = {"title": title, "description": description}
    if handle:
        snippet["customUrl"] = handle
    if thumb:
        snippet["thumbnails"] = {"medium": {"url": thumb}}
    return {"id": channel_id, "snippet": snippet}


def _channel_search_item(
    channel_id: str,
    title: str,
    description: str = "Candidate desc",
    thumb: str = "https://img.example/cand.jpg",
) -> dict:
    snippet: dict = {"channelTitle": title, "description": description}
    if thumb:
        snippet["thumbnails"] = {"default": {"url": thumb}}
    return {"id": {"channelId": channel_id}, "snippet": snippet}


def _video_item(video_id: str = VID_1, channel_id: str = CID_1, title: str = "Talk") -> dict:
    return {
        "id": {"videoId": video_id},
        "snippet": {
            "title": title,
            "description": "desc",
            "channelId": channel_id,
            "channelTitle": "Verified Channel",
            "publishedAt": "2026-12-20T00:00:00Z",
        },
    }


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


class TestSafeChannelSelection(unittest.TestCase):
    def test_existing_valid_channel_id_is_verified_before_search(self) -> None:
        calls = []

        def fake_api(endpoint, params, api_key):
            calls.append((endpoint, params))
            if endpoint == ys.CHANNELS_ENDPOINT:
                return {"items": [_channel_list_item(CID_1, title="Civic Voices")]}
            if endpoint == ys.VIDEOS_ENDPOINT:
                return {"items": [{
                    "id": VID_1,
                    "statistics": {"commentCount": "0"}
                }]}
            return {"items": [_video_item(VID_1, CID_1)]}

        with patch.object(ys, "_api_get_json", side_effect=fake_api), patch.object(
            pl, "fetch_video_comments", return_value=_ok_comments(VID_1)
        ):
            res = pl.run_detection_pipeline(FAKE_KEY, channel_name=CID_1, max_videos=1)

        self.assertEqual(
            [c[0] for c in calls],
            [ys.CHANNELS_ENDPOINT, ys.SEARCH_ENDPOINT, ys.VIDEOS_ENDPOINT],
        )
        self.assertEqual(calls[0][1]["id"], CID_1)
        self.assertEqual(calls[1][1]["channelId"], CID_1)
        self.assertEqual(res["status"], "ok")
        self.assertEqual(res["selectedChannel"]["channelId"], CID_1)
        self.assertEqual(res["selectedChannel"]["thumbnailUrl"], "https://img.example/ch.jpg")
        # 1 (channels.list) + 100 (search.list) + 1 (videos.list) + 1 (comment page) = 103
        self.assertEqual(res["summary"]["estimatedSearchQuotaUsed"], 101)
        self.assertEqual(res["summary"]["estimatedVideoStatsQuotaUsed"], 1)
        self.assertEqual(res["summary"]["estimatedCommentPagesAttempted"], 1)
        self.assertEqual(res["summary"]["estimatedQuotaUsed"], 103)

    def test_nonexistent_channel_id_returns_not_found_and_charges_one_unit(self) -> None:
        calls = []

        def fake_api(endpoint, params, api_key):
            calls.append(endpoint)
            return {"items": []}

        with patch.object(ys, "_api_get_json", side_effect=fake_api), patch.object(
            pl, "fetch_video_comments", side_effect=AssertionError("must not fetch comments")
        ):
            res = pl.run_detection_pipeline(FAKE_KEY, channel_name=CID_1)

        self.assertEqual(calls, [ys.CHANNELS_ENDPOINT])
        self.assertEqual(res["status"], "channel_not_found")
        self.assertFalse(res["requiresChannelConfirmation"])
        self.assertEqual(res["videos"], [])
        self.assertEqual(res["summary"]["estimatedSearchQuotaUsed"], 1)
        self.assertEqual(res["summary"]["estimatedQuotaUsed"], 1)

    def test_exact_handle_resolution_and_nonexistent_handle_no_name_fallback(self) -> None:
        calls = []

        def fake_found(endpoint, params, api_key):
            calls.append((endpoint, params))
            if endpoint == ys.CHANNELS_ENDPOINT:
                return {"items": [_channel_list_item(CID_1, title="TEDx", handle="@tedx")]}
            return {"items": [_video_item(VID_1, CID_1)]}

        with patch.object(ys, "_api_get_json", side_effect=fake_found):
            s_res = ys.search_videos(FAKE_KEY, channel_name="@TEDx")
        self.assertEqual(s_res["status"], "ok")
        self.assertEqual(calls[0][0], ys.CHANNELS_ENDPOINT)
        self.assertEqual(calls[0][1]["forHandle"], "@TEDx")

        calls.clear()

        def fake_missing(endpoint, params, api_key):
            calls.append(endpoint)
            return {"items": []}

        with patch.object(ys, "_api_get_json", side_effect=fake_missing), patch.object(
            pl, "fetch_video_comments", side_effect=AssertionError("must not fetch comments")
        ):
            p_res = pl.run_detection_pipeline(FAKE_KEY, channel_name="@NoSuchHandle99")
        # Must NOT fall back to name-based search.list!
        self.assertEqual(calls, [ys.CHANNELS_ENDPOINT])
        self.assertEqual(p_res["status"], "channel_not_found")
        self.assertEqual(p_res["summary"]["estimatedSearchQuotaUsed"], 1)

    def test_single_channel_name_candidate_requires_confirmation(self) -> None:
        calls = []

        def fake_single(endpoint, params, api_key):
            calls.append(endpoint)
            return {"items": [_channel_search_item(CID_1, "Exact Single Channel")]}

        with patch.object(ys, "_api_get_json", side_effect=fake_single), patch.object(
            pl, "fetch_video_comments", side_effect=AssertionError("must not fetch comments")
        ):
            res = pl.run_detection_pipeline(FAKE_KEY, channel_name="Exact Single Channel")

        # Only ONE search.list (type=channel) call; NO video search, NO comment call.
        self.assertEqual(calls, [ys.SEARCH_ENDPOINT])
        self.assertEqual(res["status"], "channel_confirmation_required")
        self.assertTrue(res["requiresChannelConfirmation"])
        self.assertIsNone(res["selectedChannel"])
        self.assertEqual(len(res["channelOptions"]), 1)
        cand = res["channelOptions"][0]
        self.assertEqual(cand["channelId"], CID_1)
        self.assertEqual(cand["title"], "Exact Single Channel")
        self.assertEqual(cand["thumbnailUrl"], "https://img.example/cand.jpg")
        self.assertEqual(cand["handle"], "")  # not invented
        self.assertIn("does not verify the real-world identity", res["message"])
        self.assertEqual(res["summary"]["estimatedSearchQuotaUsed"], 100)
        self.assertEqual(res["summary"]["estimatedCommentPagesAttempted"], 0)
        self.assertFalse(res["allCommentsRetrieved"])

    def test_unique_exact_title_among_multiple_candidates_still_requires_confirmation(self) -> None:
        items = [
            _channel_search_item(CID_1, "News Desk"),
            _channel_search_item(CID_2, "News Desk Live"),
        ]
        with patch.object(ys, "_api_get_json", return_value={"items": items}), patch.object(
            pl, "fetch_video_comments", side_effect=AssertionError("must not fetch comments")
        ):
            res = pl.run_detection_pipeline(FAKE_KEY, channel_name="News Desk")

        self.assertEqual(res["status"], "ambiguous_channel")
        self.assertTrue(res["requiresChannelConfirmation"])
        self.assertEqual(len(res["channelOptions"]), 2)
        self.assertEqual(res["summary"]["estimatedSearchQuotaUsed"], 100)

    def test_duplicate_channel_titles_with_different_ids_stay_ambiguous(self) -> None:
        items = [
            _channel_search_item(CID_1, "Same Name"),
            _channel_search_item(CID_2, "Same Name"),
        ]
        with patch.object(ys, "_api_get_json", return_value={"items": items}):
            res = ys.search_videos(FAKE_KEY, channel_name="Same Name")
        self.assertEqual(res["status"], "ambiguous_channel")
        self.assertEqual([c["channelId"] for c in res["channelOptions"]], [CID_1, CID_2])

    def test_multilingual_channel_name_preserved_without_destructive_normalization(self) -> None:
        ml_title = "കേരള വാർത്തകൾ 24x7"
        with patch.object(
            ys, "_api_get_json", return_value={"items": [_channel_search_item(CID_1, ml_title, thumb="")]}
        ):
            res = ys.search_videos(FAKE_KEY, channel_name=ml_title)
        self.assertEqual(res["status"], "channel_confirmation_required")
        self.assertEqual(res["channelOptions"][0]["title"], ml_title)
        self.assertEqual(res["channelOptions"][0]["thumbnailUrl"], "")  # never invented

    def test_continuation_using_selected_channel_id_succeeds(self) -> None:
        # Step 1: Plain name returns candidate needing confirmation.
        with patch.object(
            ys, "_api_get_json", return_value={"items": [_channel_search_item(CID_1, "Kerala News")]}
        ):
            step1 = pl.run_detection_pipeline(FAKE_KEY, channel_name="Kerala News")
        selected_id = step1["channelOptions"][0]["channelId"]

        # Step 2: Re-run with explicit channelId verifies and searches videos.
        def step2_api(endpoint, params, api_key):
            if endpoint == ys.CHANNELS_ENDPOINT:
                return {"items": [_channel_list_item(selected_id, title="Kerala News")]}
            if endpoint == ys.VIDEOS_ENDPOINT:
                return {"items": [{
                    "id": VID_1,
                    "statistics": {"commentCount": "0"}
                }]}
            return {"items": [_video_item(VID_1, selected_id)]}

        with patch.object(ys, "_api_get_json", side_effect=step2_api), patch.object(
            pl, "fetch_video_comments", return_value=_ok_comments(VID_1)
        ):
            step2 = pl.run_detection_pipeline(FAKE_KEY, channel_name=selected_id, max_videos=1)
        self.assertEqual(step2["status"], "ok")
        self.assertEqual(step2["selectedChannel"]["channelId"], selected_id)
        self.assertEqual(step2["videos"][0]["videoId"], VID_1)

    def test_malformed_channel_id_verification_response_and_failed_quota(self) -> None:
        with patch.object(ys, "_api_get_json", return_value={"items": [{"id": "bad_id"}]}):
            res = pl.run_detection_pipeline(FAKE_KEY, channel_name=CID_1)
        self.assertEqual(res["status"], "search_failed")
        self.assertEqual(res["failureStage"], "channel_resolution")
        self.assertEqual(res["error"]["category"], "malformed_response")
        self.assertEqual(res["summary"]["estimatedSearchQuotaUsed"], 1)
        self.assertEqual(res["summary"]["estimatedQuotaUsed"], 1)

    def test_insufficient_local_quota_budget_rejected_before_api_call(self) -> None:
        with patch.object(ys, "_api_get_json", side_effect=AssertionError("must not call API")):
            with self.assertRaises(ValueError):
                pl.run_detection_pipeline(FAKE_KEY, channel_name=CID_1, max_estimated_quota_units=100)
            with self.assertRaises(ValueError):
                pl.run_detection_pipeline(FAKE_KEY, channel_name="@TEDx", max_estimated_quota_units=100)

        # Plain channel name fits in 100 units because video search does not run yet.
        with patch.object(
            ys, "_api_get_json", return_value={"items": [_channel_search_item(CID_1, "News")]}
        ):
            res = pl.run_detection_pipeline(FAKE_KEY, channel_name="News", max_estimated_quota_units=100)
        self.assertEqual(res["status"], "channel_confirmation_required")
        self.assertEqual(res["summary"]["estimatedQuotaUsed"], 100)
        self.assertTrue(res["summary"]["localQuotaBudgetConsumed"])

    def test_cli_displays_confirmation_candidate_and_json_mode(self) -> None:
        with patch.object(cli, "load_api_key", return_value=FAKE_KEY), patch.object(
            ys, "_api_get_json", return_value={"items": [_channel_search_item(CID_1, "Single Chan")]}
        ):
            buf_t = io.StringIO()
            with contextlib.redirect_stdout(buf_t):
                rc_t = cli.main(["--channel", "Single Chan"])
            self.assertEqual(rc_t, 0)
            out_t = buf_t.getvalue()
            self.assertIn("Candidate channel requiring confirmation", out_t)
            self.assertIn(CID_1, out_t)
            self.assertIn('--channel "<Channel ID>"', out_t)
            self.assertIn("does not verify", out_t)
            self.assertNotIn(FAKE_KEY, out_t)

            buf_j = io.StringIO()
            with contextlib.redirect_stdout(buf_j):
                rc_j = cli.main(["--channel", "Single Chan", "--json"])
            parsed = json.loads(buf_j.getvalue())
            self.assertEqual(rc_j, 0)
            self.assertEqual(parsed["status"], "channel_confirmation_required")
            self.assertTrue(parsed["requiresChannelConfirmation"])
            self.assertEqual(parsed["channelOptions"][0]["channelId"], CID_1)
            self.assertNotIn(FAKE_KEY, buf_j.getvalue())


if __name__ == "__main__":
    unittest.main()
