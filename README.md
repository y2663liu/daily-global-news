# Daily Global News · 每日国际要闻

**简体中文** · [English](README.en.md)

将国际政治、经济、安全、科技和供应链新闻整理成中文或英文日报。每期选取 5–8 条，列出事件、影响对象和后续观察点。你可以用自己的公开 RSS 源替换默认搜索。

[快速开始](#快速开始) · [切换日报语言](#切换日报语言) · [设置日报](#设置日报) · [Google Docs 同步](docs/google-drive.md) · [定时运行](#定时运行) · [常见问题](#常见问题)

## 先选一种运行方式

| 想得到什么 | 命令参数 | 需要的服务 |
| --- | --- | --- |
| 看看能抓到哪些新闻 | `--preview` | 仅访问新闻源，不需要密钥 |
| 中文或英文分析和来源清单 | `--local-only` | 新闻源和 OpenAI API |
| 同时生成 Google 文档 | 设置 `SAVE_TO_GOOGLE=true`，直接运行 | 新闻源、OpenAI API 和 Google OAuth |

默认只保存本地文件。`--local-only` 只关闭 Google 上传，配置模型时仍可能产生 API 费用。想确保跳过模型，请用 `--preview`。

## 快速开始

准备 Python 3.10 或更新版本、Git，以及能访问新闻源的网络。以下命令均在终端执行。也可以下载仓库 ZIP，解压后直接进入项目目录，从安装步骤开始。

### Windows PowerShell

```powershell
git clone https://github.com/y2663liu/daily-global-news.git
cd daily-global-news
.\setup_windows.ps1
.\run_once.ps1 --preview
```

<details>
<summary>如果系统限制执行 PowerShell 脚本</summary>

在项目目录直接运行 Python，无需修改系统执行策略。

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
if (-not (Test-Path .env)) { Copy-Item .env.example .env }
.\.venv\Scripts\python.exe daily_global_news.py --preview
```

</details>

### macOS / Linux

```bash
git clone https://github.com/y2663liu/daily-global-news.git
cd daily-global-news
bash setup.sh
bash run_once.sh --preview
```

按默认设置运行后，打开 `output/每日国际要闻_YYYY-MM-DD_预览.md`，应能看到最多 8 条原始标题、UTC 时间、媒体和链接。文件名中的日期取电脑本地日期。

## 切换日报语言

**默认生成中文日报。** 想让下一份日报使用英文，在项目目录的 `.env` 中添加或修改这一行即可，无需重新安装。

```dotenv
REPORT_LANGUAGE=en
```

改为 `REPORT_LANGUAGE=zh` 即可切回中文。未设置或留空时也使用中文。取值不区分大小写，填写其他值会报错。

再次运行[快速开始](#快速开始)中的预览命令，无需密钥即可在 `output/Daily Global News_YYYY-MM-DD_en_preview.md` 查看英文标题和字段。完整日报的章节、分析和来源清单都会随语言切换，Google Docs 与本地 Markdown 的正文一致。

页首的语言链接只切换 README。Google News 默认使用美区英文版，新闻源的语言和地区单独设置。预览和引用中的 RSS 原始标题与媒体名称保留原文。

## 设置日报

安装脚本会从 [`.env.example`](.env.example) 创建 `.env`，已有配置会保留。用文本编辑器打开 `.env`，填写 [OpenAI API 密钥](https://platform.openai.com/api-keys)，选择账号能使用的模型。请勿把真实密钥写进示例文件。

```dotenv
OPENAI_API_KEY=
OPENAI_MODEL=gpt-4.1-mini
SAVE_TO_GOOGLE=false
```

保存后去掉 `--preview`。Windows 运行 `.\run_once.ps1`，macOS / Linux 运行 `bash run_once.sh`。完整日报保存在 `output/`，日期取电脑本地日期。

| 日报语言 | 默认文件名 |
| --- | --- |
| 中文 | `每日国际要闻_YYYY-MM-DD.md` |
| 英文 | `Daily Global News_YYYY-MM-DD_en.md` |

自定义标题前缀后，英文版仍保留 `_en` 标记，避免覆盖中文版。同一天重复生成同一种语言和类型的报告，会替换本地同名文件。

完整日报需要 OpenAI 密钥。如果有效候选少于 5 条、模型调用失败或结果不符合格式，程序将返回非零退出码，保留已有日报。

### 一条分析长什么样

> 以下为中文日报的虚构示例节选，实际报告还包含时间、来源、原文链接和趋势观察。
>
> **示例港口下月延长夜间作业时间**
>
> - **事件摘要**　港口运营方宣布试行夜间装卸，试点先覆盖两条航线。
> - **为什么重要**　新增时段可能缩短等泊时间，实际效果取决于陆路接驳安排。
> - **后续观察点**　首周平均等泊时长和铁路班次是否同步变化。

### 调整新闻来源

在 `.env` 增加检索词或公开订阅地址，同一项内用竖线 `|` 分隔。示例网址仅说明格式，使用前替换成可访问的公开源。

```dotenv
EXTRA_GOOGLE_NEWS_QUERIES=shipping insurance|central bank policy
EXTRA_RSS_FEEDS=https://example.org/world.xml|https://example.org/business.xml
```

需要完全控制来源时，将 [`config.example.json`](config.example.json) 复制为 `config.json`。`google_news_queries` 会替换内置搜索词，`additional_rss_feeds` 可配置多个公开订阅。只用自己的 RSS 时，将前者设为 `[]` 并清空 `EXTRA_GOOGLE_NEWS_QUERIES`。环境变量中的额外来源始终追加。

| 配置项 | 默认值 | 作用 |
| --- | --- | --- |
| `REPORT_LANGUAGE` | `zh` | `zh` 生成中文日报，`en` 生成英文日报 |
| `NEWS_LOOKBACK_HOURS` / `FALLBACK_LOOKBACK_HOURS` | 24 / 48 | 近期新闻少于 16 条（可调 `MIN_CANDIDATES_BEFORE_FALLBACK`）时扩大时间范围，上限 48 小时 |
| `MAX_CANDIDATES_FOR_OPENAI` | 60 | 送入模型的候选上限，调小可减少输入量，正式日报至少需要 5 条 |
| `GOOGLE_NEWS_HL` / `GOOGLE_NEWS_GL` / `GOOGLE_NEWS_CEID` | `en-US` / `US` / `US:en` | 设置 Google News 的语言、地区和版本，不影响日报语言 |
| `OPENAI_API_MODE` | `responses` | 若需要 Chat Completions，设为 `chat` |
| `OPENAI_MAX_OUTPUT_TOKENS` | 7000 | 模型输出上限，过低可能截断报告 |
| `DOC_TITLE_PREFIX` | 留空 | 根据语言使用 `每日国际要闻` 或 `Daily Global News`。旧配置中的默认值 `每日国际要闻` 也会自动切换，自定义前缀保持不变 |
| `DRIVE_FOLDER_NAME` | Global Daily News | 可选的云端目标文件夹，详见 [Google 授权教程](docs/google-drive.md) |

## 定时运行

先手动运行一次正式日报，确认输出和可选的 Google 授权。下面三种方式选一种，以免重复生成和计费。

- **Windows 任务计划程序**　运行 `.\install_windows_task.ps1 -RunAt "08:30"`，任务名为 `Daily Global News Report`。使用 `.\uninstall_windows_task.ps1` 移除。可用 `-TaskName` 自定义任务名，卸载时传入相同名称。脚本不会覆盖已有任务。
- **前台定时器**　在 `.env` 设置 `RUN_AT=08:30`，运行 `.\.venv\Scripts\python.exe local_scheduler.py` 或 `.venv/bin/python local_scheduler.py`。保持终端打开，按 Ctrl+C 停止。`RUN_AT` 只对这种方式生效。
- **cron**　按 [cron.example](cron.example) 替换为项目绝对路径，再将该行加入 `crontab -e`。

## 来源与隐私

程序按发布时间筛选、按标题去重，再按媒体、关键词和时效排序。模型只看到候选的编号、标题、媒体、时间、RSS 摘要和报告要求，输出来源编号。程序校验章节、条数和编号，再从原始候选回填时间、媒体和链接。**RSS 摘要可能不完整，模型也可能选错来源。** 重要信息请打开原文核实。

- 搜索词会发往 Google News。仅使用公开来源，请勿在搜索词、标题和订阅地址中放入私人信息或访问令牌。
- 开启 Google 上传会把日报正文和标题写入你的云端硬盘。应用仅申请 `drive.file`。先确认目标文件夹的共享范围。
- `.env`、`credentials.json`、`.google-token.json`、`config.json`、`logs/` 和 `output/` 已加入忽略规则。提交前仍请运行 `git status` 检查，反馈问题时不要贴出密钥或私人链接。

## 常见问题

**为什么切换语言后看起来没变化？** 检查当前项目 `.env` 中的 `REPORT_LANGUAGE`。系统环境变量优先于 `.env`。如果升级时前台定时器仍在运行，重启一次即可。之后每次生成都会读取最新的语言设置。请看日报标题和字段，RSS 原始标题会保留原文。

**预览没有结果怎么办？** 查看 `logs/run.log`。检查网络和系统时间，确认 RSS 返回有效发布日期。个别来源失败会跳过，全部无结果时不会创建空报告。

**为什么没有生成完整分析？** 先用 `--preview` 确认至少有 5 条新闻，并确保已填写 `OPENAI_API_KEY`。再检查模型权限、API 余额、输出上限和日志中的校验提示。

**为什么 Drive 里没有文件？** 默认关闭同步。按 [Google 授权教程](docs/google-drive.md) 完成测试，设置 `SAVE_TO_GOOGLE=true`，并去掉 `--preview` 和 `--local-only`。上传失败时本地文件仍会保留。

## 开发与测试

激活虚拟环境后运行 `python -m unittest discover -s tests -v`。测试模拟 RSS、OpenAI 和 Google 服务，不需要真实密钥。根目录的 `test_google_auth.py` 是单独的联网检查，直接执行会创建真实文档。

欢迎提交 Issue 或 Pull Request。请附上复现步骤、Python 版本和脱敏后的错误信息。修改筛选或报告逻辑时，请同步添加离线测试。

代码采用 [MIT 许可证](LICENSE)。新闻原文和第三方素材的权利归各自权利人所有。

另一个项目 · [每日 AI 要闻](https://github.com/y2663liu/daily-ai-news)
