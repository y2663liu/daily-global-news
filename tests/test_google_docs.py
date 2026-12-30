"""Offline tests. Google clients and file locations are isolated from real accounts."""

import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import Mock, patch

import google_docs as docs


class GoogleDocsTests(unittest.TestCase):
    def test_first_login_uses_only_drive_file_and_ignores_legacy_token(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            token = root / docs.TOKEN_PATH.name
            self.assertEqual(token.name, ".google-token.json")
            (root / "token.json").write_text("legacy", encoding="utf-8")
            client = root / "credentials.json"
            client.touch()
            with (
                patch.object(docs, "TOKEN_PATH", token),
                patch.object(docs, "CREDS_PATH", client),
                patch.object(docs.InstalledAppFlow, "from_client_secrets_file") as flow,
            ):
                flow.return_value.run_local_server.return_value.to_json.return_value = "{}"
                docs.google_creds()
                flow.assert_called_once_with(str(client), ["https://www.googleapis.com/auth/drive.file"])
                self.assertEqual(json.loads(token.read_text(encoding="utf-8")), {})
                self.assertEqual((root / "token.json").read_text(encoding="utf-8"), "legacy")

    def test_rejects_cache_with_excess_permissions(self):
        with (
            patch.object(docs, "TOKEN_PATH") as token,
            patch.object(docs.Credentials, "from_authorized_user_file") as load,
        ):
            token.exists.return_value = True
            load.return_value.scopes = ["https://www.googleapis.com/auth/drive"]
            with self.assertRaisesRegex(docs.GoogleDocsError, "授权范围"):
                docs.google_creds()
            load.return_value.refresh.assert_not_called()

    def test_heading_bullets_and_utf16_offsets(self):
        url = "https://example.org/item"
        requests = docs.build_format_requests(f"# 🌏新闻\r\n- 来源：测试\n- URL：🚀 {url}。")
        text = requests[0]["insertText"]["text"]
        self.assertEqual(text, f"🌏新闻\n来源：测试\nURL：🚀 {url}。\n")
        self.assertEqual(requests[1]["updateParagraphStyle"]["paragraphStyle"]["namedStyleType"], "TITLE")
        styles = [r["updateTextStyle"] for r in requests if "updateTextStyle" in r]
        self.assertEqual(styles[0]["range"], {"startIndex": 6, "endIndex": 9})
        self.assertEqual(styles[0]["textStyle"], {"bold": True})
        self.assertEqual(styles[-1]["textStyle"], {"link": {"url": url}})
        self.assertEqual(styles[-1]["range"], {"startIndex": 19, "endIndex": 19 + len(url)})
        self.assertEqual([r["createParagraphBullets"]["range"]["startIndex"] for r in requests[-2:]], [12, 6])

    def test_english_metadata_and_analysis_labels_are_bold(self):
        labels = ["Time", "Source", "URL", "Summary", "Importance", "Why it matters",
                  "Who is affected", "Industry impact", "Opportunities", "Risks and uncertainties",
                  "What to watch", "Keywords"]
        requests = docs.build_format_requests("\n".join(f"- {label}: Example" for label in labels))
        text = requests[0]["insertText"]["text"]
        bold = [r["updateTextStyle"]["range"] for r in requests
                if r.get("updateTextStyle", {}).get("textStyle", {}).get("bold")]
        self.assertEqual([text[r["startIndex"] - 1:r["endIndex"] - 1] for r in bold],
                         [label + ":" for label in labels])

    def test_creates_folder_in_root_if_missing(self):
        drive = Mock()
        files = drive.files.return_value
        files.list.return_value.execute.return_value = {}
        files.create.return_value.execute.return_value = {"id": "new-folder"}
        self.assertEqual(docs.get_or_create_folder(drive, "Today's news"), "new-folder")
        self.assertIn("Today\\'s news", files.list.call_args.kwargs["q"])
        files.create.assert_called_once_with(
            body={"name": "Today's news", "mimeType": docs.FOLDER_MIME, "parents": ["root"]},
            fields="id",
        )

    def test_does_not_pick_an_arbitrary_folder(self):
        drive = Mock()
        files = drive.files.return_value
        files.list.return_value.execute.return_value = {"files": [{"id": "a"}, {"id": "b"}]}
        with self.assertRaisesRegex(docs.GoogleDocsError, "同名"):
            docs.get_or_create_folder(drive, "News")
        files.create.assert_not_called()

    def mock_services(self):
        drive, editor = Mock(), Mock()
        files = drive.files.return_value
        files.list.return_value.execute.return_value = {"files": [{"id": "folder"}]}
        files.create.return_value.execute.return_value = {"id": "document"}
        self.enter_mock(patch.object(docs, "google_creds"))
        self.enter_mock(patch.object(docs, "build", side_effect=[drive, editor]))
        return files, editor.documents.return_value.batchUpdate

    def enter_mock(self, patcher):
        patcher.start()
        self.addCleanup(patcher.stop)

    def test_creates_in_target_folder_and_writes_once(self):
        files, update = self.mock_services()
        url = docs.create_google_doc("Title", "# Title", "News")
        self.assertEqual(url, "https://docs.google.com/document/d/document/edit")
        files.create.assert_called_once_with(
            body={"name": "Title", "mimeType": docs.DOC_MIME, "parents": ["folder"]},
            fields="id",
        )
        update.assert_called_once_with(documentId="document", body={"requests": docs.build_format_requests("# Title")})
        update.return_value.execute.assert_called_once()

    def test_write_failure_does_not_create_duplicates_or_expose_api_error(self):
        files, update = self.mock_services()
        update.return_value.execute.side_effect = RuntimeError("private detail")
        with self.assertRaisesRegex(docs.GoogleDocsError, "正文写入失败") as error:
            docs.create_google_doc("Title", "Body", "News")
        self.assertNotIn("private detail", str(error.exception))
        files.create.assert_called_once()
        update.return_value.execute.assert_called_once()


if __name__ == "__main__":
    unittest.main()
