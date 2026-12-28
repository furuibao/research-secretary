# -*- coding: utf-8 -*-
"""多台电脑同步。放在坚果云（或别的同步盘）的一个文件夹里，每台电脑只写自己的那个文件，只读别人的。

同一个文件永远只有一台电脑在写，所以同步盘不会产生“冲突副本”。
每条记录带一个修改时间，两边都有时用较新的那条；删除也是一条记录，不会被旧数据带回来。
按天的活动记录（act/…）两边合并，不互相覆盖。“设置”（meta/cfg）各电脑自己管，不同步。
"""
import json, os, platform, re, secrets, sys, threading, time
from pathlib import Path

FOLDER = "我的科研管理系统_同步数据"
PATH = re.compile(r"[\w-]+/[\w.-]+")
LOCAL_ONLY = {"meta/cfg"}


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


def union(a, b):
    """合并同一个月的活动记录：文件按路径、提交按编号去重，两边都不丢。顺序无关，两台电脑算出来一样。"""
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
        out[day] = {"f": sorted(f.values(), key=lambda i: (-i["t"], i["p"]))[:25], "c": sorted(c.values(), key=lambda i: (-i["t"], i["h"]))[:20], "n": n}
        w = [v["w"] for v in (x, y) if v.get("w")]
        if w:
            out[day]["w"] = max(w)
    return {**a, "d": out}


class Sync:
    def __init__(self, store, data, seed, fresh):
        self.busy = threading.Lock()
        self.store, self.file, self.lost = store, data / "sync.json", data / "sync_replaced.jsonl"
        self.err, self.peers, self.sig, self.dirty, self.wrote, self.where = "", {}, {}, True, 0, None
        try:
            self.seed = json.loads(seed.read_text("utf-8"))
        except (OSError, ValueError):
            self.seed = {}
        try:
            st = json.loads(self.file.read_text("utf-8"))
        except (OSError, ValueError):
            st = {}
        host = platform.node() or "computer"
        if st.get("host") != host:                # 新电脑，或者整个文件夹从别的电脑拷来的：换一个编号
            st = {"host": host, "id": re.sub(r"[^\w-]", "", host, flags=re.A)[:20] + "-" + secrets.token_hex(3), "clock": {}, "joined": False}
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
            raise OSError("找不到同步文件夹 " + str(base))
        d = base if base.name == FOLDER else base / FOLDER
        d.mkdir(exist_ok=True)
        return d

    def tick(self):
        """看看别的电脑有没有新内容，再把自己的写出去。由后台线程每几秒调用一次。"""
        with self.busy:
            self._tick()

    def _tick(self):
        try:
            d = self.folder()
            if d != self.where:
                self.where, self.sig, self.peers, self.dirty = d, {}, {}, True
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
                self.merge(m["docs"], f.name, int(m.get("at") or 0))
                self.sig[f.name] = (s.st_mtime_ns, s.st_size)
                self.peers[f.name] = {"name": str(m.get("name") or f.stem), "os": str(m.get("os") or ""), "at": int(m.get("at") or 0)}
            if not self.st["joined"] and not bad:
                self.st["joined"] = True
                self.keep()
            if self.dirty and self.st["joined"]:
                self.publish(d / mine)
            self.err = bad
        except OSError as e:
            self.err = str(e)

    def publish(self, path):
        with self.store.lock:
            self.dirty = False
            docs = {p: {"t": t, "d": self.store.docs.get(p)} for p, t in self.clock.items() if p not in LOCAL_ONLY}
        now = int(time.time() * 1000)
        try:
            save(path, {"app": "research-secretary", "v": 1, "device": self.st["id"], "name": self.st["host"], "os": sys.platform, "at": now, "docs": docs})
        except OSError:
            self.dirty = True
            raise
        self.wrote = now

    def merge(self, docs, name, at):
        st, changed = self.store, {}
        with st.lock:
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
        return {"on": bool(self.store.cfg()["sync"]), "dir": str(self.where or ""), "name": self.st["host"], "err": self.err, "wrote": self.wrote,
                "peers": sorted(self.peers.values(), key=lambda p: -p["at"])}
