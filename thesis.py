# -*- coding: utf-8 -*-
"""博士论文库：一个 Obsidian 文件夹，章节、图表、数字、节点和任务都写在笔记里。
这里把它读成一份清单。只有你在应用里改了东西（进度、数字、图、笔记），才改对应的那一处，
改之前先把原来的笔记或图片存一份到 data/论文库备份。"""
import datetime, difflib, hashlib, json, os, re, shutil, threading
from pathlib import Path

from library import Missing, inside, launch, read_note

import urllib.parse

STATE = ["未开始", "提纲", "素材齐", "初稿", "修改中", "定稿"]
FSTATE = ["待制作", "待改编", "草稿", "已出图", "已定稿"]
CHK = ["已核", "待核", "待结果"]
READ = ["未读", "在读", "已读"]
LIT = "3_资料/文献/"
PIC = (".png", ".jpg", ".jpeg", ".webp")
FDIR = ("figures", "figs", "figure", "结果图", "图")       # 论文的本地文件夹里放图的那一层
TOC = "1_框架/论文目录.md"
GROUP = {"1_框架": "框架", "2_章节": "章节", "3_资料": "资料", "4_计划": "计划", "5_收集箱": "收集箱", "6_存档": "存档"}
KV = re.compile(r"\((\w+)::\s*([^()]*(?:\([^()]*\)[^()]*)*)\)")
SEC = re.compile(r"^([ \t]*[-*][ \t]+\(sec::[ \t]*)([^)]*?)([ \t]*\)[ \t]*)(.*?)([ \t]*\(state::[ \t]*)([^)]*?)([ \t]*\))(?:[ \t]*—[ \t]*(.*?))?[ \t]*$")
MARK = re.compile(r"`=\s*\[\[[^\]]+\]\]\.\w+`|!?\[\[[^\]]*\]\]|\[[^\]]*\]\((?:https?|obsidian)[^)]*\)|\*\*.+?\*\*|__.+?__|`[^`]*`")
TASK = re.compile(r"^[ \t]*[-*][ \t]+\[([ xX])\][ \t]+(\S.*)$")


def folder(cfg):
    if cfg.get("thesis"):
        return Path(cfg["thesis"])
    raise Missing("未设置学位论文库")            # 进度会写进论文库，所以不自动找，要自己在“设置”里填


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


def real(b, e):
    if e not in PIC or not (b[:8] == b"\x89PNG\r\n\x1a\n" or b[:3] == b"\xff\xd8\xff" or b[:4] == b"RIFF" and b[8:12] == b"WEBP"):
        raise Missing("仅支持 PNG、JPG、WebP 图片")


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


def cells(line):
    """表格一行拆成格；\\| 是格子里的竖线，照原样留着。"""
    return [x.strip() for x in re.split(r"(?<!\\)\|", line.strip()[1:].rstrip()[:-1] if line.strip().endswith("|") else line.strip()[1:])]


def one(s):
    """写进一行里的字：去掉换行；连续冒号会被 Obsidian 当成登记的值，换成全角。"""
    return re.sub(r"\s+", " ", str(s or "")).strip().replace("::", "：：")


def yaml(t):
    return json.dumps(t, ensure_ascii=False) if re.search(r"^[\[{>|*&!%#`@'\"\-?]|: |:$| #", t) else t


def body_of(p):
    """(换行统一后的全文, 写回去用的函数)"""
    b = p.read_bytes()
    try:
        s = b.decode("utf-8-sig")
    except UnicodeDecodeError:
        raise Missing("“%s”非 UTF-8 编码，未作修改" % p.stem)
    bom, crlf = b.startswith(b"\xef\xbb\xbf"), "\r\n" in s
    return s.replace("\r\n", "\n"), lambda t: (b"\xef\xbb\xbf" if bom else b"") + (t.replace("\n", "\r\n") if crlf else t).encode("utf-8")


def page(p, text, keep, who="科研管理系统"):
    """整份写过来的一页（研究大纲）。别人写的同名文件不动；在别处改过的，盖掉之前先备份。"""
    text = str(text).replace("\r\n", "\n").strip() + "\n"
    h = lambda x: hashlib.md5(x.encode("utf-8")).hexdigest()
    if not p.parent.is_dir():
        raise Missing("本地文件夹不存在")
    if p.is_file():
        fm, body = front(p.read_bytes().decode("utf-8-sig", "replace").replace("\r\n", "\n"))
        if fm.get("source") != who:
            raise Missing("文件夹中已有同名的“%s”" % p.name)
        if body == text:
            return []
        if fm.get("sig") != h(body):
            stash(keep, p)
    was = p.read_bytes() if p.is_file() else None
    b = ("---\nsource: %s\nsig: %s\n---\n%s" % (who, h(text), text)).encode("utf-8")
    put(p, b)
    return [(p, was, hashlib.md5(b).hexdigest())]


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
        self.mem, self.lock, self.pics, self.same, self.found = {}, threading.Lock(), {}, {}, {}

    # ---------- 把文件读进来；没变的不重读 ----------
    def files(self, base):
        if not (base / "2_章节").is_dir():
            raise Missing("未找到学位论文库：%s" % base)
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
            if rel.startswith(("6_存档", "7_系统")) and not rel.startswith("6_存档/已删除章节/"):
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

    def index(self, base, dirs=None):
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
            c = int(fm["chapter"]) if re.fullmatch(r"\d{1,3}", fm.get("chapter", "")) else None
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
                    chs.setdefault(c, {}).setdefault("secs", []).append({"no": kv["sec"], "sub": kv["sec"].count(".") > 1, "state": STATE.index(st) if st in STATE else -1, "i": i, "raw": line,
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
        self.results(base, figs, chs, local, dirs or {}, fs)
        fr = fs.get("1_框架/论文框架.md", ("", 0))[0]
        q = re.search(r"\[!abstract\] 总问题\n((?:>.*\n?)+)", fr)
        no = self.nos(chs)
        link = {}
        for a, b, x in re.findall(r"^- \*\*第 (\d+) 章 → 第 (\d+) 章\*\*[：:]\s*(.+)$", fr, re.M):
            link["%s-%s" % (no.get(int(a), a), no.get(int(b), b))] = self.clean(x, v)
        dec = [[self.clean(x, v) for x in r] for r in re.findall(r"^\|\s*(\d{4}-\d\d-\d\d)\s*\|\s*(.+?)\s*\|\s*(.+?)\s*\|\s*$", fs.get("1_框架/决策记录.md", ("", 0))[0], re.M)]
        return {"dir": str(base), "ch": sorted(chs.values(), key=lambda o: o.get("c") or 9), "figs": figs, "nums": nums, "tasks": tasks, "docs": docs, "dec": dec, "link": link, "frame": self.blocks(fr, v),
                "q": self.clean(re.sub(r"^>\s?", "", q.group(1), flags=re.M).split("\n")[0], v) if q else "", "t": max([t for _, t in fs.values()] or [0]), "local": sett}

    # ---------- 结果图：有结果的才列 ----------
    def results(self, base, figs, chs, local, dirs, fs):
        """登记过的图，有图片或已有内容的标 has，只有计划的不标，界面上不列。
        没登记的结果图直接从本地读：章节文件夹和附件里的图，以及对应论文的本地文件夹 figures 里的图。"""
        used, text = {f["img"] for f in figs if f["img"]}, "\n".join(s for s, _ in fs.values())
        mine = {os.path.normcase(str(local / f["local"])) for f in figs if local and f["local"]}
        found = {}
        for c, o in chs.items():
            if not c:
                continue
            reg, l = [f for f in figs if f["c"] == c], []
            own = os.path.normcase(str((base / o["p"]).parent)) + os.sep if o.get("p") else None
            at = os.path.normcase(str(base / "7_系统" / "附件" / ("第%s章" % c)))
            for n, p in self.pics.items():
                x = os.path.normcase(str(p))
                up = x.startswith(at + os.sep)
                si = x.startswith(at + "附图" + os.sep)
                if n not in used and (up or si or own and x.startswith(own)) and "[[%s" % n not in text:
                    l.append((p, si or "附图" in n, ""))
            # 登记的图说不清来自哪个本地文件时，不再读论文文件夹，免得同一张图列两次
            if dirs.get(c) and not any(f["img"] and not f["local"] for f in reg):
                for p, si in self.plots(dirs[c]):
                    if os.path.normcase(str(p)) not in mine and not (si and any(f["si"] for f in reg)):
                        l.append((p, si, str(p)))
            ids = {f["id"] for f in reg}
            for p, si, loc in sorted(l, key=lambda x: [int(y) if y.isdigit() else y.lower() for y in re.split(r"(\d+)", x[0].name)]):
                k = re.sub(r"^第\d+章", "", re.sub(r"[\s_]+", "", p.stem))
                f = next((f for f in reg if not f["img"] and not f["new"] and not f.get("src") and re.match(re.escape(f["id"].replace(" ", "")) + r"(?!\d)", k)), None)
                if f:                                               # 文件名就是登记的图号，归到那一条
                    f.update(src=1, v=self.ms(p))
                    if f["state"] in FSTATE[:2]:                     # 图已经有了
                        f["state"] = "已出图"
                else:
                    n, i = p.stem, 2
                    while n in ids:
                        n, i = "%s (%d)" % (p.stem, i), i + 1
                    ids.add(n)
                    f = {"c": c, "id": n, "state": "", "pub": "", "img": "", "local": "", "si": si, "t": "", "p": "", "v": self.ms(p), "new": 0, "src": 1, "auto": 1}
                    figs.append(f)
                f["file"] = loc
                found[(c, f["id"])] = p
        for f in figs:
            f["has"] = bool(f["img"] or f["new"] or f.get("src") or f["state"] in FSTATE[2:])
        self.found = found

    @staticmethod
    def plots(d):
        """论文文件夹里的结果图：[(文件, 是不是附图)]。一张图一个文件夹时，取和文件夹同名的那张。"""
        o = []
        try:
            for top in (x for x in sorted(d.iterdir()) if x.is_dir() and x.name.lower() in FDIR):
                part = {x.name.lower(): x for x in top.iterdir() if x.is_dir()}
                main = part.get("main") or part.get("正文图")
                sup = [part[k] for k in ("supplementary", "supp", "附图") if k in part]
                for r, si in [(main or top, False)] + [(x, True) for x in sup]:
                    for x in sorted(r.iterdir()):
                        if x.is_file() and x.suffix.lower() in PIC:
                            o.append((x, si))
                        elif x.is_dir() and x not in sup and x.name[0] != ".":
                            a = sorted((y for y in x.iterdir() if y.is_file() and y.suffix.lower() in PIC), key=lambda y: PIC.index(y.suffix.lower()))
                            o += [(y, si) for y in ([y for y in a if y.stem.lower() == x.name.lower()][:1] or a)]
        except OSError:
            pass
        return o

    def seen(self, base, c, fid, dirs):
        """直接从本地列出来的那张图。只给列过的，不按路径取。"""
        if (c, fid) not in self.found:
            self.index(base, dirs)
        p = self.found.get((c, fid))
        if not p or not p.is_file():
            raise Missing("本地未找到此图")
        return p

    def addpic(self, base, c, name, src):
        """新增一张结果图：放进这一章的附件文件夹，不用登记。"""
        if c not in self.where(base):
            raise Missing("论文库没有这一章")
        b, e = src.read_bytes(), src.suffix.lower()
        real(b, e)
        stem = re.sub(r'[\\/:*?"<>|#^\[\]\x00-\x1f]+', " ", re.sub(r"\.\w+$", "", str(name or ""))).strip(" .")[:80] or "结果图"
        self.files(base)
        d, n, i = base / "7_系统" / "附件" / ("第%s章" % c), stem + e, 2
        while n.lower() in {x.lower() for x in self.pics} or (d / n).exists():
            n, i = "%s (%d)%s" % (stem, i, e), i + 1
        d.mkdir(parents=True, exist_ok=True)
        put(d / n, b)
        return {"img": str(d / n), "bak": "", "note": "", "md5": hashlib.md5(b).hexdigest()}

    @staticmethod
    def nos(chs):
        """笔记名里的“第 N 章”对应哪一章的编号。换过次序以后两者不同。"""
        o = {}
        for c, x in chs.items():
            m = re.match(r"第(\d+)章", (x.get("p") or "").rsplit("/", 1)[-1])
            if m and c is not None:
                o[int(m.group(1))] = c
        return o

    @staticmethod
    def where(base):
        """{章的编号: {p: 章节笔记}}"""
        o = {}
        for p in (base / "2_章节").glob("*/*.md"):
            fm = front(p.read_text("utf-8", "replace").replace("\r\n", "\n"))[0]
            if fm.get("type") == "章" and re.fullmatch(r"\d{1,3}", fm.get("chapter", "")):
                o[int(fm["chapter"])] = {"p": p.name}
        return o

    def blocks(self, s, v):
        """论文框架里可以改的几块：表格、编号列表、流程图里的字。i、j 是起止行，raw 是原文。"""
        o, lines, head, i, fence = [], s.split("\n"), "", 0, ""
        while i < len(lines):
            x, j = lines[i], i + 1
            h = re.match(r"#{2,4}\s+(.+)", x)
            if h:
                head = h.group(1).strip()
            if x.startswith("```"):
                while j < len(lines) and not lines[j].startswith("```"):
                    j += 1
                if x.strip() == "```mermaid":
                    raw = "\n".join(lines[i + 1:j])
                    o.append({"k": "flow", "h": "流程图", "i": i + 1, "j": j, "raw": raw, "rows": [[re.sub(r"<br\s*/?>", "\n", y)] for y in re.findall(r'"([^"\n]*)"', raw)]})
                j += 1
            elif x.startswith("|") and j < len(lines) and re.match(r"^\|[\s:|-]+\|\s*$", lines[j]):
                while j < len(lines) and lines[j].startswith("|"):
                    j += 1
                g = [cells(y) for y in lines[i:j]]
                o.append({"k": "table", "h": head, "i": i, "j": j, "raw": "\n".join(lines[i:j]), "head": [self.clean(y, v) for y in g[0]], "rows": [[self.clean(y, v) for y in r] + [""] * (len(g[0]) - len(r)) for r in g[2:]],
                          "fix": bool(g[2:]) and all(re.match(r"\[\[(旧?第\d+章|前置)", r[0]) for r in g[2:]) and "各章" in head})
            elif re.match(r"1\. ", x):
                while j < len(lines) and re.match(r"\d+\. ", lines[j]):
                    j += 1
                o.append({"k": "list", "h": head, "i": i, "j": j, "raw": "\n".join(lines[i:j]), "rows": [[self.clean(re.sub(r"^\d+\.\s+", "", y), v)] for y in lines[i:j]]})
            i = j
        return o

    def reblock(self, b, rows, v):
        """把改过的一块写回原文的样子。rows：[{o: 原来第几行, c: [各格]}]"""
        if b["k"] == "flow":
            new = [re.sub(r"\s*\n\s*", "<br/>", str(r["c"][0]).strip()).replace('"', "”") for r in rows]
            if len(new) != len(b["rows"]) or not all(new):
                raise Missing("流程图的文字不能为空")
            it = iter(new)
            return re.sub(r'"[^"\n]*"', lambda m: '"%s"' % next(it), b["raw"])
        lines, out = b["raw"].split("\n"), []
        if b["k"] == "list":
            for n, r in enumerate(rows):
                o, t = r.get("o"), one(r["c"][0])
                if not t:
                    raise Missing("内容不能为空")
                was = re.sub(r"^\d+\.\s+", "", lines[o]).strip() if o is not None else ""
                out.append("%d. %s" % (n + 1, self.weave(was, t, v) if o is not None else t))
            return "\n".join(out)
        for r in rows:
            o, c = r.get("o"), [one(x) for x in r["c"]]
            g = cells(lines[o + 2]) if o is not None else []
            g += [""] * (len(c) - len(g))
            if o is not None and [self.clean(x, v) for x in g] == c:
                out.append(lines[o + 2])
            else:
                out.append("| " + " | ".join((self.weave(x, y, v) if x else y).replace("\\|", "|").replace("|", "\\|") for x, y in zip(g, c)) + " |")
        return "\n".join(lines[:2] + out)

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

    # ---------- 章节内容：在应用里改了名称、内容、次序、增删小节，写回对应的笔记 ----------
    def weave(self, raw, new, v):
        """把改过的字写回原文。没动到的引用、双链和加粗保持原样。"""
        m = re.fullmatch(r"\*\*([^*]+)\*\*", raw)
        if m:
            return "**%s**" % self.weave(m.group(1), new, v)
        old, keep, at = "", [], 0
        for m in MARK.finditer(raw):
            old += raw[at:m.start()]
            c = self.clean(m.group(0), v)
            keep.append((len(old), len(old) + len(c), m.group(0)))
            old, at = old + c, m.end()
        old += raw[at:]
        if old == new:
            return raw
        out, pos = [], 0
        for a, b, n in difflib.SequenceMatcher(None, old, new, autojunk=False).get_matching_blocks():
            for x, y, r in keep:
                if a <= x and y <= a + n and y > x:
                    out += [new[pos:b + x - a], r]
                    pos = b + y - a
        return "".join(out) + new[pos:]

    def secs(self, text, items, v, pre=""):
        """按 items 的次序重写登记小节的那几行，返回 (新全文, {旧节号: 新节号}, {旧标题: 新标题})。"""
        lines, at, code = text.split("\n"), [], False
        for i, x in enumerate(lines):
            if x.startswith("```"):
                code = not code
            elif not code and re.match(r"[ \t]*[-*][ \t]+\(sec::", x):
                at.append(i)
        old = [SEC.match(lines[i]) for i in at]
        nos = [m and m.group(2) for m in old]
        used, out = set(), []
        for it in items:
            name, txt = one(it.get("name")).replace("—", "－"), one(it.get("text"))
            if not name:
                raise Missing("小节名称不能为空")
            i, r = it.get("i"), None
            if i is not None:
                i = int(i)
                if i not in at or i in used or lines[i] != it.get("raw"):
                    raise Missing("论文库内容已更新，请重新打开后再保存")
                used.add(i)
                r = lines[i]
            elif it.get("raw"):
                r = str(it["raw"]).split("\n")[0]                    # 从别的章移过来的，保留原来的写法
            m = r and SEC.match(r)
            if r and not m:
                if i is not None and it.get("keep"):
                    out.append([None, r, None, None])
                    continue
                raise Missing("“%s”这一行的格式无法识别，请在笔记中修改" % name)
            if m:
                was, wt = m.group(4).strip(), (m.group(8) or "").strip()
                nn, nt = self.weave(was, name, v), self.weave(wt, txt, v)
                line = re.sub(r"^[ \t]*", "    " if it.get("sub") else "", m.group(1)) + "%s" + m.group(3) + nn + m.group(5) + (it["state"] if it.get("state") in STATE else m.group(6)) + m.group(7) + (" — " + nt if nt else "")
                same = (nn, nt) == (was, wt) and bool(re.match(r"[ \t]{2,}", r)) == bool(it.get("sub")) and it.get("state") in (None, m.group(6).strip())
                out.append([m.group(2), r if same else line, line, (self.clean(was, v), name)])
            else:
                st = it.get("state") if it.get("state") in STATE else STATE[0]
                out.append([None, None, ("    " if it.get("sub") else "") + "- (sec:: %s) " + name + " (state:: " + st + ")" + (" — " + txt if txt else ""), None])
        keep = [i for i in at if i in used]
        lv = lambda n: bool(n) and n.count(".") > 1
        moved = [bool(it.get("sub")) for it in items] != [lv(n) for n in nos] or [int(it["i"]) for it in items if it.get("i") is not None] != keep or len(keep) != len(at) or len(items) != len(at)
        num = all(n and re.fullmatch(r"\d+(\.\d+){1,2}", n) for n in nos)
        if at and num:
            pre = nos[0].split(".")[0]
        new, ren, head, a, b = [], {}, {}, 0, 0
        for k, (no, same, line, nm) in enumerate(out):
            a, b = (a, b + 1) if items[k].get("sub") and a else (a + 1, 0)
            n = no if line is None or not moved or not (pre and (num or not at)) else "%s.%d" % (pre, a) + (".%d" % b if b else "")
            if line is None or (n == no and same and "%s" not in same):
                new.append(same)
            else:
                new.append(line.replace("%s", n or "", 1))
            if nm and no and items[k].get("i") is not None:
                if n != no:
                    ren[no] = n
                if nm[0] != nm[1]:
                    head["%s %s" % (no, nm[0])] = "%s %s" % (n, nm[1])
        if at:
            for j, i in enumerate(at):
                lines[i] = new[j] if j < len(new) else None
            if len(new) > len(at):
                lines[at[-1]] = "\n".join([lines[at[-1]]] + new[len(at):])
        elif new:
            i = next((i for i, x in enumerate(lines) if re.match(r"##\s+本章小节", x)), None)
            if i is None:
                lines += ["", "## 本章小节", ""] + new
            else:
                j = next((j for j in range(i + 1, len(lines)) if re.match(r"#{1,2}\s", lines[j])), len(lines))
                lines[j:j] = new + [""]
        return "\n".join(x for x in lines if x is not None), ren, head

    @staticmethod
    def renum(text, ren, head):
        """节号变了，同一篇笔记里的标题、表格第一列和“N 节”跟着变。返回 (新全文, {旧标题: 新标题})。"""
        def f(m):
            x = m.group(2)
            up = x.rsplit(".", 1)
            return m.group(1) + (ren.get(x) or (ren.get(up[0], up[0]) + "." + up[1] if x.count(".") > 1 else x))
        code, links = False, {}
        lines = text.split("\n")
        for i, x in enumerate(lines):
            if x.startswith("```"):
                code = not code
            if code or re.match(r"[ \t]*[-*][ \t]+\(sec::", x):
                continue
            h = re.match(r"(#{2,6}\s+)(.*?)\s*$", x)
            if h:
                t = h.group(2)
                n = head.get(t) or re.sub(r"^()(\d+\.\d+(?:\.\d+)?)(?=[\s.])", f, t)
                if n != t:
                    links[t], lines[i] = n, h.group(1) + n
                continue
            x = re.sub(r"^(\|\s*)(\d+\.\d+(?:\.\d+)?)(?=[\s|.])", f, x)
            x = re.sub(r"(\*\*)(\d+\.\d+(?:\.\d+)?)(?=[\s.])", f, x)
            lines[i] = re.sub(r"(?<![\d.\-–])()(\d+\.\d+(?:\.\d+)?)(?= ?节)", f, x)
        return "\n".join(lines), links

    def outline(self, base, q, keep):
        """一次保存里的全部改动：先全部核对、算好，再写；中途写不进去就全部退回。返回撤销用的记号。"""
        with self.lock:
            return self._outline(base, q, keep)

    def _outline(self, base, q, keep):
        base = base.resolve()                        # 同一篇笔记只用一种写法的路径，免得读成两份
        if not (base / "2_章节").is_dir():
            raise Missing("未找到学位论文库：%s" % base)
        self.lock.release()                          # files() 自己会上锁
        try:
            v = self.values(self.files(base))
        finally:
            self.lock.acquire()
        doc = {}

        def get(p):
            if p not in doc:
                if p.suffix.lower() != ".md" or not p.is_file():
                    raise Missing("笔记已移动或重命名：%s" % p.stem)
                t, back = body_of(p)
                doc[p] = [t, t, back]
            return doc[p]
        frame, heads = base / "1_框架" / "论文框架.md", {}
        for n in q.get("notes") or []:
            p = inside(base, n.get("p"))
            if not p.relative_to(base).as_posix().startswith("2_章节/"):
                raise Missing("只能修改章节笔记")
            d = get(p)
            if n.get("secs") is not None:
                d[1], ren, hd = self.secs(d[1], n["secs"], v)
                if ren or hd:
                    d[1], lk = self.renum(d[1], ren, hd)
                    if lk:
                        heads[p.stem] = lk
            if n.get("due") is not None:
                t = one(n["due"])
                if t:
                    datetime.date.fromisoformat(t)
                x = fline(d[1], "due")
                if x:
                    d[1] = d[1][:x[0]] + "due: " + t + ("\n" if x[2] is None else "") + d[1][x[1]:]
            for k in ("title", "stage"):
                if n.get(k) is not None:
                    x, t = fline(d[1], k), one(n[k])
                    if not t:
                        raise Missing("题目不能为空")
                    if not x:
                        raise Missing("“%s”缺少属性，请在笔记中补充" % p.stem)
                    was = (x[2] or "").strip().strip("\"'")
                    y = yaml(t)
                    d[1] = d[1][:x[0]] + k + ": " + y + ("\n" if x[2] is None else "") + d[1][x[1]:]
                    if k == "title" and frame.is_file():             # 框架里“各章分工”那张表的题目
                        f = get(frame)
                        f[1] = re.sub(r"^(\|\s*\[\[%s(?:\\?\|[^\]]*)?\]\]\s*\|\s*)%s(?=\s*\|)" % (re.escape(p.stem), re.escape(was)), lambda m: m.group(1) + t.replace("|", "\\|"), f[1], flags=re.M)
            if n.get("gist") is not None:
                m = re.search(r"^(> \[!abstract\][^\n]*\n)((?:>.*(?:\n|$))+)", d[1], re.M)
                if not m or not one(n["gist"]):
                    raise Missing("“%s”没有摘要，请在笔记中补充" % p.stem if not m else "本章摘要不能为空")
                was = re.sub(r"^>\s?", "", m.group(2), flags=re.M).replace("\n", " ").strip()
                d[1] = d[1][:m.start(2)] + "> " + self.weave(was, one(n["gist"]), v) + ("\n" if m.group(2).endswith("\n") else "") + d[1][m.end(2):]
        if q.get("frame"):                                     # 先改框架里的表，再改别的，行号才对得上
            f = get(frame)
            for x in sorted(q["frame"], key=lambda x: -int(x["i"])):
                now = min((b for b in self.blocks(f[1], v) if b["raw"] == x.get("raw")), key=lambda b: abs(b["i"] - int(x["i"])), default=None)
                if not now:
                    raise Missing("论文框架已更新，请重新打开后再保存")
                new, lines = self.reblock(now, x["rows"], v), f[1].split("\n")
                lines[now["i"]:now["j"]] = new.split("\n")
                f[1] = "\n".join(lines)
                if now.get("fix"):                                # 各章分工：题目和页数也写到那一章的属性里
                    for r, was in zip(x["rows"], now["rows"]):
                        nt = next((p for p in (base / "2_章节").glob("*/*.md") if p.stem == re.match(r"\[\[([^\]|\\]+)", cells(now["raw"].split("\n")[r["o"] + 2])[0]).group(1)), None)
                        for c, h in enumerate(now["head"]):
                            k = "pages" if "页" in h else "title" if "题目" in h else ""
                            t = one(r["c"][c])
                            if nt and k and t != now["rows"][r["o"]][c]:
                                d = get(nt)
                                y = fline(d[1], k)
                                if y:
                                    d[1] = d[1][:y[0]] + k + ": " + yaml(t) + ("\n" if y[2] is None else "") + d[1][y[1]:]
        no = {c: n for n, c in self.nos(self.where(base)).items()} if q.get("link") else {}
        for k, t in (q.get("link") or {}).items():
            m = re.fullmatch(r"(\d+)-(\d+)", k)
            f, t = get(frame), one(t)
            x = m and re.search(r"^(- \*\*第 %s 章 → 第 %s 章\*\*[：:]\s*)(.+)$" % tuple(no.get(int(y), y) for y in m.groups()), f[1], re.M)
            if not t:
                if x:
                    raise Missing("章节衔接不能为空")
                continue
            if not x:                                          # 还没写过这两章的衔接，补一行
                a, b = (no.get(int(y), int(y)) for y in m.groups())
                lines = f[1].rstrip("\n").split("\n")
                h = next((i for i, y in enumerate(lines) if re.match(r"##\s+章与章", y)), None)
                if h is None:
                    lines += ["", "## 章与章怎么接", ""]
                    h = len(lines) - 2
                i = at = h + 1
                while i < len(lines) and not lines[i].startswith("#"):
                    y = re.match(r"- \*\*第 (\d+) 章 →", lines[i])
                    if y and int(y.group(1)) < a:
                        at = i + 1
                    i += 1
                if at == h + 1 and at < len(lines) and not lines[at].strip():
                    at += 1
                lines.insert(at, "- **第 %d 章 → 第 %d 章**：%s" % (a, b, t))
                if at + 1 < len(lines) and lines[at + 1].strip() and not lines[at + 1].startswith("- "):
                    lines.insert(at + 1, "")
                f[1] = "\n".join(lines) + "\n"
                continue
            f[1] = f[1][:x.start(2)] + self.weave(x.group(2).strip(), t, v) + f[1][x.end(2):]
        if q.get("q") is not None:
            t, was = one(q["q"]), None
            for p in (frame, base / "首页.md"):
                if p != frame and not p.is_file():
                    continue
                f = get(p)
                x = re.search(r"(\[!abstract\] 总问题\n>[ \t]?)([^\n]+)", f[1])
                if not t or not x and p == frame:
                    raise Missing("总问题不能为空" if not t else "论文框架中没有总问题")
                if x and (p == frame or self.clean(x.group(2), v) == was):
                    was = self.clean(x.group(2), v)
                    f[1] = f[1][:x.start(2)] + self.weave(x.group(2).strip(), t, v) + f[1][x.end(2):]
        for stem, lk in heads.items():                 # 别的笔记里指向这些标题的链接
            pat = re.compile(r"(\[\[%s#)(%s)(?=[\]|#\\])" % (re.escape(stem), "|".join(re.escape(h) for h in sorted(lk, key=len, reverse=True))))
            for top, dirs, names in os.walk(base):
                dirs[:] = [x for x in dirs if x[0] != "." and x != "6_存档"]
                for p in (Path(top) / x for x in names if x.lower().endswith(".md") and x != "论文目录.md"):
                    if p in doc or "[[%s#" % stem in p.read_text("utf-8", "replace"):
                        d = get(p)
                        d[1] = pat.sub(lambda m: m.group(1) + lk[m.group(2)], d[1])
        new = []
        for n in q.get("create") or []:
            name = re.sub(r'[\\/:*?"<>|#^\[\]]+', " ", one(n.get("name"))).strip(" .")[:60]
            if not name:
                raise Missing("章节名称不能为空")
            no, c = int(n["no"]), int(n["c"])
            stem = name if any(x.name.startswith("第%d章" % no) for x in (base / "2_章节").iterdir()) else "第%d章 %s" % (no, name)
            p = base / "2_章节" / stem / (stem + ".md")
            if p.exists():
                raise Missing("论文库已有同名章节：%s" % stem)
            t = "---\ntype: 章\nchapter: %d\ntitle: %s\nstage: 未开始\npages: \ndue: \n---\n# 第 %d 章 %s\n\n> [!abstract] 定位\n> %s\n\n## 本章小节\n\n```dataviewjs\nawait dv.view(\"7_系统/看板\", {看: \"小节\", 章: %d})\n```\n" % (c, yaml(name), no, name, one(n.get("q")) or "待补充", c)
            new.append((p, self.secs(t, n.get("secs") or [], v, str(no))[0].rstrip() + "\n"))
        todo = [(p, d[2](d[1])) for p, d in doc.items() if d[0] != d[1]] + [(p, t.encode("utf-8")) for p, t in new]
        und = []
        try:
            for p, b in todo:
                was = p.read_bytes() if p.exists() else None
                if was is not None:
                    stash(keep, p)
                p.parent.mkdir(exist_ok=True)
                put(p, b)
                und.append((p, was, hashlib.md5(b).hexdigest()))
        except BaseException:
            self.back(und)
            raise
        return und

    @staticmethod
    def back(und):
        for p, was, _ in reversed(und):
            if was is not None:
                put(p, was)
            else:
                p.unlink()
                if p.parent.parent.name == "2_章节":              # 只去掉新增章节时一起建的空文件夹
                    try:
                        p.parent.rmdir()
                    except OSError:
                        pass

    def unoutline(self, und):
        """撤销：这几篇在保存以后都没再变过，才一起放回去。"""
        with self.lock:
            for p, _, h in und:
                if not p.is_file() or hashlib.md5(p.read_bytes()).hexdigest() != h:
                    raise Missing("“%s”已再次修改，论文库未撤销" % p.stem)
            self.back(und)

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
            raise Missing("未找到学位论文库：%s" % base)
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
            p.parent.mkdir(exist_ok=True)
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
        real(b, e)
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
        dst, note = Path(u["img"]), inside(base, u["p"]) if u.get("p") else None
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
    return {"search_thesis": (find, "在用户的学位论文库里按关键词查笔记全文（框架、各章小节、图表、数字、计划、决策记录、文献），返回相对路径。6_存档 里是停用的旧框架。", S(query="string")),
            "read_thesis": (read, "读学位论文库里的一篇笔记，数字已经填好。path 来自 search_thesis。", S(path="string", start="integer"))}
