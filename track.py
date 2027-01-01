"""修改记录：论文内容每次变了什么、改前和改后是什么。

每篇论文两个小文件，放在 data/修改记录：
  编号.jsonl  一次修改一行，只往后追加，只存变了的那几项
  编号.json   上一次记录时的样子，用来比出这次改了什么
放在 data 而不放论文文件夹：里面有未发表的原文，论文文件夹可能是会推送的 Git 仓库。
"""
import datetime
import hashlib
import json
import os
import re
import threading

import thesis

LOCK = threading.RLock()
VS = {"name": "名称", "q": "总问题", "pq": "研究问题", "journal": "目标期刊或来源", "next": "当前重点", "stage": "阶段", "goal": "最终目标", "sg": "阶段性目标", "tg": "完成标准", "due": "计划完成日期"}
CS = {"n": "章节名称", "q": "核心问题", "ti": "题目", "gi": "本章摘要", "lk": "与下一章的衔接", "du": "计划完成日期"}
SS = {"n": "小节名称", "x": "内容", "s": "写作状态", "sub": "层级"}
ACT = {"s+": "新增小节：", "s-": "删除小节：", "c+": "新增章节：", "c-": "删除章节：", "sm": "移动小节："}
A, Z = "<!-- 科研管理系统：自动更新的部分，开始 -->", "<!-- 科研管理系统：自动更新的部分，结束 -->"


def js(x):
    return json.dumps(x, ensure_ascii=False, separators=(",", ":"))


def files(d, pid):
    if not re.fullmatch(r"[\w-][\w.-]*", str(pid or "")):
        raise thesis.Missing("编号不对")
    return d / (pid + ".jsonl"), d / (pid + ".json")


def order(a, b):
    """两边都有的那些，先后变了没有。"""
    x, y = set(a), set(b)
    return [i for i in a if i in y] != [i for i in b if i in x]


def diff(o, n):
    """o 到 n 变了哪些。每项：k 种类，w 位置，a 改前，b 改后；i 小节编号，c 章的编号。"""
    out = []

    def add(k, w, a, b, **kw):
        out.append({"k": k, "w": w, **kw, "a": a, "b": b})
    for f, t in VS.items():
        a, b = o["v"].get(f), n["v"].get(f)
        if f in o["v"] and f in n["v"] and a != b:
            add("v", t, a, b, f=f)
    fo, fn = o["v"].get("fm"), n["v"].get("fm")                 # 论文框架里的几块，按标题比
    if fo is not None and fn is not None:
        for h, b in fn.items():
            if h in fo and fo[h] != b:
                add("fm", "论文框架 · " + h, fo[h], b, f=h)
    oc, nc = {g["c"]: g for g in o["l"]}, {g["c"]: g for g in n["l"]}
    many = len(nc) > 1 or len(oc) > 1
    wc = lambda g: (g.get("n") or "摘要、附录") if many else ""
    for c, g in nc.items():
        if c not in oc:
            add("c+", wc(g), None, {"n": g["n"], "q": g.get("q", "")}, c=c)
            continue
        for f, t in CS.items():
            a, b = oc[c].get(f), g.get(f)
            if a is None or b is None or a == b or f == "lk" and oc[c].get("nx") != g.get("nx"):
                continue
            add("c", wc(g) + " · " + t, a, b, c=c, f=f)
    for j, g in enumerate(o["l"]):
        if g["c"] not in nc:
            add("c-", wc(g), {**{k: g[k] for k in ("n", "q", "ti", "gi") if g.get(k)}, "j": j, "s": [s["i"] for s in g["s"]]}, None, c=g["c"])
    if order(list(oc), list(nc)):
        add("co", "章节次序", [[g["c"], g["n"]] for g in o["l"]], [[g["c"], g["n"]] for g in n["l"]])
    at = lambda l: {s["i"]: (g, j, s) for g in l for j, s in enumerate(g["s"])}
    os_, ns = at(o["l"]), at(n["l"])
    ws = lambda g, s: " · ".join(x for x in (wc(g), s["n"]) if x)
    full = lambda g, j, s: {"n": s["n"], "x": s["x"], "s": s["s"], "c": g["c"], "j": j, **({"sub": 1} if s.get("sub") else {})}
    for i, (g, j, s) in ns.items():
        if i not in os_:
            add("s+", ws(g, s), None, full(g, j, s), i=i)
            continue
        h, k, p = os_[i]
        for f, t in SS.items():
            if (p.get(f) or 0) != (s.get(f) or 0) if f == "sub" else p[f] != s[f]:
                add("s", ws(g, s) + " · " + t, p.get(f, 0), s.get(f, 0), i=i, f=f)
        if h["c"] != g["c"]:
            add("sm", ws(g, s), {"c": h["c"], "j": k, "n": wc(h)}, {"c": g["c"], "j": j, "n": wc(g)}, i=i)
    for i, (g, j, s) in os_.items():
        if i not in ns:
            add("s-", ws(g, s), full(g, j, s), None, i=i)
    for c, g in nc.items():
        if c in oc and order([s["i"] for s in oc[c]["s"]], [s["i"] for s in g["s"]]):
            add("so", " · ".join(x for x in (wc(g), "小节次序") if x), [[s["i"], s["n"]] for s in oc[c]["s"]], [[s["i"], s["n"]] for s in g["s"]], c=c)
    return out


def rows(f):
    """一行一次修改。写到一半断电留下的半行跳过。"""
    o = []
    if f.is_file():
        for x in f.read_bytes().split(b"\n"):
            if x.strip():
                try:
                    o.append(json.loads(x))
                except ValueError:
                    pass
    return o


def logs(d, pid):
    """本机的记录，加上别的电脑同步过来的，按时间排。别的电脑的单独放，不写进本机那份。"""
    o = [x for f in (files(d, pid)[0], *sorted((d / "其他设备").glob("*/" + pid + ".jsonl"))) for x in rows(f)]
    return sorted(o, key=lambda x: x.get("t") or 0)


def give(d):
    """同步时写出本机的记录和最近一次的样子。"""
    with LOCK:
        o = {}
        for g in sorted(d.glob("*.json")):
            try:
                o[g.stem] = {"at": int(g.stat().st_mtime * 1000), "snap": json.loads(g.read_bytes()), "log": rows(g.with_suffix(".jsonl"))}
            except (OSError, ValueError):
                pass
        return o


def take(d, dev, got):
    """收下另一台电脑的记录。它改得更晚时，也换成它那时的样子，不然下次会把它改的当成本机改的再记一遍。"""
    with LOCK:
        for pid, x in got.items():
            try:
                f, g = files(d, pid)
                snap, at, log = x["snap"], int(x["at"]), x["log"]
                if not isinstance(snap, dict) or not isinstance(log, list) or not all(isinstance(r, dict) and isinstance(r.get("d"), list) for r in log):
                    continue
            except (thesis.Missing, KeyError, TypeError, ValueError, AttributeError):
                continue
            p = d / "其他设备" / dev / f.name
            b = "".join(js(r) + "\n" for r in log).encode("utf-8")
            if b != (p.read_bytes() if p.is_file() else b""):
                p.parent.mkdir(parents=True, exist_ok=True)
                thesis.put(p, b)
            try:
                own = json.loads(g.read_bytes()) if g.is_file() else None
            except ValueError:
                own = None
            # 一台接了论文库、一台没接时，两边的“样子”来源不同，各用各的
            if not own or own.get("L") == snap.get("L") and at > int(g.stat().st_mtime * 1000) + 1:
                d.mkdir(parents=True, exist_ok=True)
                thesis.put(g, js(snap).encode("utf-8"))
                os.utime(g, (at / 1000, at / 1000))


def readme(old, name, block):
    """只动两个标记中间的部分，其他一个字不改。没有标记就放在第一个二级标题前面。"""
    if old is None:
        return ("# %s\n\n%s\n" % (name, block)).encode("utf-8")
    try:
        s = old.decode("utf-8")
    except UnicodeDecodeError:
        raise thesis.Missing("README 非 UTF-8 编码，未更新")
    nl = "\r\n" if "\r\n" in s else "\n"
    block = block.replace("\n", nl)
    i, j = s.find(A), s.find(Z)
    if i >= 0 or j >= 0:
        if i < 0 or j < i or s.count(A) != 1 or s.count(Z) != 1:
            raise thesis.Missing("README 中自动更新部分的标记不完整，未更新")
        return (s[:i] + block + s[j + len(Z):]).encode("utf-8")
    pos, fence, k, start = 0, "", None, 0
    m = re.match(r"\ufeff?---\r?\n.*?\n---[ \t]*(?:\r?\n|$)", s, re.S)
    start = m.end() if m else 0
    for line in s.splitlines(True):
        t = line.strip()
        if pos >= start:
            q = re.match(r"(`{3,}|~{3,})", t)
            if q and not fence:
                fence = q[1]
            elif fence and t and set(t) == {fence[0]} and len(t) >= len(fence):
                fence = ""
            elif not fence and re.match(r"##\s", line):
                k = pos
                break
        pos += len(line)
    k = len(s) if k is None else k
    gap = "" if not s[:k].strip() or re.search(r"\n\r?\n$", s[:k]) else nl if s[:k].endswith("\n") else nl * 2
    return (s[:k] + gap + block + (nl * 2 if s[k:] else nl) + s[k:]).encode("utf-8")


def find_readme(d):
    l = sorted((p for p in d.iterdir() if p.name.lower() == "readme.md" and p.is_file()), key=lambda p: p.name)
    return l[0] if l else d / "README.md"


def save(d, b, folder, keep):
    """记下这次修改，并更新论文文件夹里的大纲和 README。
    返回：改了几项、没写成的原因、撤销用的记号内容。"""
    pid, snap = b.get("id"), b.get("snap")
    f, g = files(d, pid)
    with LOCK:
        d.mkdir(parents=True, exist_ok=True)
        try:
            old = json.loads(g.read_bytes()) if g.is_file() else None
        except ValueError:
            old = None
        same = old and old.get("L") == snap.get("L")             # 接上或断开论文库时，内容的来源变了，不算修改
        ch = diff(old, snap) if same else []
        t, und, bad, ol = datetime.datetime.now(), [], [], False

        def write(p, x):
            was = p.read_bytes() if p.is_file() else None
            if was != x:
                thesis.put(p, x)
                und.append((p, was, hashlib.md5(x).hexdigest()))
        line = (js({"t": int(t.timestamp()), "d": ch}) + "\n").encode("utf-8") if ch else b""
        if folder and b.get("outline"):
            o = folder / "研究大纲.md"
            try:
                if ch or o.is_file():
                    und += thesis.page(o, b["outline"], keep)
                    ol = True
            except (thesis.Missing, OSError) as e:
                bad.append(str(e) if isinstance(e, thesis.Missing) else "文件夹无法写入")
            try:
                r = find_readme(folder) if folder.is_dir() else None
                was = r.read_bytes() if r and r.is_file() else None
                if r and (ch or was and A.encode() in was):
                    l = [(datetime.datetime.fromtimestamp(x["t"]), y) for x in reversed(logs(d, pid)[-5:] + ([json.loads(line)] if ch else [])) for y in x["d"]][:5]
                    tail = "\n\n### 最近修改\n\n" + "\n".join("- %s　%s" % (a.strftime("%Y-%m-%d"), ACT.get(y["k"], "") + " ".join(y["w"].split())) for a, y in l) if l else ""
                    new = readme(was, str(b.get("name") or folder.name), A + "\n" + str(b.get("readme")).strip() + tail + "\n\n" + Z)
                    if new != was:
                        if was is not None:
                            thesis.stash(keep, r)
                        write(r, new)
            except (thesis.Missing, OSError) as e:
                bad.append(str(e) if isinstance(e, thesis.Missing) else "README 无法写入")
        if ch:
            had = f.read_bytes() if f.is_file() else None
            x = (had or b"")
            if x and not x.endswith(b"\n"):
                x += b"\n"
            with open(f, "ab") as h:                             # 只追加，不重写整个文件
                h.write((b"\n" if had and not had.endswith(b"\n") else b"") + line)
            und.append((f, had, hashlib.md5(x + line).hexdigest()))
        write(g, js(snap).encode("utf-8"))
    return {"n": len(ch), "bad": bad, "ol": ol}, und


def undo(und):
    with LOCK:
        for p, _, h in und:
            if not p.is_file() or hashlib.md5(p.read_bytes()).hexdigest() != h:
                raise thesis.Missing("本地文件已再次修改")
        for p, was, _ in reversed(und):
            if was is None:
                p.unlink()
            else:
                thesis.put(p, was)


def read(d, pid, skip=0, n=60):
    """从新到旧读一段。"""
    with LOCK:
        files(d, pid)
        l = logs(d, pid)
    l.reverse()
    return {"n": len(l), "l": l[skip:skip + n]}
