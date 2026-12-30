"""Exercise the CLI orchestration with no network or real configuration."""

import datetime as dt
import os
import unittest
from types import SimpleNamespace
from unittest.mock import patch

import daily_global_news as app
from news_utils import Article, ReportError


class JobTests(unittest.TestCase):
    def setUp(self):
        now = dt.datetime.now(dt.timezone.utc)
        self.articles = [
            Article(f"示例{i}", f"https://example.org/{i}", "Test", now, "") for i in range(8)
        ]
        self.args = SimpleNamespace(preview=False, local_only=False)
        self.start(patch.dict(os.environ, {"OPENAI_API_KEY": "mock", "SAVE_TO_GOOGLE": "true"}, clear=True))
        self.start(patch.object(app, "options", return_value=self.args))
        self.collect = self.start(patch.object(app, "collect", return_value=(self.articles, 24)))
        self.write = self.start(patch.object(app, "save_report"))
        self.model = self.start(patch.object(app, "request_report", return_value="摘要"))
        self.start(patch.object(app, "ROOT"))
        app.ROOT.__truediv__.return_value.exists.return_value = False

    def start(self, patcher):
        self.addCleanup(patcher.stop)
        return patcher.start()

    def test_preview_skips_model_and_cloud(self):
        self.args.preview = True
        app.job()
        self.model.assert_not_called()
        self.assertFalse(self.write.call_args.kwargs["upload"])
        title, body = self.write.call_args.args
        self.assertTrue(title.endswith("_预览"))
        self.assertEqual(body.count("- URL："), 8)

    def test_full_digest_uses_custom_title_and_respects_local_only(self):
        self.args.local_only = True
        os.environ["DOC_TITLE_PREFIX"] = "示例"
        app.job()
        title = self.model.call_args.args[1]
        self.assertTrue(title.startswith("示例_"))
        self.assertEqual(self.write.call_args.args, (title, "摘要"))
        self.assertFalse(self.write.call_args.kwargs["upload"])
        self.assertEqual(self.model.call_args.args[-2:], (5, 8))

    def test_key_required_before_fetch(self):
        os.environ.pop("OPENAI_API_KEY")
        with self.assertRaises(ReportError):
            app.job()
        self.collect.assert_not_called()
        self.write.assert_not_called()

    def test_too_few_items_does_not_call_model(self):
        self.collect.return_value = (self.articles[:4], 48)
        with self.assertRaises(ReportError):
            app.job()
        self.model.assert_not_called()
        self.write.assert_not_called()

    def test_feed_only_config_disables_default_queries(self):
        path = app.ROOT.__truediv__.return_value
        path.exists.return_value = True
        path.read_text.return_value = '{"google_news_queries": [], "additional_rss_feeds":["https://example.org/rss"]}'
        self.assertEqual(app.feed_urls(), ["https://example.org/rss"])

    def test_failed_model_does_not_publish(self):
        self.model.side_effect = ReportError("Invalid structure")
        with self.assertRaises(ReportError):
            app.job()
        self.write.assert_not_called()


if __name__ == "__main__":
    unittest.main()
