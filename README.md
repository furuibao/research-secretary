# Research Secretary (科研管理系统)

A local app that keeps a graduate student's or researcher's work in one place: papers and projects, the dissertation, tasks, milestones, literature, notes, daily logs and weekly reviews. It reads the files you already have and turns them into progress. The interface is in Chinese.

Current version: 1.7.4 (2027-01-01). See [更新说明.md](更新说明.md) for changes.

## Modules

| Module | What it does |
| --- | --- |
| 首页 | Current paper, plan calendar, last 7 days, all boards |
| 研究管理 | Papers and projects: goals, milestones, tasks, writing progress, files and code |
| 专项工作 | The dissertation, in the same structure as its local note library: framework, chapters with up to three heading levels, plan, figures and key numbers, literature by chapter |
| 讨论记录 | Meetings, supervisor comments and reviews, turned into tasks |
| 文献管理 | Zotero library, reading status, tags synced with Zotero, what you gained from each paper |
| 写作笔记, 资源收藏, 备忘录 | Writing material, Obsidian notes, resources, quick memos with free tags |
| 日志记录, 统计与复盘 | Daily logs, statistics, weekly reviews and reports |

## Install

**Mac.** Download the `.dmg` from Releases (`mac-arm64` for Apple silicon, `mac-x64` for Intel), open it and drag the app to Applications. The app is not notarized by Apple yet, so the first launch is blocked: open System Settings > Privacy & Security, scroll down and click Open Anyway.

**Windows 10 or 11.** Download the installer from Releases and run it. It is a standalone desktop app (Electron window plus a bundled Python service), so no browser or Python setup is needed. No administrator rights are needed, and a desktop icon is created. The installer is not code-signed yet, so Windows SmartScreen may ask you to confirm.

The app opens straight to the home page. A setup guide dims everything except the control to click next, one step at a time: research folder, papers, chapters, AI, reference library, first task. Every step can be skipped. Chapters and sections are created when you add a paper or dissertation.

To run from source instead: install Python 3.8 or later (no packages needed), then double-click `启动.bat` or run `python server.py`.

To build the Mac version, run `bash installer/build-mac.sh arm64` (or `x64`) on a Mac. To build the Windows installer, run `installer/build.sh` on Linux, macOS or WSL with `makensis`, `node`, `curl` and `unzip`. The window code is in `desktop/`, the pages are in `web/`, and the local service is the `.py` files.

Optional: Zotero (10 or later to edit tags), Obsidian, Git.

## Progress

Every percentage uses one formula: a weighted average of section states (results 3, discussion and methods 2, introduction 1.5, others less). Section states are estimated from the headings and word counts in your Word drafts, without AI, and you can override them.

## AI (optional)

Connect any of these, and assign different ones to chat, writing and sorting:

- An account you already have, through Claude Code or Codex
- An API key: DeepSeek, Qwen, GLM, Kimi, Doubao, OpenAI, Gemini, Claude, or any OpenAI- or Anthropic-compatible endpoint
- A local model through Ollama or LM Studio

You choose which data the AI may look up. It can read, not edit.

See [使用说明.md](使用说明.md) for daily use and [部署说明.md](部署说明.md) for setup, both in Chinese.

## Privacy

- The server listens on `127.0.0.1` only, and records stay on your computer (`%LOCALAPPDATA%\ResearchSecretary` on Windows, `~/Library/Application Support/ResearchSecretary` on a Mac, `data/` when run from source, which Git ignores).
- Research files change only when you click Save, Add, Rename or Move to Recycle Bin in the file viewer. The previous content is backed up first. Tag edits are written by Zotero itself through its local interface.
- Obsidian notes and the dissertation folder change only where you edit in the app. The previous content is kept in `data/` first. Progress and the chapter outline are also written to the dissertation folder automatically; you can turn progress updates off in Settings.
- Commits and pushes happen when you click.
- AI features send the relevant text to the service you connect; local models keep it on your computer. API keys are encrypted with Windows DPAPI or kept in the macOS Keychain and are never synced, logged or committed.

## Third-party files

They keep their own licenses, see [THIRD_PARTY.md](THIRD_PARTY.md).
