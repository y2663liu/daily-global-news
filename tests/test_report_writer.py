"""Offline checks for model input, structured output and local attribution."""

import datetime as dt
import json
import os
import unittest
from unittest.mock import Mock, patch

import report_writer as writer
from news_utils import Article, ReportError


TITLE = "测试日报"
SECTIONS = ["总览", "核心新闻", "观察"]
BODY = """# 测试日报
## 总览
两条虚构新闻。
## 核心新闻
### 1. 乙
- 来源编号：2
### 2. 甲
- 来源编号: 1
## 观察
待核实。"""


class ReportWriterTests(unittest.TestCase):
    def setUp(self):
        self.articles = [
            Article(f"标题{i}", f"https://example.org/{i}", f"媒体{i}",
                    dt.datetime(2026, 1, i, tzinfo=dt.timezone.utc), f"摘要{i}")
            for i in (1, 2, 3)
        ]
        env = patch.dict(os.environ, {}, clear=True)
        env.start()
        self.addCleanup(env.stop)
        factory = patch.object(writer, "OpenAI")
        self.client = factory.start().return_value
        self.addCleanup(factory.stop)

    def render(self, body):
        return writer.render_report(body, TITLE, self.articles, SECTIONS, 2, 2)

    def request(self):
        return writer.request_report(self.articles, TITLE, "写两条。", SECTIONS, 2, 2)

    def test_local_citations_follow_selection_order(self):
        report = self.render(BODY)
        self.assertIn("### 1. 乙\n- 时间：2026-01-02 00:00 UTC\n- 来源：媒体2\n- URL：https://example.org/2", report)
        self.assertTrue(report.endswith("## 来源清单\n- 标题2：https://example.org/2\n- 标题1：https://example.org/1"))
        self.assertNotIn("来源编号", report)
        self.assertNotIn("https://example.org/3", report)

    def test_requires_one_distinct_valid_id_per_story(self):
        for bad_id in ("0", "4", "1", "01", "-1", "2.5", "二", ""):
            with self.subTest(bad_id=bad_id), self.assertRaises(ReportError):
                self.render(BODY.replace("编号：2", "编号：" + bad_id))
        for body in (
            BODY.replace("- 来源编号：2", ""),
            BODY.replace("### 2. 甲\n", ""),
            BODY.replace("- 来源编号：2\n", "") + "\n- 来源编号：2",
            BODY.replace("### 2. 甲", "- 来源编号：3\n### 2. 甲"),
        ):
            with self.subTest(body=body), self.assertRaises(ReportError):
                self.render(body)

    def test_rejects_unverified_urls_and_markup(self):
        for content in (
            "http://example.org", "HTTPS://example.org", "<a>原文</a>", chr(96) * 3,
            "[原文](//example.org/story)", "[原文][1]\n[1]: //example.org/story",
        ):
            with self.subTest(content=content), self.assertRaises(ReportError):
                self.render(BODY + "\n" + content)

    def test_rejects_wrong_title_sections_or_story_count(self):
        for body in (
            BODY.replace(TITLE, "其他标题"),
            BODY.replace("## 观察", "## 总结"),
            BODY.split("## 观察")[0],
            BODY + "\n## 额外章节",
            BODY.replace("### 1. 乙\n- 来源编号：2\n", ""),
        ):
            with self.subTest(body=body), self.assertRaises(ReportError):
                self.render(body)

    def test_responses_request_excludes_urls_and_disables_storage(self):
        create = self.client.responses.create
        create.return_value = Mock(status="completed", output_text=BODY)
        self.assertEqual(self.request(), self.render(BODY))
        kwargs = create.call_args.kwargs
        self.assertIs(kwargs["store"], False)
        user = kwargs["input"][1]["content"]
        self.assertNotIn("https://example.org/", user)
        candidates = json.loads(user.split("候选 JSON：\n")[1])
        self.assertEqual([item["id"] for item in candidates], [1, 2, 3])
        self.assertEqual(candidates[1]["summary"], "摘要2")
        self.client.chat.completions.create.assert_not_called()

    def test_chat_honors_model_and_token_budget(self):
        os.environ.update(OPENAI_API_MODE="chat", OPENAI_MODEL="example-model", OPENAI_MAX_OUTPUT_TOKENS="1200")
        create = self.client.chat.completions.create
        create.return_value.choices = [Mock(finish_reason="stop", message=Mock(content=BODY))]
        self.assertEqual(self.request(), self.render(BODY))
        kwargs = create.call_args.kwargs
        self.assertEqual(kwargs["model"], "example-model")
        self.assertEqual(kwargs["max_completion_tokens"], 1200)
        self.assertIs(kwargs["store"], False)
        self.client.responses.create.assert_not_called()

    def test_incomplete_responses_are_never_published(self):
        self.client.responses.create.return_value = Mock(status="incomplete", output_text=BODY)
        with self.assertRaises(ReportError):
            self.request()
        os.environ["OPENAI_API_MODE"] = "chat"
        self.client.chat.completions.create.return_value.choices = [Mock(finish_reason="length", message=Mock(content=BODY))]
        with self.assertRaises(ReportError):
            self.request()

    def test_english_prompt_and_local_sources_with_both_apis(self):
        title = "Brief_2026-01-02_en"
        sections = ["Overview", "Top stories", "Trends"]
        text = (f"# {title}\n## Overview\nTwo events.\n## Top stories\n"
                "### 1. Second event\n- Source ID: 2\n### 2. First event\n- Source ID: 1\n"
                "## Trends\nTo be confirmed.")
        self.articles[0].source = ""
        self.client.responses.create.return_value = Mock(status="completed", output_text=text)
        self.client.chat.completions.create.return_value.choices = [
            Mock(finish_reason="stop", message=Mock(content=text))
        ]
        for mode in ("responses", "chat"):
            with self.subTest(mode=mode):
                os.environ["OPENAI_API_MODE"] = mode
                result = writer.request_report(self.articles, title, "Write in English.", sections, 2, 2, language="en")
                if mode == "chat":
                    messages = self.client.chat.completions.create.call_args.kwargs["messages"]
                else:
                    messages = self.client.responses.create.call_args.kwargs["input"]
                self.assertIn("English", messages[0]["content"])
                self.assertIn("- Source ID: N", messages[0]["content"])
                self.assertIn(f"# {title}", messages[1]["content"])
                self.assertNotIn("https://example.org", messages[1]["content"])
                self.assertIn("- Time: 2026-01-02 00:00 UTC\n- Source: 媒体2\n- URL: https://example.org/2", result)
                self.assertIn("- Source: Unknown", result)
                self.assertNotIn("Source ID:", result)
                self.assertTrue(result.endswith("## Sources\n- 标题2: https://example.org/2\n- 标题1: https://example.org/1"))

    def test_english_validates_ids_and_section_language(self):
        text = ("# Digest\n## Overview\nSummary\n## Top stories\n"
                "### 1. A\n- Source ID: 2\n### 2. B\n- Source ID: 1\n## Trends\nDone.")
        for invalid in ("- Source ID: 1", "- Source ID: 4", "- 来源编号：2", "", "- Source ID: 2\n- Source ID: 3"):
            with self.subTest(invalid=invalid), self.assertRaises(ReportError):
                writer.render_report(text.replace("- Source ID: 2", invalid), "Digest", self.articles,
                                     ["Overview", "Top stories", "Trends"], 2, 2, language="en")
        with self.assertRaises(ReportError):
            writer.render_report(text.replace("## Trends", "## 趋势"), "Digest", self.articles,
                                 ["Overview", "Top stories", "Trends"], 2, 2, language="en")

    def test_client_errors_hide_request_details(self):
        self.client.responses.create.side_effect = RuntimeError("private request payload")
        with self.assertRaises(ReportError) as error:
            self.request()
        self.assertNotIn("private request payload", str(error.exception))
        self.assertTrue(error.exception.__suppress_context__)


if __name__ == "__main__":
    unittest.main()
