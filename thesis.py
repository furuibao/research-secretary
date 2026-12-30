# -*- coding: utf-8 -*-
"""博士论文库：一个 Obsidian 文件夹，章节、图表、数字、节点和任务都写在笔记里。
这里把它读成一份清单。只有你在应用里改了东西（进度、数字、图、笔记），才改对应的那一处，
改之前先把原来的笔记或图片存一份到 data/论文库备份。"""
import datetime, hashlib, json, os, re, shutil, threading
from pathlib import Path

from library import Missing, inside, launch, read_note

import urllib.parse

STATE = ["未开始", "提纲", "素材齐", "初稿", "修改中", "定稿"]
FSTATE = ["待制作", "待改编", "草稿", "已出图", "已定稿"]
CHK = ["已核", "待核", "待结果"]
READ = ["未读", "在读", "已读"]
LIT = "3_资料/文献/"
PIC = (".png", ".jpg", ".jpeg", ".webp")
TOC = "1_框架/论文目录.md"
GROUP = {"1_框架": "框架", "2_章节": "章节", "3_资料": "资料", "4_计划": "计划", "5_收集箱": "收集箱", "6_存档": "存档"}
KV = re.compile(r"\((\w+)::\s*([^()]*(?:\([^()]*\)[^()]*)*)\)")
TASK = re.compile(r"^[ \t]*[-*][ \t]+\[([ xX])\][ \t]+(\S.*)$")


def folder(cfg):
    if cfg.get("thesis"):
        return Path(cfg["thesis"])
    r = Path(cfg["root"])
    for p in (r.parent / "博士论文库", r / "博士论文库", Path(r"D:\博士论文库")):
        if (p / "2_章节").is_dir():
            return p
    return r.parent / "博士论文库"


def front(s):
    m = re.match(r"---\n(.*?)\n---\s*(\n|$)", s, re.S)
    if not m:
        return {}, s
    fm = {}
    for line in m.group(1).split("\n"):
        a = re.match(r"([\w\u4e00-\u9fff -]+):\s*(.*)", line)
        if a:
            fm[a.group(1).strip()] = a.group(2).strip().strip("\"'")
    return fm, s[m.end():]


def fline(s, key):
    """前面那段属性里某一项占的位置（分行列出的也算）：(起, 止, 值)。"""
    m = re.match(r"\ufeff?---\r?\n(.*?)^---[ \t]*\r?$", s, re.S | re.M)
    if not m:
        return None
    a = re.compile(r"^%s:[ \t]*([^\r\n]*)((?:\r?\n[ \t]*-[ \t][^\r\n]*)*)" % re.escape(key), re.M).search(s, m.start(1), m.end(1))
    return (a.start(), a.end(), a.group(1) + a.group(2)) if a else (m.end(1), m.end(1), None)


def lchs(v):
    """文献用在哪几章：数字是章，“旧方案”照原样留着。"""
    out = []
    for x in re.findall(r"\d+|旧方案", v or ""):
        x = int(x) if x.isdigit() else x
        if x not in out:
            out.append(x)
    return out


def stash(keep, p):
    """改之前留一份：笔记留最近 200 份，图片留最近 100 张。"""
    keep.mkdir(parents=True, exist_ok=True)
    f = keep / (datetime.datetime.now().strftime("%Y%m%d_%H%M%S_%f_") + p.name)
    shutil.copy2(p, f)                                # 连同修改时间，放回去时还能认出哪张更新
    old = sorted(x for x in keep.iterdir() if (x.suffix.lower() == ".md") == (p.suffix.lower() == ".md"))
    for x in old[:-200 if p.suffix.lower() == ".md" else -100]:
        x.unlink()
    return f


def put(p, b):
    """先写到旁边再换过去，写到一半断电也不会坏。"""
    tmp = p.with_name(p.name + ".tmp~")
    tmp.write_bytes(b)
    try:
        os.replace(tmp, p)
    except PermissionError:
        tmp.unlink()
        raise Missing("“%s”正被其他软件占用，请关闭后重试" % p.name)


def raw_note(base, rel):
    """要在应用里改的原文，连同一个记号；存的时候记号对不上，说明别处刚改过。"""
    p = inside(base, rel)
    if p.suffix.lower() != ".md" or not p.is_file():
        raise Missing("笔记已移动或重命名")
    b = p.read_bytes()
    try:
        s = b.decode("utf-8-sig")
    except UnicodeDecodeError:
        raise Missing("笔记非 UTF-8 编码，无法编辑")
    return {"text": s.replace("\r\n", "\n"), "sig": hashlib.md5(b).hexdigest()}


def save_note(base, rel, text, sig, keep):
    p, was = inside(base, rel), raw_note(base, rel)
    if was["sig"] != sig:
        raise Missing("笔记已在别处修改，未覆盖。请复制当前内容后重新打开")
    old = p.read_bytes()
    s = str(text).replace("\r\n", "\n")
    if s == was["text"]:
        return was
    if not s.strip():
        raise Missing("内容为空，未保存")
    if b"\r\n" in old:
        s = s.replace("\n", "\r\n")
    stash(keep, p)
    put(p, (b"\xef\xbb\xbf" if old.startswith(b"\xef\xbb\xbf") else b"") + s.encode("utf-8"))
    return dict(raw_note(base, rel), old=was["text"])


def raw_val(line, kind):
    """改之前的值，撤销时用。"""
    if kind == "done":
        return not re.match(r"[ \t]*[-*][ \t]+\[ \]", line)
    if kind in ("fstate", "chk"):
        m = re.search(r"\(%s::\s*([^)]*)\)" % kind.replace("fstate", "state"), line)
        return m.group(1).strip() if m else ""
    if kind == "num":
        return {k: x.strip() for k, x in KV.findall(line)}
    m = re.search(r"\(state::\s*([^)]*)\)" if kind == "state" else r"\[due::\s*([^\]]*)\]", line)
    return m.group(1).strip() if m else ""


class Lib:
    def __init__(self):
        self.mem, self.lock, self.pics, self.same = {}, threading.Lock(), {}, {}

    # ---------- 把文件读进来；没变的不重读 ----------
    def files(self, base):
        if not (base / "2_章节").is_dir():
            raise Missing("未找到博士论文库：%s" % base)
        out, pics = {}, {}
        with self.lock:
            for top, dirs, names in os.walk(base):
                dirs[:] = [d for d in dirs if d[0] != "."]
                for f in names:
                    p = Path(top) / f
                    if f.lower().endswith(PIC):
                        pics[f] = p
                    if not f.lower().endswith(".md"):
                        continue
                    try:
                        st = p.stat()
                        k, sig = str(p), (st.st_mtime_ns, st.st_size)
                        if self.mem.get(k, (0,))[0] != sig:
                            self.mem[k] = (sig, p.read_bytes()[:1_500_000].decode("utf-8-sig", "replace").replace("\r\n", "\n"))
                        out[p.relative_to(base).as_posix()] = (self.mem[k][1], round(st.st_mtime * 1000))
                    except OSError:
                        pass
            self.pics = pics
        return out

    @staticmethod
    def values(files):
        """每页里 (代号:: 值) 和开头的属性，供正文里 `= [[页名]].代号` 引用。"""
        v = {}
        for rel, (s, _) in files.items():
            if rel.startswith(("6_存档", "7_系统")):
                continue
            fm, body = front(s)
            d = v.setdefault(rel.rsplit("/", 1)[-1][:-3], {})
            d.update(fm)
            for k, x in KV.findall(body):
                d.setdefault(k, x.strip())
        return v

    @staticmethod
    def clean(s, v):
        """引用换成数值，双链只留字，登记用的括号去掉。"""
        s = re.sub(r"`=\s*\[\[([^\]]+)\]\]\.(\w+)`", lambda m: v.get(m.group(1), {}).get(m.group(2), "？"), s)
        s = re.sub(r"\[\[(?:[^\]|]*?\\?\|)?([^\]|]*)\]\]", lambda m: m.group(1).split("#")[-1], s)
        s = re.sub(r"\[([^\]]*)\]\((?:https?|obsidian)[^)]*\)", r"\1", s)
        return re.sub(r"\*\*|__|`", "", s).strip()

    def index(self, base):
        fs = self.files(base)
        v, chs, tasks, docs, figs, nums = self.values(fs), {}, [], [], [], []
        sett = front(fs.get("7_系统/设置.md", ("", 0))[0])[0].get("项目路径", "")
        local = Path(sett) if sett else None
        for rel in sorted(fs):
            s, t = fs[rel]
            part = rel.split("/")
            if part[0] in ("7_系统", "6_存档") or len(part) == 1:
                if part[0] == "6_存档" or len(part) == 1:
                    docs.append({"p": rel, "n": part[-1][:-3], "g": GROUP.get(part[0], "首页"), "t": t})
                continue
            fm, body = front(s)
            c = int(fm["chapter"]) if re.fullmatch(r"\d", fm.get("chapter", "")) else None
            typ = fm.get("type", "")
            docs.append({"p": rel, "n": part[-1][:-3], "g": "文献" if rel.startswith("3_资料/文献") else GROUP.get(part[0], ""), "t": t, "c": c, "s": fm.get("title", "") if typ != "章" else ""})
            if rel.startswith("3_资料/文献"):
                if typ == "文献":
                    x = fline(s, "chapters")
                    docs[-1]["l"] = {"a": fm.get("authors", ""), "y": fm.get("year", ""), "j": fm.get("journal", ""), "doi": fm.get("doi", ""), "ch": lchs(x and x[2]),
                                     "core": fm.get("core", "").lower() == "true", "st": fm.get("status", ""), "rd": fm.get("read", "") or READ[0]}
                continue
            head, code = "", False
            for i, line in enumerate(s.split("\n")):
                if line.startswith("```"):
                    code = not code
                if code:
                    continue
                h = re.match(r"#{2,4}\s+(.+)", line)
                if h:
                    head = h.group(1).strip()
                m = TASK.match(line)
                if m:
                    x = m.group(2)
                    due = re.search(r"\[due::\s*(\d{4}-\d\d-\d\d)\s*\]", x)
                    tasks.append({"g": head, "p": rel, "i": i, "raw": line, "done": m.group(1) != " ", "due": due.group(1) if due else "", "key": bool(re.search(r"\[key::\s*true\s*\]", x)),
                                  "text": self.clean(re.sub(r"\s*\[(due|key|done|completion)::[^\]]*\]", "", x), v), "c": c})
                    continue
                kv = dict((k, x.strip()) for k, x in KV.findall(line)) if "::" in line else {}
                if typ == "章" and "sec" in kv:
                    st = kv.get("state", "")
                    chs.setdefault(c, {}).setdefault("secs", []).append({"no": kv["sec"], "state": STATE.index(st) if st in STATE else -1, "i": i, "raw": line,
                                                                      "name": self.clean(re.sub(r"\s*—.*", "", re.sub(r"^[-*\s]*|\(\w+::[^)]*\)", "", line)), v), "text": self.clean(line.split("—", 1)[1], v) if "—" in line else ""})
                elif "fig" in kv:
                    img, loc = kv.get("img", ""), kv.get("local", "")
                    cap = head[len(kv["fig"]):].strip() if head.startswith(kv["fig"]) else ""
                    rest = self.clean(re.sub(r"^.*\)", "", line), v)
                    figs.append({"c": c, "id": kv["fig"], "state": kv.get("state", ""), "pub": kv.get("pub", ""), "img": img if img in self.pics else "", "local": loc, "si": "附图" in part[-1],
                                 "t": cap or rest, "p": rel, "i": i, "raw": line, "v": self.ms(self.pics.get(img)), "new": self.newer(self.pics.get(img), local / loc if local and loc else None)})
                elif typ == "数字" and kv:
                    k = next((k for k in kv if k not in ("src", "chk", "used", "ci")), "")
                    if k:
                        nums.append({"c": c, "k": k, "v": kv[k], "n": self.clean(re.split(r"[:：]\s*\(", re.sub(r"^[-*\s]*", "", line))[0], v), "g": head, "src": kv.get("src", ""), "chk": kv.get("chk", ""), "used": kv.get("used", ""), "ci": kv.get("ci", ""), "p": rel, "i": i, "raw": line})
            if typ == "章":
                o = chs.setdefault(c, {})
                a = re.search(r"^> \[!abstract\][^\n]*\n((?:>.*\n?)+)", body, re.M)
                o.update({"c": c, "p": rel, "title": fm.get("title", ""), "stage": fm.get("stage", ""), "due": fm.get("due", ""), "pages": fm.get("pages", ""), "gist": self.clean(re.sub(r"^>\s?", "", a.group(1), flags=re.M).replace("\n", " "), v) if a else "", "t": t})
        fr = fs.get("1_框架/论文框架.md", ("", 0))[0]
        q = re.search(r"\[!abstract\] 总问题\n((?:>.*\n?)+)", fr)
        link = {}
        for a, b, x in re.findall(r"^- \*\*第 (\d) 章 → 第 (\d) 章\*\*[：:]\s*(.+)$", fr, re.M):
            link[a + "-" + b] = self.clean(x, v)
        dec = [[self.clean(x, v) for x in r] for r in re.findall(r"^\|\s*(\d{4}-\d\d-\d\d)\s*\|\s*(.+?)\s*\|\s*(.+?)\s*\|\s*$", fs.get("1_框架/决策记录.md", ("", 0))[0], re.M)]
        return {"dir": str(base), "ch": sorted(chs.values(), key=lambda o: o.get("c") or 9), "figs": figs, "nums": nums, "tasks": tasks, "docs": docs, "dec": dec, "link": link,
                "q": self.clean(re.sub(r"^>\s?", "", q.group(1), flags=re.M).split("\n")[0], v) if q else "", "t": max([t for _, t in fs.values()] or [0]), "local": sett}

    @staticmethod
    def ms(p):
        try:
            return round(p.stat().st_mtime * 1000) if p else 0
        except OSError:
            return 0

    def newer(self, a, b):
        """本地重新出过图、论文库里还是旧的（或者还没有），返回本地那张的时间。"""
        try:
            if not b or b.suffix.lower() not in PIC or not b.is_file():
                return 0
            if not a:
                return self.ms(b)
            x, y = a.stat(), b.stat()
            k = (str(b), x.st_mtime_ns, y.st_mtime_ns, x.st_size, y.st_size)
            if k not in self.same:
                self.same[k] = x.st_size == y.st_size and hashlib.md5(a.read_bytes()).digest() == hashlib.md5(b.read_bytes()).digest()
            return 0 if self.same[k] or y.st_mtime < x.st_mtime else self.ms(b)
        except OSError:
            return 0

    def pic(self, base, name):
        if name not in self.pics:
            self.files(base)
        p = self.pics.get(name)
        if not p or not p.is_file():
            raise Missing("论文库无此图")
        return p

    def note(self, base, rel):
        """给应用里看的样子：引用换成数值，表格程序和登记用的标记去掉。"""
        s = read_note(base, rel)
        v = self.values(self.files(base))
        s = front(s)[1]
        s = re.sub(r"^```(dataviewjs|dataview|mermaid)\n.*?^```\s*$", "", s, flags=re.M | re.S)
        s = re.sub(r"`=\s*\[\[([^\]]+)\]\]\.(\w+)`", lambda m: v.get(m.group(1), {}).get(m.group(2), "？"), s)
        s = re.sub(r"^[-*] \(fig::[^\n]*\n?", "", s, flags=re.M)
        s = re.sub(r"\s*\[(key|completion)::[^\]]*\]", "", s)
        s = re.sub(r"\[due::\s*(\d{4}-\d\d-\d\d)\s*\]", r"（\1）", s)
        s = re.sub(r"\(sec::\s*([^)]*)\)", r"\1", s)
        s = re.sub(r"\((state|chk)::\s*([^)]*)\)", r"（\2）", s)
        s = KV.sub(lambda m: m.group(2).strip(), s)
        s = re.sub(r"^>\s?\[!\w+\][-+]?\s*(.*)$", lambda m: "> **%s**" % m.group(1).strip() if m.group(1).strip() else ">", s, flags=re.M)
        return re.sub(r"\n{3,}", "\n\n", s).strip()

    def open(self, base, rel):
        p = inside(base, rel)
        if not p.is_file():
            raise Missing("笔记已移动或重命名")
        launch("obsidian://open?path=" + urllib.parse.quote(str(p), safe=""))

    def edit(self, base, rel, i, raw, kind, val, keep):
        """只改一行里的一个地方：小节状态、任务的勾、日期。那一行和刚才读到的不一样就不改。"""
        p = inside(base, rel)
        if p.suffix.lower() != ".md" or not p.is_file():
            raise Missing("笔记已移动或重命名")
        with self.lock:
            b = p.read_bytes()
            try:
                s = b.decode("utf-8")
            except UnicodeDecodeError:
                raise Missing("笔记非 UTF-8 编码，未作修改")
            lines = s.split("\n")
            i = int(i)
            if not 0 <= i < len(lines) or lines[i].lstrip("\ufeff").rstrip("\r") != raw:
                raise Missing("论文库内容已更新，请刷新后重试")
            old = lines[i]
            if kind == "state":
                if val not in STATE:
                    raise Missing("没有这个状态")
                new, n = re.subn(r"\(state::[^)]*\)", "(state:: %s)" % val, old, count=1)
            elif kind == "done":
                new, n = re.subn(r"^([ \t]*[-*][ \t]+\[)[ xX](\])", r"\g<1>%s\2" % ("x" if val else " "), old, count=1)
            elif kind == "due":
                datetime.date.fromisoformat(str(val))
                new, n = re.subn(r"\[due::[^\]]*\]", "[due:: %s]" % val, old, count=1)
            elif kind in ("fstate", "chk"):
                if val not in (FSTATE if kind == "fstate" else CHK):
                    raise Missing("没有这个状态")
                f = "state" if kind == "fstate" else "chk"
                new, n = re.subn(r"\(%s::[^)]*\)" % f, "(%s:: %s)" % (f, val), old, count=1)
            elif kind == "num":
                new, n = old, 1
                for k, x in dict(val).items():
                    x = re.sub(r"\s+", " ", str(x)).strip().replace(",", "，")   # 半角逗号会被 Obsidian 拆成两个值
                    if not re.fullmatch(r"\w+", k) or x.count("(") != x.count(")") or "::" in x or k == "chk" and x not in CHK:
                        raise Missing("括号须成对，且不能包含连续冒号")
                    if not x and k not in ("ci", "src", "used"):
                        raise Missing("数值不能为空")
                    pat = re.compile(r"\(%s::\s*[^()]*(?:\([^()]*\)[^()]*)*\)" % k)
                    if not pat.search(new):
                        if x:
                            raise Missing("未登记“%s”，请在笔记中添加" % {"ci": "误差", "src": "来源", "chk": "核对"}.get(k, k))
                        continue
                    new = pat.sub(lambda m: "(%s:: %s)" % (k, x), new, count=1)
            else:
                raise Missing("没有这个操作")
            if n != 1:
                raise Missing("无可修改内容")
            back = raw_val(old, kind)
            if new == old:
                return {"raw": raw, "old": back}
            stash(keep, p)
            lines[i] = new
            put(p, "\n".join(lines).encode("utf-8"))
            return {"raw": new.lstrip("\ufeff").rstrip("\r"), "old": back}

    def lit(self, base, kind, items, log):
        """改文献笔记的一项属性，可以一次改多篇：阅读状态、章节、是否核心。先全部核对再写，改动前后都记在一个文件里。"""
        if kind not in ("read", "chapters", "core") or not isinstance(items, list) or not 0 < len(items) <= 1000:
            raise Missing("没有这个操作")
        todo, old = [], []
        with self.lock:
            for it in items:
                rel, v = str(it.get("p")), it.get("v")
                p = inside(base, rel)
                if not rel.startswith(LIT) or p.suffix.lower() != ".md" or not p.is_file():
                    raise Missing("笔记已移动或重命名")
                try:
                    s = p.read_bytes().decode("utf-8")
                except UnicodeDecodeError:
                    raise Missing("笔记非 UTF-8 编码，未作修改")
                x = fline(s, kind)
                if not x:
                    raise Missing("“%s”缺少属性，请在笔记中补充" % p.stem)
                if kind == "read":
                    if v not in READ:
                        raise Missing("没有这个状态")
                    was, new = (x[2] or "").strip().strip("\"'") or READ[0], '"%s"' % v
                elif kind == "core":
                    was, v = (x[2] or "").strip().lower() == "true", bool(v)
                    new = "true" if v else "false"
                else:
                    was, v = lchs(x[2]), lchs(json.dumps(v, ensure_ascii=False))
                    new = json.dumps(v, ensure_ascii=False)
                old.append({"p": rel, "v": was})
                if was == v:
                    continue
                nl = "\r\n" if "\r\n" in s else "\n"
                todo.append((p, s[:x[0]] + kind + ": " + new + (nl if x[2] is None else "") + s[x[1]:], {"p": rel, "k": kind, "old": s[x[0]:x[1]], "new": new}))
            if todo:
                log.parent.mkdir(parents=True, exist_ok=True)
                with open(log, "a", encoding="utf-8") as f:
                    for _, _, r in todo:
                        f.write(json.dumps({"t": datetime.datetime.now().isoformat(timespec="seconds"), **r}, ensure_ascii=False) + "\n")
            for p, s, _ in todo:
                put(p, s.encode("utf-8"))
        return {"n": len(todo), "old": old}

    def toc(self, base, text, keep):
        """论文目录：工作台整份写过来的一页。内容没变不写；在 Obsidian 里改过的，盖掉之前先备份。"""
        p, text = base / TOC, str(text).replace("\r\n", "\n").strip() + "\n"
        if not (base / "2_章节").is_dir():
            raise Missing("未找到博士论文库：%s" % base)
        if len(text) < 20 or len(text) > 400_000:
            raise Missing("目录为空，未写入")
        h = lambda x: hashlib.md5(x.encode("utf-8")).hexdigest()
        with self.lock:
            if p.is_file():
                fm, body = front(p.read_bytes().decode("utf-8-sig", "replace").replace("\r\n", "\n"))
                if body == text:
                    return {"wrote": False}
                if fm.get("sig") != h(body):
                    stash(keep, p)
            put(p, ("---\ntype: 目录\nsource: 工作台\nsig: %s\n---\n%s" % (h(text), text)).encode("utf-8"))
        return {"wrote": True}

    # ---------- 图：换成本地新出的，或者换成自己挑的一张 ----------
    def fig(self, base, c, fid):
        d = self.index(base)
        f = next((f for f in d["figs"] if f["c"] == c and f["id"] == fid), None)
        if not f:
            raise Missing("论文库未登记此图")
        return f, Path(d["local"]) / f["local"] if d["local"] and f["local"] else None

    def fresh(self, base, c, fid):
        """本地那张新图，换之前先看一眼。"""
        p = self.fig(base, c, fid)[1]
        if not p or p.suffix.lower() not in PIC or not p.is_file():
            raise Missing("本地未找到此图")
        return p

    def swap(self, base, c, fid, src, keep):
        """换图。src 不给就用登记的本地图。原图先备份；没登记过文件名的，补上文件名和图片链接。"""
        f, loc = self.fig(base, c, fid)
        src = src or self.fresh(base, c, fid)
        b, e = src.read_bytes(), src.suffix.lower()
        if e not in PIC or not (b[:8] == b"\x89PNG\r\n\x1a\n" or b[:3] == b"\xff\xd8\xff" or b[:4] == b"RIFF" and b[8:12] == b"WEBP"):
            raise Missing("仅支持 PNG、JPG、WebP 图片")
        note = inside(base, f["p"])
        with self.lock:
            s = note.read_bytes().decode("utf-8")
            lines = s.split("\n")
            line = lines[f["i"]]
            if line.lstrip("\ufeff").rstrip("\r") != f["raw"]:
                raise Missing("论文库内容已更新，请刷新后重试")
            m = re.search(r"\(img::\s*([^)]*)\)", line)
            was = m.group(1).strip() if m else ""
            name = re.sub(r"\.\w+$", e, was) if was else "第%s章_%s%s" % (c, re.sub(r'[\s\\/:*?"<>|]+', "", fid), e)
            old = self.pics.get(was)
            dst = (old.parent if old else base / "7_系统" / "附件" / ("第%s章" % c)) / name
            und = {"img": str(dst), "bak": "", "note": "", "p": f["p"]}
            if dst.is_file():
                und["bak"] = str(stash(keep, dst))
            if name != was:
                und["note"] = str(stash(keep, note))
                cr = "\r" if line.endswith("\r") else ""
                if m:
                    s = s.replace("(img:: %s)" % was, "(img:: %s)" % name).replace(m.group(0), "(img:: %s)" % name).replace("![[%s" % was, "![[%s" % name)
                else:
                    lines[f["i"]] = re.sub(r"\(state::[^)]*\)" if "(state::" in line else r"\(fig::[^)]*\)", lambda x: x.group(0) + " (img:: %s)" % name, line, count=1)
                    if re.match(r"### ", next((x for x in reversed(lines[:f["i"]]) if x.strip()), "")):
                        lines[f["i"]:f["i"] + 1] = [lines[f["i"]], cr, "![[%s]]" % name + cr]
                    s = "\n".join(lines)
            dst.parent.mkdir(parents=True, exist_ok=True)
            put(dst, b)
            if und["note"]:
                und["sig"] = hashlib.md5(s.encode("utf-8")).hexdigest()
                put(note, s.encode("utf-8"))
            self.pics[name] = dst
        und["md5"] = hashlib.md5(b).hexdigest()
        return und

    def unswap(self, base, u, keep):
        """撤销换图：只在换上的那张还没再变过时，放回原来的。"""
        dst, note = Path(u["img"]), inside(base, u["p"])
        with self.lock:
            if not dst.is_file() or hashlib.md5(dst.read_bytes()).hexdigest() != u["md5"]:
                raise Missing("图片已再次更换，未撤销")
            if u["note"]:
                if hashlib.md5(note.read_bytes()).hexdigest() != u["sig"]:
                    raise Missing("图表笔记已再次修改，未撤销")
                put(note, Path(u["note"]).read_bytes())
            if u["bak"]:
                put(dst, Path(u["bak"]).read_bytes())
                shutil.copystat(u["bak"], dst)
            else:
                stash(keep, dst)
                dst.unlink()


def tools(lib, base):
    def find(a):
        w = str(a.get("query", "")).lower().split()
        hit = []
        for rel, (s, t) in lib.files(base).items():
            x = (rel + " " + s).lower()
            if not rel.startswith("7_系统") and all(k in x for k in w):
                hit.append((rel.startswith("6_存档"), -t, rel))
        return "\n".join(r for _, _, r in sorted(hit)[:40]) or "没有找到"

    def read(a):
        t, s = lib.note(base, a.get("path")), max(0, int(a.get("start") or 0))
        return t[s:s + 12000] + ("\n……全文 %d 字符" % len(t) if len(t) > s + 12000 else "")
    S = lambda **k: {"type": "object", "properties": {n: {"type": t} for n, t in k.items()}, "required": [list(k)[0]]}
    return {"search_thesis": (find, "在用户的博士论文库里按关键词查笔记全文（框架、各章小节、图表、数字、计划、决策记录、文献），返回相对路径。6_存档 里是停用的旧框架。", S(query="string")),
            "read_thesis": (read, "读博士论文库里的一篇笔记，数字已经填好。path 来自 search_thesis。", S(path="string", start="integer"))}
