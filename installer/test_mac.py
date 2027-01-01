"""test-mac.sh 用：试系统功能，并造出一台“Windows 电脑”写好的同步文件夹。"""
import json, os, sys, threading
from pathlib import Path

sys.path.insert(0, sys.argv[1])
import ai, files, library, mac, platform, sync, track

name, num = mac.computer()
print("电脑", name, num, "git", mac.git(), "PDF", mac.pdf_apps())
assert num and mac.git() and "预览" in mac.pdf_apps()
import ssl, sqlite3, zlib
T = Path.home() / "测试 文件夹"
T.mkdir(exist_ok=True)
p = T / "要删的 文件.txt"
p.write_text("x")
r = files.trash(p, T / "备份")
assert not p.exists() and (Path.home() / ".Trash" / p.name).exists() and r.is_file()
k = ai.lock("sk-test'\"$ 1")
assert k.startswith("kc:") and ai.unlock(k) == "sk-test'\"$ 1"
mac.drop_key(k[3:])
try:
    ai.unlock(k)
    raise SystemExit("密钥没删掉")
except ai.AiError:
    pass
assert mac.script("return item 1 of argv", "中文 '\"") == "中文 '\""
d = Path.home() / "Library/CloudStorage/OneDrive-个人"
d.mkdir(parents=True, exist_ok=True)
assert any(x["name"] == "OneDrive（个人）" for x in sync.clouds()), sync.clouds()
print("系统功能正常")

C = Path.home() / "sync"
C.mkdir(exist_ok=True)
W = T / "win"
W.mkdir(exist_ok=True)


class Store:
    lock = threading.RLock()
    docs = {"meta/cfg": {"sync": str(C), "name": "我的科研系统", "root": "D:\\research", "tour": {"off": True}}, "papers/p1": {"name": "来自 Windows 的论文", "order": 1},
            "tasks/t1": {"text": "来自 Windows 的任务", "done": False}}

    def cfg(self):
        return self.docs["meta/cfg"]


(W / "seed").write_text("{}")
mac.ON, platform.node, sync.sys = False, lambda: "WINPC", type("S", (), {"platform": "win32"})
s = sync.Sync(Store(), W, W / "seed", False, track)
s.tick(True)
assert not s.err, s.err
# 这台 Mac：只选好了同步文件夹
D = mac.SUPPORT / "ResearchSecretary" / "data"
D.mkdir(parents=True, exist_ok=True)
(D / "secretary.json").write_text(json.dumps({"meta/cfg": {"sync": str(C)}}), "utf-8")
