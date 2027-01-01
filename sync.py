# -*- coding: utf-8 -*-
"""多台电脑同步。放在同步盘（坚果云、OneDrive、iCloud 云盘等）的一个文件夹里，每台电脑只写自己的那个文件，只读别人的。

同一个文件永远只有一台电脑在写，所以同步盘不会产生“冲突副本”。
每条记录带一个修改时间，两边都有时用较新的那条；删除也是一条记录，不会被旧数据带回来。
按天的活动记录（act/…）两边合并，不互相覆盖。“设置”（meta/cfg）各电脑自己管，不同步；
只有一台还没有记录的新电脑第一次加入时，带上名称、主题、目标这些和文件夹位置无关的设置。
对话里的附件放在同步文件夹的“附件”里，缺哪个补哪个。论文内容的修改记录随各自的文件一起走（见 track.py）。
"""
import json, os, platform, re, secrets, shutil, sys, threading, time
from pathlib import Path

import mac

FOLDER = "科研管理系统_同步数据"
PATH = re.compile(r"[\w-]+/[\w.-]+")
LOCAL_ONLY = {"meta/cfg"}
EVERY = 60_000           # 连续修改时最多一分钟写出一次，省同步盘的流量；关窗口时一定写出
PREFS = ("name", "theme", "eye", "topic", "target", "remind", "auto", "ob", "tauto", "skip", "diary", "tour", "dtx", "dtp")
FILE = re.compile(r"[0-9a-f]{16}\.[a-z0-9]{1,8}")


def clouds():
    """电脑上已有的同步盘，给“设置”里直接点选。别的电脑已经在用的排前面。"""
    h, out = Path.home(), []
    l = [("坚果云", h / "Nutstore/1/我的坚果云"), ("坚果云", h / "Nutstore Files/我的坚果云"), ("iCloud 云盘", h / "Library/Mobile Documents/com~apple~CloudDocs"), ("iCloud 云盘", h / "iCloudDrive"),
         *(("OneDrive", Path(os.environ[k])) for k in ("OneDrive", "OneDriveConsumer", "OneDriveCommercial") if os.environ.get(k)), ("Dropbox", h / "Dropbox")]
    try:                                         # Mac 上的同步盘大多在这里，文件夹名如 OneDrive-个人
        for p in sorted((h / "Library/CloudStorage").iterdir()):
            n, _, who = p.name.partition("-")
            g = [x for x in (p / "我的云端硬盘", p / "My Drive") if n == "GoogleDrive" and x.is_dir()]
            l.append(({"GoogleDrive": "Google Drive"}.get(n, n) + ("（%s）" % who if who else ""), g[0] if g else p))
    except OSError:
        pass
    seen = set()
    for n, p in l:
        try:
            k = os.path.normcase(os.path.realpath(p))
            if k not in seen and p.is_dir():
                seen.add(k)
                out.append({"name": n, "path": str(p), "has": (p / FOLDER).is_dir()})
        except OSError:
            continue
    return sorted(out, key=lambda x: not x["has"])


def text(d):
    return json.dumps(d, ensure_ascii=False, sort_keys=True)


def save(path, obj):
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name(path.name + ".tmp")
    with tmp.open("w", encoding="utf-8") as h:
        json.dump(obj, h, ensure_ascii=False)
        h.flush()
        os.fsync(h.fileno())
    for i in range(10):                          # 同步软件可能正占着文件
        try:
            return os.replace(tmp, path)
        except PermissionError:
            if i == 9:
                raise
            time.sleep(0.1)


RANK = {"写作": 0, "代码": 1, "笔记": 2}       # 一天的文件太多时先留哪些，和 web/app.js 的 FK 一致


def edits(x, y):
    """同一天的“正文改动段落”。一边包含另一边就用多的那边，否则合在一起，最多 20 段。"""
    if x["p"] != y["p"]:
        return max(x, y, key=text)
    a, b = set(x["x"]), set(y["x"])
    if a == b:
        return max(x, y, key=text)
    if a > b or b > a:
        return x if a > b else y
    return {"p": x["p"], "x": sorted(a | b)[:20]}


def union(a, b):
    """合并同一个月的活动记录：文件按路径、提交按编号去重，两边都不丢。顺序无关，两台电脑算出来一样。
    每天最多留几条和 web/app.js 的 doScan 一致，少了会把扫描到的记录截掉。"""
    out, da, db = {}, a.get("d") or {}, b.get("d") or {}
    for day in sorted(set(da) | set(db)):
        x, y = da.get(day) or {}, db.get(day) or {}
        f, c, n = {}, {}, {}
        for v in (x, y):
            for i in v.get("f") or []:
                if i["p"] not in f or (i["t"], text(i)) > (f[i["p"]]["t"], text(f[i["p"]])):
                    f[i["p"]] = i
            for i in v.get("c") or []:
                if i["h"] not in c or text(i) > text(c[i["h"]]):
                    c[i["h"]] = i
            for k, m in (v.get("n") or {}).items():
                n[k] = max(n.get(k, 0), m)
        keep = sorted(f.values(), key=lambda i: (RANK.get(i.get("k"), 3), -i["t"], i["p"]))[:60]
        out[day] = {"f": sorted(keep, key=lambda i: (-i["t"], i["p"])), "c": sorted(c.values(), key=lambda i: (-i["t"], i["h"]))[:20], "n": n}
        for k in sorted((set(x) | set(y)) - {"f", "c", "n"}):      # w 是正文词数，e 是正文改动；以后新增的内容也不丢
            v = [i[k] for i in (x, y) if i.get(k)]
            if v:
                out[day][k] = v[0] if len(v) < 2 else max(v) if k == "w" else edits(*v) if k == "e" else max(v, key=text)
    return {**a, "d": out}


class Sync:
    def __init__(self, store, data, seed, fresh, track=None):
        self.busy = threading.Lock()
        self.track, self.hist, self.up = track, data / "修改记录", data / "files"
        self.store, self.file, self.lost = store, data / "sync.json", data / "sync_replaced.jsonl"
        self.err, self.peers, self.sig, self.dirty, self.wrote, self.where = "", {}, {}, True, 0, None
        self.seen, self.again = None, 0
        try:
            self.seed = json.loads(seed.read_text("utf-8"))
        except (OSError, ValueError):
            self.seed = {}
        try:
            st = json.loads(self.file.read_text("utf-8"))
        except (OSError, ValueError):
            st = {}
        host, num = mac.computer() if mac.ON else (platform.node() or "computer", "")
        if st.get("num") != num if num else st.get("host") != host:                # 新电脑，或者整个文件夹从别的电脑拷来的：换一个编号
            st = {"host": host, "id": re.sub(r"[^\w-]", "", host, flags=re.A)[:20] + "-" + secrets.token_hex(3), "clock": {}, "joined": False, **({"num": num} if num else {})}
        st["host"] = host
        self.st, self.clock = st, st["clock"]
        if fresh:                                 # 数据是从备份找回来的，时间不可信，让别的电脑上较新的记录优先
            self.clock.clear()
            st["joined"] = False
        self.baseline(3)
        self.keep()

    def baseline(self, mine):
        """给没有时间的记录定一个最早的时间：和出厂内容一样的是 1，自己改过的大一点。"""
        docs = self.store.docs
        for p, d in docs.items():
            if p not in self.clock:
                self.clock[p] = 1 if self.seed.get(p) == d else mine
        for p in self.seed:
            if p not in docs and p not in self.clock:
                self.clock[p] = mine

    def keep(self):
        save(self.file, self.st)

    def touch(self, path):
        self.clock[path] = max(int(time.time() * 1000), self.clock.get(path, 0) + 1)
        self.keep()
        self.dirty = True

    def folder(self):
        base = self.store.cfg()["sync"]
        if not base:
            return None
        base = Path(base)
        if not base.is_dir():
            raise OSError("未找到同步文件夹 " + str(base))
        d = base if base.name == FOLDER else base / FOLDER
        d.mkdir(exist_ok=True)
        return d

    def tick(self, last=False):
        """看看别的电脑有没有新内容，再把自己的写出去。由后台线程每几秒调用一次。"""
        with self.busy:
            self._tick(last)

    def _tick(self, last):
        try:
            d = self.folder()
            if d != self.where:
                self.where, self.sig, self.peers, self.dirty, self.wrote = d, {}, {}, True, 0
                self.seen = None
            if d is None:
                self.err = ""
                return
            mine, bad = self.st["id"] + ".json", ""
            for f in sorted(d.glob("*.json")):
                if f.name == mine:
                    continue
                s = f.stat()
                if self.sig.get(f.name) == (s.st_mtime_ns, s.st_size):
                    continue
                try:
                    m = json.loads(f.read_text("utf-8"))
                    if m.get("app") != "research-secretary" or not isinstance(m.get("docs"), dict):
                        raise ValueError("不是同步文件")
                except (ValueError, AttributeError):      # 可能还没传完，下次再读
                    bad = "有一个文件还没传完：" + f.name
                    continue
                if m.get("device") == self.st["id"]:      # 自己文件的副本
                    self.sig[f.name] = (s.st_mtime_ns, s.st_size)
                    continue
                if self.track and isinstance(m.get("track"), dict) and re.fullmatch(r"[\w-]+", str(m.get("device") or "")):
                    self.track.take(self.hist, m["device"], m["track"])
                self.merge(m["docs"], f.name, int(m.get("at") or 0), m.get("prefs"))
                self.sig[f.name] = (s.st_mtime_ns, s.st_size)
                self.peers[f.name] = {"name": str(m.get("name") or f.stem), "os": str(m.get("os") or ""), "at": int(m.get("at") or 0)}
            if not self.st["joined"] and not bad:
                self.st["joined"] = True
                self.keep()
            self.attach(d / "附件")
            if self.dirty and self.st["joined"] and (last or not 0 <= time.time() * 1000 - self.wrote < EVERY):
                self.publish(d / mine)
            self.err = bad
        except OSError as e:
            self.err = str(e)

    def attach(self, d):
        """对话用到的附件：本机有、那边没有的放过去；那边有、本机没有的拿过来。名字是随机编号，内容不会变。"""
        if self.seen is self.store.docs and time.monotonic() < self.again:
            return
        docs = self.store.docs
        miss = False
        for i in set(FILE.findall(json.dumps([v for k, v in docs.items() if k.startswith("chats/")]))):
            for n in (i, i + ".txt"):
                a, b = self.up / n, d / n
                if a.is_file() == b.is_file():
                    miss = miss or n == i and not a.is_file()
                    continue
                x, y = (a, b) if a.is_file() else (b, a)
                y.parent.mkdir(parents=True, exist_ok=True)
                t = y.with_name(y.name + ".tmp")
                shutil.copyfile(x, t)
                os.replace(t, y)
        self.seen, self.again = docs, time.monotonic() + (30 if miss else 600)      # 附件可能比记录晚到，过一会儿再看

    def publish(self, path):
        with self.store.lock:
            self.dirty = False
            docs = {p: {"t": t, "d": self.store.docs.get(p)} for p, t in self.clock.items() if p not in LOCAL_ONLY}
            cfg = self.store.docs.get("meta/cfg") or {}
        more = {"prefs": {k: cfg[k] for k in PREFS if k in cfg}}
        now = int(time.time() * 1000)
        try:
            if self.track:
                more["track"] = self.track.give(self.hist)
            save(path, {"app": "research-secretary", "v": 1, "device": self.st["id"], "name": self.st["host"], "os": sys.platform, "at": now, "docs": docs, **more})
        except OSError:
            self.dirty = True
            raise
        self.wrote = now

    def merge(self, docs, name, at, prefs=None):
        st, changed = self.store, {}
        with st.lock:
            if isinstance(prefs, dict) and not any(not p.startswith("meta/") for p in st.docs):
                old = st.docs.get("meta/cfg") or {}
                new = {**old, **{k: v for k, v in prefs.items() if k in PREFS}}
                if new != old:
                    changed["meta/cfg"] = new
            if not self.st["joined"]:             # 第一次加入：以同步文件夹里已有的为准，本机独有的保留
                self.clock.clear()
                self.st["joined"] = True
            seen = (self.st.setdefault("seen", {})).get(name, 0)
            for p, r in docs.items():
                if p in LOCAL_ONLY or not PATH.fullmatch(p) or not isinstance(r, dict):
                    continue
                t, d, t0, old = r.get("t"), r.get("d"), self.clock.get(p, 0), st.docs.get(p)
                if not isinstance(t, (int, float)) or not (d is None or isinstance(d, dict)):
                    continue
                if p.startswith("act/") and d and old:
                    try:
                        new = union(old, d)
                    except (KeyError, TypeError, AttributeError):
                        continue
                    self.clock[p] = max(t, t0)
                    if text(new) != text(old):
                        changed[p] = new
                elif t > t0 or (t == t0 and text(d) > text(old)):
                    self.clock[p] = t
                    if text(d) != text(old):
                        changed[p] = d
                        if old is not None and (t0 > seen or t0 <= 3) and self.seed.get(p) != old:      # 两边都改过：留一份底
                            with self.lost.open("a", encoding="utf-8") as h:
                                h.write(json.dumps({"at": time.strftime("%Y-%m-%d %H:%M:%S"), "from": name, "path": p, "old": old, "new": d}, ensure_ascii=False) + "\n")
            self.baseline(2)                          # 只有本机有的
            self.st["seen"][name] = max(seen, at)
            if changed:
                st.apply(changed)
                self.dirty = True
            self.keep()

    def status(self):
        on = bool(self.store.cfg()["sync"])
        return {"on": on, "clouds": [] if on else clouds(), "dir": str(self.where or ""), "name": self.st["host"], "err": self.err, "wrote": self.wrote,
                "peers": sorted(self.peers.values(), key=lambda p: -p["at"])}
