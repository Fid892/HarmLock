"""Offline automated regression tests for HarmLock F3 Phase 1C search error handling.

Uses Python's built-in unittest module and mocked API responses only.
Makes zero live API calls and never reads .env.youtube.local.
"""

import contextlib
import io
import json
import unittest
from unittest.mock import patch
from urllib.error import HTTPError, URLError

import test_youtube_detection_pipeline as cli
import youtube_detection_pipeline as pl
import youtube_search_service as ys
from youtube_search_service import YouTubeSearchError

FAKE_KEY = "AIzaFAKE_SECRET_KEY_999"


def _http_error(code: int, reason: str, message: str) -> HTTPError:
    body = json.dumps(
        {
            "error": {
                "code": code,
                "message": message,
                "errors": [{"reason": reason, "message": message}],
            }
        }
    ).encode("utf-8")
    return HTTPError(
        url=f"https://www.googleapis.com/youtube/v3/search?key={FAKE_KEY}&q=test",
        code=code,
        msg=reason,
        hdrs=None,  # type: ignore[arg-type]
        fp=io.BytesIO(body),
    )


class TestSearchErrorHandling(unittest.TestCase):
    def test_network_failure_and_timeout_produce_structured_failures(self) -> None:
        # Network connection failure
        with patch.object(
            ys, "urlopen", side_effect=URLError("Connection refused")
        ), patch.object(
            pl, "fetch_video_comments", side_effect=AssertionError("must not fetch comments")
        ):
            res_net = pl.run_detection_pipeline(FAKE_KEY, keyword="cyberbullying")

        self.assertEqual(res_net["status"], "search_failed")
        self.assertEqual(res_net["failureStage"], "video_search")
        self.assertEqual(res_net["error"]["category"], "network_error")
        self.assertEqual(res_net["error"]["reason"], "networkError")
        self.assertFalse(res_net["executionCompleted"])
        self.assertFalse(res_net["allCommentsRetrieved"])
        self.assertFalse(res_net["isComplete"])
        self.assertEqual(res_net["summary"]["estimatedSearchQuotaUsed"], 100)
        self.assertEqual(res_net["summary"]["estimatedQuotaUsed"], 100)
        self.assertEqual(res_net["summary"]["estimatedCommentPagesAttempted"], 0)
        self.assertNotIn(FAKE_KEY, json.dumps(res_net))

        # Direct TimeoutError
        with patch.object(
            ys, "urlopen", side_effect=TimeoutError("timed out")
        ), patch.object(
            pl, "fetch_video_comments", side_effect=AssertionError("must not fetch comments")
        ):
            res_to = pl.run_detection_pipeline(FAKE_KEY, keyword="cyberbullying")

        self.assertEqual(res_to["status"], "search_failed")
        self.assertEqual(res_to["error"]["category"], "timeout")
        self.assertEqual(res_to["error"]["reason"], "timeout")
        self.assertFalse(res_to["executionCompleted"])

        # URLError wrapping TimeoutError
        with patch.object(
            ys, "urlopen", side_effect=URLError(TimeoutError("read timed out"))
        ):
            res_wrap = pl.run_detection_pipeline(FAKE_KEY, keyword="cyberbullying")
        self.assertEqual(res_wrap["error"]["category"], "timeout")

    def test_invalid_credentials_produce_auth_error(self) -> None:
        err = _http_error(400, "keyInvalid", f"API key not valid: {FAKE_KEY}")
        with patch.object(ys, "urlopen", side_effect=err), patch.object(
            pl, "fetch_video_comments", side_effect=AssertionError("must not fetch comments")
        ):
            res = pl.run_detection_pipeline(FAKE_KEY, keyword="test")

        self.assertEqual(res["status"], "search_failed")
        self.assertEqual(res["error"]["category"], "auth_error")
        self.assertEqual(res["error"]["statusCode"], 400)
        self.assertFalse(res["executionCompleted"])
        self.assertFalse(res["allCommentsRetrieved"])
        self.assertNotIn(FAKE_KEY, json.dumps(res))
        self.assertIn("[REDACTED]", res["error"]["message"])

        err_401 = _http_error(401, "authError", "Invalid Credentials")
        with patch.object(ys, "urlopen", side_effect=err_401):
            res_401 = pl.run_detection_pipeline(FAKE_KEY, keyword="test")
        self.assertEqual(res_401["error"]["category"], "auth_error")

    def test_daily_quota_exhaustion_during_search(self) -> None:
        err = _http_error(403, "quotaExceeded", "Quota exceeded.")
        with patch.object(ys, "urlopen", side_effect=err), patch.object(
            pl, "fetch_video_comments", side_effect=AssertionError("must not fetch comments")
        ):
            res = pl.run_detection_pipeline(FAKE_KEY, keyword="test")

        self.assertEqual(res["status"], "quota_exceeded")
        self.assertEqual(res["error"]["category"], "quota_exhausted")
        self.assertTrue(res["summary"]["quotaExhausted"])
        self.assertFalse(res["summary"]["rateLimited"])
        self.assertFalse(res["executionCompleted"])
        self.assertFalse(res["allCommentsRetrieved"])
        self.assertEqual(res["summary"]["estimatedQuotaUsed"], 100)

    def test_temporary_rate_limit_during_search(self) -> None:
        err = _http_error(403, "rateLimitExceeded", "Too many requests.")
        with patch.object(ys, "urlopen", side_effect=err), patch.object(
            pl, "fetch_video_comments", side_effect=AssertionError("must not fetch comments")
        ):
            res = pl.run_detection_pipeline(FAKE_KEY, keyword="test")

        self.assertEqual(res["status"], "rate_limited")
        self.assertEqual(res["error"]["category"], "rate_limited")
        self.assertTrue(res["summary"]["rateLimited"])
        self.assertFalse(res["summary"]["quotaExhausted"])
        self.assertFalse(res["executionCompleted"])
        self.assertFalse(res["allCommentsRetrieved"])
        self.assertEqual(res["summary"]["estimatedQuotaUsed"], 100)

    def test_server_error_during_search(self) -> None:
        err = _http_error(503, "backendError", "Service unavailable.")
        with patch.object(ys, "urlopen", side_effect=err), patch.object(
            pl, "fetch_video_comments", side_effect=AssertionError("must not fetch comments")
        ):
            res = pl.run_detection_pipeline(FAKE_KEY, keyword="test")

        self.assertEqual(res["status"], "search_failed")
        self.assertEqual(res["error"]["category"], "server_error")
        self.assertEqual(res["error"]["statusCode"], 503)
        self.assertFalse(res["executionCompleted"])
        self.assertEqual(res["summary"]["estimatedQuotaUsed"], 100)

    def test_malformed_api_responses(self) -> None:
        for label, payload in [
            ("non-object json", []),
            ("items not a list", {"items": "bad"}),
            ("item not a dict", {"items": ["bad_item"]}),
        ]:
            with self.subTest(label=label):
                with patch.object(ys, "_api_get_json", return_value=payload):
                    res = pl.run_detection_pipeline(FAKE_KEY, keyword="test")
                self.assertEqual(res["status"], "search_failed")
                self.assertEqual(res["error"]["category"], "malformed_response")
                self.assertEqual(res["error"]["reason"], "invalidResponse")
                self.assertFalse(res["executionCompleted"])
                self.assertEqual(res["summary"]["estimatedQuotaUsed"], 100)

        # Invalid JSON syntax from urlopen
        class _BadResp:
            def __enter__(self):
                return self

            def __exit__(self, *args):
                return False

            def read(self):
                return b"{not valid json"

        with patch.object(ys, "urlopen", return_value=_BadResp()):
            res_json = pl.run_detection_pipeline(FAKE_KEY, keyword="test")
        self.assertEqual(res_json["error"]["category"], "malformed_response")

    def test_channel_resolution_attempted_quota_accounting(self) -> None:
        cid = "UC" + "c" * 22

        # 1. Plain channel name resolution fails -> ONLY 100 units (video search never ran)
        with patch.object(
            ys, "_api_get_json", side_effect=YouTubeSearchError("Timeout", reason="timeout")
        ):
            res_ch_fail = pl.run_detection_pipeline(FAKE_KEY, channel_name="TEDx")
        self.assertEqual(res_ch_fail["failureStage"], "channel_resolution")
        self.assertEqual(res_ch_fail["summary"]["estimatedSearchQuotaUsed"], 100)
        self.assertEqual(res_ch_fail["summary"]["estimatedQuotaUsed"], 100)

        # 2. @handle resolution fails -> ONLY 1 unit (video search never ran)
        with patch.object(
            ys, "_api_get_json", side_effect=YouTubeSearchError("Timeout", reason="timeout")
        ):
            res_h_fail = pl.run_detection_pipeline(FAKE_KEY, channel_name="@TEDx")
        self.assertEqual(res_h_fail["failureStage"], "channel_resolution")
        self.assertEqual(res_h_fail["summary"]["estimatedSearchQuotaUsed"], 1)
        self.assertEqual(res_h_fail["summary"]["estimatedQuotaUsed"], 1)

        # 3. Plain channel name returns candidate for confirmation ONLY (100 units, no video search).
        def plain_returns_candidate(endpoint, params, api_key):
            if params.get("type") == "channel":
                return {"items": [{"id": {"channelId": cid}, "snippet": {"channelTitle": "TEDx"}}]}
            raise AssertionError("Must NOT run video search before channel confirmation!")

        with patch.object(ys, "_api_get_json", side_effect=plain_returns_candidate), patch.object(
            pl, "fetch_video_comments", side_effect=AssertionError("must not fetch comments")
        ):
            res_confirm = pl.run_detection_pipeline(FAKE_KEY, channel_name="TEDx")
        self.assertEqual(res_confirm["status"], "channel_confirmation_required")
        self.assertTrue(res_confirm["requiresChannelConfirmation"])
        self.assertEqual(res_confirm["summary"]["estimatedSearchQuotaUsed"], 100)
        self.assertEqual(res_confirm["summary"]["estimatedQuotaUsed"], 100)

        # 4. Explicit UC... ID verifies (1), THEN video search fails (100) -> 101 units!
        def id_then_fail(endpoint, params, api_key):
            if endpoint == ys.CHANNELS_ENDPOINT:
                return {"items": [{"id": cid, "snippet": {"title": "TEDx", "customUrl": "@tedx"}}]}
            raise YouTubeSearchError("Server error", status_code=503, reason="backendError")

        with patch.object(ys, "_api_get_json", side_effect=id_then_fail), patch.object(
            pl, "fetch_video_comments", side_effect=AssertionError("must not fetch comments")
        ):
            res_id_101 = pl.run_detection_pipeline(FAKE_KEY, channel_name=cid)
        self.assertEqual(res_id_101["failureStage"], "video_search")
        self.assertEqual(res_id_101["error"]["category"], "server_error")
        self.assertEqual(res_id_101["summary"]["estimatedSearchQuotaUsed"], 101)
        self.assertEqual(res_id_101["summary"]["estimatedQuotaUsed"], 101)

        # 5. @handle resolves (1), THEN video search fails (100) -> 101 units!
        def handle_then_fail(endpoint, params, api_key):
            if endpoint == ys.CHANNELS_ENDPOINT:
                return {"items": [{"id": cid, "snippet": {"title": "TEDx", "customUrl": "@tedx"}}]}
            raise YouTubeSearchError("Server error", status_code=500, reason="internalError")

        with patch.object(ys, "_api_get_json", side_effect=handle_then_fail):
            res_101 = pl.run_detection_pipeline(FAKE_KEY, channel_name="@TEDx")
        self.assertEqual(res_101["failureStage"], "video_search")
        self.assertEqual(res_101["summary"]["estimatedSearchQuotaUsed"], 101)
        self.assertEqual(res_101["summary"]["estimatedQuotaUsed"], 101)

    def test_empty_not_found_and_ambiguous_remain_non_error_outcomes(self) -> None:
        with patch.object(ys, "_api_get_json", return_value={"items": []}):
            res_empty = pl.run_detection_pipeline(FAKE_KEY, keyword="nothing")
        self.assertEqual(res_empty["status"], "ok")
        self.assertTrue(res_empty["executionCompleted"])
        self.assertIsNone(res_empty["error"])

        with patch.object(ys, "_api_get_json", return_value={"items": []}):
            res_nf = pl.run_detection_pipeline(FAKE_KEY, channel_name="MissingChannelXYZ")
        self.assertEqual(res_nf["status"], "channel_not_found")
        self.assertTrue(res_nf["executionCompleted"])
        self.assertIsNone(res_nf["error"])

        amb_items = [
            {"id": {"channelId": "UC" + "1" * 22}, "snippet": {"channelTitle": "News A"}},
            {"id": {"channelId": "UC" + "2" * 22}, "snippet": {"channelTitle": "News B"}},
        ]
        with patch.object(ys, "_api_get_json", return_value={"items": amb_items}):
            res_amb = pl.run_detection_pipeline(FAKE_KEY, channel_name="News")
        self.assertEqual(res_amb["status"], "ambiguous_channel")
        self.assertTrue(res_amb["executionCompleted"])
        self.assertIsNone(res_amb["error"])
        self.assertEqual(len(res_amb["channelOptions"]), 2)

    def test_error_sanitization_redacts_key_query_param(self) -> None:
        leaked = f"Failed GET https://www.googleapis.com/youtube/v3/search?q=test&key={FAKE_KEY}&part=snippet"
        sanitized = ys.sanitize_message(leaked, "")
        self.assertNotIn(FAKE_KEY, sanitized)
        self.assertIn("key=[REDACTED]", sanitized)

        sanitized_known = ys.sanitize_message(f"bad {FAKE_KEY}", FAKE_KEY)
        self.assertEqual(sanitized_known, "bad [REDACTED]")

    def test_cli_json_and_exit_codes_for_search_failure_and_non_errors(self) -> None:
        with patch.object(cli, "load_api_key", return_value=FAKE_KEY), patch.object(
            ys, "urlopen", side_effect=_http_error(503, "backendError", f"Down key={FAKE_KEY}")
        ):
            buf_j = io.StringIO()
            with contextlib.redirect_stdout(buf_j):
                rc_j = cli.main(["--keyword", "test", "--json"])
            parsed = json.loads(buf_j.getvalue())
            self.assertEqual(rc_j, 1)
            self.assertEqual(parsed["status"], "search_failed")
            self.assertEqual(parsed["failureStage"], "video_search")
            self.assertEqual(parsed["error"]["category"], "server_error")
            self.assertFalse(parsed["executionCompleted"])
            self.assertNotIn(FAKE_KEY, buf_j.getvalue())

            buf_t = io.StringIO()
            with contextlib.redirect_stdout(buf_t):
                rc_t = cli.main(["--keyword", "test"])
            self.assertEqual(rc_t, 1)
            self.assertIn("Failure Stage           : video_search", buf_t.getvalue())
            self.assertIn("server_error", buf_t.getvalue())
            self.assertNotIn(FAKE_KEY, buf_t.getvalue())

        # Empty search stays exit code 0 in CLI
        with patch.object(cli, "load_api_key", return_value=FAKE_KEY), patch.object(
            ys, "_api_get_json", return_value={"items": []}
        ):
            buf_ok = io.StringIO()
            with contextlib.redirect_stdout(buf_ok):
                rc_ok = cli.main(["--keyword", "nothing", "--json"])
            self.assertEqual(rc_ok, 0)
            self.assertEqual(json.loads(buf_ok.getvalue())["status"], "ok")


if __name__ == "__main__":
    unittest.main()
