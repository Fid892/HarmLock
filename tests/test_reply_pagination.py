
"""Offline tests for automatic YouTube reply pagination."""

import unittest
from unittest.mock import patch

import youtube_reply_service as yr
from youtube_search_service import YouTubeSearchError

KEY = "FAKE_PAGINATION_TEST_KEY"
VIDEO = "OE1aiGDYRLE"
PARENT = "parent_001"


def make_reply(reply_id):
    return {
        "id": reply_id,
        "snippet": {
            "parentId": PARENT,
            "videoId": VIDEO,
            "textOriginal": "Test reply 😡",
            "authorDisplayName": "@test_user",
            "likeCount": 0,
        },
    }


def make_page(ids, token=None):
    result = {
        "items": [make_reply(i) for i in ids]
    }

    if token is not None:
        result["nextPageToken"] = token

    return result


class TestReplyPagination(unittest.TestCase):

    def fetch(self, **kwargs):
        return yr.fetch_parent_replies(
            KEY, VIDEO, PARENT, **kwargs
        )

    def test_multiple_pages(self):
        pages = [
            make_page(["r1", "r2"], "page2"),
            make_page(["r3", "r4"]),
        ]

        with patch.object(
            yr, "_api_get_json", side_effect=pages
        ) as api:
            result = self.fetch()

        self.assertEqual(result["status"], "ok")
        self.assertEqual(result["fetchedReplyCount"], 4)
        self.assertEqual(result["pagesFetched"], 2)
        self.assertEqual(result["pagesAttempted"], 2)
        self.assertEqual(result["estimatedQuotaUsed"], 2)
        self.assertTrue(result["allRepliesForParentRetrieved"])
        self.assertFalse(result["truncated"])
        self.assertEqual(
            api.call_args_list[1].args[1]["pageToken"],
            "page2",
        )

    def test_cross_page_duplicates(self):
        pages = [
            make_page(["r1", "r2"], "page2"),
            make_page(["r2", "r3"]),
        ]

        with patch.object(
            yr, "_api_get_json", side_effect=pages
        ):
            result = self.fetch()

        self.assertEqual(result["fetchedReplyCount"], 3)
        self.assertEqual(result["duplicatesSkipped"], 1)
        self.assertEqual(
            [r["commentId"] for r in result["replies"]],
            ["r1", "r2", "r3"],
        )

    def test_maximum_reply_limit(self):
        pages = [
            make_page(["r1", "r2"], "page2"),
            make_page(["r3"], "page3"),
        ]

        with patch.object(
            yr, "_api_get_json", side_effect=pages
        ) as api:
            result = self.fetch(
                max_results=2,
                max_replies=3,
            )

        self.assertEqual(result["fetchedReplyCount"], 3)
        self.assertEqual(result["stopReason"], "reply_limit")
        self.assertTrue(result["truncated"])
        self.assertFalse(result["limitedByBudget"])
        self.assertEqual(api.call_count, 2)
        self.assertEqual(
            api.call_args_list[1].args[1]["maxResults"], 1
        )

    def test_maximum_page_limit(self):
        with patch.object(
            yr, "_api_get_json",
            return_value=make_page(["r1"], "page2")
        ) as api:
            result = self.fetch(max_pages=1)

        self.assertEqual(api.call_count, 1)
        self.assertEqual(result["stopReason"], "page_limit")
        self.assertTrue(result["truncated"])
        self.assertTrue(result["hasMore"])
        self.assertEqual(result["nextPageToken"], "page2")

    def test_quota_budget_limit(self):
        with patch.object(
            yr, "_api_get_json",
            return_value=make_page(["r1"], "page2")
        ) as api:
            result = self.fetch(
                max_pages=3,
                max_quota_units=1,
            )

        self.assertEqual(api.call_count, 1)
        self.assertEqual(result["estimatedQuotaUsed"], 1)
        self.assertEqual(
            result["remainingEstimatedQuotaUnits"], 0
        )
        self.assertTrue(result["limitedByBudget"])
        self.assertTrue(result["truncated"])
        self.assertFalse(result["quotaExceeded"])
        self.assertEqual(
            result["stopReason"], "quota_budget_limit"
        )

    def test_zero_quota_budget(self):
        with patch.object(yr, "_api_get_json") as api:
            result = self.fetch(max_quota_units=0)

        api.assert_not_called()
        self.assertEqual(
            result["status"], "skipped_budget_limit"
        )
        self.assertEqual(result["pagesAttempted"], 0)
        self.assertEqual(result["estimatedQuotaUsed"], 0)
        self.assertTrue(result["limitedByBudget"])
        self.assertIsNone(result["hasMore"])

    def test_exact_quota_without_truncation(self):
        with patch.object(
            yr, "_api_get_json",
            return_value=make_page(["r1"])
        ):
            result = self.fetch(max_quota_units=1)

        self.assertEqual(result["estimatedQuotaUsed"], 1)
        self.assertTrue(result["allRepliesForParentRetrieved"])
        self.assertFalse(result["limitedByBudget"])
        self.assertFalse(result["truncated"])

    def test_partial_results_after_failure(self):
        error = YouTubeSearchError(
            "Simulated server error",
            status_code=503,
            reason="backendError",
        )

        with patch.object(
            yr, "_api_get_json",
            side_effect=[
                make_page(["r1", "r2"], "page2"),
                error,
            ]
        ):
            result = self.fetch()

        self.assertEqual(result["status"], "partial")
        self.assertEqual(result["fetchedReplyCount"], 2)
        self.assertEqual(result["pagesAttempted"], 2)
        self.assertEqual(result["pagesFetched"], 1)
        self.assertEqual(result["estimatedQuotaUsed"], 2)
        self.assertEqual(result["nextPageToken"], "page2")
        self.assertTrue(result["partial"])
        self.assertFalse(result["allRepliesForParentRetrieved"])

    def test_daily_quota_exhaustion(self):
        error = YouTubeSearchError(
            "Daily quota exhausted",
            status_code=403,
            reason="quotaExceeded",
        )

        with patch.object(
            yr, "_api_get_json",
            side_effect=[
                make_page(["r1"], "page2"),
                error,
            ]
        ) as api:
            result = self.fetch()

        self.assertEqual(api.call_count, 2)
        self.assertTrue(result["quotaExceeded"])
        self.assertFalse(result["rateLimited"])
        self.assertEqual(result["status"], "partial")
        self.assertEqual(result["fetchedReplyCount"], 1)

    def test_temporary_rate_limiting(self):
        error = YouTubeSearchError(
            "Temporary rate limit",
            status_code=429,
            reason="rateLimitExceeded",
        )

        with patch.object(
            yr, "_api_get_json", side_effect=error
        ) as api:
            result = self.fetch()

        self.assertEqual(api.call_count, 1)
        self.assertEqual(result["status"], "rate_limited")
        self.assertTrue(result["rateLimited"])
        self.assertFalse(result["quotaExceeded"])
        self.assertEqual(result["estimatedQuotaUsed"], 1)

    def test_repeated_pagination_tokens(self):
        pages = [
            make_page(["r1"], "page2"),
            make_page(["r2"], "page3"),
            make_page(["r3"], "page2"),
        ]

        with patch.object(
            yr, "_api_get_json", side_effect=pages
        ) as api:
            result = self.fetch(
                max_pages=5,
                max_quota_units=5,
            )

        self.assertEqual(api.call_count, 3)
        self.assertTrue(result["repeatedPageTokenDetected"])
        self.assertEqual(result["fetchedReplyCount"], 3)
        self.assertEqual(result["status"], "partial")
        self.assertIsNone(result["nextPageToken"])
        self.assertIsNone(result["hasMore"])
        self.assertFalse(result["allRepliesForParentRetrieved"])

    def test_resume_from_page_token(self):
        with patch.object(
            yr, "_api_get_json",
            return_value=make_page(["r3"])
        ) as api:
            result = self.fetch(page_token="page2")

        self.assertEqual(
            api.call_args.args[1]["pageToken"], "page2"
        )
        self.assertFalse(result["startedFromBeginning"])
        self.assertFalse(result["allRepliesForParentRetrieved"])
        self.assertFalse(result["hasMore"])
        self.assertEqual(
            result["stopReason"], "resumed_pages_finished"
        )

    def test_invalid_limits(self):
        cases = [
            {"max_pages": 0},
            {"max_pages": 11},
            {"max_pages": True},
            {"max_replies": 0},
            {"max_replies": 1001},
            {"max_quota_units": -1},
            {"max_quota_units": 11},
            {"max_quota_units": True},
            {"max_results": 101},
            {"page_token": "invalid token"},
        ]

        with patch.object(yr, "_api_get_json") as api:
            for kwargs in cases:
                with self.subTest(kwargs=kwargs):
                    with self.assertRaises(ValueError):
                        self.fetch(**kwargs)

            api.assert_not_called()


if __name__ == "__main__":
    unittest.main()
