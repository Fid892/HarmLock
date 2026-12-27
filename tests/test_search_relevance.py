"""Offline automated regression tests for HarmLock F3 Phase 1A search relevance.

Uses Python's built-in unittest module and mocked YouTube API responses only.
Makes zero live API calls and never reads .env.youtube.local.
"""

from datetime import datetime, timezone
import unicodedata
import unittest
from unittest.mock import patch

import youtube_detection_pipeline as pl
import youtube_search_service as ys

FAKE_KEY = "FAKE_TEST_KEY_00001"
FIXED_NOW = datetime(2026, 12, 26, 12, 0, 0, tzinfo=timezone.utc)


def _raw_video(
    video_id: str,
    title: str,
    description: str = "",
    channel_id: str = "UC" + "a" * 22,
    channel_name: str = "Test Channel",
    published_at: str = "2026-06-15T10:00:00Z",
) -> dict:
    return {
        "id": {"videoId": video_id},
        "snippet": {
            "title": title,
            "description": description,
            "channelId": channel_id,
            "channelTitle": channel_name,
            "publishedAt": published_at,
            "thumbnails": {"medium": {"url": f"https://img.example/{video_id}.jpg"}},
        },
    }


def _comment_result(video_id: str, text: str) -> dict:
    return {
        "status": "ok",
        "videoId": video_id,
        "comments": [
            {
                "videoId": video_id,
                "commentId": f"cmt_{video_id}",
                "authorName": "@viewer",
                "authorChannelId": "UCx",
                "commentText": text,
                "publishedAt": "2026-06-16T00:00:00Z",
                "updatedAt": "2026-06-16T00:00:00Z",
                "likeCount": 1,
                "replyCount": 0,
                "youtubeCommentUrl": f"https://www.youtube.com/watch?v={video_id}&lc=cmt_{video_id}",
            }
        ],
        "fetchedCount": 1,
        "pageTotalResults": 1,
        "duplicatesSkipped": 0,
        "pagesFetched": 1,
        "nextPageToken": None,
        "hasMore": False,
        "partial": False,
        "isComplete": True,
        "repeatedPageTokenDetected": False,
        "error": None,
        "message": "",
    }


class TestSearchRelevanceAndOrdering(unittest.TestCase):
    def test_person_only_search(self) -> None:
        captured = {}

        def fake_get(endpoint, params, api_key):
            captured.update(params)
            return {
                "items": [
                    _raw_video("vid00000001", "Unrelated Campus Update", "No mention here"),
                    _raw_video("vid00000002", "Malala Yousafzai Interview", "Speaking on girls"),
                ]
            }

        with patch.object(ys, "_api_get_json", side_effect=fake_get):
            res = ys.search_videos(FAKE_KEY, person_name="Malala Yousafzai", max_results=3)

        self.assertEqual(captured["q"], "Malala Yousafzai")
        self.assertEqual(captured["order"], "relevance")
        self.assertNotIn("publishedAfter", captured)
        self.assertEqual(res["totalResults"], 2)
        self.assertEqual(res["videos"][0]["videoId"], "vid00000002")
        self.assertEqual(res["videos"][0]["metadataMatch"]["matchLevel"], "strong")
        self.assertEqual(res["videos"][1]["videoId"], "vid00000001")
        self.assertEqual(res["videos"][1]["metadataMatch"]["matchLevel"], "uncertain")

    def test_keyword_only_search_preserves_youtube_order(self) -> None:
        captured = {}

        def fake_get(endpoint, params, api_key):
            captured.update(params)
            return {
                "items": [
                    _raw_video("vid00000001", "First YouTube Result", "cyberbullying"),
                    _raw_video("vid00000002", "Second YouTube Result", "awareness"),
                ]
            }

        with patch.object(ys, "_api_get_json", side_effect=fake_get):
            res = ys.search_videos(FAKE_KEY, keyword="cyberbullying awareness")

        self.assertEqual(captured["q"], "cyberbullying awareness")
        self.assertEqual(captured["order"], "relevance")
        self.assertEqual([v["videoId"] for v in res["videos"]], ["vid00000001", "vid00000002"])
        self.assertEqual(res["videos"][0]["metadataMatch"]["matchLevel"], "not_applicable")
        self.assertEqual(res["videos"][0]["metadataMatch"]["matchedKeywordTerms"], ["cyberbullying"])

    def test_combined_person_and_keyword_query_building(self) -> None:
        self.assertEqual(ys.build_search_query("Malala", "education"), "Malala education")
        self.assertEqual(
            ys.build_search_query("Malala Yousafzai", "education"),
            '"Malala Yousafzai" education',
        )
        self.assertEqual(
            ys.build_search_query('"Malala Yousafzai"', "education"),
            '"Malala Yousafzai" education',
        )
        # Single-word Malayalam name stays unquoted to allow suffixes.
        self.assertEqual(ys.build_search_query("മലയാളം", "വിദ്യാഭ്യാസം"), "മലയാളം വിദ്യാഭ്യാസം")

    def test_date_filtering_keeps_relevance_ordering_by_default(self) -> None:
        captured = {}

        def fake_get(endpoint, params, api_key):
            captured.update(params)
            return {
                "items": [
                    _raw_video("vid00000001", "Oxford University News", "Student event"),
                    _raw_video("vid00000002", "Panel mentions Malala", "About education"),
                ]
            }

        with patch.object(ys, "_api_get_json", side_effect=fake_get):
            res = ys.search_videos(
                FAKE_KEY,
                person_name="Malala",
                keyword="education",
                monitoring_mode="from-date",
                from_date="2026-01-01",
                now_utc=FIXED_NOW,
            )

        self.assertEqual(captured["publishedAfter"], "2026-01-01T00:00:00Z")
        self.assertEqual(captured["order"], "relevance")
        self.assertEqual(res["query"]["searchOrder"], "relevance")
        # Oxford upload is retained as "uncertain" and placed AFTER strong match.
        self.assertEqual(res["videos"][0]["videoId"], "vid00000002")
        self.assertEqual(res["videos"][0]["metadataMatch"]["matchLevel"], "strong")
        self.assertEqual(res["videos"][1]["videoId"], "vid00000001")
        self.assertEqual(res["videos"][1]["metadataMatch"]["matchLevel"], "uncertain")

    def test_explicit_date_order_still_supported_and_invalid_rejected(self) -> None:
        captured = {}

        def fake_get(endpoint, params, api_key):
            captured.update(params)
            return {"items": []}

        with patch.object(ys, "_api_get_json", side_effect=fake_get):
            ys.search_videos(
                FAKE_KEY,
                keyword="education",
                from_date="2026-01-01",
                now_utc=FIXED_NOW,
                search_order="date",
            )
        self.assertEqual(captured["order"], "date")

        with self.assertRaises(ValueError):
            ys.validate_search_inputs(keyword="education", search_order="views")
        with self.assertRaises(ValueError):
            pl.validate_pipeline_inputs(keyword="education", search_order="popular")

    def test_daily_mode_uses_relevance_order_and_24h_cutoff(self) -> None:
        captured = {}

        def fake_get(endpoint, params, api_key):
            captured.update(params)
            return {"items": []}

        with patch.object(ys, "_api_get_json", side_effect=fake_get):
            res = ys.search_videos(
                FAKE_KEY,
                keyword="cyberbullying",
                monitoring_mode="daily",
                now_utc=FIXED_NOW,
            )

        self.assertEqual(captured["publishedAfter"], "2026-12-25T12:00:00Z")
        self.assertEqual(captured["order"], "relevance")
        self.assertEqual(res["query"]["monitoring_mode"], "daily")

        with self.assertRaises(ValueError):
            ys.validate_search_inputs(
                keyword="cyberbullying",
                monitoring_mode="daily",
                from_date="2026-12-01",
                now_utc=FIXED_NOW,
            )

    def test_unicode_and_malayalam_metadata_matching(self) -> None:
        nfd_name = unicodedata.normalize("NFD", "José García")
        nfc_title = unicodedata.normalize("NFC", "Interview with José García on Safety")
        match_latin = ys.evaluate_video_relevance(
            {"title": nfc_title, "description": "", "channelName": "News"},
            person_name=nfd_name,
        )
        self.assertEqual(match_latin["matchLevel"], "strong")
        self.assertIn("title", match_latin["personMatchedIn"])

        ml_match = ys.evaluate_video_relevance(
            {
                "title": "സൈബർ സുരക്ഷാ ചർച്ച",
                "description": "രാഹുൽ സംസാരിക്കുന്നു",
                "channelName": "Kerala Talks",
            },
            person_name="രാഹുൽ",
            keyword="സൈബർ",
        )
        self.assertEqual(ml_match["matchLevel"], "weak")
        self.assertEqual(ml_match["personMatchedIn"], ["description"])
        self.assertEqual(ml_match["matchedKeywordTerms"], ["സൈബർ"])
        self.assertIn("does not prove", ml_match["disclaimer"])

    def test_strong_weak_uncertain_ranking_keeps_all_videos(self) -> None:
        videos = [
            _raw_video("vid00000001", "Oxford Daily Vlog", "General campus life"),
            _raw_video("vid00000002", "Education Summit", "Features Malala Yousafzai keynote"),
            _raw_video("vid00000003", "Malala Yousafzai on Education", "Full speech"),
            _raw_video("vid00000004", "Yousafzai Foundation News", "Charity event"),
        ]
        with patch.object(ys, "_api_get_json", return_value={"items": videos}):
            res = ys.search_videos(FAKE_KEY, person_name="Malala Yousafzai", keyword="education")

        ordered = [(v["videoId"], v["metadataMatch"]["matchLevel"]) for v in res["videos"]]
        self.assertEqual(len(ordered), 4)
        self.assertEqual(ordered[0], ("vid00000003", "strong"))
        self.assertEqual(ordered[1][1], "weak")
        self.assertEqual(ordered[2][1], "weak")
        self.assertEqual(ordered[3], ("vid00000001", "uncertain"))
        for v in res["videos"]:
            for forbidden in ("severity", "harmfulComments", "confidenceScore"):
                self.assertNotIn(forbidden, v)

    def test_channel_handle_and_channel_id_searches(self) -> None:
        calls = []
        cid = "UC" + "b" * 22

        def fake_handle(endpoint, params, api_key):
            calls.append((endpoint, params))
            if endpoint == ys.CHANNELS_ENDPOINT:
                return {"items": [{"id": cid, "snippet": {"title": "TEDx Talks", "customUrl": "@tedx"}}]}
            return {"items": [_raw_video("vid00000009", "TEDx Talk", channel_id=cid, channel_name="TEDx Talks")]}

        with patch.object(ys, "_api_get_json", side_effect=fake_handle):
            res_h = ys.search_videos(FAKE_KEY, channel_name="@TEDx", from_date="2026-01-01", now_utc=FIXED_NOW)
        self.assertEqual(res_h["selectedChannel"]["channelId"], cid)
        self.assertEqual(calls[1][1]["channelId"], cid)
        self.assertEqual(calls[1][1]["order"], "relevance")

        calls.clear()
        with patch.object(ys, "_api_get_json", side_effect=fake_handle):
            res_id = ys.search_videos(FAKE_KEY, channel_name=cid)
        # Explicit channel IDs are now verified via channels.list before search.list.
        self.assertEqual(len(calls), 2)
        self.assertEqual(calls[0][0], ys.CHANNELS_ENDPOINT)
        self.assertEqual(calls[0][1]["id"], cid)
        self.assertEqual(calls[1][0], ys.SEARCH_ENDPOINT)
        self.assertEqual(res_id["selectedChannel"]["channelId"], cid)

    def test_empty_search_results(self) -> None:
        with patch.object(ys, "_api_get_json", return_value={"items": []}):
            res = ys.search_videos(FAKE_KEY, keyword="nonexistenttopicxyz")
        self.assertEqual(res["status"], "ok")
        self.assertEqual(res["videos"], [])
        self.assertEqual(res["totalResults"], 0)

    def test_pipeline_prioritizes_stronger_matches_and_preserves_comments(self) -> None:
        ml_comment = "ഇത് വളരെ മോശം f*** behavior! 😡🔥"
        raw_items = [
            _raw_video("vid00000001", "Oxford News", "Unrelated campus item"),
            _raw_video("vid00000002", "Malala Education Speech", "About Malala and education"),
        ]
        fetched_order = []

        def fake_comments(api_key, video_id, **kwargs):
            fetched_order.append(video_id)
            return _comment_result(video_id, ml_comment)

        with patch.object(ys, "_api_get_json", return_value={"items": raw_items}), patch.object(
            pl, "fetch_video_comments", side_effect=fake_comments
        ):
            res = pl.run_detection_pipeline(
                FAKE_KEY,
                person_name="Malala",
                keyword="education",
                from_date="2026-01-01",
                max_videos=2,
                max_estimated_quota_units=102,
                now_utc=FIXED_NOW,
            )

        # 100 (search) + 1 (videos.list) + 1 (comment) = 102: pipeline MUST pick strong Malala match first!
        self.assertEqual(fetched_order, ["vid00000002"])
        self.assertEqual(res["summary"]["estimatedQuotaUsed"], 102)
        self.assertEqual(res["summary"]["videosSkippedBudget"], 1)
        self.assertEqual(res["videos"][0]["metadataMatch"]["matchLevel"], "strong")
        self.assertEqual(res["videos"][0]["comments"][0]["commentText"], ml_comment)
        self.assertEqual(res["videos"][1]["metadataMatch"]["matchLevel"], "uncertain")
        self.assertEqual(res["videos"][1]["commentStatus"], "skipped_budget_limit")
        self.assertEqual(res["mlClassificationStatus"], "pending")
        self.assertNotIn(FAKE_KEY, str(res))

    def test_quota_and_future_date_regressions(self) -> None:
        with self.assertRaises(ValueError):
            ys.validate_search_inputs(keyword="test", from_date="2099-01-01", now_utc=FIXED_NOW)
        # @handle and explicit channel ID require 101 units (1 verify + 100 video search).
        with self.assertRaises(ValueError):
            pl.validate_pipeline_inputs(channel_name="@TEDx", max_estimated_quota_units=100)
        with self.assertRaises(ValueError):
            pl.validate_pipeline_inputs(channel_name="UC" + "a" * 22, max_estimated_quota_units=100)
        self.assertEqual(pl.estimate_search_quota_units(""), 100)
        self.assertEqual(pl.estimate_search_quota_units("@TEDx"), 101)
        self.assertEqual(pl.estimate_search_quota_units("UC" + "a" * 22), 101)
        # Plain channel name runs candidate search only (100 units) until confirmed.
        self.assertEqual(pl.estimate_search_quota_units("News"), 100)
        self.assertEqual(ys.sanitize_message(f"bad {FAKE_KEY}", FAKE_KEY), "bad [REDACTED]")

    def test_prevents_false_substring_matches_for_short_names(self) -> None:
        videos = [
            _raw_video("vid00000001", "Annual Report 2026", "Summary of Annabelle highlights"),
            _raw_video("vid00000002", "Annabelle Trailer", "Horror movie preview"),
            _raw_video("vid00000003", "Interview with Ann", "Public discussion"),
        ]
        with patch.object(ys, "_api_get_json", return_value={"items": videos}):
            res = ys.search_videos(FAKE_KEY, person_name="Ann")

        by_id = {v["videoId"]: v["metadataMatch"] for v in res["videos"]}
        # All 3 videos are preserved (none silently discarded).
        self.assertEqual(len(res["videos"]), 3)
        self.assertEqual(res["videos"][0]["videoId"], "vid00000003")
        self.assertEqual(by_id["vid00000003"]["matchLevel"], "strong")
        self.assertEqual(by_id["vid00000003"]["personMatchedIn"], ["title"])

        # Neither "Annual Report" nor "Annabelle" matches "Ann".
        self.assertEqual(by_id["vid00000001"]["matchLevel"], "uncertain")
        self.assertEqual(by_id["vid00000001"]["matchedPersonTerms"], [])
        self.assertEqual(by_id["vid00000002"]["matchLevel"], "uncertain")
        self.assertEqual(by_id["vid00000002"]["matchedPersonTerms"], [])

    def test_quoted_person_name_matches_unquoted_title(self) -> None:
        match = ys.evaluate_video_relevance(
            {"title": "Malala Yousafzai Interview", "description": "", "channelName": "Global TV"},
            person_name='"Malala Yousafzai"',
        )
        self.assertEqual(match["matchLevel"], "strong")
        self.assertEqual(match["personMatchedIn"], ["title"])
        self.assertEqual(match["matchedPersonTerms"], ["malala", "yousafzai"])
        self.assertEqual(match["missingPersonTerms"], [])

    def test_rejects_punctuation_only_person_names_before_api_call(self) -> None:
        for bad_name in ("!!!", "...", '""', "   ---  ", "@#$%"):
            with self.subTest(bad_name=bad_name):
                with self.assertRaises(ValueError):
                    ys.validate_search_inputs(person_name=bad_name)
                with self.assertRaises(ValueError):
                    pl.validate_pipeline_inputs(person_name=bad_name)

        # Also rejected even when a valid keyword is supplied alongside it.
        with patch.object(ys, "_api_get_json", side_effect=AssertionError("must not call API")):
            with self.assertRaises(ValueError):
                ys.search_videos(FAKE_KEY, person_name="!!!", keyword="education")

    def test_malayalam_suffix_variations_are_weak_not_strong(self) -> None:
        cases = [
            ("രാഹുൽ", "രാഹുലിനെതിരെ ചർച്ച", "weak"),
            ("രാഹുൽ", "രാഹുലിനെക്കുറിച്ച് പ്രത്യേക റിപ്പോർട്ട്", "weak"),
            ("രാഹുൽ", "രാഹുലിന്റെ പ്രസംഗം", "weak"),
            ("രാഹുൽ", "രാഹുലിന് പിന്തുണ", "weak"),
            ("അനു", "അനുവിനെ കണ്ടുമുട്ടി", "weak"),
            ("രവി", "രവിയുടെ അഭിപ്രായം", "weak"),
            ("മലയാളം", "മലയാളത്തിൽ സൈബർ സുരക്ഷ", "weak"),
            ("രാഹുൽ", "രാഹുകാലം ഇന്ന്", "uncertain"),
            ("അനു", "അനുഭൂതി നിറഞ്ഞ ഗാനം", "uncertain"),
        ]
        # Exact uninflected title match remains strong.
        strong_ml = ys.evaluate_video_relevance(
            {"title": "രാഹുൽ സംസാരിക്കുന്നു", "description": "", "channelName": "Kerala"},
            person_name="രാഹുൽ",
        )
        self.assertEqual(strong_ml["matchLevel"], "strong")
        self.assertEqual(strong_ml["personMatchedIn"], ["title"])

        # Inflected Malayalam forms match conservatively as weak, never strong.
        for person, title, expected_level in cases:
            with self.subTest(person=person, title=title):
                match = ys.evaluate_video_relevance(
                    {"title": title, "description": "", "channelName": "News"},
                    person_name=person,
                )
                self.assertEqual(match["matchLevel"], expected_level)
                if expected_level == "weak":
                    self.assertEqual(match["personMatchedIn"], [])
                    self.assertEqual(match["matchedPersonTerms"], [person])
                else:
                    self.assertEqual(match["matchedPersonTerms"], [])

    def test_word_boundary_with_punctuation_and_unicode_combining_marks(self) -> None:
        # Punctuation around a valid name still produces a strong word match.
        m_punct = ys.evaluate_video_relevance(
            {"title": "Spotlight: (Ann) speaks!", "description": "", "channelName": "Studio"},
            person_name="Ann",
        )
        self.assertEqual(m_punct["matchLevel"], "strong")

        # Decomposed Malayalam chillu (ല + ് + ZWJ) still matches stem conservatively.
        decomposed_rahul = "രാഹുല\u0d4d\u200d"
        m_zwj = ys.evaluate_video_relevance(
            {"title": "രാഹുലിനെതിരെ പ്രതിഷേധം", "description": "", "channelName": "News"},
            person_name=decomposed_rahul,
        )
        self.assertEqual(m_zwj["matchLevel"], "weak")
        self.assertEqual(m_zwj["personMatchedIn"], [])

        # English keyword prefix must not falsely match longer unrelated words.
        m_kw = ys.evaluate_video_relevance(
            {"title": "Daily Schedule Update", "description": "", "channelName": "Info"},
            keyword="edu",
        )
        self.assertEqual(m_kw["matchLevel"], "not_applicable")
        self.assertEqual(m_kw["matchedKeywordTerms"], [])

    def test_rejects_invisible_combining_and_joiner_only_person_names(self) -> None:
        invalid_names = [
            ("\u200b", "zero-width space"),
            ("\u200c", "ZWNJ"),
            ("\u200d", "ZWJ"),
            ("\u200c\u200d\u200b\ufeff\u2060", "mixed invisible chars"),
            ("\u0301\u0308", "Latin combining marks only"),
            ("\u0d3e\u0d3f\u0d4d", "Malayalam vowel signs/virama only"),
            ("\u200d\u0d4d!!!", "ZWJ + combining mark + punctuation"),
            ("\u200b   ", "invisible char + spaces"),
            ("   \t\n  ", "whitespace only"),
            ("\u00a0\u2003", "Unicode spaces only"),
        ]
        for bad_name, label in invalid_names:
            with self.subTest(label=label):
                with self.assertRaises(ValueError):
                    ys.validate_search_inputs(person_name=bad_name)
                with self.assertRaises(ValueError):
                    pl.validate_pipeline_inputs(person_name=bad_name)

        # Invalid non-empty invisible/combining person inputs rejected even WITH valid keyword/channel.
        with patch.object(ys, "_api_get_json", side_effect=AssertionError("must not call API")):
            for bad_name in ("\u200d", "\u200c\u200b", "\u0d3e\u0d4d", "\u0301", "\u200d!!!"):
                with self.subTest(combined_bad=repr(bad_name)):
                    with self.assertRaises(ValueError):
                        ys.search_videos(FAKE_KEY, person_name=bad_name, keyword="education")
                    with self.assertRaises(ValueError):
                        ys.search_videos(FAKE_KEY, person_name=bad_name, channel_name="@TEDx")
                    with self.assertRaises(ValueError):
                        pl.run_detection_pipeline(FAKE_KEY, person_name=bad_name, keyword="education")

    def test_preserves_valid_multilingual_names_with_marks_and_joiners(self) -> None:
        valid_cases = [
            "രാഹുൽ",
            "രാഹുല\u0d4d\u200d",  # decomposed Malayalam chillu with virama + ZWJ
            "Malala Yousafzai",
            '"Malala Yousafzai"',
            "enthada Rahul",  # Manglish
            "مُحَمَّد",  # Arabic with diacritics (combining marks)
            "فاطمة",  # Arabic
            unicodedata.normalize("NFD", "José García"),  # accented Latin with combining marks
            "007",  # numeric identifier
        ]
        for name in valid_cases:
            with self.subTest(name=name):
                validated = ys.validate_search_inputs(person_name=name)
                # Legitimate combining marks and joiners are preserved unmodified.
                self.assertEqual(validated["person_name"], name.strip())


if __name__ == "__main__":
    unittest.main()
