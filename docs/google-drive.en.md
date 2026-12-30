# Save your daily digest to Google Docs

[简体中文](google-drive.md) · **English**

By default, the script saves a Markdown file on your computer. You can also create a Google Doc for each run to read on your phone or browse by date. You'll use your own Google Cloud project and Google account.

## 1. Create desktop app credentials

1. Open the [Google Cloud console](https://console.cloud.google.com/) and create or select a project. Enable both the [Google Docs API](https://console.cloud.google.com/apis/library/docs.googleapis.com) and the [Google Drive API](https://console.cloud.google.com/apis/library/drive.googleapis.com) in that project.
2. In Google Auth Platform, set the app name, contact email, and audience. For a personal Google account, choose **External**. If your app is in testing, add the email address you'll sign in with as a test user.
3. Go to [Clients](https://console.cloud.google.com/auth/clients) and create an OAuth client. Choose **Desktop app** as the application type. Download the JSON file, rename it to `credentials.json`, and place it next to `test_google_auth.py`. An API key or a service account JSON file won't work here.
4. Set `DRIVE_FOLDER_NAME` in `.env` or keep the default. Enter the folder name and leave out the Drive URL.

For more detail, see [Google's Python quickstart](https://developers.google.com/workspace/docs/api/quickstart/python). This project includes its own authorization script, so you can skip copying Google's sample code.

## 2. Test Google access

**This test creates a real document in Google Drive, even when `SAVE_TO_GOOGLE=false`.** It skips news feeds and OpenAI. Run the command from the project directory on a computer with a web browser.

Windows PowerShell

```powershell
.\.venv\Scripts\python.exe test_google_auth.py
```

macOS / Linux

```bash
.venv/bin/python test_google_auth.py
```

Confirm your account and grant access in the browser. The script prints the document link in your terminal and saves the authorization token to `.google-token.json` on your computer. Open the document and check the title, lists, source links, and destination folder. You can delete the test document afterward.

## 3. Enable Google Docs export

Set `SAVE_TO_GOOGLE=true` in `.env` and follow the [README](../README.en.md) to generate a full digest. The script saves the local file first, then uploads the report. Each upload creates a new document, even if one with the same name already exists.

Use `--local-only` to skip the upload for one run. Use `--preview` to skip both the model and the upload.

## Permissions and troubleshooting

- **Folder access.** The app requests only [Google's recommended `drive.file` permission](https://developers.google.com/workspace/docs/api/auth). It can access files it created or that you explicitly authorized. A folder you created manually in the root of My Drive may be invisible to the app. In that case, the app creates a new folder with the same name. If it finds more than one matching folder, set `DRIVE_FOLDER_NAME` to a unique name.
- **Sharing.** Check who can access the destination folder before enabling export. Other people may already have access to it. The script does not create public sharing links.
- **Authorization.** If you see `access_denied`, check the test user list, your signed-in account, and any organization policies. To renew expired access or switch accounts, move `.google-token.json` out of the project and run the test again. The script ignores the legacy `token.json` file. You can revoke access in your [Google Account connections](https://myaccount.google.com/connections).
- **Empty document.** If Google creates a document but fails to write the content, an empty document may remain. Check the destination folder before trying again. Your local report is still in `output/`.
- **Private data.** Never commit or share `.env`, OAuth JSON files, cached tokens, generated reports, raw logs, or screenshots that show document links. Remove personal information from error messages before asking for help.
