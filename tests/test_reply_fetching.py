
"""Offline tests for HarmLock YouTube reply fetching."""

import json
import unittest
from unittest.mock import patch

import youtube_reply_service as yr
from youtube_search_service import YouTubeSearchError


FAKE_KEY = "FAKE_REPLY_TEST_KEY"
VIDEO_ID = "OE1aiGDYRLE"
PARENT_ID = "parent_comment_001"

MULTILINGUAL_TEXT = (
    "ഇത് വളരെ മോശം! enthada scene "
    "f*** behavior 😡🔥"
)


def make_reply(reply_id="reply_001", text=MULTILINGUAL_TEXT):
    return {
        "id": reply_id,
        "snippet": {
            "parentId": PARENT_ID,
            "videoId": VIDEO_ID,
            "authorDisplayName": "@test_user",
            "authorChannelId": {"value": "UCtest"},
            "textOriginal": text,
            "publishedAt": "2026-12-26T10:00:00Z",
            "updatedAt": "2026-12-26T10:00:00Z",
            "likeCount": 2,
        },
    }


class TestReplyFetching(unittest.TestCase):

    def fetch(self, **kwargs):
        return yr.fetch_replies_page(
            FAKE_KEY, VIDEO_ID, PARENT_ID, **kwargs
        )

    def test_successful_reply_fetching(self):
        with patch.object(
            yr, "_api_get_json",
            return_value={"items": [make_reply()]}
        ) as api:
            result = self.fetch()

        self.assertEqual(result["status"], "ok")
        self.assertEqual(result["fetchedReplyCount"], 1)
        self.assertEqual(result["pagesFetched"], 1)
        self.assertEqual(result["estimatedQuotaUsed"], 1)
        self.assertTrue(result["allRepliesForParentRetrieved"])

        endpoint, params, key = api.call_args.args
        self.assertEqual(endpoint, yr.REPLIES_ENDPOINT)
        self.assertEqual(params["parentId"], PARENT_ID)
        self.assertEqual(params["textFormat"], "plainText")
        self.assertEqual(key, FAKE_KEY)

    def test_parent_comment_linking(self):
        with patch.object(
            yr, "_api_get_json",
            return_value={"items": [make_reply()]}
        ):
            result = self.fetch()

        reply = result["replies"][0]
        self.assertEqual(reply["parentCommentId"], PARENT_ID)
        self.assertEqual(reply["videoId"], VIDEO_ID)
        self.assertEqual(reply["commentType"], "reply")

    def test_multilingual_text_preservation(self):
        with patch.object(
            yr, "_api_get_json",
            return_value={"items": [make_reply()]}
        ):
            result = self.fetch()

        self.assertEqual(
            result["replies"][0]["commentText"],
            MULTILINGUAL_TEXT,
        )

    def test_duplicate_replies(self):
        with patch.object(
            yr, "_api_get_json",
            return_value={
                "items": [
                    make_reply("reply_001"),
                    make_reply("reply_001"),
                    make_reply("reply_002"),
                ]
            }
        ):
            result = self.fetch()

        self.assertEqual(result["fetchedReplyCount"], 2)
        self.assertEqual(result["duplicatesSkipped"], 1)

    def test_empty_replies(self):
        with patch.object(
            yr, "_api_get_json",
            return_value={"items": []}
        ):
            result = self.fetch()

        self.assertEqual(result["status"], "ok")
        self.assertEqual(result["fetchedReplyCount"], 0)
        self.assertFalse(result["hasMore"])
        self.assertTrue(result["allRepliesForParentRetrieved"])

    def test_invalid_inputs(self):
        cases = [
            ("bad", PARENT_ID, 20),
            (VIDEO_ID, "", 20),
            (VIDEO_ID, "invalid parent", 20),
            (VIDEO_ID, PARENT_ID, 0),
            (VIDEO_ID, PARENT_ID, 101),
            (VIDEO_ID, PARENT_ID, True),
        ]

        with patch.object(yr, "_api_get_json") as api:
            for video, parent, limit in cases:
                with self.subTest(
                    video=video, parent=parent, limit=limit
                ):
                    with self.assertRaises(ValueError):
                        yr.fetch_replies_page(
                            FAKE_KEY, video, parent, limit
                        )

            with self.assertRaises(ValueError):
                self.fetch(page_token="invalid token")

            api.assert_not_called()

    def test_pagination_metadata(self):
        with patch.object(
            yr, "_api_get_json",
            return_value={
                "items": [make_reply()],
                "nextPageToken": "token_2",
            }
        ):
            result = self.fetch()

        self.assertTrue(result["hasMore"])
        self.assertEqual(result["nextPageToken"], "token_2")
        self.assertFalse(result["allRepliesForParentRetrieved"])

    def test_resumed_page_not_marked_complete(self):
        with patch.object(
            yr, "_api_get_json",
            return_value={"items": [make_reply()]}
        ) as api:
            result = self.fetch(page_token="token_2")

        self.assertFalse(result["startedFromBeginning"])
        self.assertFalse(result["allRepliesForParentRetrieved"])
        self.assertFalse(result["hasMore"])
        self.assertEqual(
            api.call_args.args[1]["pageToken"], "token_2"
        )

    def test_repeated_page_token(self):
        with patch.object(
            yr, "_api_get_json",
            return_value={
                "items": [make_reply()],
                "nextPageToken": "token_2",
            }
        ):
            result = self.fetch(page_token="token_2")

        self.assertTrue(result["repeatedPageTokenDetected"])
        self.assertIsNone(result["nextPageToken"])
        self.assertIsNone(result["hasMore"])
        self.assertFalse(result["allRepliesForParentRetrieved"])

    def test_malformed_response(self):
        wrong_parent = make_reply()
        wrong_parent["snippet"]["parentId"] = "wrong_parent"

        wrong_video = make_reply()
        wrong_video["snippet"]["videoId"] = "AAAAAAAAAAA"

        cases = [
            {},
            {"items": None},
            {"items": "invalid"},
            {"items": [123]},
            {"items": [{"id": "reply_001"}]},
            {"items": [wrong_parent]},
            {"items": [wrong_video]},
            {"items": [], "nextPageToken": 123},
        ]

        for payload in cases:
            with self.subTest(payload=payload):
                with patch.object(
                    yr, "_api_get_json",
                    return_value=payload
                ):
                    result = self.fetch()

                self.assertEqual(result["status"], "failed")
                self.assertEqual(
                    result["error"]["reason"], "invalidResponse"
                )
                self.assertEqual(result["pagesAttempted"], 1)
                self.assertEqual(result["pagesFetched"], 0)
                self.assertFalse(
                    result["allRepliesForParentRetrieved"]
                )

    def test_api_error_handling(self):
        cases = [
            ("quotaExceeded", 403, "quota_exceeded"),
            ("dailyLimitExceeded", 403, "quota_exceeded"),
            ("rateLimitExceeded", 403, "rate_limited"),
            ("userRateLimitExceeded", 403, "rate_limited"),
            ("commentNotFound", 404, "parent_not_found"),
            ("commentsDisabled", 403, "comments_disabled"),
            ("backendError", 503, "failed"),
            ("networkError", None, "failed"),
            ("timeout", None, "failed"),
        ]

        for reason, code, expected in cases:
            with self.subTest(reason=reason):
                error = YouTubeSearchError(
                    "Simulated API error",
                    status_code=code,
                    reason=reason,
                )

                with patch.object(
                    yr, "_api_get_json",
                    side_effect=error
                ):
                    result = self.fetch()

                self.assertEqual(result["status"], expected)
                self.assertEqual(result["estimatedQuotaUsed"], 1)
                self.assertEqual(result["pagesFetched"], 0)
                self.assertIsNone(result["hasMore"])
                self.assertFalse(
                    result["allRepliesForParentRetrieved"]
                )

    def test_api_key_redaction(self):
        error = YouTubeSearchError(
            f"Request failed: key={FAKE_KEY}",
            status_code=403,
            reason="forbidden",
        )

        with patch.object(
            yr, "_api_get_json", side_effect=error
        ):
            result = self.fetch()

        self.assertNotIn(FAKE_KEY, json.dumps(result))
        self.assertIn(
            "[REDACTED]", result["error"]["message"]
        )


if __name__ == "__main__":
    unittest.main()
