#!/bin/sh
# 做安装包。需要 makensis（NSIS 3）、curl、unzip、node（含 npm），Linux、macOS 或 WSL 都行。结果在 dist/
# 窗口用 Electron 官方发布的 64 位版本，按下面的校验值核对。FAST=1 时压缩快、文件大，只用来测试
# 自带的 Python 是 python.org 官方发布在 NuGet 上的 64 位版本
set -e
cd "$(dirname "$0")/.."
VER=$(sed -n "s/^const VER='\([0-9.]*\)'.*/\1/p" web/app.js)
V4=$(echo "$VER.0.0.0" | cut -d. -f1-4)          # 版本号可以是 1.4、1.4.1 或 1.4.1.1
PYV=${PYV:-3.13.17}
ELV=45.8.3
ELS=ecd177071a451c969516cc945187ea1c9dcd5c95804c852081e8d36a994c7600
CACHE=${CACHE:-$HOME/.cache/research-secretary}
[ -f web/viewer/editor.js ] || sh tools/viewer/build.sh
W=$(mktemp -d)
trap 'rm -rf "$W"' EXIT
C="$W/app/resources/core"
mkdir -p dist "$C/python" "$W/nu" "$CACHE"
curl -fsSL -o "$W/py.zip" "https://api.nuget.org/v3-flatcontainer/python/$PYV/python.$PYV.nupkg"
unzip -q "$W/py.zip" "tools/*" -d "$W/nu"
cp -R "$W/nu/tools/." "$C/python/"
cd "$C/python"
# 用不到的部分：测试、Tk 界面、IDLE、pip、头文件
rm -rf include libs Lib/test Lib/idlelib Lib/tkinter Lib/turtledemo Lib/turtle.py Lib/ensurepip Lib/lib2to3 Lib/site-packages Lib/venv Lib/pydoc_data tcl
rm -f DLLs/tcl*.dll DLLs/tk*.dll DLLs/_tkinter.pyd DLLs/_test*.pyd DLLs/_ctypes_test.pyd DLLs/xxlimited*.pyd
find . -name __pycache__ -type d -prune -exec rm -rf {} +
cd - >/dev/null
cp -R server.py ai.py files.py folders.py library.py mac.py thesis.py shelf.py track.py sync.py repo.py taskicon.py seed.json web 论文库模板 使用说明.md 部署说明.md THIRD_PARTY.md "$C/"
echo "$VER" > "$C/installed"
E="$CACHE/electron-v$ELV-win32-x64.zip"
[ -f "$E" ] || { curl -fsSL -o "$E.part" "https://github.com/electron/electron/releases/download/v$ELV/electron-v$ELV-win32-x64.zip"; mv "$E.part" "$E"; }
echo "$ELS  $E" | sha256sum -c - >/dev/null
unzip -q "$E" -d "$W/app"
rm -f "$W/app/resources/default_app.asar"
find "$W/app/locales" -name '*.pak' ! -name zh-CN.pak ! -name en-US.pak -delete
mv "$W/app/LICENSE" "$W/app/LICENSE.electron.txt"
npm i --silent --no-audit --no-fund --ignore-scripts --prefix "$W/npm" resedit@3.1.1 >/dev/null
cp installer/pack.js "$W/npm/"
node "$W/npm/pack.js" "$W/app/electron.exe" "$W/app/ResearchSecretary.exe" web/icon.ico "$VER"
rm "$W/app/electron.exe"
mkdir "$W/app/resources/app"
cp desktop/main.js desktop/preload.js "$W/app/resources/app/"
sed "s/0\.0\.0/${V4%.*}/" desktop/package.json > "$W/app/resources/app/package.json"
LC_ALL=C.UTF-8 makensis -V2 ${FAST:+-DFAST} -INPUTCHARSET UTF8 -DVER="$VER" -DVER4="$V4" -DSRC="$W/app" -DOUT="$PWD/dist/research-secretary-$VER-setup.exe" installer/setup.nsi
ls -l dist
