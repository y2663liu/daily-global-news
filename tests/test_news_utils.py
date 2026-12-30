"""Exercise the report pipeline without live feeds, credentials or a real output folder."""

import datetime as dt
import os
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch
from urllib.parse import parse_qs, urlsplit

import google_docs
import news_utils as news


NOW = dt.datetime(2026, 1, 5, 12, tzinfo=dt.timezone.utc)


class FixedTime(dt.datetime):
    @classmethod
    def now(cls, tz=None):
        return NOW.astimezone(tz)


def entry(title, age, **fields):
    return {
        "title": title,
        "link": "https://example.org/story",
        "published_parsed": (NOW - dt.timedelta(hours=age)).utctimetuple(),
        **fields,
    }


class SelectionTests(unittest.TestCase):
    def collect(self, *feeds, threshold=2, limit=20):
        urls = [f"https://example.org/{i}?key=private" for i in range(len(feeds))]
        results = [f if isinstance(f, Exception) else SimpleNamespace(entries=f) for f in feeds]
        with patch.object(news, "read_feed", side_effect=results), patch.object(news.dt, "datetime", FixedTime):
            return news.collect(urls, 24, 48, threshold, limit, lambda item, now: -item.age_hours(now))

    def test_deduplication_keeps_newest_across_feeds_and_ranks_before_limiting(self):
        articles, hours = self.collect(
            [entry("AI launch", 10), entry("Second", 6)],
            [entry("AI: Launch! - Daily", 1, source={"title": "Daily"}), entry("Third", 9)],
            limit=2,
        )
        self.assertEqual(hours, 24)
        self.assertEqual([item.title for item in articles], ["AI: Launch!", "Second"])
        self.assertEqual(articles[0].source, "Daily")

    def test_window_expands_only_when_too_few_unique_recent_articles(self):
        entries = [entry("Today", 24), entry("TODAY", 24), entry("Yesterday", 48),
                   entry("Expired", 49), entry("Future", -1)]
        articles, hours = self.collect(entries)
        self.assertEqual((hours, [item.title for item in articles]), (48, ["Today", "Yesterday"]))
        articles, hours = self.collect(entries, threshold=1)
        self.assertEqual((hours, [item.title for item in articles]), (24, ["Today"]))

    def test_skips_failed_source_without_logging_the_url(self):
        with self.assertLogs(news.log, level="WARNING") as messages:
            articles, _ = self.collect(news.FeedError("private"), [entry("Available", 1)])
        self.assertEqual(articles[0].title, "Available")
        self.assertNotIn("private", " ".join(messages.output))

    def test_no_usable_candidates_raises_report_error(self):
        with self.assertRaises(news.ReportError):
            self.collect([entry("No date", 1, published_parsed=None), entry("Bad date", 1, published_parsed=(2026, 15, 1)),
                          entry("Unsafe", 1, link="file:///tmp/news"), entry("", 1), entry("Old", 60)])

    def test_clean_html_and_fallback_fields(self):
        item = news.parse_entry({
            "title": "<b>Science</b> - Example",
            "id": "https://news.google.com/example",
            "updated_parsed": NOW.utctimetuple(),
            "description": "News &amp; <i>research</i>",
        })
        self.assertEqual((item.title, item.source, item.summary), ("Science", "Example", "News & research"))
        self.assertIn("2026-01-05 12:00 UTC", news.index_report("Daily", [item]))


class ConfigurationTests(unittest.TestCase):
    @patch.dict(os.environ, {}, clear=True)
    def test_hours_are_bounded_and_ordered(self):
        self.assertEqual(news.windows(), (24, 48))
        for value in ("", "no", "0", "-1", "49"):
            with self.subTest(value=value), patch.dict(os.environ, NEWS_LOOKBACK_HOURS=value):
                with self.assertRaises(news.ReportError):
                    news.windows()
        with patch.dict(os.environ, FALLBACK_LOOKBACK_HOURS="12"), self.assertRaises(news.ReportError):
            news.windows()

    @patch.dict(os.environ, {}, clear=True)
    def test_title_rejects_paths_and_control_characters(self):
        self.assertEqual(news.report_title("日报"), f"日报_{dt.date.today().isoformat()}")
        for prefix in ("../outside", r"..\outside", "C:report", "a\nb", "a*?", "a" * 101):
            with self.subTest(prefix=prefix), patch.dict(os.environ, DOC_TITLE_PREFIX=prefix):
                with self.assertRaises(news.ReportError):
                    news.report_title("Daily")

    @patch.dict(os.environ, {"GOOGLE_NEWS_HL": "zh-CN"}, clear=True)
    def test_search_parameters_are_encoded(self):
        query = parse_qs(urlsplit(news.google_news_url("R&D + AI")).query)
        self.assertEqual(query["q"], ["R&D + AI when:2d"])
        self.assertEqual(query["hl"], ["zh-CN"])

    @patch.dict(os.environ, {}, clear=True)
    def test_export_requires_opt_in_and_respects_both_local_modes(self):
        args = SimpleNamespace(preview=False, local_only=False)
        self.assertFalse(news.should_upload(args))
        os.environ["SAVE_TO_GOOGLE"] = "TRUE"
        self.assertTrue(news.should_upload(args))
        for preview, local_only in ((True, False), (False, True), (True, True)):
            self.assertFalse(news.should_upload(SimpleNamespace(preview=preview, local_only=local_only)))

    def test_unexpected_error_is_sanitized_and_returns_failure(self):
        def fail():
            raise OSError("secret path")

        with self.assertLogs(news.log, level="ERROR") as messages:
            self.assertEqual(news.run_job(fail), 1)
        self.assertNotIn("secret path", " ".join(messages.output))


class SaveTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        root = Path(temp.name)
        self.path = root / "output" / "Daily.md"
        for mock in (patch.object(news, "ROOT", root), patch("builtins.print")):
            mock.start()
            self.addCleanup(mock.stop)

    def test_local_save_replaces_existing_report_without_upload(self):
        with patch.object(google_docs, "create_google_doc") as create:
            news.save_report("Daily", "old", upload=False, folder="News")
            news.save_report("Daily", "新内容\n\n", upload=False, folder="News")
            create.assert_not_called()
        self.assertEqual(self.path.read_text(encoding="utf-8"), "新内容\n")
        self.assertEqual(list(self.path.parent.iterdir()), [self.path])

    def test_failed_replace_preserves_previous_report_and_cleans_temp_file(self):
        self.path.parent.mkdir()
        self.path.write_text("old", encoding="utf-8")
        with patch.object(Path, "replace", side_effect=OSError), self.assertRaises(OSError):
            news.save_report("Daily", "new", upload=False, folder="News")
        self.assertEqual(self.path.read_text(encoding="utf-8"), "old")
        self.assertEqual(list(self.path.parent.iterdir()), [self.path])

    @patch.dict(os.environ, {"DRIVE_FOLDER_NAME": "Target"})
    def test_google_failure_leaves_complete_local_copy(self):
        with patch.object(google_docs, "create_google_doc", side_effect=google_docs.GoogleDocsError("failed")) as create:
            with self.assertRaises(news.ReportError):
                news.save_report("Daily", "content", upload=True, folder="News")
            create.assert_called_once_with("Daily", "content", "Target")
        self.assertEqual(self.path.read_text(encoding="utf-8"), "content\n")
