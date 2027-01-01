#!/bin/bash
# 做 Mac 安装包，要在 macOS 上运行：bash installer/build-mac.sh arm64（Apple 芯片）或 x64（Intel）。结果在 dist/
# 窗口用 Electron 官方发布的版本，自带的 Python 来自 python-build-standalone，都按下面的校验值核对
set -euo pipefail
cd "$(dirname "$0")/.."
ARCH=${1:-$(uname -m | sed 's/x86_64/x64/')}
VER=$(sed -n "s/^const VER='\([0-9.]*\)'.*/\1/p" web/app.js)
ELV=45.8.3
PYV=3.13.18; PYT=20261215
case $ARCH in
  arm64) ELS=84f1ec67f762bcdefc201c230cbbf289259e9e095ff7327094f6a3c9776a9cb2; PA=aarch64; PYS=d48c41b0e03bb060c3a87e18b00e4b1947671fb0286fa6c9066e1637f40c82c8 ;;
  x64) ELS=f95e531c5e2c6ecc4f867b9b8f3e5d636115e4f4cd55b34acc74ff43e6119a5b; PA=x86_64; PYS=f42a1c210e73a27dcbecb5bafc0ef6733b5d9f2606c73fc714ecef3e3428cfc0 ;;
  *) echo "不认识的架构 $ARCH"; exit 1 ;;
esac
[ -f web/viewer/editor.js ] || sh tools/viewer/build.sh
W=$(mktemp -d)
trap 'rm -rf "$W"' EXIT
get() { curl -fsSL --retry 3 -o "$1" "$2"; echo "$3  $1" | shasum -a 256 -c - >/dev/null; }
get "$W/el.zip" "https://github.com/electron/electron/releases/download/v$ELV/electron-v$ELV-darwin-$ARCH.zip" $ELS &
get "$W/py.tgz" "https://github.com/astral-sh/python-build-standalone/releases/download/$PYT/cpython-$PYV+$PYT-$PA-apple-darwin-install_only_stripped.tar.gz" $PYS &
wait %1; wait %2
mkdir -p dist "$W/dmg"
ditto -x -k "$W/el.zip" "$W/el"
A="$W/dmg/科研管理系统.app"
mv "$W/el/Electron.app" "$A"
R="$A/Contents/Resources"; C="$R/core"
mv "$A/Contents/MacOS/Electron" "$A/Contents/MacOS/ResearchSecretary"
rm -f "$R/default_app.asar" "$R/electron.icns"
find "$R" "$A/Contents/Frameworks/Electron Framework.framework/Versions/A/Resources" -maxdepth 1 -name '*.lproj' ! -name zh_CN.lproj ! -name en.lproj -exec rm -rf {} +
cp "$W/el/LICENSE" "$R/LICENSE.electron.txt"

mkdir -p "$C"
tar -xzf "$W/py.tgz" -C "$C"
L="$C/python/lib/python3.13"
# 用不到的部分：测试、Tk 界面、IDLE、pip、头文件
rm -rf "$C/python/include" "$C/python/share" "$L"/{test,idlelib,tkinter,turtledemo,turtle.py,ensurepip,lib2to3,site-packages,venv,pydoc_data} "$L"/config-* "$C"/python/lib/{tcl*,tk*,itcl*,thread*,libtcl*,libtk*,pkgconfig}
rm -f "$L"/lib-dynload/_tkinter* "$L"/lib-dynload/_test*
find "$C/python/bin" ! -name 'python3*' \( -type f -o -type l \) -delete
rm -f "$C"/python/bin/*-config
cp -R server.py ai.py files.py folders.py library.py mac.py thesis.py shelf.py track.py sync.py repo.py taskicon.py seed.json web 论文库模板 使用说明.md 部署说明.md THIRD_PARTY.md "$C/"
echo "$VER" > "$C/installed"
# 先编译好：签名以后，应用里面就不能再写文件了
"$C/python/bin/python3" -m compileall -q --invalidation-mode unchecked-hash "$C" >/dev/null || true
mkdir "$R/app"
cp desktop/main.js desktop/preload.js "$R/app/"
sed "s/0\.0\.0/$(echo "$VER.0.0" | cut -d. -f1-3)/" desktop/package.json > "$R/app/package.json"

mkdir "$W/i.iconset"                                      # Mac 图标四周要留白
sips -s format png -Z 824 web/icon.png --out "$W/i.png" >/dev/null
sips -p 1024 1024 "$W/i.png" >/dev/null
for s in 16 32 128 256 512; do
  sips -z $s $s "$W/i.png" --out "$W/i.iconset/icon_${s}x${s}.png" >/dev/null
  sips -z $((s*2)) $((s*2)) "$W/i.png" --out "$W/i.iconset/icon_${s}x${s}@2x.png" >/dev/null
done
iconutil -c icns "$W/i.iconset" -o "$R/icon.icns"

P="$A/Contents/Info.plist"
put() { /usr/libexec/PlistBuddy -c "Delete :$1" "$P" 2>/dev/null || true; /usr/libexec/PlistBuddy -c "Add :$1 $2 $3" "$P"; }
put CFBundleExecutable string ResearchSecretary
put CFBundleIdentifier string io.github.furuibao.research-secretary
put CFBundleName string 科研管理系统
put CFBundleDisplayName string 科研管理系统
put CFBundleIconFile string icon.icns
put CFBundleShortVersionString string "$VER"
put CFBundleVersion string "$VER"
put CFBundleDevelopmentRegion string zh_CN
put LSApplicationCategoryType string public.app-category.productivity
for k in Documents Desktop Downloads NetworkVolumes RemovableVolumes; do put NS${k}FolderUsageDescription string 读取所选文件夹中的论文、笔记和同步数据; done
put NSNetworkVolumesUsageDescription string 读取所选文件夹中的论文、笔记和同步数据
put NSRemovableVolumesUsageDescription string 读取所选文件夹中的论文、笔记和同步数据
put NSFileProviderDomainUsageDescription string 读取同步盘中的论文、笔记和同步数据
put NSLocationUsageDescription string 显示当地天气
put NSLocationWhenInUseUsageDescription string 显示当地天气
/usr/libexec/PlistBuddy -c "Delete :ElectronAsarIntegrity" "$P" 2>/dev/null || true
echo "最低系统 $(/usr/libexec/PlistBuddy -c 'Print :LSMinimumSystemVersion' "$P")"

# 没有开发者证书，做本地签名：由内到外签一遍，保证文件完整
xattr -cr "$A"
find "$C/python" -type f \( -name '*.so' -o -name '*.dylib' -o -perm -u+x \) -print0 | while IFS= read -r -d '' f; do
  file -b "$f" | grep -q Mach-O && codesign --force --sign - "$f" 2>/dev/null || true
done
codesign --force --deep --sign - "$A"
codesign --verify --deep --strict "$A"
ln -s /Applications "$W/dmg/应用程序"
O="dist/research-secretary-$VER-mac-$ARCH.dmg"
rm -f "$O"
for i in 1 2 3; do hdiutil create -quiet -volname 科研管理系统 -srcfolder "$W/dmg" -fs HFS+ -format ULMO "$O" && break; sleep 5; done
ls -l dist
