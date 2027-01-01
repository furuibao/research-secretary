# -*- coding: utf-8 -*-
"""Zotero 文献库、PDF 批注、Obsidian 笔记。对三者都只读。例外有三处，都要用户动手才会动：new_note() 只新建笔记，zotero_import() 请 Zotero 自己导入，ZoteroTags 请 Zotero 自己改标签。"""
import datetime, hashlib, html, json, os, re, secrets, shutil, subprocess, sys, tempfile, threading, time, urllib.error, urllib.parse, urllib.request, zlib
from pathlib import Path

import mac

WIN = os.name == "nt"
if WIN:                                       # conda 环境没激活时，sqlite3 的 dll 要自己指路
    _d = Path(sys.prefix) / "Library" / "bin"
    if _d.is_dir():
        os.add_dll_directory(str(_d))
        os.environ["PATH"] = str(_d) + os.pathsep + os.environ.get("PATH", "")
try:
    import sqlite3
except ImportError as _e:
    sqlite3, NO_SQL = None, str(_e)


class Missing(Exception):
    pass


# ---------- 找到它们在哪 ----------
def zotero_dir(cfg):
    return Path(cfg.get("zotero") or Path.home() / "Zotero")


def vault_dir(cfg):
    if cfg.get("vault"):
        return Path(cfg["vault"])
    try:                                      # Obsidian 自己记着有哪些库，取最近打开的
        v = json.loads(((mac.SUPPORT if mac.ON else Path(os.environ["APPDATA"])) / "obsidian" / "obsidian.json").read_text("utf-8"))["vaults"].values()
        return Path(max(v, key=lambda x: (bool(x.get("open")), x.get("ts", 0)))["path"])
    except (KeyError, OSError, ValueError):
        return Path.home() / "Documents" / "Obsidian Vault"


# ---------- Zotero ----------
ANN = {1: "高亮", 2: "便签", 3: "图片", 4: "手写", 5: "下划线", 6: "文字"}
FIELDS = "title date DOI url publicationTitle proceedingsTitle university volume issue pages abstractNote".split()


def plain(h):
    h = re.sub(r"<br\s*/?>|</(p|li|h\d|div)>", "\n", h or "")
    return re.sub(r"\n\s*\n+", "\n", html.unescape(re.sub(r"<[^>]+>", "", h))).strip()


def day(utc):
    """Zotero 存的是 UTC，换成本地日期。"""
    try:
        return datetime.datetime.strptime(utc, "%Y-%m-%d %H:%M:%S").replace(tzinfo=datetime.timezone.utc).astimezone().date().isoformat()
    except (TypeError, ValueError):
        return ""


MARKS = {"高亮", "下划线", "删除线"}


class Zotero:
    """把数据库复制一份再读，Zotero 开着也不影响，原文件一个字节都不动。"""

    def __init__(self, cache):
        self.cache, self.sig, self.data, self.ann, self.lock = cache, None, None, None, threading.Lock()

    def load(self, base):
        db = base / "zotero.sqlite"
        if not db.is_file():
            raise Missing("未找到 Zotero 文献库")
        if not sqlite3:
            raise Missing("Python 里的 sqlite3 用不了：" + NO_SQL)
        with self.lock:
            sig = self._sig(db)
            if sig != self.sig:
                for i in range(3):
                    try:
                        self.data = self._read(db, base)
                        break
                    except sqlite3.DatabaseError:     # 正好赶上 Zotero 在写，再复制一次
                        if i == 2:
                            raise
                self.sig = sig
            return self.data

    @staticmethod
    def _sig(db):
        out = [str(db)]
        for x in (db, Path(str(db) + "-wal")):
            if x.exists():
                s = x.stat()
                out += [s.st_mtime_ns, s.st_size]
        return out

    def _read(self, db, base):
        with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) if sys.version_info >= (3, 10) else tempfile.TemporaryDirectory() as d:
            t = Path(d) / "z.sqlite"
            shutil.copyfile(db, t)
            wal = Path(str(db) + "-wal")
            if wal.exists():
                shutil.copyfile(wal, str(t) + "-wal")
            c = sqlite3.connect(str(t))
            try:
                return self._query(c, base)
            finally:
                c.close()

    @staticmethod
    def _query(c, base):
        q = lambda s: c.execute(s).fetchall()
        has = lambda t, f: any(r[1] == f for r in q("pragma table_info(%s)" % t))
        grp = dict(q("select libraryID,groupID from groups")) if q("select 1 from sqlite_master where name='groups'") else {}
        live = "libraryID in (select libraryID from libraries where type<>'feed') and itemID not in (select itemID from deletedItems)"
        items, ids = {}, {}
        for i, k, t, a, m, lib in q("select itemID,key,typeName,dateAdded,dateModified,libraryID from items join itemTypes using(itemTypeID) "
                               "where typeName not in ('attachment','note','annotation') and " + live):
            ids[i] = items[k] = {"key": k, "lib": grp.get(lib, 0), "type": t, "added": day(a), "mod": day(m), "au": [], "cols": [], "tags": [], "pdf": [], "notes": [], "ann": []}
        for i, f, v in q("select itemID,fieldName,value from itemData join fields using(fieldID) join itemDataValues using(valueID) "
                         "where fieldName in (%s)" % ",".join("'%s'" % f for f in FIELDS)):
            if i in ids:
                ids[i][f] = str(v)
        for i, l, f in q("select itemID,lastName,firstName from itemCreators join creators using(creatorID) order by itemID,orderIndex"):
            if i in ids:
                ids[i]["au"].append(l + (", " + f if f else ""))
        for i, n in q("select itemID,name from itemTags join tags using(tagID)"):
            if i in ids:
                ids[i]["tags"].append(n)
        gone = "where collectionID not in (select collectionID from deletedCollections)" if q("select 1 from sqlite_master where name='deletedCollections'") else ""
        cols = {i: {"key": k, "name": n, "up": p} for i, k, n, p in q("select collectionID,key,collectionName,parentCollectionID from collections " + gone)}
        for o in cols.values():
            o["up"] = cols[o["up"]]["key"] if o["up"] in cols else ""
        for i, n in q("select itemID,collectionID from collectionItems"):
            if i in ids and n in cols:
                ids[i]["cols"].append(cols[n]["key"])
        att = {}
        last = "lastRead" if has("itemAttachments", "lastRead") else "null"
        for i, k, up, path, lr in q("select itemID,key,parentItemID,path,%s from itemAttachments join items using(itemID) where contentType='application/pdf' and %s" % (last, live)):
            path = str(path or "")
            f = base / "storage" / k / path[8:] if path.startswith("storage:") else Path(path)
            try:
                st = f.stat() if path else None
            except OSError:
                st = None
            a = {"key": k, "file": str(f), "here": bool(st), "t": round(st.st_mtime * 1000) if st else 0, "read": int(lr or 0) * 1000}
            if up in ids:
                ids[up]["pdf"].append(a)
                att[i] = (ids[up], a)
        for i, up, n in q("select itemID,parentItemID,note from itemNotes join items using(itemID) where " + live):
            n = plain(n)
            if up in ids and len(n) > 40:                  # 太短的多半是导入时留下的编号
                ids[up]["notes"].append(n[:6000])
        for up, t, x, s, p, m in q("select n.parentItemID,n.type,n.text,n.comment,n.pageLabel,i.dateModified from itemAnnotations n join items i using(itemID) where " + live + " order by n.sortIndex"):
            if up in att:
                o, a = att[up]
                o["ann"].append({"page": p or "", "kind": ANN.get(t, "批注"), "quote": (x or "")[:2000], "text": (s or "")[:2000], "date": day(m), "pdf": a["key"]})
        return {"items": items, "cols": list(cols.values())}

    # PDF 里自带的批注：后台慢慢读一遍，结果按修改时间缓存
    def notes_of(self, a):
        if self.ann is None:
            try:
                self.ann = json.loads(self.cache.read_text("utf-8"))
            except (OSError, ValueError):
                self.ann = {}
        old = self.ann.get(a["key"])
        if old and old["t"] == a["t"]:
            return old["l"]
        try:
            l = pdf_notes(Path(a["file"]))
        except Exception:                                  # 个别 PDF 结构不规范，跳过它，不影响其他
            l = []
        was = {(x["page"], x["kind"], x["text"], x["date"]): x["q"] for x in (old or {}).get("l", []) if x.get("q")}
        if was and [x for x in l if x["kind"] in MARKS] and len(l) == len(old["l"]):       # 只是改了别处，标出的原文不用重取
            for x, y in zip(l, old["l"]):
                if y.get("q") and all(x[k] == y[k] for k in ("page", "kind", "text", "date")):
                    x["q"] = y["q"]
        self.ann[a["key"]] = {"t": a["t"], "l": l}
        return l

    def save(self):
        tmp = self.cache.with_suffix(".tmp")
        tmp.write_text(json.dumps(self.ann, ensure_ascii=False), "utf-8")
        os.replace(tmp, self.cache)

    def marks(self, key):
        """哪些批注是划线类的，还缺原文。"""
        return [{"page": x["page"], "mark": x["kind"] in MARKS} for x in ((self.ann or {}).get(key) or {}).get("l", [])]

    def quote(self, key, q):
        l = ((self.ann or {}).get(key) or {}).get("l", [])
        for i, t in q.items():
            if str(i).isdigit() and int(i) < len(l):
                l[int(i)]["q"] = str(t)[:1500]
        self.save()

    def sweep(self, base):
        n = 0
        for o in list(self.load(base)["items"].values()):
            for a in o["pdf"]:
                if a["here"] and (self.ann or {}).get(a["key"], {}).get("t") != a["t"]:
                    self.notes_of(a)
                    n += 1
        if n:
            self.save()
        return n

    def public(self, base):
        """给网页的清单。PDF 批注没扫到的先不等。"""
        d = self.load(base)
        out = []
        for o in d["items"].values():
            o = dict(o, pdf=[{k: v for k, v in a.items() if k != "file"} for a in o["pdf"]], ann=list(o["ann"]))
            for a in o["pdf"]:
                o["ann"] += [dict(x, pdf=a["key"], quote=x.get("q", "")) for x in ((self.ann or {}).get(a["key"]) or {}).get("l", [])]
                a["need"] = a["here"] and any(x["kind"] in MARKS and "q" not in x for x in ((self.ann or {}).get(a["key"]) or {}).get("l", []))
            out.append(o)
        return {"items": out, "cols": d["cols"], "dir": str(base)}


def find_pdf(z, base, key):
    for o in z.load(base)["items"].values():
        for a in o["pdf"]:
            if a["key"] == key:
                return a
    raise Missing("文献库里没有这个 PDF")


def pdf_apps():
    """电脑上装了哪些 PDF 软件（从 Windows 的“打开方式”里找）。"""
    if mac.ON:
        return mac.pdf_apps()
    if not WIN:
        return {}
    import winreg
    out = {}

    def value(root, path, name=""):
        try:
            with winreg.OpenKey(root, path) as k:
                return str(winreg.QueryValueEx(k, name)[0])
        except OSError:
            return ""

    def names(root, path, vals):
        r = []
        try:
            with winreg.OpenKey(root, path) as k:
                for i in range(200):
                    r.append(winreg.EnumValue(k, i)[0] if vals else winreg.EnumKey(k, i))
        except OSError:
            pass
        return r
    HK, CU = winreg.HKEY_CLASSES_ROOT, winreg.HKEY_CURRENT_USER
    ids = names(HK, r".pdf\OpenWithProgids", True) + names(CU, r"Software\Microsoft\Windows\CurrentVersion\Explorer\FileExts\.pdf\OpenWithProgids", True)
    ids += ["Applications\\" + n for n in names(HK, "Applications", False) if re.search(r"pdf|acro|foxit|sumatra|zotero|知云|zhiyun|drawboard|okular", n, re.I)]
    for i in ids:
        m = re.match(r'\s*"([^"]+\.exe)"|\s*(\S+\.exe)', value(HK, i + r"\shell\open\command"), re.I)
        exe = os.path.expandvars((m.group(1) or m.group(2)) if m else "")
        if exe and os.path.isfile(exe):
            out[Path(exe).stem] = exe
    return out


def launch(uri):
    if WIN:
        os.startfile(uri)
    else:
        subprocess.Popen(["/usr/bin/open" if mac.ON else "xdg-open", uri])


def open_paper(z, base, key, how, page, app):
    if not re.fullmatch(r"[A-Z0-9]{8}", key):
        raise Missing("文献编号不对")
    if how == "select":
        return launch("zotero://select/library/items/" + key)
    a = find_pdf(z, base, key)
    if app == "zotero":
        return launch("zotero://open-pdf/library/items/%s%s" % (key, "?page=%d" % page if page else ""))
    if not a["here"]:
        raise Missing("本机无此 PDF，请先在 Zotero 中下载")
    exe = pdf_apps().get(app) if app else None
    if not exe:
        return launch(a["file"])
    if mac.ON:
        return subprocess.Popen(["/usr/bin/open", "-a", exe, a["file"]])
    acro = page and re.search("acro", Path(exe).name, re.I)
    subprocess.Popen([exe] + (["/A", "page=%d" % page] if acro else []) + [a["file"]])


# ---------- 导入到 Zotero：交给正在运行的 Zotero 自己存，不直接改它的数据库 ----------
ZPORT = 23119


def zotero_import(text):
    """把 RIS 或 BibTeX 交给 Zotero 的导入接口（浏览器插件用的也是它），返回导入了几篇。"""
    if not text.strip():
        raise Missing("文件为空")
    req = urllib.request.Request("http://127.0.0.1:%d/connector/import?session=%s" % (ZPORT, secrets.token_hex(8)), text.encode("utf-8"),
                                 {"Content-Type": "application/x-research-info-systems", "X-Zotero-Connector-API-Version": "3", "User-Agent": "research-secretary"})
    try:
        with urllib.request.build_opener(urllib.request.ProxyHandler({})).open(req, timeout=90) as r:
            got = json.loads(r.read() or b"[]")
    except urllib.error.HTTPError as e:
        raise Missing("文件格式无法识别，请使用 RIS 或 BibTeX" if e.code == 400 else "Zotero 导入失败（%d），请在 Zotero 中导入" % e.code)
    except OSError:
        raise Missing("Zotero 未启动，请启动后重新导入")
    return len(got) if isinstance(got, list) else 1


# ---------- 改 Zotero 的标签：用 Zotero 10 起自带的本机接口，由 Zotero 自己写，也由它自己同步到别的设备 ----------
class ZoteroTags:
    """第一次写之前 Zotero 会弹窗问用户，选了“始终允许”才把钥匙记在 keyfile 里。每次改动的前后都记一行在 ledger。"""

    def __init__(self, keyfile, ledger, port=ZPORT):
        self.keyfile, self.ledger, self.port, self.lock = keyfile, ledger, port, threading.Lock()

    def call(self, path, body=None, timeout=30, **head):
        """返回 (状态码, 响应头, 内容)。连不上时状态码是 0。"""
        h = {"User-Agent": "research-secretary", "Zotero-API-Version": "3", **{k.replace("_", "-"): v for k, v in head.items()}}
        if body is not None:
            h["Content-Type"] = "application/json"
        req = urllib.request.Request("http://127.0.0.1:%d/api/%s" % (self.port, path), None if body is None else json.dumps(body).encode("utf-8"), h)
        try:
            with urllib.request.build_opener(urllib.request.ProxyHandler({})).open(req, timeout=timeout) as r:
                return r.status, r.headers, r.read()
        except urllib.error.HTTPError as e:
            return e.code, e.headers, e.read()
        except OSError:
            return 0, {}, b""

    def key(self, sid):
        try:
            k = json.loads(self.keyfile.read_text("utf-8"))
            return k["key"] if k.get("server") == sid else ""
        except (OSError, ValueError, KeyError):
            return ""

    def ask(self, sid):
        """请 Zotero 弹窗问用户。返回 (钥匙, 没成的原因)。"""
        c, _, b = self.call("local/authorize", {"appName": "科研管理系统"}, 180, Zotero_Server_ID=sid)
        if c != 200:
            return "", "denied" if c == 403 else "busy" if c == 429 else "auth"
        k = json.loads(b)
        if k.get("remember"):
            tmp = self.keyfile.with_suffix(".tmp")
            tmp.write_text(json.dumps({"key": k["key"], "server": sid}), "utf-8")
            os.replace(tmp, self.keyfile)
        return k["key"], ""

    def push(self, items, ask):
        """items: [{key, lib, add, del}]。只动列出来的标签，这一篇其余的标签照旧。"""
        items = [{"key": x["key"], "lib": int(x.get("lib") or 0), "add": [t.strip() for t in x.get("add") or [] if t.strip()], "del": list(x.get("del") or [])}
                 for x in items if re.fullmatch(r"[A-Z0-9]{8}", str(x.get("key")))]
        with self.lock:
            c, h, _ = self.call("")
            ver = h.get("X-Zotero-Version") or ""
            out = {"state": "ok", "ver": ver, "done": {}, "fail": {}}
            if not c:
                return dict(out, state="off")
            if int((re.match(r"\d+", ver) or ["0"])[0]) < 10:
                return dict(out, state="old")
            if c == 403:
                return dict(out, state="closed")
            sid = h.get("Zotero-Server-ID")
            if c != 200 or not sid:
                return dict(out, state="error", msg="Zotero 无响应（%d）" % c)
            key = self.key(sid)
            for lib in {x["lib"] for x in items}:
                l = [x for x in items if x["lib"] == lib]
                for i in range(0, len(l), 50):
                    key, bad = self._some(l[i:i + 50], "groups/%d" % lib if lib else "users/0", sid, key, ask, out)
                    if bad:
                        return dict(out, state=bad)
            return out

    def _some(self, todo, where, sid, key, ask, out):
        for _ in range(4):                                   # 写的时候 Zotero 里正好也改了这一篇，就重读再写
            c, _h, b = self.call("%s/items?itemKey=%s" % (where, ",".join(x["key"] for x in todo)), Zotero_Server_ID=sid)
            if c != 200:
                return key, "off" if not c else "error"
            now = {o["key"]: o for o in json.loads(b)}
            send = []
            for x in todo:
                o = now.get(x["key"])
                if not o:
                    out["fail"][x["key"]] = "Zotero 中未找到该文献"
                    continue
                old = o["data"].get("tags") or []
                new = [t for t in old if t["tag"] not in x["del"] or t["tag"] in x["add"]]
                new += [{"tag": t} for t in dict.fromkeys(x["add"]) if t not in {y["tag"] for y in new}]
                if new == old:
                    out["done"][x["key"]] = [t["tag"] for t in old]
                else:
                    send.append((x, old, new, o["version"]))
            if not send:
                return key, ""
            if not key:
                if not ask:
                    return "", "auth"
                key, bad = self.ask(sid)
                if bad:
                    return "", bad
            c, _h, b = self.call("%s/items" % where, [{"key": x["key"], "version": v, "tags": n} for x, _o, n, v in send], 60, Zotero_Server_ID=sid, Zotero_API_Key=key)
            if c == 401:                                     # 钥匙作废了，或者上次选的是只允许一次
                key, todo = "", [x for x, *_ in send]
                continue
            if c != 200:
                return key, "off" if not c else "error"
            r = json.loads(b)
            todo = []
            for i, (x, old, new, _v) in enumerate(send):
                f = (r.get("failed") or {}).get(str(i))
                if f and f.get("code") == 412:
                    todo.append(x)
                elif f:
                    out["fail"][x["key"]] = str(f.get("message") or "Zotero 写入失败")
                else:
                    out["done"][x["key"]] = [t["tag"] for t in new]
                    with self.ledger.open("a", encoding="utf-8") as g:
                        g.write(json.dumps({"at": datetime.datetime.now().isoformat(timespec="seconds"), "key": x["key"], "old": [t["tag"] for t in old], "new": [t["tag"] for t in new]}, ensure_ascii=False) + "\n")
            if not todo:
                return key, ""
        for x in todo:
            out["fail"][x["key"]] = "Zotero 正在修改该文献，请稍后重试"
        return key, ""


# ---------- PDF 批注 ----------
PDF_KIND = {b"Highlight": "高亮", b"Underline": "下划线", b"Squiggly": "下划线", b"StrikeOut": "删除线", b"Text": "便签", b"FreeText": "文字"}


def pdf_string(b, i):
    """从 i 处读一个 PDF 字符串，返回文字。"""
    while i < len(b) and b[i] in b" \r\n\t":
        i += 1
    if b[i:i + 1] == b"<":
        h = re.sub(rb"[^0-9A-Fa-f]", b"", b[i + 1:b.find(b">", i)])
        raw = bytes.fromhex((h + b"0" * (len(h) % 2)).decode())
    elif b[i:i + 1] == b"(":
        out, depth, i = bytearray(), 1, i + 1
        while i < len(b):
            c = b[i]
            if c == 92:
                m = re.match(rb"[0-7]{1,3}", b[i + 1:i + 4])
                if m:
                    out.append(int(m.group(), 8) & 255)
                    i += 1 + len(m.group())
                    continue
                n = b[i + 1:i + 2]
                if n == b"\r" and b[i + 2:i + 3] == b"\n":
                    i += 1
                out += {b"n": b"\n", b"r": b"\r", b"t": b"\t", b"b": b"", b"f": b"", b"\n": b"", b"\r": b""}.get(n, n)
                i += 2
                continue
            depth += (c == 40) - (c == 41)
            if not depth:
                break
            out.append(c)
            i += 1
        raw = bytes(out)
    else:
        return ""
    if raw[:2] in (b"\xfe\xff", b"\xff\xfe"):
        return raw.decode("utf-16", "replace")
    try:
        return raw.decode("utf-8")
    except UnicodeDecodeError:
        return raw.decode("latin-1")


def pdf_notes(p):
    """读 PDF 里自带的批注（Acrobat、UPDF 等直接写进 PDF 的那种）：第几页、哪一类、写了什么。"""
    b = p.read_bytes()
    if b"/Encrypt" in b[-4096:]:
        return []
    obj = {}
    for m in re.finditer(rb"(?<!\d)(\d{1,8})\s+\d{1,5}\s+obj\b", b):       # 后写的版本盖掉先写的
        s = m.end()
        e = b.find(b"endobj", s)
        k = b.find(b"stream", s, e if e > 0 else len(b))
        head = b[s:k if k > 0 else e]
        obj[int(m.group(1))] = head
        if k > 0 and re.search(rb"/Type\s*/ObjStm", head):
            try:
                d = zlib.decompressobj().decompress(b[k + 6:].lstrip(b"\r\n") if len(b) - k < 1000 else b[k + 6 + (2 if b[k + 6:k + 8] == b"\r\n" else 1):e])
                n, first = (int(re.search(rb"/%s\s+(\d+)" % x, head).group(1)) for x in (b"N", b"First"))
                nums = [int(x) for x in d[:first].split()[:2 * n]]
                off = nums[1::2] + [len(d) - first]
                for i, num in enumerate(nums[::2]):
                    obj[num] = d[first + off[i]:first + off[i + 1]]
            except (zlib.error, AttributeError, ValueError, IndexError):
                pass
    ref = lambda key, o: [int(x) for x in re.findall(rb"(\d+)\s+\d+\s+R", (re.search(rb"/%s\s*(\[[^\]]*\]|\d+\s+\d+\s+R)" % key, o) or [b"", b""])[1])]
    pages, seen = [], set()

    def walk(n):
        o = obj.get(n, b"")
        if n in seen:
            return
        seen.add(n)
        if re.search(rb"/Type\s*/Pages\b", o):
            for k in ref(b"Kids", o):
                walk(k)
        elif re.search(rb"/Type\s*/Page\b", o):
            pages.append(n)
    cat = [n for n, o in obj.items() if re.search(rb"/Type\s*/Catalog\b", o)]
    for n in cat[-1:]:
        for k in ref(b"Pages", obj[n]):
            walk(k)
    out = []
    for i, n in enumerate(pages, 1):
        a = ref(b"Annots", obj[n])
        if len(a) == 1 and not re.search(rb"/Subtype", obj.get(a[0], b"")):
            a = [int(x) for x in re.findall(rb"(\d+)\s+\d+\s+R", obj.get(a[0], b""))]
        for x in a:
            o = obj.get(x, b"")
            m = re.search(rb"/Subtype\s*/(\w+)", o)
            if not m or m.group(1) not in PDF_KIND:
                continue
            c = re.search(rb"/Contents\s*(?=[(<])", o)
            d = re.search(rb"/(?:M|CreationDate)\s*\(D:(\d{8})", o)
            t = d.group(1).decode() if d else ""
            out.append({"page": i, "kind": PDF_KIND[m.group(1)], "text": pdf_string(o, c.end()).replace("\r", "\n").strip()[:2000] if c else "",
                        "date": "%s-%s-%s" % (t[:4], t[4:6], t[6:]) if t else ""})
    return out[:500]


# ---------- Obsidian ----------
class Vault:
    def __init__(self):
        self.mem, self.lock = {}, threading.Lock()

    def index(self, base):
        if not base.is_dir():
            raise Missing("未找到 Obsidian 库")
        out, seen = [], set()
        with self.lock:
            for top, dirs, files in os.walk(base):
                dirs[:] = [d for d in dirs if d[0] != "." and d != "node_modules"]
                for f in files:
                    if not f.lower().endswith(".md"):
                        continue
                    p = Path(top) / f
                    try:
                        st = p.stat()
                        rel = p.relative_to(base).as_posix()
                        seen.add(rel)
                        o = self.mem.get(rel)
                        if not o or o["t"] != round(st.st_mtime * 1000) or o["s"] != st.st_size:
                            o = self.mem[rel] = dict(self.parse(p.read_bytes()[:1_500_000].decode("utf-8", "replace")), p=rel, t=round(st.st_mtime * 1000), s=st.st_size)
                        out.append(o)
                    except OSError:
                        pass
            for k in set(self.mem) - seen:
                del self.mem[k]
        out.sort(key=lambda o: -o["t"])
        return {"dir": str(base), "notes": out, "daily": self.daily(out)}

    @staticmethod
    def parse(s):
        s = s.lstrip("\ufeff").replace("\r\n", "\n")
        fm, body = {}, s
        m = re.match(r"---\n(.*?)\n---\s*(\n|$)", s, re.S)
        if m:
            body, key = s[m.end():], ""
            for line in m.group(1).split("\n"):
                a = re.match(r"([\w\u4e00-\u9fff -]+):\s*(.*)", line)
                b = re.match(r"\s*-\s+(.+)", line)
                if a:
                    key = a.group(1).strip()
                    fm[key] = a.group(2).strip().strip("\"'")
                elif b and key:
                    fm[key] = (fm.get(key, "") + "," + b.group(1).strip().strip("\"'")).strip(",")
        code = re.sub(r"```.*?(```|$)", "", body, flags=re.S)
        h = re.search(r"^#\s+(.+)", code, re.M)
        doi = re.search(r"10\.\d{4,9}/[^\s\"'<>，。；）)\]]+", fm.get("source", "") + " " + fm.get("doi", "") + (" " + body[:1500] if "文献" in fm.get("type", "") or fm.get("type") == "literature" else ""))
        text = re.sub(r"^\s*(#.*|>.*|---.*)$", "", code, flags=re.M)
        text = re.sub(r"\[\[(?:[^\]|]*\|)?([^\]]*)\]\]", r"\1", re.sub(r"[*`]|!\[.*?\]\(.*?\)", "", text))
        todo = [t.strip()[:300] for t in re.findall(r"^[ \t]*[-*][ \t]+\[ \][ \t]+(\S.*)$", code, re.M)]
        return {"title": (h.group(1).strip() if h else "")[:160], "type": fm.get("type", ""), "status": fm.get("status", ""), "topic": fm.get("topic", ""), "proj": fm.get("project", ""),
                "tags": [x for x in re.split(r"[,\s\[\]]+", fm.get("tags", "")) if x][:12], "doi": doi.group(0).rstrip(".,;").lower() if doi else "",
                "links": sorted(set(x.strip().split("/")[-1] for x in re.findall(r"\[\[([^\]|#^]+)", s)) - {""})[:200],
                "todo": todo[:40], "lead": re.sub(r"\s+", " ", text).strip()[:180]}

    @staticmethod
    def daily(notes):
        """日志放在哪个文件夹：最近一篇 YYYYMMDD.md（或 YYYY-MM-DD.md）所在的地方。"""
        d = [(re.sub("-", "", m.group(2)), m.group(1), "-" in m.group(2)) for m in (re.fullmatch(r"(?:(.*)/)?(\d{8}|\d{4}-\d\d-\d\d)\.md", o["p"]) for o in notes) if m]
        if not d:
            return None
        n, folder, dash = max(d, key=lambda x: x[0])
        return {"dir": folder or "", "last": n, "dash": dash}


def inside(base, rel):
    rel = str(rel or "").replace("\\", "/")
    p = (base / rel).resolve()
    if ":" in rel or rel.startswith("/") or any(x[:1] == "." for x in rel.split("/")) or base.resolve() not in p.parents:
        raise Missing("只能读 Obsidian 库里的笔记")
    return p


def read_note(base, rel):
    p = inside(base, rel)
    if p.suffix.lower() != ".md" or not p.is_file():
        raise Missing("笔记已移动或重命名")
    return p.read_bytes()[:1_500_000].decode("utf-8-sig", "replace").replace("\r\n", "\n")


def open_note(base, rel):
    p = inside(base, rel)
    if not p.is_file():
        raise Missing("笔记已移动或重命名")
    launch("obsidian://open?path=" + urllib.parse.quote(str(p), safe=""))


LOGS = re.compile(r"日志|日记|daily|journal|^logs?$", re.I)


def near(s):
    return re.sub(r"[\W_]", "", s).lower()


def paper_home(tree, p):
    """某篇论文在库里的文件夹。按它的本地文件夹名和名称找，取层级最浅的。"""
    name = re.sub(r"^(?:小?论文|paper)\s*[\d一二三四五六七八九]+[\s:：、.]*", "", p["name"], flags=re.I)
    no = re.search(r"^(?:小?论文|paper)\s*([\d一二三四五六七八九]+)", p["name"], re.I)
    no = no or next((m for m in (re.search(r"part[_ -]?(\d+)", d, re.I) for d in p["dirs"]) if m), None)
    keys = [k for k in [near(short(d)) for d in p["dirs"]] + [near(name)] if len(k) > 3]
    same = {near(d) for d in p["dirs"]} | set(keys)
    if no:
        n = no.group(1)
        i = "一二三四五六七八九".index(n) + 1 if n in "一二三四五六七八九" else int(n) if n.isdigit() else 0
        cn = "零一二三四五六七八九"[i] if 0 < i < 10 else n
        same |= {"论文%s" % i, "论文" + cn, "小论文%s" % i, "第%s部分" % i, "第%s部分" % cn, "part%s" % i, "paper%s" % i}
    if p["thesis"]:
        same |= {"博论", "博士论文", "硕士论文", "学位论文"}

    def score(f):
        k = near(f)
        if k in same:
            return 3
        if any(x in k for x in keys):
            return 2
        for x in keys:                         # 词尾不同也算，如 ecological 和 ecology
            i = 0
            while i < min(len(x), len(k)) and x[i] == k[i]:
                i += 1
            if i >= 8 and i >= .85 * max(len(x), len(k)):
                return 1
        return 0
    hit = [(-score(d.split("/")[-1]), d.count("/"), d) for d in tree if score(d.split("/")[-1])]
    return min(hit, key=lambda x: (x[1], x[0], x[2]))[2] if hit else ""


def short(d):
    """PhD_Part3_forest-model 取 forest-model。"""
    b = d.replace("\\", "/").rstrip("/").split("/")[-1]
    return re.sub(r"^(?:phd|msc)?[_ -]*(?:part|paper|论文)[_ -]*\d+[_ -]+", "", b, flags=re.I) or b


def log_dir(base, notes, proj, papers):
    """日志放进它所属论文的文件夹。不属于任何论文的放在公共的日志文件夹；只用一个日志文件夹的库照旧。返回 (文件夹, 文件名带不带横线)。"""
    last = Vault.daily(notes) or {"dir": "日志记录", "dash": False}
    tree = []
    for top, dirs, _ in os.walk(base):
        dirs[:] = sorted(d for d in dirs if d[0] != "." and d != "node_modules" and not LOGS.search(d))
        tree += [(Path(top) / d).relative_to(base).as_posix() for d in dirs]
    papers = [{"name": str(p.get("name") or ""), "dirs": [str(d) for d in p.get("dirs") or [] if d != "."], "thesis": bool(p.get("thesis"))} for p in papers if isinstance(p, dict)]
    homes = [(p, paper_home(tree, p)) for p in papers]
    word = last["dir"].split("/")[-1] if LOGS.search(last["dir"].split("/")[-1]) else "日志记录"

    def logs(home):
        sub = sorted((d.name for d in (base / home).iterdir() if d.is_dir() and LOGS.search(d.name)), key=lambda n: (n != word, n))
        return home + "/" + (sub[0] if sub else word)
    me = next(((p, h) for p, h in homes if near(proj) and near(p["name"]) == near(proj)), None)
    if me and me[1]:
        return logs(me[1]), last["dash"]
    taken = [h for p, h in homes if h]
    free = [o for o in notes if not any(o["p"].startswith(h + "/") for h in taken)]
    if me:
        old = Vault.daily([o for o in free if near(o.get("proj", "")) == near(proj)])
        if old:                                # 文件夹名对不上，但以前的日志放在这里
            return old["dir"], old["dash"]
        if taken:                              # 别的论文都有自己的文件夹，给这篇也建一个，和它们放在一起
            up = taken[0].rpartition("/")[0]
            n = short(me[0]["dirs"][0]) if me[0]["dirs"] else me[0]["name"]
            n = re.sub(r"\s+", " ", re.sub(r'[\\/:*?"<>|\r\n#^\[\]]', "", n)).strip(" .")[:60] or "论文"
            return (up + "/" if up else "") + n + "/" + word, last["dash"]
    d = Vault.daily(free)
    return (d["dir"], d["dash"]) if d else (word, last["dash"]) if taken else (last["dir"], last["dash"])


def log_pick(base, path):
    """用户选的文件夹，换成库里的相对路径。库本身是空字符串。"""
    b, p = base.resolve(), Path(str(path)).resolve()
    if p != b and b not in p.parents:
        raise Missing("请选择 Obsidian 库里的文件夹")
    rel = "" if p == b else p.relative_to(b).as_posix()
    if any(x[:1] == "." for x in rel.split("/")):
        raise Missing("不能选择隐藏文件夹")
    return rel


def log_where(vault, base, proj, papers):
    notes = vault.index(base)["notes"]
    return {"dir": log_dir(base, notes, proj, papers)[0], "base": str(base)}


def new_note(vault, base, kind, name, text, folder=None, proj="", papers=()):
    """只新建。同名的已经有了就停下，绝不覆盖。"""
    notes = vault.index(base)
    if kind == "daily":
        if not re.fullmatch(r"\d{4}-\d\d-\d\d", name):
            raise Missing("日期不对")
        auto, dash = log_dir(base, notes["notes"], proj, papers)
        rel = (auto if folder is None else str(folder)) + "/" + (name if dash else name.replace("-", ""))
    else:
        c = {}
        for o in notes["notes"]:
            if o["p"].split("/")[-1].startswith("LIT_"):
                f = o["p"].rpartition("/")[0]
                c[f] = c.get(f, 0) + 1
        rel = (max(c, key=c.get) if c else "文献笔记") + "/" + re.sub(r'[\\/:*?"<>|\r\n#^\[\]]', "", name)[:80]
    rel = rel.lstrip("/") + ".md"
    p = inside(base, rel)
    p.parent.mkdir(parents=True, exist_ok=True)
    try:
        with p.open("x", encoding="utf-8", newline="\n") as h:
            h.write(text)
    except FileExistsError:
        raise Missing("Obsidian 中已存在 %s，未作修改" % rel)
    return rel


def drop_note(base, rel, sig, keep):
    """撤销刚新建的日志：内容和新建时一样才移走，原文在备份里留一份。"""
    p = inside(base, rel)
    if p.suffix.lower() != ".md" or not p.is_file():
        return
    if hashlib.md5(p.read_bytes()).hexdigest() != sig:
        raise Missing("日志已在别处修改，未删除")
    keep.mkdir(parents=True, exist_ok=True)
    shutil.copy2(p, keep / (time.strftime("%Y%m%d_%H%M%S_") + p.name))
    p.unlink()


# ---------- 给 Claude 用的只读工具 ----------
def tools(z, zbase, vault, vbase):
    def papers(a):
        w = str(a.get("query", "")).lower().split()
        hit = []
        for o in z.load(zbase)["items"].values():
            s = " ".join([o.get("title", ""), " ".join(o["au"]), o.get("date", "")[:4], o.get("publicationTitle", ""), " ".join(o["tags"]), o.get("abstractNote", "")]).lower()
            if all(x in s for x in w):
                hit.append(o)
        hit.sort(key=lambda o: o.get("date", ""), reverse=True)
        return "\n".join("%s | %s | %s %s | %s" % (o["key"], o.get("title", ""), (o["au"] or [""])[0], o.get("date", "")[:4], o.get("publicationTitle", "")) for o in hit[:40]) or "没有找到"

    def paper(a):
        o = z.load(zbase)["items"].get(str(a.get("key")))
        if not o:
            raise Missing("没有这篇文献")
        s = max(0, int(a.get("start") or 0))
        full = ""
        for x in o["pdf"]:
            f = Path(x["file"]).parent / ".zotero-ft-cache"
            if f.is_file():
                full = f.read_text("utf-8", "replace")
                break
        out = full[s:s + 12000]
        if not s:
            ann = o["ann"] + [n for x in o["pdf"] if x["here"] for n in z.notes_of(x)]
            out = "\n".join([o.get("title", ""), "; ".join(o["au"][:8]), "%s %s %s" % (o.get("publicationTitle", ""), o.get("date", ""), o.get("DOI", "")), "摘要：" + o.get("abstractNote", "无"),
                             "用户的批注：\n" + ("\n".join("p.%s %s %s" % (n["page"], n.get("quote") or n.get("q", ""), n["text"]) for n in ann if n.get("quote") or n.get("q") or n["text"])[:5000] or "无"),
                             "用户的 Zotero 笔记：\n" + ("\n".join(o["notes"])[:3000] or "无"), "全文：" + (out[:8000] or "没有")])
        return out + ("\n……全文 %d 字符，可以换一个 start 接着读" % len(full) if len(full) > s + 8000 else "")

    def notes(a):
        w = str(a.get("query", "")).lower().split()
        hit = []
        for o in vault.index(vbase)["notes"]:
            s = (o["p"] + " " + o["title"] + " " + " ".join(o["tags"]) + " " + o["lead"]).lower()
            if all(x in s for x in w):
                hit.append(o)
        return "\n".join("%s | %s | %s" % (o["p"], o["title"], datetime.date.fromtimestamp(o["t"] / 1000)) for o in hit[:40]) or "没有找到"

    def note(a):
        t, s = read_note(vbase, a.get("path")), max(0, int(a.get("start") or 0))
        return t[s:s + 12000] + ("\n……全文 %d 字符" % len(t) if len(t) > s + 12000 else "")
    S = lambda **k: {"type": "object", "properties": {n: {"type": t} for n, t in k.items()}, "required": [list(k)[0]]}
    return {"search_papers": (papers, "在用户的 Zotero 文献库里按关键词查文献（题目、作者、年份、期刊、标签、摘要，英文文献用英文词），返回 key、题目、作者、期刊。多个词都要匹配。", S(query="string")),
            "read_paper": (paper, "读一篇文献：题录、摘要、用户的批注和笔记、PDF 全文文字。key 来自 search_papers，start 是全文的起始字符。", S(key="string", start="integer")),
            "search_notes": (notes, "在用户的 Obsidian 库里按关键词查笔记（路径、标题、标签、开头），返回相对路径，最近改过的在前。", S(query="string")),
            "read_note": (note, "读一篇 Obsidian 笔记。path 来自 search_notes。", S(path="string", start="integer"))}


# ---------- 稿件的标题结构 ----------
_NUM = re.compile(r"^(第\s*[一二三四五六七八九十\d]+\s*章|\d{1,2}(\.\d{1,2}){0,3}[.、]?(?=\s|[\u4e00-\u9fffA-Z])|[一二三四五六七八九十]+、|[（(][一二三四五六七八九十\d]+[）)])\s*")
_KNOWN = re.compile(r"^(abstract|summary|introduction|background|related work|literature review|(materials? and )?methods?|methodology|data( and methods?)?|study area|results?( and discussion)?|discussions?|conclusions?|(discussion and )?conclusions?|references|bibliography|acknowledge?ments?|appendix.*|supplementary.*|"
                    r"摘\s*要|中文摘要|英文摘要|引\s*言|前\s*言|绪\s*论|文献综述|研究进展|数据与方法|材料与方法|研究方法|方\s*法|结\s*果|研究结果|结果与(分析|讨论)|讨\s*论|结\s*论|结论与展望|参考文献|致\s*谢|附\s*录.*)$", re.I)


def count(s):
    """中文按字、英文按词，和网页里的 words() 一样。"""
    return len(re.findall(r"[\u3400-\u9fff]", s)) + len(re.findall(r"[A-Za-z0-9][\w.,'’–−-]*", re.sub(r"[\u3400-\u9fff]", " ", s)))


def outline(path):
    """按标题样式切开；没用标题样式的稿子，按“第 1 章”“1.2”和常见的部分名称认。返回 {secs:[{h,l,n}], n 总字数, zh 是不是中文为主, cm 批注和修订的处数}。"""
    import zipfile
    with zipfile.ZipFile(path) as z:
        names = set(z.namelist())
        body = z.read("word/document.xml").decode("utf-8")
        sty = z.read("word/styles.xml").decode("utf-8") if "word/styles.xml" in names else ""
        cm = len(re.findall(r"<w:comment ", z.read("word/comments.xml").decode("utf-8"))) if "word/comments.xml" in names else 0
    lv, base, toc = {}, {}, set()
    for i, x in re.findall(r'<w:style [^>]*?w:styleId="([^"]+)"[^>]*>([\s\S]*?)</w:style>', sty):
        n = (re.search(r'<w:name w:val="([^"]+)"', x) or [0, ""])[1].lower()
        m, o = re.match(r"(?:heading|标题) ?(\d)$", n), re.search(r'<w:outlineLvl w:val="(\d)"', x)
        if m or o:
            lv[i] = int(m[1]) if m else int(o[1]) + 1
        if re.match(r"toc\b|目录", n):
            toc.add(i)
        b = re.search(r'<w:basedOn w:val="([^"]+)"', x)
        if b:
            base[i] = b[1]
    for i in list(base):
        j, k = i, 0
        while j not in lv and j in base and k < 8:
            j, k = base[j], k + 1
        if j in lv:
            lv.setdefault(i, lv[j])
    cm += len(re.findall(r"<w:(?:ins|del) [^>]*w:author", body))
    body = re.sub(r"<w:del [\s\S]*?</w:del>|<w:instrText[^>]*>[^<]*</w:instrText>", "", body)
    ps = []
    for q in re.findall(r"<w:p[ >][\s\S]*?</w:p>", body):
        t = html.unescape("".join(b or " " for b in (m[1] for m in re.finditer(r"<w:t(?: [^>]*)?>([^<]*)|<w:(?:tab|br)\b", q)))).strip()
        if not t:
            continue
        s = (re.search(r'<w:pStyle w:val="([^"]+)"', q) or [0, ""])[1]
        o = re.search(r'<w:outlineLvl w:val="(\d)"', q)
        if s in toc or re.search(r"[.…]{4,}\s*\d+$|\s\d{1,3}$", t) and _NUM.match(t) and not (o or s in lv):
            continue
        ps.append((t, int(o[1]) + 1 if o and int(o[1]) < 9 else lv.get(s, 0)))
    styled = sum(1 for t, l in ps if 0 < l < 5 and len(t) < 80) >= 3
    secs, cur, total = [], None, 0
    for t, l in ps:
        k = _KNOWN.match(_NUM.sub("", t).rstrip(":： ")) if len(t) < 60 else None
        m = _NUM.match(t) if len(t) < 50 and not re.search(r"[。；;，,.]$", t) else None
        if not styled and (k or m):
            l = len(re.findall(r"\d+", m[0])) if m and re.match(r"\d", m[0]) else 1
        elif styled and not l and k and not m:           # 用了样式，但摘要、参考文献常常漏掉
            l = 1
        if l and l < 6 and len(t) < 120:
            cur = {"h": t[:120], "l": l, "n": 0}
            secs.append(cur)
            continue
        n = count(t)
        total += n
        if cur:
            cur["n"] += n
    z = "".join(t for t, _ in ps)
    zh = len(re.findall(r"[\u3400-\u9fff]", z))
    return {"t": next((t for t, _ in ps if len(t) > 5), "")[:300], "secs": secs[:400], "n": total, "zh": zh > len(z) * 0.3, "cm": cm}
