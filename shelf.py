# -*- coding: utf-8 -*-
"""论文库的结构：文件夹、章节文件名、小节层级。

thesis.py 只改一行一行的内容，这里管整座库：章节改名或换次序时，文件夹、笔记名、双链、
数字引用、节号和图号一起改；导入别的库时补齐标准结构；没有库时新建一座。
都是先在内存里算完，再把要改的原文存一份，最后才写；写到一半失败就全部退回，写完也能撤销。"""
import datetime, hashlib, json, os, re, shutil, zipfile
from pathlib import Path

import thesis
from library import Missing

DIRS = ["1_框架", "2_章节", "3_资料/文献", "4_计划", "5_收集箱", "6_存档", "7_系统/模板", "7_系统/附件"]
GONE = "6_存档/已删除章节"
BOARD = "7_系统/看板.js"
SNAP = "7_系统/数字快照.json"
TPL = Path(__file__).resolve().parent / "论文库模板"
OLD = re.compile(r"^(6_存档/|7_系统/|1_框架/(决策记录|旧内容去向|论文目录)\.md$)")      # 历史记录里的章节号不改
NO = re.compile(r"^第(\d+)章\s*(.*)$")
bad = lambda s: re.sub(r'[\\/:*?"<>|#^\[\]]+', " ", thesis.one(s)).strip(" .")[:60]
md5 = lambda b: hashlib.md5(b).hexdigest()


def page(kind, c, no):
    return "---\ntype: %s\nchapter: %d\n---\n# 第 %d 章 %s\n\n```dataviewjs\nawait dv.view(\"7_系统/看板\", {看: \"%s\", 章: %d})\n```\n" % (kind, c, no, kind, "图" if kind == "图表" else kind, c)


class Shelf:
    """整座库在内存里的样子。t 是全文，mv 是要搬的文件（旧位置 → 新位置）。"""

    def __init__(self, base):
        self.base = Path(base).resolve()
        if not self.base.is_dir():
            raise Missing("未找到学位论文库：%s" % base)
        self.was, self.t, self.mv, self.all = {}, {}, {}, set()
        for top, dirs, names in os.walk(self.base):
            dirs[:] = [d for d in dirs if d not in (".git", ".trash", "plugins")]
            for n in names:
                p = Path(top) / n
                r = p.relative_to(self.base).as_posix()
                self.all.add(r)
                if n.lower().endswith(".md") or r in (SNAP, BOARD) or re.fullmatch(r"\.obsidian/(bookmarks|workspace)\.json", r):
                    b = p.read_bytes()
                    try:
                        self.was[r], self.t[r] = b, b.decode("utf-8").replace("\r\n", "\n")
                    except UnicodeDecodeError:
                        pass

    def chapters(self):
        """{章的编号: 章节笔记的位置}"""
        o = {}
        for r, s in self.t.items():
            if r.startswith("2_章节/") and r.endswith(".md"):
                fm = thesis.front(s)[0]
                if fm.get("type") == "章" and re.fullmatch(r"\d{1,3}", fm.get("chapter", "")):
                    o.setdefault(int(fm["chapter"]), r)
        return o

    # ---------- 章节的文件夹和文件名 ----------
    def arrange(self, chs, add=()):
        """add 是这次新增的章，缺的图表页、数字页一起建；删过又恢复的，从存档里拿回来。chs 是现在的各章，按次序：[{c, n}]。文件夹名、笔记名和软件里的章名保持一致；不在里面的章收进存档。"""
        cur, want, nos, stems, moves, gone, back = self.chapters(), {}, {}, {}, {}, set(), []
        for i, x in enumerate([x for x in chs if x.get("c")]):
            want[int(x["c"])] = (i + 1, bad(x["n"]) or "未命名")
        for c, r in cur.items():
            if not c:
                continue
            d, stem = r.split("/")[:-1], Path(r).stem
            own = len(d) > 1                                        # 章节笔记有自己的文件夹
            m = NO.match(stem)
            if c in want:
                new, no = "第%d章 %s" % want[c], want[c][0]
                if m and int(m[1]) != no:
                    nos[int(m[1])] = no
                to, pre = "2_章节/" + new, "第%d章 " % no
            else:
                if m:
                    gone.add(int(m[1]))
                new, to, pre = "旧" + stem, GONE + "/" + Path(r).parent.name if own else GONE, None
            for f in [x for x in self.all if own and x.startswith("/".join(d) + "/")] or [r]:
                sub = f[len("/".join(d)) + 1:]
                name = sub.split("/")[-1]
                if f == r:
                    sub = new + ".md"
                elif name.endswith(".md") and "/" not in sub and NO.match(name):
                    sub = (pre + NO.match(name)[2]) if pre else "旧" + name
                moves[f] = to + "/" + sub
        for c in add:
            if c not in want or c not in cur:
                continue
            (no, name), have = want[c], None
            for f in sorted(self.all):
                m = re.fullmatch(re.escape(GONE) + r"/([^/]+)/旧第(\d+)章 " + re.escape(name) + r"\.md", f)
                if m:
                    have = f
            for kind in ("图表", "数字"):
                f = "2_章节/第%d章 %s/第%d章 %s.md" % (no, name, no, kind)
                old = have and next((x for x in self.all if re.fullmatch(re.escape(Path(have).parent.as_posix()) + r"/旧第\d+章 %s\.md" % kind, x)), None)
                if old:
                    moves[old] = f
                    self.t[old] = re.sub(r"(?m)^chapter:.*$", "chapter: %d" % c, self.t[old], count=1)
                elif not any(b == f for b in moves.values()) and f not in self.all:
                    self.t[f] = page(kind, c, no)
            if have:
                back.append((c, have, int(re.match(r"旧第(\d+)章", Path(have).stem)[1]), no))
                for x in [x for x in self.all if x.startswith(Path(have).parent.as_posix() + "/旧第") and x != have and x not in moves]:
                    moves[x] = "2_章节/第%d章 %s/" % (no, name) + "第%d章 " % no + re.sub(r"^旧第\d+章 ", "", x.split("/")[-1])
                    self.t[x] = re.sub(r"(?m)^chapter:.*$", "chapter: %d" % c, self.t[x], count=1)
        moves = {a: b for a, b in moves.items() if a != b}
        if not moves:
            return self.split(chs, want, {})
        rest = {x.lower() for x in self.all if x not in moves}
        if len({b.lower() for b in moves.values()}) != len(moves) or any(b.lower() in rest for b in moves.values()):
            raise Missing("论文库中有重名的笔记，章节文件夹未改名")
        for a, b in moves.items():
            if a.endswith(".md"):
                stems[Path(a).stem], stems[a[:-3]] = Path(b).stem, b[:-3]
        for c, h, _, no in back:
            stems[Path(h).stem] = stems[h[:-3]] = "第%d章 %s" % want[c]
        self.links(stems, nos, gone, {a: b for _, _, a, b in back}, {cur[c] for c in add if c in cur})
        for c, h, _, _ in back:
            self.t[cur[c]] = self.t[cur[c]].rstrip() + "\n\n删除前的笔记见 [[%s]]。\n" % Path(h).stem
        for a, b in moves.items():
            self.mv[a] = b
        # 记着路径的几个文件
        ds = sorted({(a, b) for a, b in moves.items()}, key=lambda x: -len(x[0]))
        for r in (".obsidian/bookmarks.json", ".obsidian/workspace.json"):
            if r in self.t:
                try:
                    o = json.loads(self.t[r])
                except ValueError:
                    continue
                mp = dict(ds)
                def go(x):
                    return {mp.get(k, k): go(v) for k, v in x.items()} if isinstance(x, dict) else [go(v) for v in x] if isinstance(x, list) else mp.get(x, x) if isinstance(x, str) else x
                if go(o) != o:
                    self.t[r] = json.dumps(go(o), ensure_ascii=False, indent=2)
        if SNAP in self.t:
            try:
                o = json.loads(self.t[SNAP])
                n = {(stems.get(k.split("#")[0], k.split("#")[0]) + "#" + k.split("#", 1)[1] if "#" in k else k): v for k, v in o.items()}
                if n != o:
                    self.t[SNAP] = json.dumps(n, ensure_ascii=False, indent=1)
            except (ValueError, AttributeError):
                pass
        self.split(chs, want, {c: self.mv.get(r, r) for c, r in cur.items()})

    def split(self, chs, want, cur):
        """论文框架“各章分工”那张表：行的次序跟着章走，新增的章补一行，删掉的章去掉一行。"""
        f = "1_框架/论文框架.md"
        if f not in self.t:
            return
        cur = cur or self.chapters()
        L = thesis.Lib()
        b = next((b for b in L.blocks(self.t[f], {}) if b.get("fix")), None)
        if not b:
            return
        lines = self.t[f].split("\n")
        rows, at = lines[b["i"] + 2:b["j"]], {Path(r).stem: c for c, r in cur.items()}
        of = lambda x: at.get(re.match(r"\[\[([^\]|\\#]+)", thesis.cells(x)[0])[1].split("/")[-1], "")
        have, o = {of(x): x for x in rows}, []
        for c, (no, name) in want.items():
            if c in have:
                o.append(re.sub(r"(\\\|)\d+(?=\]\])", lambda m: m[1] + str(no), have[c], count=1))
            elif c in cur:
                o.append("| [[%s\\|%d]] | %s |%s" % (Path(cur[c]).stem, no, name.replace("|", "\\|"), "  |" * (len(b["head"]) - 2)))
        o += [x for x in rows if of(x) == 0 or of(x) == ""and Path(re.match(r"\[\[([^\]|\\#]+)", thesis.cells(x)[0])[1]).stem.startswith("前置")]
        if o != rows:
            lines[b["i"] + 2:b["j"]] = o
            self.t[f] = "\n".join(lines)

    def links(self, stems, nos, gone, again, fresh):
        """双链换成新笔记名；章号变了的，现行笔记里的“第 N 章”“图 N-1”“N.1 节”一起换。"""
        n = lambda x: str(nos.get(int(x), x))
        g = lambda x: "已删除的" if int(x) in gone else ""
        nos = {**{k: k for k in gone}, **nos} if gone else nos
        own = {Path(r).parent.as_posix(): int(NO.match(Path(r).stem)[1]) for r in self.chapters().values() if NO.match(Path(r).stem)}

        def words(s, here):
            s = re.sub(r"已删除的(第 ?|[图表] ?)(\d+)(?=( ?章)|-\d)", lambda m: "\ue002" + m[1] + str(again[int(m[2])]) + "\ue003" if int(m[2]) in again and (m[3] is not None) == m[1].startswith("第") else m[0], s)
            s = re.sub(r"(?<![旧原的\ue002])(第 ?)(\d+)(?= ?章)", lambda m: g(m[2]) + m[1] + n(m[2]), s)
            s = re.sub(r"(第 ?)(\d+)([–-])(\d+)(?= ?章)", lambda m: m[0] if n(m[2]) == m[2] and n(m[4]) == m[4] else m[1] + n(m[2]) + m[3] + n(m[4]), s)
            s = re.sub(r"(?<![的\ue002])(附?[图表] ?)(\d+)(?=-\d)", lambda m: g(m[2]) + m[1] + n(m[2]), s)
            s = re.sub(r"(?<![\d.\-–v/])(\d+)(?=\.\d+\.\d+(?![\d.]))", lambda m: n(m[1]), s)
            s = re.sub(r"(?<![\d.\-–v/])(\d+)(?=\.\d+ ?节)", lambda m: n(m[1]), s)
            if here is not None:                                  # 本章自己的节号：登记行、标题、表格第一列、加粗
                s = re.sub(r"(?m)^(#{2,6}[ \t]+|\|[ \t]*|[ \t]*[-*][ \t]+\(sec::[ \t]*)(%d)(?=\.\d+[\s.)|])" % here, lambda m: m[1] + n(m[2]), s)
                s = re.sub(r"(\*\*)(%d)(?=\.\d+[\s.])" % here, lambda m: m[1] + n(m[2]), s)
            return re.sub("[\ue002\ue003]", "", s)
        dead = {d for d, x in own.items() if x in gone}
        for r in list(self.t):
            if not r.endswith(".md"):
                continue
            hist, here, out, at = bool(OLD.match(r)) or r in fresh or Path(r).parent.as_posix() in dead, own.get(Path(r).parent.as_posix()), [], 0
            s = self.t[r]
            fm = re.match(r"---\n.*?\n---\s*\n", s, re.S)
            at = fm.end() if fm else 0
            out.append(s[:at])
            body = s[at:]
            marks, k = {}, [0]

            def link(m):
                name, tail = m[2], m[3]
                if not hist and nos and tail:
                    tail = words("\n" + tail[1:], None)[1:]
                    tail = m[3][0] + re.sub(r"^(\d+)(?=\.\d)", lambda x: n(x[1]) if stems.get(name.split("/")[-1]) else x[0], tail)
                k[0] += 1
                key = "\ue000%d\ue001" % k[0]
                al = m[4] or ""
                if al and not hist and name in stems and NO.match(name) and NO.match(stems[name]) and re.search(r"\|%s$" % NO.match(name)[1], al):
                    al = al[:al.index("|") + 1] + NO.match(stems[name])[1]
                marks[key] = m[1] + stems.get(name, name) + tail + al
                return key
            body = re.sub(r"(\[\[)([^\]|#\\\n]+)((?:#[^\]|\\\n]*)?)(\\?\|\d+(?=\]\]))?", link, body)
            if (nos or again) and not hist:
                body = words(body, here)
            self.t[r] = "".join(out) + re.sub(r"\ue000\d+\ue001", lambda m: marks[m[0]], body)

    # ---------- 三级小节 ----------
    def levels(self):
        """正文里用表格或一句话写的“3.2.1 名称”，改成登记行下面的三级小节；要点表并到对应的小节。原文一个字不少。"""
        for r in self.chapters().values():
            self.t[r] = self.level(self.t[r])

    @staticmethod
    def level(s):
        lines, sec, code = s.split("\n"), {}, False
        for i, x in enumerate(lines):
            code ^= x.startswith("```")
            m = None if code else thesis.SEC.match(x)
            if m:
                sec[m[2].strip()] = i
        add, text, drop = {}, {}, set()
        # 内容里写着“3.3.1 甲；3.3.2 乙；…”
        for no, i in sec.items():
            t = (thesis.SEC.match(lines[i])[8] or "").strip()
            l = [x.strip() for x in re.split("[；;]", t.rstrip("。"))]
            g = [re.fullmatch(re.escape(no) + r"\.(\d+)[ 　]+(.+)", x) for x in l]
            if len(l) > 1 and all(g) and not any(k.startswith(no + ".") for k in sec):
                add[no], text[no] = [(x[2], "") for x in g], ""
        i, under = 0, ""
        while i < len(lines):
            h = re.match(r"#{2,6} (\S+)", lines[i])
            under = h[1] if h else under
            if lines[i].startswith("|") and i + 1 < len(lines) and re.match(r"^\|[\s:|-]+\|\s*$", lines[i + 1]):
                j = i + 2
                while j < len(lines) and lines[j].startswith("|"):
                    j += 1
                cells = [[c.strip().replace("\\|", "|") for c in re.split(r"(?<!\\)\|", x.strip().strip("|"))] for x in lines[i:j] if not re.match(r"^\|[\s:|-]+\|\s*$", x)]
                head, body = cells[0], cells[1:]
                one = lambda c: "。".join(([c[1].rstrip("。")] if len(c) > 1 and c[1] not in ("", "—") else []) + ["%s：%s" % (h, v.rstrip("。")) for h, v in zip(head[2:], c[2:]) if v not in ("", "—")])
                g3 = [re.fullmatch(r"(\d+\.\d+)\.(\d+)[ 　]+(.+)", c[0]) for c in body]
                plain = lambda c: not any("(" + k + "::" in y for y in c for k in ("sec", "state"))
                see = lambda no: re.search(r"见下表。?$", (thesis.SEC.match(lines[sec[no]])[8] or "")) if no in sec else None
                if body and head[0] == "小节" and not any(re.match(r"\d", c[0]) for c in body) and see(under):       # 没写编号的，照次序编
                    for k, c in enumerate(body):
                        c[0] = "%s.%d %s" % (under, k + 1, c[0])
                    g3 = [re.fullmatch(r"(\d+\.\d+)\.(\d+)[ 　]+(.+)", c[0]) for c in body]
                if body and all(g3) and len({x[1] for x in g3}) == 1 and g3[0][1] in sec and g3[0][1] not in add and not any(k.startswith(g3[0][1] + ".") for k in sec) and all(map(plain, body)):
                    no = g3[0][1]
                    add[no] = [(x[3], one(c)) for x, c in zip(g3, body)]
                    if see(no):
                        text[no] = re.sub(r"(，|。|^)([一二三四五六七八九十]+个小节，)?见下表。?$", "", thesis.SEC.match(lines[sec[no]])[8]).strip()
                    drop.update(range(i, j))
                elif body and all(re.fullmatch(r"\d+\.\d+", c[0]) and c[0] in sec for c in body) and all(map(plain, body)) and not any((thesis.SEC.match(lines[sec[c[0]]])[8] or "").strip() for c in body):
                    for c in body:
                        text[c[0]] = one(c)
                    drop.update(range(i, j))
                i = j
            else:
                i += 1
        if not add and not text:
            return s
        for no, i in sec.items():
            if no not in add and no not in text:
                continue
            m = thesis.SEC.match(lines[i])
            t = text.get(no, (m[8] or "").strip())
            out = [m[1] + m[2] + m[3] + m[4] + m[5] + m[6] + m[7] + (" — " + t if t else "")]
            out += ["    - (sec:: %s.%d) %s (state:: %s)%s" % (no, k + 1, a.replace("—", "－"), m[6].strip(), " — " + b if b else "") for k, (a, b) in enumerate(add.get(no, []))]
            lines[i] = "\n".join(out)
        keep = [None if i in drop else x for i, x in enumerate(lines)]
        # 表格搬空以后只剩标题的那一段，标题也去掉
        for i, x in enumerate(keep):
            if x and re.match(r"#{2,6} ", x):
                j = i + 1
                while j < len(keep) and (keep[j] is None or not keep[j].strip()):
                    j += 1
                if any(k in drop for k in range(i, j)) and (j == len(keep) or re.match(r"#{1,%d} " % len(x.split(" ")[0]), keep[j])):
                    keep[i] = None
        return re.sub(r"\n{3,}", "\n\n", "\n".join(x for x in keep if x is not None))

    # ---------- 标准结构里缺的部分 ----------
    def fill(self, chs, q="", name=""):
        """补上缺的文件夹、页面和看板；已经有的页面不动。"""
        names = {Path(r).name for r in self.all if not r.startswith("6_存档/")}
        rows = [x for x in chs if x.get("c")]
        for p in sorted(TPL.rglob("*")):
            r = p.relative_to(TPL).as_posix()
            if r.startswith("obsidian/"):
                r = "." + r
            if not p.is_file() or r in self.all or (self.base / r).exists() or r.endswith(".md") and p.name in names:
                continue
            s = p.read_text("utf-8").replace("{{名称}}", name or "学位论文").replace("{{总问题}}", q or "待补充")
            if "{{" in s:
                f = lambda i, x: "[[第%d章 %s\\|%d]]" % (i + 1, bad(x["n"]), i + 1)
                s = s.replace("{{分工}}", "\n".join("| %s | %s |  |" % (f(i, x), x["n"].replace("|", "\\|")) for i, x in enumerate(rows)))
                s = s.replace("{{衔接}}", "\n".join("- **第 %d 章 → 第 %d 章**：待补充" % (i + 1, i + 2) for i in range(len(rows) - 1)))
                s = s.replace("{{流程}}", "\n".join(['  A%d["第 %d 章<br/>%s"]' % (i + 1, i + 1, bad(x["n"]).replace('"', "")) for i, x in enumerate(rows)] + ["  A%d --> A%d" % (i + 1, i + 2) for i in range(len(rows) - 1)]))
            self.t[r] = s
            self.all.add(r)
        b = (TPL / BOARD).read_text("utf-8")
        if self.t.get(BOARD) != b and (BOARD not in self.was or self.t[BOARD].startswith("// 博士论文库的全部看板")):
            self.t[BOARD] = b
        have, top = self.chapters(), {x.split("/")[1] for x in self.all if x.startswith("2_章节/")}
        for i, x in enumerate(rows + [{"c": 0, "n": "前置与附录"}]):
            c = int(x["c"])
            if c in have:
                continue
            stem = "第%d章 %s" % (i + 1, bad(x["n"])) if c else "前置与附录"
            if stem in top:
                continue
            l, k, j = [], 0, 0
            for y in x.get("s") or []:
                sub = y.get("sub") and k
                k, j = (k, j + 1) if sub else (k + 1, 0)
                t = thesis.one(y.get("x")).replace("\n", " ")
                l.append("%s- (sec:: %d.%d%s) %s (state:: %s)%s" % ("    " if sub else "", i + 1 if c else 0, k, ".%d" % j if sub else "", thesis.one(y["n"]).replace("—", "－"), thesis.STATE[int(y.get("st") or 0)], " — " + t if t else ""))
            h = "第 %d 章 %s" % (i + 1, x["n"]) if c else "前置与附录"
            r = "2_章节/%s/%s.md" % (stem, stem)
            self.t[r] = "---\ntype: 章\nchapter: %d\ntitle: %s\nstage: 未开始\npages: \ndue: \n---\n# %s\n\n> [!abstract] 定位\n> %s\n\n## 本章小节\n\n```dataviewjs\nawait dv.view(\"7_系统/看板\", {看: \"小节\", 章: %d})\n```\n\n%s\n" % (c, thesis.yaml(x["n"]), h, thesis.one(x.get("q")) or "待补充", c, "\n".join(l))
            self.all.add(r)
            if c:
                for kind in ("图表", "数字"):
                    r = "2_章节/%s/第%d章 %s.md" % (stem, i + 1, kind)
                    self.t[r] = page(kind, c, i + 1)
                    self.all.add(r)

    # ---------- 写 ----------
    def news(self):
        """要写的：{新位置: 内容}；没变的不写，换行符照原样。"""
        o = {}
        for r, s in self.t.items():
            b = s.encode("utf-8")
            w = self.was.get(r)
            if w is not None and w.count(b"\r\n") > w.count(b"\n") / 2:
                b = b.replace(b"\n", b"\r\n")
            if w is None or w.replace(b"\r\n", b"\n") != s.encode("utf-8"):
                o[self.mv.get(r, r)] = b
        return o

    def commit(self, keep):
        """返回撤销用的记号；没有改动时是 None。"""
        new, B = self.news(), self.base
        if not new and not self.mv:
            return None
        back = {v: k for k, v in self.mv.items()}
        for r, w in self.was.items():                              # 算的这段时间里别处改过，就不写
            if (self.mv.get(r, r) in new or r in self.mv) and (B / r).read_bytes() != w:
                raise Missing("论文库内容已更新，请重试")
        keep.mkdir(parents=True, exist_ok=True)
        z = keep / ("整理_%s.zip" % datetime.datetime.now().strftime("%Y-%m-%d_%H%M%S_%f"))
        with zipfile.ZipFile(z, "w", zipfile.ZIP_DEFLATED) as f:
            for r in sorted({back.get(x, x) for x in new} | set(self.mv)):
                if (B / r).is_file():
                    f.write(B / r, r)
            f.writestr("移动.json", json.dumps(self.mv, ensure_ascii=False))
        und = {"base": B, "mv": [], "w": [], "d": [], "zip": str(z)}
        try:
            for d in DIRS if (B / "7_系统").is_dir() or any(x.startswith("7_系统/") for x in new) else []:
                self.mk(B / d, und)
            self.move(list(self.mv.items()), und)
            for r, b in new.items():
                p = B / r
                was = p.read_bytes() if p.exists() else None
                self.mk(p.parent, und)
                thesis.put(p, b)
                und["w"].append((p, was, md5(b)))
        except BaseException as e:
            undo(und, force=True)
            if isinstance(e, OSError):
                raise Missing("论文库中的文件正在被其他程序使用，未作修改，请关闭后重试")
            raise
        return und

    def mk(self, d, und):
        l = []
        while not d.is_dir():
            l.append(d)
            d = d.parent
        for x in reversed(l):
            x.mkdir()
            und["d"].append(x)

    def move(self, l, und):
        """互换名字的两章也能搬：先都搬到临时名，再搬到位。"""
        B, tmp = self.base, []
        for k, (a, b) in enumerate(l):
            t = B / a
            t = t.with_name("~搬动%d_%s" % (k, t.name))
            os.replace(B / a, t)
            und["mv"].append((B / a, t))
            tmp.append((t, B / b))
        for t, b in tmp:
            self.mk(b.parent, und)
            os.replace(t, b)
            und["mv"].append((t, b))
        for a, _ in l:
            sweep((B / a).parent, und)


def sweep(d, und=None):
    """搬空的文件夹去掉，里面还有东西的不动。"""
    while d.name and not re.match(r"\d_", d.name):
        try:
            d.rmdir()
        except OSError:
            return
        d = d.parent


def undo(und, force=False):
    if not force:
        for p, _, h in und["w"]:
            if not p.is_file() or md5(p.read_bytes()) != h and p.name not in ("workspace.json", "论文目录.md"):
                raise Missing("“%s”已再次修改，论文库未撤销" % p.stem)
        for _, b in und["mv"][len(und["mv"]) // 2:]:
            if not b.is_file():
                raise Missing("“%s”已移动，论文库未撤销" % b.stem)
    for p, was, _ in reversed(und["w"]):
        p.unlink() if was is None else thesis.put(p, was)
    for a, b in reversed(und["mv"]):
        a.parent.mkdir(parents=True, exist_ok=True)
        os.replace(b, a)
    for d in reversed(und["d"]):
        sweep(d) if not re.match(r"\d_", d.name) else [d.rmdir()] if not any(d.iterdir()) else None
    for _, b in und["mv"]:
        if b.parent.is_dir():
            sweep(b.parent)


def need(base, chs):
    """和标准结构差多少：要改名的文件、三级小节、缺的页面。只看不写。"""
    s = Shelf(base)
    s.arrange(chs)
    a = len(s.mv)
    t = dict(s.t)
    s.levels()
    b = [r for r in sorted(s.t) if s.t[r] != t.get(r)]
    k = set(s.t)
    s.fill(chs)
    return {"mv": [[x, y] for x, y in sorted(s.mv.items())][:40], "nmv": a, "lv": [Path(x).stem for x in b], "add": sorted(x for x in set(s.t) - k if x.endswith((".md", ".js"))), "bd": s.t.get(BOARD) != t.get(BOARD) and BOARD in t}


def apply(base, chs, keep, q="", name=""):
    s = Shelf(base)
    s.arrange(chs)
    s.levels()
    s.fill(chs, q, name)
    return s.commit(keep)


def rename(base, chs, keep, new=()):
    s = Shelf(base)
    s.arrange(chs, [int(c) for c in new])
    return s.commit(keep)


def create(parent, name, chs, keep, q=""):
    """新建一座库。只在空文件夹里建。"""
    parent = Path(parent)
    if not parent.is_dir():
        raise Missing("文件夹不存在")
    d = parent / (bad(name or "") or "学位论文库") if any(parent.iterdir()) else parent
    if d.exists() and any(d.iterdir()):
        raise Missing("“%s”已存在，请选择其他位置" % d.name)
    made = not d.exists()
    d.mkdir(exist_ok=True)
    try:
        s = Shelf(d)
        s.fill(chs, q, name)
        s.commit(keep)
    except BaseException:
        if made:
            shutil.rmtree(d, ignore_errors=True)
        raise
    return str(d)
