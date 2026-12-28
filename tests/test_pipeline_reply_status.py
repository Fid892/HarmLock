import unittest
from unittest.mock import patch

import youtube_detection_pipeline as pl
import sys

from pathlib import Path

sys.path.insert(
    0,
    str(Path(__file__).resolve().parents[1] / "backend")
)

from search_storage import is_cacheable_result

FAKE_KEY = "FAKE_REPLY_STATUS_KEY"
VID = "vidRPL00001"

VIDEO = {
    "videoId": VID,
    "title": "Test video",
    "channelId": "UC" + "a" * 22,
    "channelName": "Test channel",
    "publishedAt": "2026-12-20T00:00:00Z",
}

COMMENT = {
    "videoId": VID,
    "commentId": "parent-1",
    "commentText": "Original comment",
    "replyCount": 1,
}

REPLY = {
    "videoId": VID,
    "commentId": "reply-1",
    "parentCommentId": "parent-1",
    "commentText": "Original reply",
}


def reply_result(
    status="ok",
    complete=True,
    quota=False,
    rate=False,
    error=None,
    limited=False,
    stop_reason=None,
):
    replies = [dict(REPLY)] if complete else []

    return {
        "status": status,
        "replies": replies,
        "fetchedReplyCount": len(replies),
        "pagesAttempted": 1,
        "pagesFetched": 1 if complete else 0,
        "estimatedQuotaUsed": 1,
        "allRepliesForParentRetrieved": complete,
        "partial": status == "partial",
        "quotaExceeded": quota,
        "rateLimited": rate,
        "limitedByBudget": limited,
        "repeatedPageTokenDetected": False,
        "truncated": not complete,
        "stopReason": stop_reason,
        "error": error,
    }


class TestPipelineReplyStatus(unittest.TestCase):

    def run_case(self, reply=None, **options):
        search = {
            "status": "ok",
            "query": {},
            "videos": [dict(VIDEO)],
        }

        comments = {
            "status": "ok",
            "comments": [dict(COMMENT)],
            "fetchedCount": 1,
            "pagesFetched": 1,
            "pagesAttempted": 1,
            "hasMore": False,
            "isComplete": True,
            "allTopLevelCommentsRetrieved": True,
            "startedFromBeginning": True,
            "partial": False,
            "error": None,
        }

        settings = {
            "keyword": "test",
            "max_videos": 1,
            "include_video_comment_counts": False,
            "include_replies": True,
        }
        settings.update(options)

        with patch.object(
            pl, "search_videos", return_value=search
        ), patch.object(
            pl, "fetch_video_comments",
            return_value=comments
        ), patch.object(
            pl, "fetch_parent_replies",
            return_value=reply
        ) as mock_reply:

            result = pl.run_detection_pipeline(
                FAKE_KEY, **settings
            )

        self.assertEqual(
            result["videos"][0]["comments"],
            [COMMENT]
        )

        self.assertTrue(
            result["allTopLevelCommentsRetrieved"]
        )

        return result, mock_reply.call_count

    def test_successful_reply_retrieval(self):
        res, calls = self.run_case(reply_result())

        self.assertEqual(res["status"], "ok")
        self.assertFalse(res["partial"])
        self.assertFalse(res["truncated"])
        self.assertTrue(res["executionCompleted"])
        self.assertTrue(res["allRepliesRetrieved"])
        self.assertTrue(res["repliesRetrieved"])
        self.assertEqual(res["summary"]["totalRepliesFetched"], 1)
        self.assertEqual(res["summary"]["estimatedQuotaUsed"], 102)
        self.assertEqual(calls, 1)
        self.assertIs(is_cacheable_result(res), True)


    def test_reply_api_failure(self):
        error = {
            "statusCode": 503,
            "reason": "backendError",
            "message": "Test server failure",
        }

        res, calls = self.run_case(
            reply_result(
                status="failed",
                complete=False,
                error=error,
            )
        )

        self.assertEqual(res["status"], "partial")
        self.assertTrue(res["partial"])
        self.assertTrue(res["truncated"])
        self.assertTrue(res["executionCompleted"])
        self.assertFalse(res["allRepliesRetrieved"])
        self.assertEqual(res["summary"]["replyParentsIncomplete"], 1)
        self.assertEqual(calls, 1)
        self.assertIs(is_cacheable_result(res), False)


    def test_reply_quota_exhaustion(self):
        error = {
            "statusCode": 403,
            "reason": "quotaExceeded",
            "message": "Test quota failure",
        }

        res, calls = self.run_case(
            reply_result(
                status="quota_exceeded",
                complete=False,
                quota=True,
                error=error,
            )
        )

        self.assertEqual(res["status"], "quota_exceeded")
        self.assertFalse(res["executionCompleted"])
        self.assertTrue(res["summary"]["quotaExhausted"])
        self.assertFalse(res["summary"]["rateLimited"])
        self.assertFalse(res["allRepliesRetrieved"])
        self.assertEqual(res["error"], error)
        self.assertEqual(calls, 1)
        self.assertIs(is_cacheable_result(res), False)


    def test_reply_rate_limit(self):
        error = {
            "statusCode": 403,
            "reason": "rateLimitExceeded",
            "message": "Test rate limit",
        }

        res, calls = self.run_case(
            reply_result(
                status="rate_limited",
                complete=False,
                rate=True,
                error=error,
            )
        )

        self.assertEqual(res["status"], "rate_limited")
        self.assertFalse(res["executionCompleted"])
        self.assertTrue(res["summary"]["rateLimited"])
        self.assertFalse(res["summary"]["quotaExhausted"])
        self.assertFalse(res["allRepliesRetrieved"])
        self.assertEqual(res["error"], error)
        self.assertEqual(calls, 1)
        self.assertIs(is_cacheable_result(res), False)


    def test_no_remaining_reply_budget(self):
        res, calls = self.run_case(
            max_estimated_quota_units=101
        )

        self.assertEqual(calls, 0)
        self.assertEqual(res["status"], "partial")
        self.assertTrue(res["truncated"])
        self.assertTrue(res["summary"]["workSkippedDueToBudget"])
        self.assertFalse(res["allRepliesRetrieved"])
        self.assertEqual(res["summary"]["estimatedQuotaUsed"], 101)
        self.assertIs(is_cacheable_result(res), False)


    def test_reduced_reply_page_budget(self):
        res, calls = self.run_case(
            reply_result(
                complete=False,
                stop_reason="page_limit",
            ),
            max_reply_pages_per_parent=2,
            max_total_reply_pages=1,
        )

        self.assertEqual(calls, 1)
        self.assertEqual(res["status"], "partial")
        self.assertTrue(res["summary"]["workSkippedDueToBudget"])
        self.assertFalse(res["allRepliesRetrieved"])
        self.assertIs(is_cacheable_result(res), False)


    def test_intentional_reply_limit(self):
        res, calls = self.run_case(
            reply_result(
                complete=False,
                stop_reason="reply_limit",
            )
        )

        self.assertEqual(res["status"], "ok")
        self.assertFalse(res["partial"])
        self.assertTrue(res["truncated"])
        self.assertFalse(res["allRepliesRetrieved"])
        self.assertFalse(res["summary"]["workSkippedDueToBudget"])
        self.assertEqual(calls, 1)
        self.assertIs(is_cacheable_result(res), False)


    def test_replies_disabled(self):
        res, calls = self.run_case(
            include_replies=False
        )

        self.assertEqual(calls, 0)
        self.assertEqual(res["status"], "ok")
        self.assertEqual(res["retrievalScope"], "top_level_comments")
        self.assertIsNone(res["allRepliesRetrieved"])
        self.assertFalse(res["repliesRetrieved"])
        self.assertEqual(res["summary"]["estimatedQuotaUsed"], 101)
        self.assertIs(is_cacheable_result(res), True)

if __name__ == "__main__":
    unittest.main()
