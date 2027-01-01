#!/bin/bash
# 在干净的 Mac 上试安装包（GitHub 自动打包时用）：bash installer/test-mac.sh dmg文件 [存截图的文件夹]
# 会装到“应用程序”并写入真实的数据位置，不要在自己的电脑上运行
set -euo pipefail
[ -n "${CI:-}" ] || { echo "只在 CI 上运行"; exit 1; }
HERE=$(cd "$(dirname "$0")" && pwd); OUT=${2:-$(mktemp -d)}; mkdir -p "$OUT"
A="/Applications/科研管理系统.app"; D="$HOME/Library/Application Support/ResearchSecretary/data"
M=$(hdiutil attach -nobrowse "$1" | sed -n 's/.*\(\/Volumes\/.*\)/\1/p' | tail -1)
ditto "$M/科研管理系统.app" "$A"; hdiutil detach -quiet "$M" || true
codesign --verify --deep --strict "$A"
file "$A/Contents/MacOS/ResearchSecretary" "$A/Contents/Resources/core/python/bin/python3.13"
P="$A/Contents/Resources/core/python/bin/python3"; export PYTHONDONTWRITEBYTECODE=1
"$P" "$HERE/test_mac.py" "$A/Contents/Resources/core"
open -n "$A" --args --remote-debugging-port=9333
node "$HERE/test-mac.js" "$OUT"
osascript -e 'with timeout of 15 seconds' -e 'tell application id "io.github.furuibao.research-secretary" to quit' -e 'end timeout' || pkill -TERM -f MacOS/ResearchSecretary
# 进程名超过 16 个字会被截断，所以按完整路径找
for i in $(seq 30); do pgrep -f 'MacOS/ResearchSecretary|core/server.py' >/dev/null || break; sleep 1; done
if pgrep -fl MacOS/ResearchSecretary || pgrep -fl core/server.py || [ -e "$D/run.json" ]; then echo "没有正常退出"; exit 1; fi
cat "$D/log.txt"
ls "$HOME/sync/科研管理系统_同步数据"
[ "$(ls "$HOME/sync/科研管理系统_同步数据/"*.json | wc -l)" -eq 2 ]
codesign --verify --deep --strict "$A"        # 运行过以后签名仍然完整
echo "全部通过"
