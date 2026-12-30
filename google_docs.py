"""Optional Google Docs export for a locally generated Markdown report."""

from __future__ import annotations

import os
import re
import tempfile
from pathlib import Path
from typing import Any

from google.auth.transport.requests import Request
from google.oauth2.credentials import Credentials
from google_auth_oauthlib.flow import InstalledAppFlow
from googleapiclient.discovery import build

ROOT = Path(__file__).resolve().parent
CREDS_PATH = ROOT / "credentials.json"
TOKEN_PATH = ROOT / ".google-token.json"
SCOPES = ["https://www.googleapis.com/auth/drive.file"]
FOLDER_MIME = "application/vnd.google-apps.folder"
DOC_MIME = "application/vnd.google-apps.document"

FIELD_LABELS = (
    "时间", "来源", "URL", "事件摘要", "重要性评分", "重要性判断", "为什么重要",
    "影响对象", "产业影响", "机会判断", "风险/不确定性", "后续观察点", "关键词",
    "Time", "Source", "Summary", "Importance", "Why it matters", "Who is affected",
    "Industry impact", "Opportunities", "Risks and uncertainties", "What to watch", "Keywords",
)
FIELD_PATTERN = re.compile(r"^(?:" + "|".join(map(re.escape, FIELD_LABELS)) + r")[：:]")
HEADING_STYLES = ("TITLE", "HEADING_1", "HEADING_2", "HEADING_3")


class GoogleDocsError(RuntimeError):
    """Safe to display without exposing raw OAuth or API errors."""


def google_creds() -> Credentials:
    if TOKEN_PATH.exists():
        creds = Credentials.from_authorized_user_file(str(TOKEN_PATH))
        if set(creds.scopes or []) != set(SCOPES):
            raise GoogleDocsError("授权范围不匹配，请移走 .google-token.json 后重新授权。")
        if creds.valid:
            return creds
        if not creds.refresh_token:
            raise GoogleDocsError("授权已失效，请移走 .google-token.json 后重新授权。")
        creds.refresh(Request())
    else:
        if not CREDS_PATH.is_file():
            raise GoogleDocsError("缺少 credentials.json，请先配置 Google 桌面应用 OAuth 客户端。")
        flow = InstalledAppFlow.from_client_secrets_file(str(CREDS_PATH), SCOPES)
        creds = flow.run_local_server(host="127.0.0.1", port=0, authorization_prompt_message=None)

    # Create a private temporary file and replace the old cache only on success.
    with tempfile.NamedTemporaryFile(
        dir=TOKEN_PATH.parent, prefix=".google-token-", suffix=".json", delete=False
    ) as handle:
        temp_path = Path(handle.name)
    try:
        temp_path.write_text(creds.to_json(), encoding="utf-8")
        os.replace(temp_path, TOKEN_PATH)
    finally:
        temp_path.unlink(missing_ok=True)
    return creds


def get_or_create_folder(drive: Any, name: str) -> str:
    """Only folders visible to this OAuth app can be reused."""
    escaped = name.replace("\\", "\\\\").replace("'", "\\'")
    query = (
        f"name = '{escaped}' and mimeType = '{FOLDER_MIME}' "
        "and 'root' in parents and trashed = false"
    )
    files = drive.files()
    result = files.list(q=query, spaces="drive", fields="files(id)", pageSize=2).execute()
    matches = result.get("files", [])
    if len(matches) > 1:
        raise GoogleDocsError("云端硬盘中有多个同名文件夹，请设置唯一的 DRIVE_FOLDER_NAME。")
    if matches:
        return matches[0]["id"]
    folder = files.create(
        body={"name": name, "mimeType": FOLDER_MIME, "parents": ["root"]},
        fields="id",
    ).execute()
    return folder["id"]


def utf16_len(text: str) -> int:
    """Docs indexes count UTF-16 code units, including two for most emoji."""
    return len(text.encode("utf-16-le")) // 2


def build_format_requests(markdown: str) -> list[dict[str, Any]]:
    """Render the subset of Markdown used in the report in one Docs batch."""
    lines = []
    styles = []
    bullets = []
    start = 1
    for line in markdown.splitlines():
        text = line.rstrip()
        heading = re.match(r"^(#{1,4})\s+(.+)", text)
        bullet = text.startswith("- ")
        if heading:
            text = heading[2].strip()
        elif bullet:
            text = text[2:].strip()
        lines.append(text + "\n")
        end = start + utf16_len(text)
        span = {"startIndex": start, "endIndex": end}
        if heading and text:
            styles.append({"updateParagraphStyle": {
                "range": span,
                "paragraphStyle": {"namedStyleType": HEADING_STYLES[len(heading[1]) - 1]},
                "fields": "namedStyleType",
            }})
        if bullet and text:
            bullets.append({"createParagraphBullets": {
                "range": span, "bulletPreset": "BULLET_DISC_CIRCLE_SQUARE",
            }})
        label = FIELD_PATTERN.match(text)
        if label:
            styles.append({"updateTextStyle": {
                "range": {"startIndex": start, "endIndex": start + utf16_len(label[0])},
                "textStyle": {"bold": True}, "fields": "bold",
            }})
        for match in re.finditer(r"https?://[^\s）)]+", text):
            url = match[0].rstrip(".,;，。；")
            offset = start + utf16_len(text[:match.start()])
            styles.append({"updateTextStyle": {
                "range": {"startIndex": offset, "endIndex": offset + utf16_len(url)},
                "textStyle": {"link": {"url": url}}, "fields": "link",
            }})
        start = end + 1

    insert = {"insertText": {"location": {"index": 1}, "text": "".join(lines)}}
    # Creating bullets can change offsets. Apply them last, from bottom to top.
    return [insert, *styles, *reversed(bullets)]


def create_google_doc(title: str, markdown_body: str, folder_name: str) -> str:
    """Create exactly one new document in the target folder and return its URL."""
    if not all(value.strip() for value in (title, markdown_body, folder_name)):
        raise GoogleDocsError("文档标题、正文和云端文件夹名称不能为空。")
    requests = build_format_requests(markdown_body)
    try:
        creds = google_creds()
        drive = build("drive", "v3", credentials=creds)
        docs = build("docs", "v1", credentials=creds)
        folder_id = get_or_create_folder(drive, folder_name)
        doc = drive.files().create(
            body={"name": title, "mimeType": DOC_MIME, "parents": [folder_id]},
            fields="id",
        ).execute()
    except GoogleDocsError:
        raise
    except Exception:
        raise GoogleDocsError("Google 授权或文档创建失败，请检查网络、OAuth 配置和 API 启用状态。") from None
    try:
        docs.documents().batchUpdate(documentId=doc["id"], body={"requests": requests}).execute()
    except Exception:
        raise GoogleDocsError("Google 文档已创建，但正文写入失败。请先检查云端文件夹，避免重复创建。") from None
    return f"https://docs.google.com/document/d/{doc['id']}/edit"
