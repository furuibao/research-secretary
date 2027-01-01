# -*- coding: utf-8 -*-
"""只在 macOS 上用到的几样：打开文件、废纸篓、钥匙串、选择文件夹、找 PDF 软件和命令行工具。全部用系统自带的功能。"""
import ctypes, ctypes.util, hashlib, os, re, shlex, subprocess, sys, tempfile
from pathlib import Path

ON = sys.platform == "darwin"
HOME = Path.home()
SUPPORT = HOME / "Library" / "Application Support"
KEYS = "ResearchSecretary AI"           # 钥匙串里的名字
# 从“程序坞”打开的应用拿不到终端里的 PATH，这些地方要自己加上
BINS = [str(HOME / ".local/bin"), "/opt/homebrew/bin", "/usr/local/bin", str(HOME / ".npm-global/bin"), str(HOME / ".claude/local")]


def path():
    have = os.environ.get("PATH", "").split(":")
    os.environ["PATH"] = ":".join(have + [b for b in BINS if b not in have])


def git():
    """没装开发工具时，/usr/bin/git 是个空壳，一运行就弹安装窗口，所以先看装没装。"""
    for g in ("/opt/homebrew/bin/git", "/usr/local/bin/git"):
        if os.path.isfile(g):
            return g
    try:
        d = subprocess.run(["/usr/bin/xcode-select", "-p"], stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, timeout=10)
        return "/usr/bin/git" if d.returncode == 0 and os.path.isdir(d.stdout.decode().strip()) else None
    except (OSError, subprocess.SubprocessError):
        return None


def script(code, *args):
    """运行一段 AppleScript，返回它的结果；用户点了取消时是空的。参数单独传，不拼进脚本。"""
    r = subprocess.run(["/usr/bin/osascript", "-e", "on run argv", *sum((["-e", x] for x in code.splitlines()), []), "-e", "end run", *args], stdout=subprocess.PIPE, stderr=subprocess.DEVNULL)
    return r.stdout.decode("utf-8", "replace").rstrip("\n") if r.returncode == 0 else ""


def start(p, how=""):
    """how：空是默认程序，with 是由用户选程序，show 是在“访达”里定位。"""
    if how == "show":
        subprocess.Popen(["/usr/bin/open", "-R", str(p)])
    elif how == "with":
        # 选程序的窗口会一直等着，不能挡住别的操作
        subprocess.Popen([sys.executable, "-c", "import sys;sys.path.insert(0,sys.argv[1]);import mac;mac.choose(sys.argv[2])", str(Path(__file__).parent), str(p)])
    else:
        subprocess.Popen(["/usr/bin/open", str(p)])


def choose(p):
    a = script('activate\nreturn POSIX path of (choose application with title "打开方式" with prompt "选择应用程序" as alias)')
    if a:
        subprocess.Popen(["/usr/bin/open", "-a", a, str(p)])


def pick(title, at):
    d = at if at and os.path.isdir(at) else str(HOME)
    r = script("activate\nreturn POSIX path of (choose folder with prompt (item 1 of argv) default location (POSIX file (item 2 of argv)))", title or "选择文件夹", d)
    return r.rstrip("/") or r


def terminal(cmd):
    """在“终端”里运行一条命令，登录时要看得到提示。"""
    fd, f = tempfile.mkstemp(".command", "rs-login-")
    with os.fdopen(fd, "w", encoding="utf-8") as h:
        h.write("#!/bin/sh\nrm -f %s\nexport PATH=%s\n%s\n" % (shlex.quote(f), shlex.quote(os.environ.get("PATH", "")), " ".join(map(shlex.quote, cmd))))
    os.chmod(f, 0o700)
    subprocess.Popen(["/usr/bin/open", "-a", "Terminal", f])


def trash(p):
    """移到废纸篓。用系统的 NSFileManager，不需要额外授权，访达里能“放回原处”。"""
    objc = ctypes.CDLL("/usr/lib/libobjc.A.dylib")
    ctypes.CDLL("/System/Library/Frameworks/Foundation.framework/Foundation")
    P = ctypes.c_void_p
    objc.objc_getClass.restype, objc.objc_getClass.argtypes = P, [ctypes.c_char_p]
    objc.sel_registerName.restype, objc.sel_registerName.argtypes = P, [ctypes.c_char_p]
    at = ctypes.cast(objc.objc_msgSend, P).value

    def send(o, sel, *a, types=(), ret=P):
        return ctypes.CFUNCTYPE(ret, P, P, *types)(at)(o, objc.sel_registerName(sel), *a)
    cls = objc.objc_getClass
    pool = send(send(cls(b"NSAutoreleasePool"), b"alloc"), b"init")
    try:
        s = send(cls(b"NSString"), b"stringWithUTF8String:", os.fsencode(str(p)), types=(ctypes.c_char_p,))
        u = send(cls(b"NSURL"), b"fileURLWithPath:", s, types=(P,))
        m = send(cls(b"NSFileManager"), b"defaultManager")
        ok = send(m, b"trashItemAtURL:resultingItemURL:error:", u, None, None, types=(P, P, P), ret=ctypes.c_bool)
    finally:
        send(pool, b"drain", ret=None)
    return bool(ok) and not os.path.lexists(p)


# ---------- 钥匙串 ----------
def put_key(key):
    """密钥存进登录钥匙串，返回它的编号。命令从标准输入给，密钥不会出现在进程列表里。"""
    i = hashlib.sha256(key.encode()).hexdigest()[:16]
    r = subprocess.run(["/usr/bin/security", "-i"], input=("add-generic-password -U -s %s -a %s -X %s\n" % (shlex.quote(KEYS), i, key.encode().hex())).encode(), stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
    if r.returncode or get_key(i) != key:
        raise OSError("钥匙串无法写入")
    return i


def get_key(i):
    r = subprocess.run(["/usr/bin/security", "find-generic-password", "-s", KEYS, "-a", i, "-w"], stdout=subprocess.PIPE, stderr=subprocess.DEVNULL)
    if r.returncode:
        raise OSError("钥匙串里没有这个密钥")
    return r.stdout.decode("utf-8").rstrip("\n")


def drop_key(i):
    subprocess.run(["/usr/bin/security", "delete-generic-password", "-s", KEYS, "-a", i], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)


# ---------- 其他 ----------
def pdf_apps():
    out = {}
    for d in (Path("/Applications"), HOME / "Applications", Path("/System/Applications")):
        for a in sorted(d.glob("*.app")) + sorted(d.glob("Adobe*/*.app")) if d.is_dir() else ():
            if a.stem == "Preview":
                out["预览"] = str(a)
            elif re.search(r"pdf|acrobat|skim|foxit|zotero|知云|zhiyun|marginnote|okular", a.stem, re.I) and not re.search(r"uninstall|distiller", a.stem, re.I):
                out[a.stem] = str(a)
    return out


def computer():
    """这台 Mac 的名字和不变的编号。系统的主机名会随网络变，不能用来认电脑。"""
    def run(*a):
        try:
            return subprocess.run(a, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, timeout=10).stdout.decode("utf-8", "replace").strip()
        except (OSError, subprocess.SubprocessError):
            return ""
    m = re.search(r'IOPlatformUUID"\s*=\s*"([^"]+)"', run("/usr/sbin/ioreg", "-rd1", "-c", "IOPlatformExpertDevice"))
    return run("/usr/sbin/scutil", "--get", "ComputerName") or "Mac", hashlib.sha256(m.group(1).encode()).hexdigest()[:16] if m else ""
