# Research Secretary (我的科研管理系统)

A local app that keeps a PhD student's research in one place: papers and projects, tasks, milestones, literature, notes, daily logs and weekly reviews. It reads the files you already have and turns them into progress. The interface is in Chinese.

## Requirements

- Windows 10 or 11, Python 3.8 or later (no packages to install), Microsoft Edge or Chrome
- Optional: Zotero, Obsidian, Git, Claude Code

## Quick start

1. Download this repository and double-click `启动.bat`, or run `python server.py`.
2. Open 设置 (Settings), fill in your research folder and topic, and save.
3. Go back to the home page and click 允许并开始 to start scanning.

The first start loads a small example from `seed.json`. Chapter names are in `CH` near the top of `web/app.js`. See [部署说明.md](部署说明.md) for full instructions in Chinese.

## Privacy

- The server listens on `127.0.0.1` only, and records stay in `data/`, which Git ignores.
- Research files, Zotero and Obsidian are only read. New files, commits and pushes happen when you click.
- Optional Claude features send the relevant text to Anthropic through your own Claude Code account.

## Third-party files

They keep their own licenses, see [THIRD_PARTY.md](THIRD_PARTY.md).
