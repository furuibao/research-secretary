# -*- coding: utf-8 -*-
"""科研管理系统：本地服务。只用 Python 标准库，3.8 以上都能运行。

  python server.py              启动并打开窗口
  python server.py --shortcut   在桌面放一个快捷方式
  python server.py --autostart  登录 Windows 时自动启动（--no-autostart 取消）

网页在 web/ 里，数据在 data/secretary.json，每天自动备份到 data/backup/，应用文件夹外面再留一份（见 SAFE）。
多台电脑同步见 sync.py。
对研究文件夹只读。Obsidian 笔记和论文库只在你改了东西时才写，写之前先备份；文献标签改了以后请 Zotero 自己写，不碰它的数据库。
"""
import base64, datetime, hashlib, html, json, mimetypes, os, queue, re, secrets, shutil, signal, subprocess, sys, threading, time, urllib.parse, urllib.request, webbrowser, zipfile
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

import ai, files, folders, library, mac, repo, shelf, sync, taskicon, thesis, track

# ---------- 可以改的设置 ----------
PORT = 8790                 # 被别的程序占用时会自动往后找
AI_TIMEOUT = 600            # 一次 AI 请求最多等多少秒
IDLE = 120                  # 所有窗口关掉多少秒后自动退出
KEEP_BACKUPS = 60           # 保留多少天的备份

APP = Path(__file__).resolve().parent
WEB = APP / "web"
WIN, MAC = os.name == "nt", mac.ON
if MAC:
    mac.path()
# 用安装包装的：程序和记录分开放，升级、卸载都碰不到记录。直接用源码时，记录在程序旁边的 data 里
INSTALLED = (APP / "installed").is_file()
DATA = Path(os.environ.get("RS_DATA") or (Path(os.environ["LOCALAPPDATA"]) / "ResearchSecretary" / "data" if INSTALLED and WIN else mac.SUPPORT / "ResearchSecretary" / "data" if INSTALLED and MAC else APP / "data"))
APP_ID = "research-secretary-app"
DB_FILE, SEED = DATA / "secretary.json", APP / "seed.json"
HIDE = {"creationflags": 0x08000000} if WIN else {}      # 不弹黑窗口
# 应用文件夹被整个删掉或替换时，还能从这里找回来
SAFE = Path(os.environ.get("LOCALAPPDATA") or (mac.SUPPORT if MAC else Path.home() / ".local" / "share")) / "research_secretary_backup" / hashlib.sha1(os.path.normcase(str(APP)).encode()).hexdigest()[:8]
if MAC and INSTALLED:                          # Mac 上应用可以随意挪位置，不按位置区分
    SAFE = SAFE.with_name("app")
TOKEN = secrets.token_urlsafe(24)
NAME = "科研管理系统"     # 默认名字，在“设置”里可以改
ZOT, VAULT, THES = library.Zotero(DATA / "pdf_notes.json"), library.Vault(), thesis.Lib()
BOX = ai.Box(DATA / "ai.json")
ZTAG = library.ZoteroTags(DATA / "zotero_key.json", DATA / "zotero标签记录.jsonl")
KIND = {}
for _k, _v in {"写作": "docx doc tex", "笔记": "md txt", "代码": "py js r rmd qmd ipynb m jl sh sql yaml yml toml", "图": "png svg tif tiff jpg jpeg gif webp bmp",
               "结果": "csv tsv xls xlsx parquet", "汇报": "ppt pptx", "文献与 PDF": "pdf ris bib"}.items():
    for _e in _v.split():
        KIND[_e] = _k
# 直接打开是安全的类型；其余（比如 .py、.js 双击会运行）只在资源管理器里定位
OPENABLE = set("docx doc docm xlsx xls csv tsv pptx ppt pdf png jpg jpeg gif webp bmp svg tif tiff md txt log tex bib ris yaml yml toml json geojson".split())
SKIP = "data,shared_data,sample_data,node_modules,__pycache__,envs,venv,env,site-packages,cache,temp,tmp,$RECYCLE.BIN"


def log(*a):
    try:
        DATA.mkdir(parents=True, exist_ok=True)
        f = DATA / "log.txt"
        if f.exists() and f.stat().st_size > 1_000_000:
            f.write_text("", "utf-8")
        with f.open("a", encoding="utf-8") as h:
            h.write(time.strftime("%Y-%m-%d %H:%M:%S ") + " ".join(map(str, a)) + "\n")
    except OSError:
        pass


class Problem(Exception):
    def __init__(self, msg, code="error"):
        super().__init__(msg)
        self.code = code


# ---------- 数据 ----------
class Store:
    """所有记录放在一个 JSON 文件里：{"集合/编号": {...}}。先写临时文件再替换，断电也不会写坏。"""

    def __init__(self):
        self.lock, self.subs = threading.RLock(), []
        DATA.mkdir(parents=True, exist_ok=True)
        self.fresh = not DB_FILE.exists()
        self.docs = self._load()
        self.sync = sync.Sync(self, DATA, SEED, self.fresh, track)

    def _load(self):
        if not DB_FILE.exists():
            docs = None
            for b in sorted([*(DATA / "backup").glob("*.json"), *SAFE.glob("*.json")], key=lambda f: f.name, reverse=True):
                try:
                    docs = json.loads(b.read_text("utf-8"))
                    log("数据文件不见了，从备份找回", b)
                    break
                except (OSError, ValueError):
                    continue
            if docs is None:
                docs = json.loads(SEED.read_text("utf-8"))
            self._write(DB_FILE, docs)
            return docs
        try:
            return json.loads(DB_FILE.read_text("utf-8"))
        except ValueError:                       # 文件坏了：留下原件，用最近的备份
            bad = DATA / ("broken-%d.json" % time.time())
            shutil.copy2(DB_FILE, bad)
            for b in sorted((DATA / "backup").glob("*.json"), reverse=True):
                try:
                    log("数据文件损坏，已用备份", b.name)
                    return json.loads(b.read_text("utf-8"))
                except ValueError:
                    continue
            raise

    @staticmethod
    def _write(path, docs):
        path.parent.mkdir(parents=True, exist_ok=True)
        tmp = path.with_suffix(".tmp")
        with tmp.open("w", encoding="utf-8") as h:
            json.dump(docs, h, ensure_ascii=False, indent=1)
            h.flush()
            os.fsync(h.fileno())
        for i in range(10):                      # 杀毒软件可能会短暂占用
            try:
                return os.replace(tmp, path)
            except PermissionError:
                if i == 9:
                    raise
                time.sleep(0.1)

    def backup(self):
        """每天第一次改动前，data/backup 里留一份改动前的；应用文件夹外面那份随时更新到最新。"""
        name = datetime.date.today().isoformat() + ".json"
        f = DATA / "backup" / name
        if not f.exists():
            self._write(f, self.docs)
            for old in sorted(f.parent.glob("*.json"))[:-KEEP_BACKUPS]:
                old.unlink()

    def mirror(self):
        try:
            self._write(SAFE / (datetime.date.today().isoformat() + ".json"), self.docs)
            for old in sorted(SAFE.glob("*.json"))[:-KEEP_BACKUPS]:
                old.unlink()
        except OSError as e:
            log("应用外的备份没写成", e)

    def tell(self, path, data):
        for q in list(self.subs):
            q.put({"path": path, "data": data})

    def apply(self, changed):
        """同步带来的改动，一次写完。None 表示删除。"""
        with self.lock:
            self.backup()
            new = {**self.docs, **changed}
            new = {k: v for k, v in new.items() if v is not None}
            self._write(DB_FILE, new)
            self.docs = new
            for p, d in changed.items():
                self.tell(p, d)
            self.tell("event/sync", len(changed))

    def batch(self, items):
        """一次保存里的几条一起写，要么全写进去，要么都不写。None 表示删除。"""
        ch = {str(p): d for p, d in items}
        if not all(re.fullmatch(r"[\w-]+/[\w.-]+", p) and (d is None or isinstance(d, dict)) for p, d in ch.items()):
            raise Problem("编号不对", "invalid_argument")
        with self.lock:
            self.backup()
            new = {k: v for k, v in {**self.docs, **ch}.items() if v is not None}
            for p in ch:
                self.sync.touch(p)
            self._write(DB_FILE, new)
            self.docs = new
            for p, d in ch.items():
                self.tell(p, d)
        return {}

    def change(self, op, path, data=None):
        if not re.fullmatch(r"[\w-]+/[\w.-]+", path or ""):
            raise Problem("编号不对", "invalid_argument")
        with self.lock:
            self.backup()
            new = dict(self.docs)
            if op == "delete":
                new.pop(path, None)
            elif not isinstance(data, dict):
                raise Problem("内容不对", "invalid_argument")
            elif op == "set":
                new[path] = data
            elif op == "update":
                if path not in new:
                    raise Problem("记录不存在", "not_found")
                new[path] = {**new[path], **data}
            else:
                raise Problem("不认识的操作", "invalid_argument")
            self.sync.touch(path)
            self._write(DB_FILE, new)
            self.docs = new
            self.tell(path, new.get(path))
            return {"path": path, "data": new.get(path)}

    def cfg(self):
        global EXTRA
        c = self.docs.get("meta/cfg") or {}
        x = c.get("ext")
        EXTRA = {str(k): str(v) for k, v in x.items() if k and v} if isinstance(x, dict) else {}
        return {"root": c.get("root") or "", "skip": c.get("skip", SKIP), "zotero": c.get("zotero") or "", "vault": c.get("vault") or "", "thesis": c.get("thesis") or "", "pdf": c.get("pdf") or "", "sync": c.get("sync") or "",
                "name": c.get("name") or NAME}


# ---------- 研究文件夹 ----------
EXTRA = {}          # 论文单独选的、在研究文件夹外面的文件夹：{名称: 完整路径}，路径的第一段是名称


def inside(root, rel):
    """把相对路径变成绝对路径，不许跑到研究文件夹和论文文件夹外面。"""
    one, _, rest = str(rel or "").replace("\\", "/").partition("/")
    if one in EXTRA:
        root, rel = EXTRA[one], rest
    if not root:
        raise Problem("未选择研究文件夹", "noroot")
    base = Path(root).resolve()
    rel = str(rel or "").replace("\\", "/")
    if rel.startswith("/") or ":" in rel or ".." in rel.split("/"):
        raise Problem("只能读研究文件夹里的文件")
    p = (base / rel).resolve()
    if p != base and base not in p.parents:
        raise Problem("只能读研究文件夹里的文件")
    return p


def ext(name):
    return name.rsplit(".", 1)[-1].lower() if "." in name else ""


def kind(rel):
    x = ext(rel)
    if x == "pdf" and re.search(r"(^|/)(figures?|figs?|plots?|results?)/", rel, re.I):
        return "图"                                  # 脚本画出来的 PDF 图，不算文献
    return KIND[x]


def scan(root, skip):
    more = dict(EXTRA)
    if not root and not more:
        raise Problem("未选择研究文件夹", "noroot")
    if root and not os.path.isdir(root):
        raise Problem("未找到 " + str(root), "not_found")
    sk = {s.strip().lower() for s in re.split(r"[,，\n]", skip) if s.strip()}
    files, repos, bad, full, stack, me = [], [], 0, True, [*([("", str(root))] if root else []), *more.items()], os.path.normcase(str(APP))
    while stack:
        rel, path = stack.pop()
        try:
            with os.scandir(path) as it:
                entries = list(it)
        except OSError:
            bad += 1
            continue
        for e in entries:
            try:
                r = rel + "/" + e.name if rel else e.name
                if e.name == ".git":
                    repos.append(rel)
                    continue
                if e.is_symlink():
                    continue
                if e.is_dir(follow_symlinks=False):
                    st = e.stat(follow_symlinks=False)
                    if getattr(st, "st_reparse_tag", 0) == 0xA0000003:      # 目录联接，避免绕圈
                        continue
                    if e.name[0] == "." or e.name.lower() in sk or os.path.normcase(e.path) == me:
                        continue
                    stack.append((r, e.path))
                elif KIND.get(ext(e.name)) and not e.name.startswith("~$"):
                    if len(files) >= 200000:
                        full = False
                        stack.clear()
                        break
                    st = e.stat(follow_symlinks=False)
                    files.append({"p": r, "k": kind(r), "t": round(st.st_mtime * 1000), "s": st.st_size})
            except OSError:
                bad += 1
    return {"files": files, "repos": repos, "bad": bad, "full": full}


def find_exe(name, *extra):
    p = shutil.which(name)
    if p:
        return p
    for e in extra:
        e = os.path.expandvars(os.path.expanduser(e))
        if os.path.isfile(e):
            return e
    return None


GIT = threading.Lock()


def git_exe():
    if MAC:
        return mac.git()
    return find_exe("git", r"%ProgramFiles%\Git\cmd\git.exe", r"%LOCALAPPDATA%\Programs\Git\cmd\git.exe")


def git_info(root, rel):
    exe = git_exe()
    out = {"dir": rel, "commits": [], "dirty": 0, "ahead": None}
    if not exe:
        out["err"] = 1
        return out
    env = dict(os.environ, GIT_OPTIONAL_LOCKS="0", GIT_TERMINAL_PROMPT="0")      # 不写索引，不弹登录

    def g(*a):
        r = subprocess.run([exe, "-c", "core.quotepath=false", "-c", "core.fsmonitor=false", "-c", "i18n.logOutputEncoding=utf-8", *a],
                           cwd=inside(root, rel), env=env, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE,
                           stderr=subprocess.DEVNULL, timeout=30, **HIDE)
        if r.returncode:
            raise OSError("git %d" % r.returncode)
        return r.stdout.decode("utf-8", "replace")
    fail = (OSError, subprocess.SubprocessError)
    try:
        mail = g("config", "user.email").strip()
    except fail:
        mail = ""
    try:
        for line in g("log", "--since=200.days", "-n", "600", "--pretty=format:%h%x09%ae%x09%at%x09%s").splitlines():
            h, m, t, s = (line.split("\t", 3) + [""] * 4)[:4]
            if t.isdigit() and (not mail or m == mail):
                out["commits"].append({"h": h, "t": int(t) * 1000, "s": s})
    except fail:
        out["err"] = 1
    try:
        out["dirty"] = sum(1 for x in g("status", "--porcelain").splitlines() if x)
    except fail:
        out["err"] = 1
    try:
        out["ahead"] = int(g("rev-list", "--count", "@{u}..HEAD"))
    except (*fail, ValueError):
        pass
    return out


def open_path(p, how=""):
    """how：空是默认程序，with 是由用户选程序，show 是在文件夹里定位。会运行的类型（.py、.js）不直接打开。"""
    if not p.exists():
        raise Problem("文件已移动或重命名", "ENOENT")
    if MAC:
        safe = ext(p.name) in OPENABLE or p.is_dir() and p.suffix != ".app"
        mac.start(p, how if how == "show" or how == "with" and p.is_file() else "" if safe else "show")
    elif not WIN:
        subprocess.Popen(["xdg-open", str(p.parent if how == "show" else p)])
    elif how == "with" and p.is_file():
        subprocess.Popen('rundll32.exe shell32.dll,OpenAs_RunDLL %s' % p)
    elif how != "show" and (p.is_dir() or ext(p.name) in OPENABLE):
        os.startfile(str(p))
    else:
        subprocess.Popen('explorer /select,"%s"' % p)


def start(p):
    """用默认程序打开应用自己的文件或文件夹。"""
    if WIN:
        os.startfile(str(p))
    else:
        subprocess.Popen(["/usr/bin/open" if MAC else "xdg-open", str(p)])


DRAFT = {}


def drafts(root, rel):
    """稿件的标题结构：[{h 标题, l 级别, n 字数}]，再加批注数和有没有修订痕迹。没改过的文件用上次的结果。"""
    try:
        p = inside(root, rel)
        if ext(p.name) != "docx":
            return None
        st = p.stat()
        k = (str(p), st.st_mtime_ns, st.st_size)
        if k not in DRAFT:
            if st.st_size > 100_000_000:
                return None
            DRAFT[k] = library.outline(p)
        return DRAFT[k]
    except (Problem, OSError, KeyError, ValueError, zipfile.BadZipFile) as e:
        log("读稿件", repr(e)[:200])
        return None


def save_report(root, name, text):
    d = inside(root, NAME)
    if not Path(root).is_dir():
        raise Problem("未找到研究文件夹")
    d.mkdir(exist_ok=True)
    name = re.sub(r'[\\/:*?"<>|\r\n]', "", str(name))[:60] or "报告"
    base = name if re.match(r"\d{4}-\d\d-\d\d_", name) else datetime.date.today().isoformat() + "_" + name
    for i in range(1, 1000):
        p = d / (base + ("_%d" % i if i > 1 else "") + ".md")
        try:
            with p.open("x", encoding="utf-8") as h:      # x：绝不覆盖已有文件
                h.write(text)
            return str(p)
        except FileExistsError:
            continue
    raise Problem("同名文件过多")


PLAIN = tuple("md txt py js r tex csv tsv bib ris json yaml yml xml html log ipynb m jl rmd qmd sh do".split())


def sheet_text(z):
    """Excel 里每张表的内容，一行一行用制表符分开。公式给的是上次算好的结果。"""
    names, say = z.namelist(), lambda q: html.unescape("".join(re.findall(r"<t(?: [^>]*)?>([^<]*)", re.sub(r"<rPh[\s\S]*?</rPh>", "", q))))
    shared = [say(q) for q in re.findall(r"<si>([\s\S]*?)</si>", z.read("xl/sharedStrings.xml").decode("utf-8"))] if "xl/sharedStrings.xml" in names else []
    rel = {}
    for t in re.findall(r"<Relationship [^>]*>", z.read("xl/_rels/workbook.xml.rels").decode("utf-8")):
        a = dict(re.findall(r'(\w+)="([^"]*)"', t))
        rel[a.get("Id")] = a.get("Target", "").lstrip("/")
    out = []
    for t in re.findall(r"<sheet [^>]*>", z.read("xl/workbook.xml").decode("utf-8")):
        a = dict(re.findall(r'([\w:]+)="([^"]*)"', t))
        f = rel.get(a.get("r:id"), "")
        f = f if f.startswith("xl/") else "xl/" + f
        if f not in names:
            continue
        out.append("【工作表 %s】" % a.get("name", ""))
        for row in re.findall(r"<row[ >][\s\S]*?</row>", z.read(f).decode("utf-8")):
            cells, at = [], 0
            for head, inner in re.findall(r"<c ([^>]*?)(?:/>|>([\s\S]*?)</c>)", row):
                h = dict(re.findall(r'(\w+)="([^"]*)"', head))
                col = 0
                for ch in re.sub(r"[^A-Z]", "", h.get("r", "")):
                    col = col * 26 + ord(ch) - 64
                cells += [""] * min(max(0, col - 1 - at), 200)          # 中间的空格子
                at = max(at + 1, col)
                v = re.search(r"<v>([^<]*)</v>", inner)
                v = html.unescape(v.group(1)) if v else say(inner)
                cells.append(shared[int(v)] if h.get("t") == "s" and v.isdigit() and int(v) < len(shared) else v)
            if any(cells):
                out.append("\t".join(cells))
    return "\n".join(out)


def file_text(p):
    x = ext(p.name)
    if x not in ("docx", "pptx", "xlsx") + PLAIN:
        raise Problem("读不了这种文件")
    if p.stat().st_size > 30_000_000:
        raise Problem("文件太大")
    if x in PLAIN:
        b = p.read_bytes()
        for enc in ("utf-8-sig", "gb18030"):
            try:
                return b.decode(enc)
            except UnicodeDecodeError:
                pass
        return b.decode("utf-8", "replace")
    with zipfile.ZipFile(p) as z:
        if x == "xlsx":
            return sheet_text(z)
        if x == "docx":
            s = z.read("word/document.xml").decode("utf-8")
            s = re.sub(r"<w:del [\s\S]*?</w:del>", "", s)
            out = ["".join(re.findall(r"<w:t(?: [^>]*)?>([^<]*)", q)) for q in s.split("</w:p>")]
        else:
            ns = sorted((n for n in z.namelist() if re.fullmatch(r"ppt/slides/slide\d+\.xml", n)), key=lambda n: int(re.findall(r"\d+", n)[0]))
            out = []
            for i, n in enumerate(ns, 1):
                out.append("【第 %d 页】" % i)
                out += ["".join(re.findall(r"<a:t>([^<]*)", q)) for q in z.read(n).decode("utf-8").split("</a:p>")]
    return "\n".join(html.unescape(t) for t in out if t.strip())


# ---------- 对话里上传的文件：存一份在 data/files，旁边的 .txt 是读出来的文字 ----------
UP = DATA / "files"
PICS = {"png": "image/png", "jpg": "image/jpeg", "jpeg": "image/jpeg", "webp": "image/webp", "gif": "image/gif"}


FIGU, TRASH = {}, {}


def fail(m):
    raise Problem(m)


def ch_dirs(cfg, docs):
    """{章的编号: 对应论文的本地文件夹}，论文库的结果图从这里读。"""
    o = {}
    for k, d in docs.items():
        if k.startswith("papers/") and re.fullmatch(r"\d{1,3}", str(d.get("ch") or "")) and isinstance(d.get("dirs"), list) and d["dirs"]:
            try:
                o.setdefault(int(d["ch"]), inside(cfg["root"], d["dirs"][0]))
            except Problem:
                pass
    return o


def up_file(i):
    if not re.fullmatch(r"[0-9a-f]{16}\.[a-z0-9]{1,8}", str(i or "")) or not (UP / i).is_file():
        raise Problem("本机无此文件", "nofile")
    return UP / i


def up_text(i, text=None):
    t = up_file(i).with_name(i + ".txt")
    if text is not None:
        t.write_text(text, "utf-8")
    return t.read_text("utf-8") if t.is_file() else ""


def upload(name, b):
    x = ext(name)
    if x in ("doc", "xls", "ppt"):
        raise Problem("不支持旧版 .%s 格式，请另存为 .%sx" % (x, x))
    if x not in ("pdf", "docx", "pptx", "xlsx") + PLAIN and x not in PICS:
        raise Problem("不支持的文件格式：" + name[:60])
    i = secrets.token_hex(8) + "." + x
    UP.mkdir(parents=True, exist_ok=True)
    (UP / i).write_bytes(b)
    if x in PICS or x == "pdf":                       # PDF 的文字由窗口里的 pdf.js 读出来，再存回来
        return {"id": i, "n": 0}
    try:
        return {"id": i, "n": len(up_text(i, file_text(UP / i)))}
    except (Problem, zipfile.BadZipFile, KeyError, ValueError) as e:
        (UP / i).unlink()
        raise e if isinstance(e, Problem) else Problem("文件无法打开，可能已损坏或加密")


def tidy_uploads(docs):
    """删掉没有对话在用、放了两天以上的上传副本。"""
    used = set(re.findall(r"[0-9a-f]{16}\.[a-z0-9]{1,8}", json.dumps({k: v for k, v in docs.items() if k.startswith("chats/")})))
    for f in UP.glob("*") if UP.is_dir() else ():
        m = re.match(r"[0-9a-f]{16}\.[a-z0-9]{1,8}", f.name)
        if m and m.group(0) not in used and time.time() - f.stat().st_mtime > 2 * 86400:
            f.unlink()


def comments(p):
    """读 Word 批注：谁、哪天、说了什么、批在哪句话上。已标记为“已解决”的跳过。"""
    if ext(p.name) != "docx" or p.stat().st_size > 100_000_000 or not zipfile.is_zipfile(p):
        return []
    with zipfile.ZipFile(p) as z:
        names = set(z.namelist())
        if "word/comments.xml" not in names:
            return []
        cm, body = z.read("word/comments.xml").decode("utf-8"), z.read("word/document.xml").decode("utf-8")
        ex = z.read("word/commentsExtended.xml").decode("utf-8") if "word/commentsExtended.xml" in names else ""
    done = set()
    for t in re.findall(r"<w15:commentEx [^>]*>", ex):
        if re.search(r'w15:done="(1|true)"', t):
            done.update(re.findall(r'w15:paraId="(\w+)"', t))
    say = lambda t: html.unescape("\n".join("".join(re.findall(r"<w:t(?: [^>]*)?>([^<]*)", q)) for q in t.split("</w:p>"))).strip()
    out = []
    for head, inner in re.findall(r"<w:comment (.*?)>(.*?)</w:comment>", cm, re.S):
        at = dict(re.findall(r'w:(\w+)="([^"]*)"', head))
        text = say(inner)
        if not text or done & set(re.findall(r'w14:paraId="(\w+)"', inner)):
            continue
        i = re.escape(at.get("id", ""))
        m = re.search(r'<w:commentRangeStart [^>]*w:id="%s"[^>]*>(.*?)<w:commentRangeEnd [^>]*w:id="%s"' % (i, i), body, re.S)
        out.append({"who": html.unescape(at.get("author", "")), "date": at.get("date", "")[:10], "text": text,
                    "quote": say(m.group(1)).replace("\n", " ") if m else ""})
    return out


# ---------- 给 Claude 用的只读工具（MCP，走标准输入输出） ----------
TOOLS = [
    {"name": "find_files", "description": "按关键词查找研究文件夹里的文件，返回相对路径、类型和修改日期，最近的在前。多个关键词用空格分开，都要匹配路径。",
     "inputSchema": {"type": "object", "properties": {"query": {"type": "string"}}, "required": ["query"]}},
    {"name": "read_file", "description": "读取研究文件夹里一个文件的文字（docx、pptx、md、txt、py、js、r、tex、csv、bib、ris）。path 用 find_files 返回的相对路径，start 是起始字符。每次最多 12000 字符。",
     "inputSchema": {"type": "object", "properties": {"path": {"type": "string"}, "start": {"type": "integer"}}, "required": ["path"]}}]


TOOLS.append({"name": "read_upload", "description": "接着读用户在对话里上传的文件的文字。id 是对话里给出的文件编号，start 是起始字符。每次最多 20000 字符。",
              "inputSchema": {"type": "object", "properties": {"id": {"type": "string"}, "start": {"type": "integer"}}, "required": ["id"]}})
RECORDS = {"tasks": "任务", "memos": "备忘", "snips": "写作素材", "res": "资源收藏", "learn": "日常学习", "meets": "讨论记录", "notes": "讨论和审稿意见", "marks": "节点", "papers": "论文与项目", "lit": "文献要点与阅读笔记", "gains": "文献里得到的想法、知识点、方法和疑问",
           "log": "完成记录和随手记", "diary": "研究日志", "know": "文献综述", "review": "每周复盘", "sections": "论文小节", "outs": "成果", "keys": "关键事项"}
TOOLS.append({"name": "search_records", "description": "查用户在这个系统里自己记下的内容：" + "、".join(RECORDS.values()) + "。query 用空格分开关键词，留空就按 kind 列出最近的。",
              "inputSchema": {"type": "object", "properties": {"query": {"type": "string"}, "kind": {"type": "string", "enum": list(RECORDS.values())}}}})


def weather(q):
    """首页的天气：只在用户选了位置以后才查。发出去的只有大约 10 公里精度的坐标，或者输入的城市名。"""
    if "name" in q:
        name = q["name"].strip()[:60]
        if len(name) < 2:
            raise Problem("请输入完整的城市名称")
        u = "https://geocoding-api.open-meteo.com/v1/search?" + urllib.parse.urlencode({"name": name, "count": 8, "language": "zh"})
    else:
        try:
            la, lo = round(float(q["lat"]), 1), round(float(q["lon"]), 1)
        except (KeyError, ValueError):
            raise Problem("位置无效")
        if not (-90 <= la <= 90 and -180 <= lo <= 180):
            raise Problem("位置无效")
        u = "https://api.open-meteo.com/v1/forecast?" + urllib.parse.urlencode({
            "latitude": la, "longitude": lo, "timezone": "auto", "forecast_days": 1, "daily": "sunrise,sunset",
            "current": "temperature_2m,weather_code,cloud_cover,wind_speed_10m,snow_depth,is_day"})
    try:
        with urllib.request.urlopen(urllib.request.Request(u, headers={"User-Agent": "Mozilla/5.0"}), timeout=15) as r:
            d = json.loads(r.read(1_000_000))
    except (OSError, ValueError):
        raise Problem("天气获取失败，请检查网络", "net")
    if "name" in q:
        return {"list": [{"name": x["name"], "at": "，".join(dict.fromkeys(y for y in (x.get("admin1"), x.get("country")) if y and y != x["name"])),
                          "lat": round(x["latitude"], 1), "lon": round(x["longitude"], 1)} for x in d.get("results") or []]}
    c, y = d.get("current") or {}, d.get("daily") or {}
    if c.get("weather_code") is None:
        raise Problem("天气获取失败", "net")
    hm = lambda k: (lambda t: int(t[11:13]) + int(t[14:16]) / 60 if len(t) >= 16 else None)(str((y.get(k) or [""])[0] or ""))
    return {"code": c["weather_code"], "t": c.get("temperature_2m"), "cloud": c.get("cloud_cover"), "wind": c.get("wind_speed_10m"),
            "snow": c.get("snow_depth"), "rise": hm("sunrise"), "set": hm("sunset")}


def records(a):
    docs, w, out = json.loads(DB_FILE.read_text("utf-8")), str(a.get("query") or "").lower().split(), []
    for p, d in docs.items():
        k = RECORDS.get(p.split("/")[0])
        if not k or (a.get("kind") and a["kind"] != k):
            continue
        sec = docs.get("sections/" + str(d.get("sec") or ""), {})
        t = "；".join("%s=%s" % (x, "，".join(z["t"] + ("（完成）" if z.get("ok") else "") for z in y) if x in ("tg", "subs") else "，".join(map(str, y)) if x == "tags" else y)
                    for x, y in d.items() if isinstance(y, (str, list)) and y and x not in ("sig", "sec", "uses", "ref", "meet", "task", "proj", "mark")) + ("；用在 %s %s" % (docs.get("papers/" + str(sec.get("pj") or ""), {}).get("name", "") or "学位论文 " + str(sec.get("no", "")), sec.get("name", "")) if sec else "")
        uses = [(lambda o: " ".join(str(o.get(x) or "") for x in ("no", "name")).strip() if o else u)(docs.get(u)) for u in d.get("uses") or [] if isinstance(u, str)]
        if uses:
            t += "；用在 " + "、".join(uses)
        proj = docs.get("papers/" + str(d.get("proj") or ""), {})
        if proj:
            t += "；属于 " + str(proj.get("name", ""))
        ref = docs.get(str(d.get("ref") or ""), {})
        if ref:
            t += "；针对 %s" % " ".join(str(ref.get(x) or "") for x in ("no", "name", "text")).strip()
        if k in ("研究日志", "每周复盘"):
            t = p.split("/")[1] + "；" + t
        if all(x in (p + " " + t).lower() for x in w):
            out.append((str(d.get("at") or d.get("date") or ""), "【%s】%s%s" % (k, "（已完成）" if d.get("done") else "", t[:2000 if k == "讨论记录" else 700])))
    out.sort(key=lambda x: x[0], reverse=True)
    return "\n".join(t for _, t in out[:40])[:14000] or "没有找到"


def tool(root, skip, extra, name, a, cache={}):
    if name == "search_records":
        return records(a)
    if name == "read_upload":
        t, s = up_text(a.get("id")), max(0, int(a.get("start") or 0))
        return t[s:s + 20000] + ("\n……全文 %d 字符，可以从 %d 接着读" % (len(t), s + 20000) if len(t) > s + 20000 else "")
    if name in extra:
        return extra[name][0](a)
    if name == "find_files":
        if "f" not in cache:
            cache["f"] = sorted(scan(root, skip)["files"], key=lambda f: -f["t"])
        w = str(a.get("query", "")).lower().split()
        hit = [f for f in cache["f"] if all(x in f["p"].lower() for x in w)][:40]
        return "\n".join("%s | %s | %s" % (f["p"], f["k"], datetime.date.fromtimestamp(f["t"] / 1000)) for f in hit) or "没有找到"
    if name == "read_file":
        rel = str(a.get("path") or "").replace("\\", "/")
        sk = {x.strip().lower() for x in re.split(r"[,，\n]", skip) if x.strip()}
        if any(x.lower() in sk or x.startswith(".") for x in rel.split("/")[:-1]):
            raise Problem("这个文件夹设置成了跳过")
        t = file_text(inside(root, rel))
        s = max(0, int(a.get("start") or 0))
        return t[s:s + 12000] + ("\n……全文 %d 字符，可以从 %d 接着读" % (len(t), s + 12000) if len(t) > s + 12000 else "")
    raise Problem("没有这个工具")


def toolbox(cfg):
    """AI 能用的只读工具，按“可查阅的资料”里的开关过滤。返回 (清单, 另外两个模块提供的工具)。"""
    extra = library.tools(ZOT, library.zotero_dir(cfg), VAULT, library.vault_dir(cfg))
    lib = cfg["thesis"] and thesis.folder(cfg)
    if lib and (lib / "2_章节").is_dir():
        extra.update(thesis.tools(THES, lib))
    src = BOX.load()["src"]
    off = {n for k, l in ai.SRC.items() if not src[k] or k == "file" and not (cfg["root"] or EXTRA) for n in l}
    return [t for t in TOOLS + [{"name": n, "description": d, "inputSchema": s} for n, (_, d, s) in extra.items()] if t["name"] not in off], extra


def mcp(root, skip, zotero="", vault="", thes=""):
    listed, extra = toolbox({"root": root, "zotero": zotero, "vault": vault, "thesis": thes})
    names = {t["name"] for t in listed}
    out = sys.stdout.buffer
    for line in sys.stdin.buffer:
        try:
            m = json.loads(line)
        except ValueError:
            continue
        if "id" not in m or "method" not in m:
            continue
        r, p = {"jsonrpc": "2.0", "id": m["id"]}, m.get("params") or {}
        if m["method"] == "initialize":
            r["result"] = {"protocolVersion": p.get("protocolVersion", "2025-06-18"), "capabilities": {"tools": {}},
                           "serverInfo": {"name": "research-files", "version": "1.0"}}
        elif m["method"] == "tools/list":
            r["result"] = {"tools": listed}
        elif m["method"] == "tools/call":
            try:
                if p.get("name") not in names:
                    raise Problem("没有这个工具")
                r["result"] = {"content": [{"type": "text", "text": tool(root, skip, extra, p.get("name"), p.get("arguments") or {})}]}
            except Exception as e:
                r["result"] = {"content": [{"type": "text", "text": "出错：%s" % e}], "isError": True}
        elif m["method"] == "ping":
            r["result"] = {}
        else:
            r["error"] = {"code": -32601, "message": "not supported"}
        out.write(json.dumps(r, ensure_ascii=False).encode("utf-8") + b"\n")
        out.flush()


# ---------- Claude（通过本机的 Claude Code，用你自己的账号，可选） ----------
def claude_exe():
    return find_exe("claude", r"%USERPROFILE%\.local\bin\claude.exe", r"%APPDATA%\npm\claude.cmd",
                    r"%LOCALAPPDATA%\Microsoft\WinGet\Links\claude.exe", "~/.local/bin/claude")


def claude_env():
    env = dict(os.environ)
    for k, v in urllib.request.getproxies().items():       # Windows 的系统代理，命令行程序默认不会用
        if k in ("http", "https") and not (env.get(k.upper() + "_PROXY") or env.get(k + "_proxy")):
            env[k.upper() + "_PROXY"] = v if "://" in v else "http://" + v
    return env


def codex_exe():
    return find_exe("codex", r"%APPDATA%\npm\codex.cmd", r"%LOCALAPPDATA%\Microsoft\WinGet\Links\codex.exe", "~/.local/bin/codex")


def tool_state(v):
    """官方工具的状态：missing 没装，login 没登录，ok 可以用。"""
    exe = claude_exe() if v == "claude" else codex_exe()
    if not exe:
        return "missing"
    try:
        DATA.mkdir(parents=True, exist_ok=True)
        r = subprocess.run([exe, *(["auth", "status"] if v == "claude" else ["login", "status"])], stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
                           timeout=60, cwd=str(DATA), env=claude_env(), **HIDE)
        if v == "codex":
            return "login" if r.returncode else "ok"
        return "ok" if json.loads(r.stdout.decode("utf-8", "replace")).get("loggedIn") else "login"
    except (OSError, ValueError, subprocess.SubprocessError) as e:
        log(v, "登录状态", repr(e)[:200])
        return "login"


def ai_status(full=False):
    """现在用的连接能不能用。full 时把两个官方工具都查一遍，“设置”里要显示。"""
    d = BOX.load()
    on = next((c for c in d["list"] if c["id"] == d["on"]), None)
    need = {"claude", "codex"} if full or not d["init"] else {c["kind"] for c in d["list"]} & {"claude", "codex"}
    tools = {}
    ts = [threading.Thread(target=lambda v=v: tools.__setitem__(v, tool_state(v))) for v in need]
    [t.start() for t in ts]
    [t.join() for t in ts]
    if not d["init"]:
        BOX.first(tools)
        d = BOX.load()
        on = next((c for c in d["list"] if c["id"] == d["on"]), None)
    state = "missing" if not on else tools.get(on["kind"], "ok")
    return {**BOX.public(), "state": state, "tools": tools}


def windows(info):
    """Claude Code 每次回答时带回的用量：{窗口: {used: 用掉的比例, reset: 什么时候重置（秒）}}。"""
    out, w = {}, info.get("unifiedWindows")
    for k, v in (w if isinstance(w, dict) else {info.get("rateLimitType"): info}).items():
        if k and isinstance(v, dict) and isinstance(v.get("utilization"), (int, float)):
            out[str(k)] = {"used": v["utilization"], "reset": v.get("resetsAt") or 0}
    return out


def ai_usage(state={"off": False}):
    """不提问也能看余量：让 Claude Code 执行它自带的 /usage，这一步不经过模型，不花额度。"""
    exe, out = claude_exe(), {}
    if not exe or state["off"]:
        return out
    DATA.mkdir(parents=True, exist_ok=True)
    try:
        r = subprocess.run([exe, "-p", "/usage", "--output-format", "json", "--no-session-persistence", "--setting-sources", "user", "--strict-mcp-config", "--tools="],
                           stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, timeout=45, cwd=str(DATA), env=claude_env(), **HIDE)
        m = json.loads(r.stdout.decode("utf-8", "replace"))
    except (OSError, ValueError, subprocess.SubprocessError) as e:
        log("读余量", repr(e)[:200])
        return out
    if m.get("num_turns"):                            # 万一以后的版本把它当成提问，就不再这样读
        state["off"] = True
    now = datetime.datetime.now()
    for name, used, rest in re.findall(r"Current (session|week[^:\n]*):\s*(\d+)% used([^\n]*)", str(m.get("result") or "")):
        t = re.search(r"resets (?:([A-Z][a-z]{2}) (\d+)(?:,)? at )?(\d+)(?::(\d+))?\s*(am|pm)", rest)
        at = 0
        if t:
            h = int(t.group(3)) % 12 + (12 if t.group(5) == "pm" else 0)
            mon = "Jan Feb Mar Apr May Jun Jul Aug Sep Oct Nov Dec".split()
            try:
                d = now.replace(hour=h, minute=int(t.group(4) or 0), second=0, microsecond=0)
                if t.group(1) in mon:
                    d = d.replace(month=mon.index(t.group(1)) + 1, day=int(t.group(2)))
                    if d < now - datetime.timedelta(days=30):
                        d = d.replace(year=d.year + 1)
                elif d < now:
                    d += datetime.timedelta(days=1)
                at = int(d.timestamp())
            except ValueError:
                pass
        x = re.search(r"\((.*?)\)", name)
        k = "five_hour" if name == "session" else "seven_day" if not x or "all" in x.group(1) else "week " + x.group(1).replace(" only", "")
        out[k] = {"used": int(used) / 100, "reset": at}
    return out


def ai_login(v="claude"):
    exe = codex_exe() if v == "codex" else claude_exe()
    if not exe:
        raise Problem("未安装 " + ai.VENDORS["codex" if v == "codex" else "claude"][0], "missing")
    if MAC:
        return mac.terminal([exe, *(["login"] if v == "codex" else ["auth", "login"])])
    subprocess.Popen([exe, *(["login"] if v == "codex" else ["auth", "login"])], cwd=str(DATA), env=claude_env(), **({"creationflags": 0x00000010} if WIN else {}))


def mcp_cmd(cfg):
    py = Path(sys.executable)
    if py.name.lower() == "pythonw.exe" and py.with_name("python.exe").exists():
        py = py.with_name("python.exe")
    return str(py), [str(APP / "server.py"), "--mcp", cfg["root"], cfg["skip"], cfg["zotero"], cfg["vault"], cfg["thesis"], json.dumps(EXTRA)]


def lines(cmd, send):
    """运行一个命令行工具，逐行产出它的输出；没有新内容时产出 None，最后产出 ("end", 错误输出)。不再要结果时连同子进程一起停掉。"""
    p = subprocess.Popen(cmd, stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE, cwd=str(DATA), env=claude_env(), start_new_session=not WIN, **HIDE)
    q, err, end = queue.Queue(), [], time.monotonic() + AI_TIMEOUT

    def feed():
        try:
            p.stdin.write(send)
            p.stdin.close()
        except OSError:
            pass

    def read():
        for line in p.stdout:
            q.put(line)
        q.put(None)
    for t in (feed, read, lambda: err.append(p.stderr.read())):
        threading.Thread(target=t, daemon=True).start()
    try:
        while True:
            if time.monotonic() > end:
                raise ai.AiError("响应超时", "timeout")
            try:
                line = q.get(timeout=2)
            except queue.Empty:
                yield None
                continue
            if line is None:
                time.sleep(0.2)
                yield "end", b"".join(err).decode("utf-8", "replace").strip()
                return
            try:
                m = json.loads(line)
            except ValueError:
                continue
            if isinstance(m, dict):
                yield m
    finally:
        if p.poll() is None:
            if WIN:
                subprocess.run(["taskkill", "/T", "/F", "/PID", str(p.pid)], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, **HIDE)
            else:
                try:
                    os.killpg(p.pid, signal.SIGKILL)      # 连同它开的子进程
                except OSError:
                    p.kill()
        p.wait()


def codex_stream(prompt, tools, cfg, model="", effort="", web=False, pics=()):
    """用 ChatGPT 账号，经 Codex 的非交互方式。关掉它执行命令的能力，只给这里的只读工具。"""
    exe = codex_exe()
    if not exe:
        raise Problem("未安装 Codex", "missing")
    DATA.mkdir(parents=True, exist_ok=True)
    cmd = [exe, "exec", "--json", "--ephemeral", "--skip-git-repo-check", "--ignore-user-config", "--sandbox", "read-only",
           "--disable", "shell_tool", "--no-subagents", "--web-search", "live" if web else "disabled"]
    if re.fullmatch(r"[a-z][\w.\-]{1,60}", model):
        cmd += ["--model", model]
    if effort in ("low", "medium", "high", "xhigh"):
        cmd += ["--effort", effort]
    if tools:
        py, args = mcp_cmd(cfg)
        q = lambda x: json.dumps(x, ensure_ascii=False)
        for k, v in (("command", q(py)), ("args", q(args)), ("default_tools_approval_mode", '"approve"')):
            cmd += ["-c", "mcp_servers.research.%s=%s" % (k, v)]
    for x in pics:
        try:
            cmd += ["--image", str(up_file(x.get("id")))]
        except Problem:
            continue
    yield {"model": model or "ChatGPT"}
    text = why = ""
    for m in lines(cmd + ["-"], (ai.SYSTEM + "\n\n" + prompt).encode("utf-8")):
        if m is None:
            yield None
        elif isinstance(m, tuple):
            log("codex 没有返回结果", m[1][-300:])
            yield {"error": why or "ChatGPT 没有返回结果", "code": "login" if re.search(r"log ?in|401|unauthorized", why + m[1][-500:], re.I) else "ai"}
            return
        elif m.get("type") in ("item.started", "item.completed"):
            i = m.get("item") or {}
            if i.get("type") == "mcp_tool_call" and m["type"] == "item.started":
                a = i.get("arguments") or {}
                yield {"step": str(i.get("tool") or ""), "arg": str(next((a[k] for k in ("query", "path", "key", "id", "kind") if a.get(k)), ""))[:200]}
            elif i.get("type") == "web_search" and m["type"] == "item.started":
                yield {"step": "WebSearch", "arg": str(i.get("query") or "")[:200]}
            elif i.get("type") == "agent_message" and i.get("text"):
                text = i["text"]
                yield {"text": text}
        elif m.get("type") in ("error", "turn.failed"):
            why = str(m.get("message") or (m.get("error") or {}).get("message") or "")[:300]
        elif m.get("type") == "turn.completed":
            u = m.get("usage") or {}
            yield {"tok": [u.get("input_tokens") or 0, u.get("output_tokens") or 0]}
            yield {"done": text} if text else {"error": why or "ChatGPT 没有返回结果", "code": "ai"}
            return


def ai_go(b, cfg):
    """按用途选好连接和模型，再交给对应的方式。所有方式产出的格式都一样。"""
    c, model = BOX.pick(str(b.get("use") or "chat"), str(b.get("conn") or ""), str(b.get("model") or ""))
    prompt, tools, effort, web = str(b.get("prompt") or ""), bool(b.get("tools")), str(b.get("effort") or ""), bool(b.get("web"))
    pics = [x for x in b.get("pics") or [] if isinstance(x, dict)][-20:]
    if c["kind"] == "claude":
        g = ai_stream(prompt, tools, cfg, model, effort, web, pics)
    elif c["kind"] == "codex":
        g = codex_stream(prompt, tools, cfg, model, effort, web, pics)
    else:
        l, extra = toolbox(cfg) if tools else ([], {})
        img = []
        for x in pics:
            try:
                f = up_file(x.get("id"))
                img.append((str(x.get("name") or ""), PICS[ext(f.name)], base64.b64encode(f.read_bytes()).decode()))
            except (Problem, KeyError):
                continue
        g = ai.ask(c, model, ai.unlock(c.get("key")), prompt, img, l, lambda n, a: tool(cfg["root"], cfg["skip"], extra, n, a, {}), effort, web, AI_TIMEOUT)
    tok = None
    try:
        for m in g:
            if m and m.get("tok"):
                tok = m["tok"]
                continue
            if m and m.get("error"):
                log("AI 出错", c["v"], m.get("code"))
            yield m
    except ai.AiError as e:
        yield {"error": str(e), "code": e.code}
    finally:
        g.close()
        tok = tok or c.get("_tok")
        if tok:
            BOX.add(c["id"], *tok)


def ai_stream(prompt, tools, cfg, model="", effort="", web=False, pics=()):
    """先产出 {"model": 实际用的模型}；查资料时产出 {"step": 工具名, "arg": 查什么}；产出 {"text": 到目前为止的文字}，最后产出 {"done": 全文} 或 {"error":…, "code":…}；没有新内容时产出 None。"""
    exe = claude_exe()
    if not exe:
        raise Problem("未安装 Claude Code", "missing")
    DATA.mkdir(parents=True, exist_ok=True)
    # 不给任何内置工具，不读项目里的配置，不留会话记录
    cmd = [exe, "-p", "--output-format", "stream-json", "--verbose", "--include-partial-messages", "--no-session-persistence",
           "--setting-sources", "user", "--strict-mcp-config", "--disable-slash-commands", "--permission-mode", "dontAsk",
           "--system-prompt", ai.SYSTEM,
           "--tools=" + ("WebSearch" if web else "")]
    allow = ["WebSearch"] if web else []
    if re.fullmatch(r"[a-z][\w.\-]{1,60}", model):
        cmd += ["--model", model]
    if effort in ("low", "medium", "high", "xhigh", "max"):
        cmd += ["--effort", effort]
    if tools:
        py, args = mcp_cmd(cfg)
        f = DATA / "mcp.json"
        f.write_text(json.dumps({"mcpServers": {"research": {"command": py, "args": args}}}), "utf-8")
        cmd += ["--mcp-config", str(f)]
        allow += ["mcp__research__" + t["name"] for t in toolbox(cfg)[0]]
    if allow:
        cmd += ["--allowedTools", ",".join(allow)]
    send = prompt.encode("utf-8")
    if pics:                                          # 有图时，文字和图一起按 JSON 传进去
        parts = [{"type": "text", "text": prompt}]
        for x in pics:
            try:
                f = up_file(x.get("id"))
            except Problem:
                continue
            parts += [{"type": "text", "text": "图：" + str(x.get("name") or "")},
                      {"type": "image", "source": {"type": "base64", "media_type": PICS[ext(f.name)], "data": base64.b64encode(f.read_bytes()).decode()}}]
        cmd += ["--input-format", "stream-json"]
        send = json.dumps({"type": "user", "message": {"role": "user", "content": parts}}).encode("utf-8") + b"\n"
    text = ""
    for m in lines(cmd, send):
        if m is None:
            yield None
        elif isinstance(m, tuple):
            log("claude 没有返回结果", m[1][-500:])
            yield {"error": m[1][-200:] or "Claude 没有返回结果", "code": "ai"}
            return
        elif m.get("type") == "stream_event" and not m.get("parent_tool_use_id"):
            e = m.get("event") or {}
            if e.get("type") == "message_start":
                text = ""
            elif e.get("type") == "content_block_delta" and e["delta"].get("type") == "text_delta":
                text += e["delta"]["text"]
                yield {"text": text}
        elif m.get("type") == "system" and m.get("subtype") == "init":
            yield {"model": str(m.get("model") or "")}
        elif m.get("type") == "rate_limit_event":
            w = windows(m.get("rate_limit_info") or {})
            if w:
                yield {"usage": w}
        elif m.get("type") == "assistant" and not m.get("parent_tool_use_id"):
            for c in (m.get("message") or {}).get("content") or []:
                if isinstance(c, dict) and c.get("type") == "tool_use":
                    a = c.get("input") or {}
                    yield {"step": str(c.get("name") or "").replace("mcp__research__", ""), "arg": str(a.get("query") or a.get("path") or a.get("key") or a.get("id") or a.get("kind") or "")[:200]}
        elif m.get("type") == "result":
            u = m.get("usage") or {}
            yield {"tok": [sum(int(u.get(k) or 0) for k in ("input_tokens", "cache_read_input_tokens", "cache_creation_input_tokens")), int(u.get("output_tokens") or 0)]}
            r = str(m.get("result") or "")
            if m.get("is_error") or m.get("subtype") != "success":
                log("claude 出错", m.get("subtype"), r[:500])
                code = "credits" if "usage credits" in r else "login" if re.search(r"log ?in|authenticat|API key", r, re.I) else "limit" if re.search(r"limit|429", r, re.I) else "ai"
                yield {"error": r[:300] or str(m.get("subtype")), "code": code}
            else:
                yield {"done": r or text}
            return


# ---------- 网页服务 ----------
class Server(ThreadingHTTPServer):
    daemon_threads = True
    allow_reuse_address = not WIN          # Windows 上打开它会让两个程序同时占一个端口
    store = None
    quit = False
    pages, seen = 0, time.monotonic()      # 开着几个窗口；最后一次有窗口的时间
    count = threading.Lock()


class Handler(BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"

    def log_message(self, *a):
        pass

    def send(self, code, body, kind="application/json; charset=utf-8"):
        if not isinstance(body, bytes):
            body = json.dumps(body, ensure_ascii=False).encode("utf-8")
        self.send_response(code)
        for k, v in {"Content-Type": kind, "Content-Length": str(len(body)), "Cache-Control": "no-store",
                     "X-Content-Type-Options": "nosniff", "X-Frame-Options": "DENY", "Referrer-Policy": "no-referrer",
                     "Content-Security-Policy": "default-src 'self'; script-src 'self' 'wasm-unsafe-eval'; style-src 'self' 'unsafe-inline'; img-src 'self' data:; frame-ancestors 'none'"}.items():
            self.send_header(k, v)
        self.end_headers()
        self.wfile.write(body)

    def allowed(self, q):
        """只接受本机窗口发来的请求，别的网页碰不到这里。"""
        port = self.server.server_address[1]
        if self.headers.get("Host") not in ("127.0.0.1:%d" % port, "localhost:%d" % port):
            return False
        return secrets.compare_digest((self.headers.get("X-Token") or q.get("token") or "").encode(), TOKEN.encode())

    def stream_start(self, kind):
        self.close_connection = True
        self.send_response(200)
        self.send_header("Content-Type", kind)
        self.send_header("Cache-Control", "no-store")
        self.send_header("Connection", "close")
        self.end_headers()

    def do_GET(self):
        u = urllib.parse.urlsplit(self.path)
        q = dict(urllib.parse.parse_qsl(u.query))
        if u.path == "/api/ping":
            return self.send(200, {"app": APP_ID})
        if not u.path.startswith("/api/"):
            return self.static(u.path)
        self.guard(q, lambda: self.get(u.path, q))

    def do_POST(self):
        def go():
            n = int(self.headers.get("Content-Length") or 0)
            u = urllib.parse.urlsplit(self.path)
            up = u.path == "/api/upload"
            if n > (50_000_000 if up else 20_000_000):
                self.close_connection = True
                raise Problem("文件过大，上限 50 MB" if up else "内容太大")
            if up:
                return self.send(200, upload(dict(urllib.parse.parse_qsl(u.query)).get("name", ""), self.rfile.read(n)))
            body = json.loads(self.rfile.read(n) or b"{}")
            self.post(urllib.parse.urlsplit(self.path).path, body)
        self.guard({}, go)

    def guard(self, q, f):
        if not self.allowed(q):
            self.close_connection = True
            return self.send(403, {"error": "不允许"})
        try:
            f()
        except (BrokenPipeError, ConnectionError):
            self.close_connection = True
        except Problem as e:
            self.send(400, {"error": str(e), "code": e.code})
        except files.FileError as e:
            self.send(400, {"error": str(e), "code": e.code})
        except ai.AiError as e:
            self.send(400, {"error": str(e), "code": e.code})
        except repo.GitError as e:
            self.send(400, {"error": str(e), "code": "git"})
        except library.Missing as e:
            self.send(400, {"error": str(e), "code": "missing_source"})
        except Exception as e:
            log(self.path.split("?")[0], repr(e))
            self.send(500, {"error": str(e), "code": "error"})

    def static(self, path):
        p = (WEB / (urllib.parse.unquote(path).lstrip("/") or "index.html")).resolve()
        if WEB not in p.parents or not p.is_file():
            return self.send(404, {"error": "没有这个页面"})
        b = p.read_bytes()
        if p.name == "index.html":
            port = self.server.server_address[1]
            if self.headers.get("Host") not in ("127.0.0.1:%d" % port, "localhost:%d" % port):
                return self.send(403, {"error": "不允许"})
            b = b.replace(b"__TOKEN__", TOKEN.encode()).replace(b"__NAME__", html.escape(self.server.store.cfg()["name"]).encode())
        kind = {".js": "text/javascript", ".mjs": "text/javascript", ".css": "text/css", ".html": "text/html", ".woff2": "font/woff2"}.get(p.suffix)
        self.send(200, b, kind + "; charset=utf-8" if kind and kind[:4] == "text" else kind if kind else mimetypes.guess_type(p.name)[0] or "application/octet-stream")

    @staticmethod
    def file(cfg, b, write=False):
        """w 说明是哪里的文件：空是研究文件夹，z 是 Zotero 里的 PDF，u 是对话里的附件（这两种只能看）。"""
        w = b.get("w") or ""
        if w and write:
            raise Problem("此文件不能修改")
        if w == "u":
            return up_file(b.get("path"))
        if w == "z":
            a = library.find_pdf(ZOT, library.zotero_dir(cfg), str(b.get("path") or ""))
            if not a["here"]:
                raise Problem("本机无此 PDF，请先在 Zotero 中下载")
            return Path(a["file"])
        return inside(cfg["root"], b.get("path"))

    def get(self, path, q):
        st = self.server.store
        cfg = st.cfg()
        if path == "/api/db":
            self.send(200, st.docs)
        elif path == "/api/scan":
            self.send(200, scan(cfg["root"], cfg["skip"]))
        elif path == "/api/git":
            self.send(200, git_info(cfg["root"], q.get("dir", "")))
        elif path == "/api/repo":
            self.send(200, repo.Repo(git_exe(), inside(cfg["root"], q.get("dir"))).detail())
        elif path == "/api/read":
            self.send(200, inside(cfg["root"], q.get("path")).read_bytes(), "application/octet-stream")
        elif path == "/api/fview":                    # 在应用里预览
            self.send(200, files.view(self.file(cfg, q), int(q.get("sheet") or 0)))
        elif path == "/api/fraw":
            p = self.file(cfg, q)
            self.send(200, *(files.part(p, q["part"]) if q.get("part") else files.raw(p)))
        elif path == "/api/comments":
            self.send(200, comments(inside(cfg["root"], q.get("path"))))
        elif path == "/api/zotero":
            base = library.zotero_dir(cfg)
            self.send(200, ZOT.public(base))
            if not Handler.sweeping:                 # 先把清单给网页，再在后台读 PDF 里的批注
                Handler.sweeping = True
                threading.Thread(target=self.sweep, args=(st, base), daemon=True).start()
        elif path == "/api/vault":
            self.send(200, VAULT.index(library.vault_dir(cfg)))
        elif path == "/api/note":
            self.send(200, {"text": library.read_note(library.vault_dir(cfg), q.get("path"))})
        elif path == "/api/thesis":
            self.send(200, THES.index(thesis.folder(cfg), ch_dirs(cfg, st.docs)))
        elif path == "/api/tracklog":
            self.send(200, track.read(DATA / "修改记录", q.get("id"), int(q.get("skip") or 0)))
        elif path == "/api/tnote":
            self.send(200, {"text": THES.note(thesis.folder(cfg), q.get("path"))})
        elif path == "/api/tpic":
            f = THES.seen(thesis.folder(cfg), int(q["c"]), q["src"], ch_dirs(cfg, st.docs)) if q.get("src") else THES.fresh(thesis.folder(cfg), int(q["c"]), q.get("id")) if q.get("id") else THES.pic(thesis.folder(cfg), q.get("f"))
            self.send(200, f.read_bytes(), mimetypes.guess_type(f.name)[0] or "image/png")
        elif path == "/api/rawnote":                  # 在应用里改笔记之前，读原文
            self.send(200, thesis.raw_note(thesis.folder(cfg) if q.get("w") == "t" else library.vault_dir(cfg), q.get("path")))
        elif path == "/api/help":
            f = APP / "使用说明.md"
            self.send(200, {"text": f.read_text("utf-8-sig").replace("\r\n", "\n") if f.is_file() else ""})
        elif path == "/api/pdf":                      # 取划线处的原文时用，只读
            a = library.find_pdf(ZOT, library.zotero_dir(cfg), q.get("key"))
            if not a["here"]:
                raise Problem("本机无此 PDF")
            self.send(200, Path(a["file"]).read_bytes(), "application/pdf")
        elif path == "/api/marks":
            self.send(200, ZOT.marks(q.get("key")))
        elif path == "/api/pdfapps":
            self.send(200, sorted(library.pdf_apps()))
        elif path == "/api/dirs":
            self.send(200, folders.common())
        elif path == "/api/sync":
            self.send(200, st.sync.status())
        elif path == "/api/upload":                  # 对话里显示缩略图
            f = up_file(q.get("id"))
            if ext(f.name) not in PICS:
                raise Problem("不是图片")
            self.send(200, f.read_bytes(), PICS[ext(f.name)])
        elif path == "/api/uptext":
            self.send(200, {"text": up_text(q.get("id"))})
        elif path == "/api/weather":
            self.send(200, weather(q))
        elif path == "/api/usage":
            self.send(200, ai_usage())
        elif path == "/api/aimodel":                 # 只问账号默认是哪个模型，知道了就停，不等回答
            g, name = ai_stream("hi", False, cfg), ""
            for m in g:
                if m and "model" in m:
                    name = m["model"]
                if m:
                    break
            g.close()
            self.send(200, {"model": name})
        elif path == "/api/ai":
            self.send(200, ai_status(bool(q.get("full"))))
        elif path == "/api/events":
            self.events(st)
        else:
            self.send(404, {"error": "没有这个接口"})

    sweeping = False

    @staticmethod
    def sweep(st, base):
        try:
            if ZOT.sweep(base):
                st.tell("event/pdfnotes", None)
        except Exception as e:
            log("读 PDF 批注", repr(e))
        finally:
            Handler.sweeping = False

    def events(self, st):
        box, s = queue.Queue(), self.server
        st.subs.append(box)
        with s.count:
            s.pages += 1
        try:
            self.stream_start("text/event-stream; charset=utf-8")
            while True:
                try:
                    m = "data: " + json.dumps(box.get(timeout=10), ensure_ascii=False)
                except queue.Empty:
                    m = ": ok"
                self.wfile.write((m + "\n\n").encode("utf-8"))
                self.wfile.flush()
        finally:
            st.subs.remove(box)
            with s.count:
                s.pages -= 1
                s.seen = time.monotonic()

    def post(self, path, b):
        st = self.server.store
        cfg = st.cfg()
        if path == "/api/db":
            self.send(200, st.batch(b.get("items") or []) if b.get("op") == "batch" else st.change(b.get("op"), b.get("path"), b.get("data")))
        elif path == "/api/open":
            open_path(self.file(cfg, b), str(b.get("how") or ""))
            self.send(200, {})
        elif path == "/api/fsave":                    # 以下四个只在用户点了保存、新增、重命名、移到回收站时才会走到
            self.send(200, files.save(self.file(cfg, b, True), b.get("text"), b.get("sig"), DATA / "文件备份", bool(b.get("force"))))
        elif path == "/api/fnew":
            d = "" if b.get("dir") in (None, ".") else str(b["dir"]).replace("\\", "/").strip("/")
            p = files.create(self.file(cfg, {"path": d}, True), b.get("name"))
            self.send(200, {"p": d + "/" * bool(d) + p.name})
        elif path == "/api/frename":
            p, (d, x, _) = files.rename(self.file(cfg, b, True), b.get("name")), str(b.get("path")).replace("\\", "/").rpartition("/")
            self.send(200, {"p": d + x + p.name})
        elif path == "/api/ftrash":
            if b.get("undo"):
                files.restore(*(TRASH.pop(b["undo"], None) or fail("无法撤销，请从回收站还原")))
                self.send(200, {})
            else:
                p = self.file(cfg, b, True)
                f = files.trash(p, DATA / "文件备份")
                k = secrets.token_hex(8) if f else ""
                if f:
                    TRASH[k] = (f, p)
                self.send(200, {"undo": k})
        elif path == "/api/git":                      # 只有点了按钮才会走到这里
            g, op = repo.Repo(git_exe(), inside(cfg["root"], b.get("dir"))), b.get("op")
            if op == "diff":
                return self.send(200, g.diff(b.get("files")))
            with GIT:
                if op == "commit":
                    return self.send(200, {"h": g.commit(b.get("files"), b.get("msg"))})
                if op not in ("push", "pull", "fetch"):
                    raise Problem("没有这个操作")
                getattr(g, op)()
            self.send(200, {})
        elif path == "/api/report":
            self.send(200, {"path": save_report(cfg["root"], b.get("name"), str(b.get("text") or ""))})
        elif path == "/api/paper":
            library.open_paper(ZOT, library.zotero_dir(cfg), str(b.get("key")), b.get("how"), int(re.sub(r"\D", "", str(b.get("page") or "")) or 0), cfg["pdf"])
            self.send(200, {})
        elif path == "/api/zimport":
            if b.get("text"):
                self.send(200, {"n": library.zotero_import(str(b["text"]))})
            else:
                library.launch("zotero://select/library")
                self.send(200, {})
        elif path == "/api/ztag":                     # 在应用里改了文献标签，请 Zotero 写进去
            self.send(200, ZTAG.push(b.get("items") or [], bool(b.get("ask"))))
        elif path == "/api/quotes":
            ZOT.quote(str(b.get("key")), b.get("q") or {})
            st.tell("event/pdfnotes", None)
            self.send(200, {})
        elif path == "/api/opennote":
            library.open_note(library.vault_dir(cfg), b.get("path"))
            self.send(200, {})
        elif path == "/api/topen":
            THES.open(thesis.folder(cfg), b.get("path"))
            self.send(200, {})
        elif path == "/api/savenote":                 # 在应用里改完笔记，点了“保存”
            t = b.get("w") == "t"
            self.send(200, thesis.save_note(thesis.folder(cfg) if t else library.vault_dir(cfg), b.get("path"), b.get("text"), b.get("sig"), DATA / ("论文库备份" if t else "Obsidian备份")))
        elif path == "/api/tfig":                     # 在应用里换图；u 是撤销要用的记号，只留在内存里
            base, keep = thesis.folder(cfg), DATA / "论文库备份"
            if b.get("undo"):
                THES.unswap(base, FIGU.pop(b["undo"], None) or fail("无法撤销，原图保存在 data\\论文库备份"), keep)
                self.send(200, {})
            else:
                u = THES.addpic(base, b.get("c"), b["add"], up_file(b.get("up"))) if b.get("add") else THES.swap(base, b.get("c"), b.get("id"), up_file(b["up"]) if b.get("up") else None, keep)
                k = secrets.token_hex(8)
                FIGU[k] = u
                self.send(200, {"u": k})
        elif path == "/api/tedit":                    # 在应用里改了进度、数字、图的状态
            self.send(200, THES.edit(thesis.folder(cfg), b.get("path"), b.get("i"), b.get("raw"), b.get("kind"), b.get("v"), DATA / "论文库备份"))
        elif path == "/api/toutline":                 # 章节的名称、内容、次序和增删；撤销的记号只留在内存里
            if b.get("undo"):
                u, m = FIGU.pop(b["undo"], None) or fail("无法撤销，原笔记保存在 data\\论文库备份")
                if m:
                    shelf.undo(m)
                if u:
                    THES.unoutline(u)
                self.send(200, {})
            else:
                base, keep = thesis.folder(cfg), DATA / "论文库备份"
                u, m = THES.outline(base, b, keep), None
                if b.get("arrange"):                  # 章节改名、换次序、增删：文件夹、笔记名和链接一起改
                    try:
                        m = shelf.rename(base, b["arrange"], keep, [x["c"] for x in b.get("create") or []])
                    except BaseException:
                        THES.unoutline(u)
                        raise
                k = secrets.token_hex(8) if u or m else ""
                if k:
                    FIGU[k] = (u, m)
                self.send(200, {"u": k, "n": len(u)})
        elif path == "/api/tshelf":                   # 论文库的结构：检查、整理、撤销、新建
            keep = DATA / "论文库备份"
            if b.get("undo"):
                shelf.undo(FIGU.pop(b["undo"], None) or fail("无法撤销，原笔记保存在 data\\论文库备份"))
                self.send(200, {})
            elif b.get("op") == "new":
                self.send(200, {"path": shelf.create(b.get("parent") or "", b.get("name"), b.get("chs") or [], keep, b.get("q") or "")})
            elif b.get("op") == "apply":
                u = shelf.apply(thesis.folder(cfg), b.get("chs") or [], keep, b.get("q") or "", b.get("name") or "")
                k = secrets.token_hex(8) if u else ""
                if u:
                    FIGU[k] = u
                self.send(200, {"u": k, "zip": u["zip"] if u else ""})
            else:
                self.send(200, shelf.need(thesis.folder(cfg), b.get("chs") or []))
        elif path == "/api/track":                    # 论文内容变了：记一条，并更新它的大纲和 README
            d = DATA / "修改记录"
            if b.get("undo"):
                track.undo(FIGU.pop(b["undo"], None) or fail("无法撤销"))
                self.server.store.sync.dirty = True
                self.send(200, {})
            else:
                try:
                    f, why = inside(cfg["root"], b["dir"]) if b.get("dir") else None, None
                except Problem as e:
                    f, why = None, str(e)
                r, u = track.save(d, b, f, DATA / "文件备份")
                if why:
                    r["bad"].append(why)
                r["u"] = secrets.token_hex(8) if u and b.get("keep") else ""
                if r["u"]:
                    FIGU[r["u"]] = u
                self.server.store.sync.dirty = True
                self.send(200, r)
        elif path == "/api/tlit":                     # 文献笔记的阅读状态、章节、核心
            self.send(200, THES.lit(thesis.folder(cfg), b.get("k"), b.get("l"), DATA / "文献修改记录.jsonl"))
        elif path == "/api/ttoc":                     # 章节目录整份写到论文库
            self.send(200, THES.toc(thesis.folder(cfg), b.get("text"), DATA / "论文库备份"))
        elif path == "/api/helpopen":
            f = APP / "使用说明.md"
            start(f)
            self.send(200, {})
        elif path == "/api/logdir":                   # 日志放在哪个文件夹：给出建议，或核对用户选的
            base = library.vault_dir(cfg)
            self.send(200, {"dir": library.log_pick(base, b["pick"]), "base": str(base)} if b.get("pick") else library.log_where(VAULT, base, str(b.get("proj") or ""), b.get("papers") or []))
        elif path == "/api/newnote":
            self.send(200, {"path": library.new_note(VAULT, library.vault_dir(cfg), b.get("kind"), str(b.get("name") or ""), str(b.get("text") or ""), b.get("dir"), str(b.get("proj") or ""), b.get("papers") or [])})
        elif path == "/api/delnote":                  # 撤销一句话记录时，移走它刚新建的那篇
            library.drop_note(library.vault_dir(cfg), str(b.get("path") or ""), b.get("sig"), DATA / "Obsidian备份")
            self.send(200, {})
        elif path == "/api/data":
            start(DATA)
            self.send(200, {})
        elif path == "/api/uptext":
            self.send(200, {"n": len(up_text(b.get("id"), str(b.get("text") or "")))})
        elif path == "/api/upopen":
            f = up_file(b.get("id"))
            if ext(f.name) not in OPENABLE:
                raise Problem("不支持打开此类文件")
            start(f)
            self.send(200, {})
        elif path == "/api/aiconnect":                # 核对密钥，读出模型列表
            self.send(200, ai.connect(BOX, b))
        elif path == "/api/aisave":
            self.send(200, {"id": BOX.put(b)})
        elif path == "/api/aiset":
            BOX.change(b)
            self.send(200, BOX.public())
        elif path == "/api/pickdir":                  # 系统自带的选择文件夹窗口
            self.send(200, {"path": folders.pick(str(b.get("title") or ""), str(b.get("at") or ""))})
        elif path == "/api/drafts":                   # 每份稿件按标题切开，数出各节的字数
            self.send(200, {p: drafts(cfg["root"], p) for p in (b.get("paths") or [])[:40]})
        elif path == "/api/quit":                     # 安装新版本前先退出
            self.send(200, {})
            self.server.quit = True
        elif path == "/api/login":
            ai_login(str(b.get("v") or "claude"))
            self.send(200, {})
        elif path == "/api/ai":
            g = ai_go(b, cfg)
            first = next(g)                       # 装没装好，在开始回复之前就能知道
            self.stream_start("application/x-ndjson; charset=utf-8")
            try:
                while True:
                    self.wfile.write((json.dumps(first, ensure_ascii=False) if first else "").encode("utf-8") + b"\n")
                    self.wfile.flush()            # 窗口关了或点了“停”，这里会报错，随后结束 Claude
                    first = next(g)
            except StopIteration:
                pass
            except OSError:
                pass
            finally:
                g.close()
        else:
            self.send(404, {"error": "没有这个接口"})


# ---------- 启动 ----------
def titles(store):
    """窗口标题：设置里起的名字，没起过就是默认的。"""
    return {NAME, (store.docs.get("meta/cfg") or {}).get("name") or NAME}


def open_window(port):
    url = "http://127.0.0.1:%d/" % port
    if WIN:
        for e in (r"%ProgramFiles(x86)%\Microsoft\Edge\Application\msedge.exe", r"%ProgramFiles%\Microsoft\Edge\Application\msedge.exe",
                  r"%ProgramFiles%\Google\Chrome\Application\chrome.exe", r"%LOCALAPPDATA%\Google\Chrome\Application\chrome.exe"):
            e = os.path.expandvars(e)
            if os.path.isfile(e):
                return subprocess.Popen([e, "--app=" + url])
    webbrowser.open(url)


def running(port):
    try:
        no_proxy = urllib.request.build_opener(urllib.request.ProxyHandler({}))
        with no_proxy.open("http://127.0.0.1:%d/api/ping" % port, timeout=2) as r:
            return json.loads(r.read()).get("app") == APP_ID
    except (OSError, ValueError):
        return False


def shortcut(folder, remove=False):
    """folder 是 Desktop 或 Startup。路径用环境变量传给 PowerShell，中文路径也没问题。"""
    if not WIN:
        raise SystemExit("快捷方式只支持 Windows")
    py = Path(sys.executable)
    w = py.with_name("pythonw.exe")
    try:                                          # 快捷方式用你在“设置”里起的名字
        name = json.loads(DB_FILE.read_text("utf-8"))["meta/cfg"].get("name") or NAME
    except (OSError, ValueError, KeyError):
        name = NAME
    name = re.sub(r'[\\/:*?"<>|]', "", name) or NAME
    env = dict(os.environ, RS_NAME=name + ".lnk", RS_EXE=str(w if w.exists() else py), RS_ARG='"%s"' % (APP / "server.py"), RS_DIR=str(APP), RS_ICO=str(WEB / "icon.ico"), RS_WHERE=folder)
    ps = ("$d=[Environment]::GetFolderPath($env:RS_WHERE);$p=Join-Path $d $env:RS_NAME;")
    ps += "if(Test-Path $p){Remove-Item $p}" if remove else (
        "$s=(New-Object -ComObject WScript.Shell).CreateShortcut($p);$s.TargetPath=$env:RS_EXE;$s.Arguments=$env:RS_ARG;"
        "$s.WorkingDirectory=$env:RS_DIR;$s.IconLocation=$env:RS_ICO;$s.Save()")
    subprocess.run(["powershell", "-NoProfile", "-Command", ps], env=env, check=True)
    print("好了")


CODE = [APP / "ai.py", APP / "files.py", APP / "folders.py", APP / "sync.py", APP / "library.py", APP / "mac.py", APP / "repo.py", APP / "shelf.py", APP / "taskicon.py", APP / "thesis.py", APP / "track.py", APP / "server.py"]


def stamp():
    return [f.stat().st_mtime for f in CODE]


def updated(born):
    try:
        if stamp() == born:
            return False
        for f in CODE:
            compile(f.read_text("utf-8"), str(f), "exec")      # 没写完或有错就先不换
        return True
    except (OSError, SyntaxError, ValueError):
        return False


def keep_up(store):
    last = None
    while True:
        time.sleep(4)
        try:
            store.sync.tick()
            if store.docs is not last:
                store.mirror()
                last = store.docs
        except Exception as e:
            log("同步", repr(e))


def leave(store):
    store.sync.tick(True)
    store.mirror()


def stop_running():
    """安装或卸载时用：让正在运行的那一个存好数据再退出，最多等 15 秒。"""
    try:
        o = json.loads((DATA / "run.json").read_text("utf-8"))
        if not running(o["port"]):
            return
        u = "http://127.0.0.1:%d/api/quit" % o["port"]
        urllib.request.build_opener(urllib.request.ProxyHandler({})).open(urllib.request.Request(u, b"{}", {"X-Token": o["token"], "Content-Type": "application/json"}), timeout=5).close()
        for _ in range(30):
            time.sleep(0.5)
            if not (DATA / "run.json").exists():
                time.sleep(1)
                return
    except (OSError, ValueError, KeyError):
        pass


def main(argv):
    if argv[:1] == ["--mcp"]:
        if len(argv) > 6:
            EXTRA.update(json.loads(argv[6]))
        return mcp(argv[1], argv[2] if len(argv) > 2 else SKIP, *argv[3:6])
    if argv[:1] == ["--shortcut"]:
        return shortcut("Desktop")
    if argv[:1] in (["--autostart"], ["--no-autostart"]):
        return shortcut("Startup", argv[0] == "--no-autostart")
    if argv[:1] == ["--quit"]:
        return stop_running()
    show = "--no-window" not in argv
    folders.sharp()
    srv = None
    for port in range(PORT, PORT + 20):
        try:
            srv = Server(("127.0.0.1", port), Handler)
            break
        except OSError:
            if running(port):                       # 已经开着，再开一个窗口就行
                if not show and sys.stdout:
                    print(NAME + "已启动：http://127.0.0.1:%d/" % port, flush=True)
                return open_window(port) if show else None
    if not srv:
        raise SystemExit("没有可用的端口")
    srv.store = Store()
    srv.store.backup()
    try:
        tidy_uploads(srv.store.docs)
    except OSError as e:
        log("清理上传的文件", repr(e))
    srv.store.sync.tick()                       # 先把别的电脑的新内容拿进来，再开窗口
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    threading.Thread(target=keep_up, args=(srv.store,), daemon=True).start()
    if not os.environ.get("RS_DESKTOP"):          # 桌面版的窗口自带图标
        threading.Thread(target=taskicon.keep, args=(WEB / "icon.ico", lambda: titles(srv.store), log), daemon=True).start()
    (DATA / "run.json").write_text(json.dumps({"port": port, "token": TOKEN}), "utf-8")
    log("启动", "端口", port, "Python", sys.version.split()[0])
    if sys.stdout:
        print(NAME + "已启动：http://127.0.0.1:%d/" % port, flush=True)
    if show:
        open_window(port)
    # 所有窗口关掉后自动退出，不留后台程序
    srv.seen, me = time.monotonic(), APP / "server.py"
    born = stamp()
    try:
        while not srv.quit and (srv.pages or time.monotonic() - srv.seen < IDLE):
            time.sleep(1)
            if updated(born):                   # 换了新版本：自己重启，开着的窗口会自动刷新
                srv.shutdown()
                leave(srv.store)
                srv.server_close()
                log("更新后重启")
                subprocess.Popen([sys.executable, str(me), "--no-window"], cwd=str(APP), **HIDE)
                return
    except KeyboardInterrupt:
        pass
    leave(srv.store)
    (DATA / "run.json").unlink(missing_ok=True)
    log("退出")


if __name__ == "__main__":
    try:
        main(sys.argv[1:])
    except Exception as e:
        log("启动失败", repr(e))
        raise
