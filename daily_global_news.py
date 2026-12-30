"""Collect, rank and summarize international news in Chinese or English."""

import datetime as dt
import json
import os

from news_utils import (
    ROOT, Article, ReportError, collect, google_news_url, index_report, integer,
    options, report_language, report_title, run_job, save_report, should_upload, windows,
)
from report_writer import request_report

DEFAULT_GOOGLE_NEWS_QUERIES = [
    '(international politics OR geopolitics OR diplomacy OR election OR sanctions)',
    '(global economy OR central bank OR inflation OR trade OR tariffs OR debt)',
    '(security OR defense OR war OR military OR NATO OR cybersecurity)',
    '(technology OR artificial intelligence OR semiconductor OR chips OR quantum OR space)',
    '(industry OR supply chain OR energy OR oil OR shipping OR automaker OR pharma)',
    '(Reuters OR AP OR Bloomberg OR Financial Times) (world OR economy OR security)',
    '(IMF OR World Bank OR WTO OR OECD OR ECB OR Federal Reserve) (policy OR forecast OR rates)',
    '(European Union OR China OR United States OR India OR Japan OR Middle East) (policy OR security OR economy)',
]

AUTHORITATIVE_SOURCES = [
    "reuters",
    "associated press",
    "ap news",
    "bloomberg",
    "financial times",
    "wall street journal",
    "wsj",
    "nikkei asia",
    "the economist",
    "bbc",
    "dw",
    "france 24",
    "politico",
    "axios",
    "cnbc",
    "the guardian",
    "new york times",
    "washington post",
    "nature",
    "science",
    "mit technology review",
]

OFFICIAL_SOURCES = [
    "white house",
    "state department",
    "department of defense",
    "federal reserve",
    "european commission",
    "european central bank",
    "ecb",
    "nato",
    "united nations",
    "un news",
    "imf",
    "world bank",
    "wto",
    "oecd",
    "bank for international settlements",
    "bis",
]

HIGH_IMPACT_TERMS = [
    "sanction",
    "tariff",
    "rate cut",
    "rate hike",
    "central bank",
    "inflation",
    "recession",
    "war",
    "ceasefire",
    "missile",
    "nuclear",
    "defense",
    "military",
    "election",
    "treaty",
    "summit",
    "chip",
    "semiconductor",
    "artificial intelligence",
    "ai",
    "supply chain",
    "energy",
    "oil",
    "gas",
    "shipping",
    "cybersecurity",
    "merger",
    "acquisition",
    "bankruptcy",
    "earnings",
    "guidance",
]

LOW_VALUE_TERMS = [
    "opinion",
    "analysis:",
    "column",
    "what to watch",
    "explainer",
    "live updates",
    "photos",
    "video",
    "rumor",
    "could",
    "might",
    "tips",
    "how to",
]


def source_score(source: str) -> float:
    src = (source or "").lower()
    score = 0.0
    if any(x in src for x in AUTHORITATIVE_SOURCES):
        score += 10.0
    if any(x in src for x in OFFICIAL_SOURCES):
        score += 12.0
    return score


def rank_article(article: Article, now: dt.datetime) -> float:
    text = f"{article.title} {article.summary} {article.source}".lower()
    score = source_score(article.source)
    for term in HIGH_IMPACT_TERMS:
        if term in text:
            score += 2.2
    for term in LOW_VALUE_TERMS:
        if term in text:
            score -= 2.5
    age = article.age_hours(now)
    score += max(0, 14 - age / 2)
    if len(article.summary) > 80:
        score += 1.0
    return score


def feed_urls():
    path = ROOT / "config.json"
    try:
        config = json.loads(path.read_text(encoding="utf-8-sig")) if path.exists() else {}
    except (ValueError, OSError):
        raise ReportError("无法读取 config.json，请检查 JSON 语法和文件权限。") from None
    if not isinstance(config, dict):
        raise ReportError("config.json 应为 JSON 对象，请参考 config.example.json。")

    def strings(key, env, default):
        values = config.get(key, default)
        if not isinstance(values, list) or not all(isinstance(x, str) and x.strip() for x in values):
            raise ReportError(f"config.json 中的 {key} 应为字符串数组。")
        extra = os.getenv(env, "").split("|")
        return [x.strip() for x in values + extra if x.strip()]

    queries = strings("google_news_queries", "EXTRA_GOOGLE_NEWS_QUERIES", DEFAULT_GOOGLE_NEWS_QUERIES)
    feeds = strings("additional_rss_feeds", "EXTRA_RSS_FEEDS", [])
    if not queries and not feeds:
        raise ReportError("请至少配置一个 Google News 搜索词或公共 RSS 源。")
    return [google_news_url(q) for q in queries] + feeds


def build_report(articles, title, hours, *, language="zh"):
    if language == "en":
        instructions = f"""
Select 5 to 8 distinct international stories from the last {hours} hours.
Cover politics, the economy, security, technology and industry. Prefer primary and named sources.
Avoid duplicate events, commentary and unverified rumors. Mark stories older than 24 hours as background.
Use exactly these Markdown sections in this order.

## Overview
Summarize the most important international development in one sentence.

## Top stories
Repeat the following template for each story. Use consecutive numbers for the headlines, starting at 1.
For Source ID, replace N with the selected candidate's integer id from the JSON.
### 1. English headline
- Source ID: N
- Summary: Describe the participants, actions and context using only the available evidence.
- Importance: Give a score from 1 to 10 and a reason.
- Why it matters:
- Who is affected:
- What to watch:
- Keywords:

## Trends
Identify trends supported by the reporting.
## Risks and opportunities
Distinguish observed changes from possible effects.
## Tomorrow's watchlist
List events, institutions or indicators to follow.
"""
    else:
        instructions = f"""
从最近 {hours} 小时的候选中选出 5 到 8 条不同的国际新闻，关注政治、经济、安全、科技和产业。
优先选择一手信息和具名来源，避免重复事件、评论和未经证实的传闻。
对超过 24 小时的报道注明补充。严格使用下列 Markdown 二级标题和顺序，不添加其他章节。

## 一句话总览
一句话概括最重要的国际变化。

## 今日核心新闻
按下列模板逐条输出，序号从 1 递增。N 替换为实际数字，来源编号采用 JSON 的 id。
### N. 中文标题
- 来源编号：N
- 事件摘要：用简明中文说明参与方、行动和背景，资料不足时不要扩写。
- 重要性评分：给出 1 到 10 分及理由
- 为什么重要：
- 影响对象：
- 后续观察点：
- 关键词：

## 今日趋势信号
列出有报道支持的趋势。
## 风险与机会
区分已经发生的变化与潜在影响。
## 明日观察清单
列出值得核实的事件、机构或指标。
"""
    sections = [line[3:] for line in instructions.splitlines() if line.startswith("## ")]
    return request_report(articles, title, instructions, sections, 5, 8, language=language)


def job():
    args = options("每日国际要闻")
    language = report_language()
    if not args.preview and not os.getenv("OPENAI_API_KEY", "").strip():
        raise ReportError("请配置 OPENAI_API_KEY，或使用 --preview 只生成本地索引。")
    title = report_title("每日国际要闻", "Daily Global News", language=language)
    threshold = integer("MIN_CANDIDATES_BEFORE_FALLBACK", 16, 100)
    limit = integer("MAX_CANDIDATES_FOR_OPENAI", 60, 100)
    articles, hours = collect(feed_urls(), *windows(), threshold, limit, rank_article)
    if args.preview:
        title += "_preview" if language == "en" else "_预览"
        body = index_report(title, articles[:8], language=language)
    else:
        if len(articles) < 5:
            raise ReportError("候选少于 5 条，未调用模型。请增加来源或扩大时间范围。")
        body = build_report(articles, title, hours, language=language)
    save_report(title, body, upload=should_upload(args), folder="Global Daily News")


if __name__ == "__main__":
    raise SystemExit(run_job(job))
