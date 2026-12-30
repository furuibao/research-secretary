# Research Secretary (我的科研管理系统)

A local app that keeps a PhD student's research in one place: papers and projects, the dissertation, tasks, milestones, literature, notes, daily logs and weekly reviews. It reads the files you already have and turns them into progress. The interface is in Chinese.

Current version: 9.2 (2026-12-29)

## Modules

| Module | What it does |
| --- | --- |
| 首页 | Current paper, plan calendar, last 7 days, all boards |
| 研究管理 | Papers and projects: goals, milestones, tasks, writing progress, files and code |
| 专项工作 | The dissertation: editable chapters, plan, figures and key numbers, literature by chapter |
| 讨论记录 | Meetings, supervisor comments and reviews, turned into tasks |
| 文献管理 | Zotero library, reading status, tags synced with Zotero, what you gained from each paper |
| 写作笔记, 资源收藏, 备忘录 | Writing material, Obsidian notes, resources, quick memos with free tags |
| 日志记录, 统计与复盘 | Daily logs, statistics, weekly reviews and reports |

## Requirements

- Windows 10 or 11, Python 3.8 or later (no packages to install), Microsoft Edge or Chrome
- Optional: Zotero (10 or later to edit tags), Obsidian, Git, Claude Code

## Quick start

1. Download this repository and double-click `启动.bat`, or run `python server.py`.
2. Open 设置 (Settings), fill in your research folder and topic, and save.
3. Go back to the home page and click 授权并开始 to start scanning.

The first start loads a small example from `seed.json`. Chapters can be added, renamed and reordered in 专项工作. See [使用说明.md](使用说明.md) for daily use and [部署说明.md](部署说明.md) for setup, both in Chinese.

## Privacy

- The server listens on `127.0.0.1` only, and records stay in `data/`, which Git ignores.
- Research files are only read. Tag edits are written by Zotero itself through its local interface.
- Obsidian notes and the dissertation folder change only where you edit in the app. The previous content is kept in `data/` first. Progress and the chapter outline are also written to the dissertation folder automatically; you can turn progress updates off in Settings.
- Commits and pushes happen when you click.
- Optional Claude features send the relevant text to Anthropic through your own Claude Code account.

## Third-party files

They keep their own licenses, see [THIRD_PARTY.md](THIRD_PARTY.md).
