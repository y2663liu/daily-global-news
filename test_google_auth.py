"""Manual integration check. Running this file creates a real Google document."""

import datetime as dt
import os

from dotenv import load_dotenv

from google_docs import ROOT, GoogleDocsError, create_google_doc

DEFAULT_FOLDER = "Global Daily News"


def main() -> int:
    load_dotenv(ROOT / ".env")
    folder = os.getenv("DRIVE_FOLDER_NAME", "").strip() or DEFAULT_FOLDER
    title = "Google Docs 测试 " + dt.datetime.now().strftime("%Y-%m-%d %H-%M-%S")
    body = f"# {title}\n\n## 写入测试\n- 来源：本机\n- URL：https://docs.google.com/"
    print("将在云端硬盘中创建一份测试文档。首次授权请在浏览器中完成。")
    try:
        print(create_google_doc(title, body, folder))
    except GoogleDocsError as exc:
        print(exc)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
