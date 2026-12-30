"""Local reporting, RSS selection and privacy-aware logging."""

from __future__ import annotations

import argparse
import datetime as dt
import logging
import os
import re
import sys
import tempfile
from dataclasses import dataclass
from logging.handlers import RotatingFileHandler
from pathlib import Path
from urllib.parse import quote_plus

from bs4 import BeautifulSoup
from dotenv import load_dotenv

from rss_reader import FeedError, is_web_url, read_feed

ROOT = Path(__file__).resolve().parent
log = logging.getLogger("news")


class ReportError(Exception):
    """A message safe to print without request or response bodies."""


def configure_logging():
    folder = ROOT / "logs"
    folder.mkdir(exist_ok=True)
    log.setLevel(logging.INFO)
    log.propagate = False
    for handler in list(log.handlers):
        log.removeHandler(handler)
        handler.close()
    for handler in (
        RotatingFileHandler(folder / "run.log", maxBytes=2_000_000, backupCount=3, encoding="utf-8"),
        logging.StreamHandler(sys.stderr),
    ):
        handler.setFormatter(logging.Formatter("%(asctime)s %(levelname)s %(message)s"))
        log.addHandler(handler)


def options(description):
    parser = argparse.ArgumentParser(description=description)
    parser.add_argument("--preview", action="store_true", help="只读取 RSS 并保存本地索引，跳过 OpenAI 和 Google Docs")
    parser.add_argument("--local-only", action="store_true", help="本次不上传 Google Docs，仍按配置调用 OpenAI")
    args = parser.parse_args()
    load_dotenv(ROOT / ".env", interpolate=False)
    configure_logging()
    return args


def integer(name, default, maximum):
    try:
        value = int(os.getenv(name, str(default)))
        if 1 <= value <= maximum:
            return value
    except ValueError:
        pass
    raise ReportError(f"{name} 需要填写 1 到 {maximum} 的整数。")


def windows():
    primary = integer("NEWS_LOOKBACK_HOURS", 24, 48)
    extended = integer("FALLBACK_LOOKBACK_HOURS", 48, 48)
    if extended < primary:
        raise ReportError("FALLBACK_LOOKBACK_HOURS 不能小于 NEWS_LOOKBACK_HOURS。")
    return primary, extended


def report_language():
    language = os.getenv("REPORT_LANGUAGE", "").strip().lower() or "zh"
    if language not in {"zh", "en"}:
        raise ReportError("REPORT_LANGUAGE 仅支持 zh 或 en。Use zh for Chinese or en for English.")
    return language


def report_title(default, english_default=None, *, language="zh"):
    prefix = os.getenv("DOC_TITLE_PREFIX", "").strip() or default
    # Older .env files explicitly set the Chinese default. Keep custom titles.
    if language == "en" and prefix == default and english_default:
        prefix = english_default
    if len(prefix) > 100 or re.search(r'[<>:"/\\|?*\x00-\x1f]', prefix):
        raise ReportError("DOC_TITLE_PREFIX 须为不含路径或特殊文件名字符的短标题。")
    suffix = "_en" if language == "en" else ""
    return f"{prefix}_{dt.date.today().isoformat()}{suffix}"


@dataclass
class Article:
    title: str
    url: str
    source: str
    published: dt.datetime
    summary: str

    def age_hours(self, now):
        return (now - self.published).total_seconds() / 3600

    def display_source(self, language):
        return self.source or ("Unknown" if language == "en" else "未知")

    def citation(self, language):
        source = self.display_source(language)
        if language == "en":
            return f"- Time: {self.display_time()}\n- Source: {source}\n- URL: {self.url}"
        return f"- 时间：{self.display_time()}\n- 来源：{source}\n- URL：{self.url}"

    def display_time(self):
        return self.published.astimezone(dt.timezone.utc).strftime("%Y-%m-%d %H:%M UTC")


def clean_html(text):
    if "<" in text or "&" in text:
        text = BeautifulSoup(text, "html.parser").get_text(" ", strip=True)
    return " ".join(text.split())


def google_news_url(query):
    locale = "&".join(
        f"{key}={quote_plus(os.getenv('GOOGLE_NEWS_' + key.upper(), default))}"
        for key, default in (("hl", "en-US"), ("gl", "US"), ("ceid", "US:en"))
    )
    return f"https://news.google.com/rss/search?q={quote_plus(query)}%20when%3A2d&{locale}"


def parse_entry(entry):
    title = clean_html(entry.get("title") or "")
    url = entry.get("link") or entry.get("id") or ""
    date = entry.get("published_parsed") or entry.get("updated_parsed")
    if not title or not is_web_url(url) or not date:
        return None
    try:
        published = dt.datetime(*date[:6], tzinfo=dt.timezone.utc)
    except (ValueError, TypeError):
        return None
    source = clean_html((entry.get("source") or {}).get("title") or "")
    if " - " in title:
        headline, suffix = title.rsplit(" - ", 1)
        if suffix == source or ("news.google.com/" in url and not source):
            title, source = headline, suffix
    summary = clean_html(entry.get("summary") or entry.get("description") or "")
    return Article(title[:400], url, source[:150], published, summary[:1200])


def collect(urls, primary, extended, threshold, limit, score):
    now = dt.datetime.now(dt.timezone.utc)
    unique = {}
    for number, url in enumerate(urls, 1):
        try:
            feed = read_feed(url)
        except FeedError:
            log.warning("第 %d 个 RSS 源读取失败，已跳过。", number)
            continue
        for entry in feed.entries:
            article = parse_entry(entry)
            if not article or not 0 <= article.age_hours(now) <= extended:
                continue
            key = re.sub(r"[\W_]+", "", article.title.casefold())
            if key and (key not in unique or article.published > unique[key].published):
                unique[key] = article
    recent = [a for a in unique.values() if a.age_hours(now) <= primary]
    used = primary
    if len(recent) < threshold:
        recent = list(unique.values())
        used = extended
    if not recent:
        raise ReportError("没有符合时间范围的新闻，请检查网络、RSS 来源和时间设置。")
    ranked = sorted(recent, key=lambda item: score(item, now), reverse=True)
    log.info("检索范围 %d 小时，候选 %d 条。", used, min(limit, len(ranked)))
    return ranked[:limit], used


def index_report(title, articles, *, language="zh"):
    note = ("RSS headlines and sources only. No model analysis is included."
            if language == "en" else "仅列出 RSS 标题和来源，未进行模型分析。")
    lines = [f"# {title}", "", note]
    for i, article in enumerate(articles, 1):
        lines.extend(["", f"### {i}. {article.title}", article.citation(language)])
    return "\n".join(lines)


def save_report(title, body, *, upload, folder):
    # A failed write must not truncate an earlier report from the same day.
    output = ROOT / "output"
    output.mkdir(exist_ok=True)
    target = output / f"{title}.md"
    with tempfile.NamedTemporaryFile(dir=output, delete=False, suffix=".tmp") as temp:
        path = Path(temp.name)
    try:
        path.write_text(body.rstrip() + "\n", encoding="utf-8")
        path.replace(target)
    finally:
        path.unlink(missing_ok=True)
    print(f"已保存 {target.relative_to(ROOT)}")
    log.info("本地 Markdown 已保存。")
    if upload:
        from google_docs import create_google_doc, GoogleDocsError
        try:
            url = create_google_doc(title, body, os.getenv("DRIVE_FOLDER_NAME", "").strip() or folder)
        except GoogleDocsError as exc:
            raise ReportError(f"Google 写入失败，本地报告已保留。{exc}") from None
        print(f"Google Docs: {url}")
        log.info("Google Docs 已写入。")


def should_upload(args):
    return not args.preview and not args.local_only and os.getenv("SAVE_TO_GOOGLE", "").strip().lower() == "true"


def run_job(job):
    try:
        job()
    except ReportError as exc:
        log.error("%s", exc)
        return 1
    except Exception as exc:
        log.error("运行中断（%s），请检查依赖、配置和读写权限。", type(exc).__name__)
        return 1
    return 0
