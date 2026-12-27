
import unittest
from unittest.mock import patch

from youtube_detection_pipeline import _collect_video_replies


def make_reply(comment_id):
    return {
        "commentId": comment_id,
        "parentCommentId": "parent-1",
        "commentText": "Test reply",
        "commentType": "reply",
    }


def make_result(replies=None, pages=1, quota=1, status="ok",
                quota_exceeded=False, rate_limited=False):
    replies = replies or []

    return {
        "status": status,
        "replies": replies,
        "fetchedReplyCount": len(replies),
        "pagesAttempted": pages,
        "pagesFetched": pages,
        "estimatedQuotaUsed": quota,
        "quotaExceeded": quota_exceeded,
        "rateLimited": rate_limited,
        "allRepliesForParentRetrieved": True,
        "error": None,
    }


class TestPipelineReplyCollection(unittest.TestCase):

    def setUp(self):
        self.videos = [{
            "videoId": "video-1",
            "comments": [
                {
                    "commentId": "parent-1",
                    "replyCount": 2,
                    "commentText": "Original comment",
                },
                {
                    "commentId": "parent-2",
                    "replyCount": 1,
                    "commentText": "Another comment",
                },
            ],
        }]

    @patch("youtube_detection_pipeline.fetch_parent_replies")
    def test_multiple_parent_comments(self, mock_fetch):
        mock_fetch.side_effect = [
            make_result([make_reply("reply-1")]),
            make_result([make_reply("reply-2")]),
        ]

        result = _collect_video_replies(
            "FAKE_KEY", self.videos, 20, 2, 10, 20
        )

        self.assertEqual(result["totalRepliesFetched"], 2)
        self.assertEqual(len(self.videos[0]["replies"]), 2)
        self.assertEqual(mock_fetch.call_count, 2)

    @patch("youtube_detection_pipeline.fetch_parent_replies")
    def test_duplicate_replies_are_removed(self, mock_fetch):
        duplicate = make_reply("same-reply")

        mock_fetch.side_effect = [
            make_result([duplicate]),
            make_result([duplicate]),
        ]

        result = _collect_video_replies(
            "FAKE_KEY", self.videos, 20, 2, 10, 20
        )

        self.assertEqual(result["totalRepliesFetched"], 1)
        self.assertEqual(
            len(self.videos[0]["replies"]), 1
        )

    @patch("youtube_detection_pipeline.fetch_parent_replies")
    def test_zero_quota_makes_no_api_request(self, mock_fetch):
        result = _collect_video_replies(
            "FAKE_KEY", self.videos, 20, 2, 10, 0
        )

        self.assertEqual(mock_fetch.call_count, 0)
        self.assertEqual(result["totalRepliesFetched"], 0)
        self.assertEqual(result["replyPagesAttempted"], 0)
        self.assertEqual(
            result["remainingEstimatedQuotaUnits"], 0
        )

    @patch("youtube_detection_pipeline.fetch_parent_replies")
    def test_total_reply_page_limit(self, mock_fetch):
        mock_fetch.return_value = make_result(
            [make_reply("reply-1")],
            pages=2,
            quota=2,
        )

        result = _collect_video_replies(
            "FAKE_KEY", self.videos, 20, 2, 2, 20
        )

        self.assertEqual(mock_fetch.call_count, 1)
        self.assertEqual(result["replyPagesAttempted"], 2)

    @patch("youtube_detection_pipeline.fetch_parent_replies")
    def test_api_error_preserves_original_comments(self, mock_fetch):
        mock_fetch.return_value = make_result(
            [], pages=1, quota=1, status="error"
        )

        original_comments = list(self.videos[0]["comments"])

        _collect_video_replies(
            "FAKE_KEY", self.videos, 20, 2, 10, 20
        )

        self.assertEqual(
            self.videos[0]["comments"], original_comments
        )

    @patch("youtube_detection_pipeline.fetch_parent_replies")
    def test_quota_exhaustion_stops_later_requests(self, mock_fetch):
        mock_fetch.return_value = make_result(
            [], pages=1, quota=1,
            status="quota_exceeded",
            quota_exceeded=True,
        )

        result = _collect_video_replies(
            "FAKE_KEY", self.videos, 20, 2, 10, 20
        )

        self.assertEqual(mock_fetch.call_count, 1)
        self.assertTrue(result["quotaExhausted"])

    @patch("youtube_detection_pipeline.fetch_parent_replies")
    def test_original_comments_remain_unchanged(self, mock_fetch):
        mock_fetch.side_effect = [
            make_result([make_reply("reply-1")]),
            make_result([make_reply("reply-2")]),
        ]

        original_comments = [
            dict(comment) for comment in self.videos[0]["comments"]
        ]

        _collect_video_replies(
            "FAKE_KEY", self.videos, 20, 2, 10, 20
        )

        self.assertEqual(
            self.videos[0]["comments"], original_comments
        )
        self.assertEqual(
            len(self.videos[0]["replies"]), 2
        )


if __name__ == "__main__":
    unittest.main()
