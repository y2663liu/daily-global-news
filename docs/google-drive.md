# 把日报保存到 Google Docs

**简体中文** · [English](google-drive.en.md)

默认只写本地 Markdown。想在手机上阅读或按日期归档时，可以额外生成原生 Google 文档。整个流程使用你自己的 Google Cloud 项目和 Google 账号。

## 1. 创建桌面应用凭据

1. 打开 [Google Cloud 控制台](https://console.cloud.google.com/)，新建或选择一个项目。在同一个项目中启用 [Google Docs API](https://console.cloud.google.com/apis/library/docs.googleapis.com) 和 [Google Drive API](https://console.cloud.google.com/apis/library/drive.googleapis.com)。
2. 在 Google Auth Platform 配置应用名称、联系邮箱和受众。个人账号通常选 External。如果应用处于测试状态，将自己登录的邮箱添加为测试用户。
3. 在 [Clients](https://console.cloud.google.com/auth/clients) 创建 OAuth 客户端，应用类型选 **Desktop app（桌面应用）**。下载 JSON，放在与 `test_google_auth.py` 同一目录，改名为 `credentials.json`。不要使用 API Key 或服务账号 JSON 代替。
4. 在 `.env` 中设置 `DRIVE_FOLDER_NAME`，或沿用默认值。这里填写文件夹名称，无需粘贴 Drive 链接。

参见 [Google 官方 Python 快速入门](https://developers.google.com/workspace/docs/api/quickstart/python)。本项目自带授权脚本，无需复制官方示例代码。

## 2. 单独验证授权

**下面的命令会创建一份真实的测试文档**，即使 `SAVE_TO_GOOGLE=false` 也会写入。它不会抓取新闻或调用 OpenAI。请在能打开浏览器的电脑上运行。

Windows PowerShell

```powershell
.\.venv\Scripts\python.exe test_google_auth.py
```

macOS / Linux

```bash
.venv/bin/python test_google_auth.py
```

在浏览器确认账号及授权。脚本会在终端打印文档链接，并将授权缓存写入本机的 `.google-token.json`。打开测试文档，确认标题、列表、来源链接和所在文件夹符合预期。测试文档可以自行移除。

## 3. 开启日报同步

在 `.env` 中将 `SAVE_TO_GOOGLE` 改为 `true`，再按 [README](../README.md) 运行一次正式日报。脚本先写本地文件，再上传正文。每次上传创建一份新文档，不会替换同名文档。`--local-only` 暂时跳过上传，`--preview` 同时跳过模型和上传。

## 权限和排错

- 只请求 [Google 推荐的 `drive.file` 权限](https://developers.google.com/workspace/docs/api/auth)。应用只能操作它创建或获准访问的特定文件。根目录中手动创建的同名文件夹可能对应用不可见，此时会新建一个文件夹。出现多个可见的同名目录时，请换一个独特的名称。
- 既有文件夹可能已共享给他人。开启同步前，请确认其共享范围。脚本不会主动创建公开分享链接。
- 遇到 `access_denied` 时，核对测试用户、登录账号和组织策略。如果授权过期或需要切换账号，将 `.google-token.json` 移出项目并重新运行测试。旧版 `token.json` 不会被读取。若要撤销原有授权，请在 [Google 账号的第三方连接](https://myaccount.google.com/connections) 中管理。
- 云端创建成功但写入失败时，可能留下空文档。请先检查目标文件夹，本地 `output/` 中的报告仍然保留。
- 不要提交或分享 `.env`、OAuth JSON、缓存、输出、原始日志或带文档链接的截图。排查问题时只提供去除个人信息后的错误说明。
