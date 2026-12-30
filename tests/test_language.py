"""Exercise language selection from a temporary .env through to saved reports."""

import datetime as dt
import os
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import daily_global_news as app
import google_docs
import local_scheduler
import news_utils as news


class LanguageTests(unittest.TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.root = Path(directory.name)
        self.output = self.root / "output"
        self.today = dt.date.today().isoformat()
        self.start(patch.object(news, "ROOT", self.root))
        self.start(patch.object(app, "ROOT", self.root))
        self.start(patch.object(news, "configure_logging"))
        self.start(patch("builtins.print"))
        articles = [
            news.Article(f"原文{i}", f"https://example.org/{i}", "Example" if i else "",
                         dt.datetime.now(dt.timezone.utc), "")
            for i in range(5)
        ]
        self.collect = self.start(patch.object(app, "collect", return_value=(articles, 24)))
        self.model = self.start(patch.object(app, "request_report", return_value="English summary"))
        self.upload = self.start(patch.object(google_docs, "create_google_doc"))

    def start(self, patcher):
        self.addCleanup(patcher.stop)
        return patcher.start()

    def generate(self, settings, *flags, **environment):
        (self.root / ".env").write_text(settings, encoding="utf-8")
        # Each invocation reads the file as a fresh CLI process would.
        with patch.dict(os.environ, environment, clear=True), patch.object(sys, "argv", ["news", *flags]):
            app.job()

    def test_preview_defaults_to_chinese_and_keeps_original_headlines(self):
        for setting in ("", "REPORT_LANGUAGE=", "REPORT_LANGUAGE=zh"):
            with self.subTest(setting=setting):
                self.generate(setting, "--preview")
                path = self.output / f"每日国际要闻_{self.today}_预览.md"
                self.assertIn("- 来源：Example", path.read_text(encoding="utf-8"))
                path.unlink()
        self.generate("REPORT_LANGUAGE=EN\nDOC_TITLE_PREFIX=每日国际要闻\nSAVE_TO_GOOGLE=true", "--preview")
        path = self.output / f"Daily Global News_{self.today}_en_preview.md"
        body = path.read_text(encoding="utf-8")
        self.assertIn("### 1. 原文0", body)
        self.assertIn("- Time: ", body)
        self.assertIn("- Source: Example", body)
        self.assertIn("- Source: Unknown", body)
        self.assertIn("- URL: https://example.org/0", body)
        self.model.assert_not_called()
        self.upload.assert_not_called()

    def test_custom_prefix_keeps_both_languages_and_exports_the_english_body(self):
        settings = "OPENAI_API_KEY=mock\nDOC_TITLE_PREFIX=Brief\nSAVE_TO_GOOGLE=true\n"
        self.model.return_value = "中文摘要"
        self.generate(settings + "REPORT_LANGUAGE=zh", "--local-only")
        self.model.return_value = "English summary"
        self.generate(settings + "REPORT_LANGUAGE=en")
        self.assertEqual(self.model.call_args.kwargs["language"], "en")
        _, model_title, instructions, sections, *_ = self.model.call_args.args
        self.assertNotRegex(instructions + "".join(sections), r"[\u4e00-\u9fff]")
        title = f"Brief_{self.today}"
        self.assertEqual(model_title, f"{title}_en")
        self.assertEqual((self.output / f"{title}.md").read_text(encoding="utf-8").strip(), "中文摘要")
        self.assertEqual((self.output / f"{title}_en.md").read_text(encoding="utf-8").strip(), "English summary")
        self.upload.assert_called_once_with(f"{title}_en", "English summary", "Global Daily News")

    def test_invalid_language_stops_before_any_external_call(self):
        with self.assertRaisesRegex(news.ReportError, "REPORT_LANGUAGE"):
            self.generate("REPORT_LANGUAGE=invalid\nOPENAI_API_KEY=mock\nSAVE_TO_GOOGLE=true")
        self.collect.assert_not_called()
        self.model.assert_not_called()
        self.upload.assert_not_called()
        self.assertFalse(self.output.exists())

    def test_scheduler_does_not_cache_report_language_in_child_environment(self):
        (self.root / ".env").write_text("REPORT_LANGUAGE=en\nRUN_AT=07:45\n", encoding="utf-8")
        with (
            patch.dict(os.environ, {}, clear=True),
            patch.object(local_scheduler, "ROOT", self.root),
            patch.object(local_scheduler, "schedule") as scheduler,
        ):
            scheduler.run_pending.side_effect = KeyboardInterrupt
            local_scheduler.main()
            scheduler.every.return_value.day.at.assert_called_once_with("07:45")
            self.assertNotIn("REPORT_LANGUAGE", os.environ)

    def test_environment_overrides_dotenv(self):
        self.generate("REPORT_LANGUAGE=en", "--preview", REPORT_LANGUAGE="zh")
        self.assertTrue((self.output / f"每日国际要闻_{self.today}_预览.md").exists())


if __name__ == "__main__":
    unittest.main()
