"""代码仓库：看改动、提交、拉取、推送。只在用户点按钮时才写仓库；从不强制推送，也不改历史。"""
import os
import re
import subprocess
import tempfile

HIDE = {"creationflags": 0x08000000} if os.name == "nt" else {}
BIG = 50_000_000
PRIVATE = re.compile(r"(^|/)(private|handoff)(/|$)|handoff|storyline|manuscript|\.docx?$", re.I)
KEYS = re.compile(r"(^|/)(\.env[^/]*|[^/]*(credential|secret|service.?account)[^/]*\.(json|ya?ml|txt|ini)|id_(rsa|ed25519)|[^/]+\.(pem|p12|key))$", re.I)
SECRET = re.compile(rb"ghp_\w{30}|github_pat_\w{30}|sk-[\w-]{30}|AKIA[0-9A-Z]{16}|AIza[\w-]{35}|-----BEGIN [A-Z ]*PRIVATE KEY")
WORD = {"A": "新增", "?": "新增", "D": "删除", "R": "改名", "U": "冲突"}
SAY = ((r"who you are|unable to auto-detect email|empty ident", "Git 还不知道你的名字和邮箱，先在 PyCharm 里提交一次，或在终端里设置 user.name 和 user.email"),
       (r"non-fast-forward|fetch first|\[rejected\]", "GitHub 上有这台电脑没有的提交，先点“拉取”再推送"),
       (r"not possible to fast-forward|divergent|diverging", "两边都有新提交，需要合并。请在 PyCharm 里合并，这里不替你动"),
       (r"overwritten by merge", "拉取会盖掉你还没提交的改动，先提交再拉取"),
       (r"could not read (username|password)|authentication failed|permission denied|access denied|\b403\b", "GitHub 没有放行。先在 PyCharm 里推送一次、登录 GitHub，之后这里就能用"),
       (r"exceeds github's file size limit|large files detected|pre-receive hook declined", "GitHub 拒绝了这次推送，多半是有文件超过 100 MB"),
       (r"could not resolve|failed to connect|timed? ?out|connection was reset|unable to access", "连不上 GitHub，检查一下网络或代理再试"),
       (r"index\.lock|another git process", "另一个程序正在用这个仓库，等它结束再试"),
       (r"during a merge|unmerged|unresolved conflict", "仓库里有没处理完的合并，请先在 PyCharm 里处理"),
       (r"nothing to commit|no changes added", "没有可以提交的改动"),
       (r"dubious ownership", "Git 不信任这个文件夹的归属，请先在 PyCharm 里打开并选择信任"))


class GitError(Exception):
    pass


class Repo:
    def __init__(self, exe, path):
        if not exe:
            raise GitError("这台电脑上没找到 Git")
        if not (path / ".git").exists():
            raise GitError("这个文件夹不是 Git 仓库")
        self.exe, self.path = exe, path

    def run(self, *a, write=False, inp=None, wait=40, ok=(0,)):
        env = dict(os.environ, GIT_TERMINAL_PROMPT="0", LC_ALL="C.UTF-8", LANGUAGE="en")
        if not write:
            env["GIT_OPTIONAL_LOCKS"] = "0"
        try:
            r = subprocess.run([self.exe, "--literal-pathspecs", "-c", "core.quotepath=false", "-c", "core.fsmonitor=false", "-c", "i18n.logOutputEncoding=utf-8", *a],
                               cwd=self.path, env=env, stdout=subprocess.PIPE, stderr=subprocess.PIPE, timeout=wait,
                               **({"input": inp} if inp is not None else {"stdin": subprocess.DEVNULL}), **HIDE)
        except subprocess.TimeoutExpired:
            raise GitError("等太久了，没有完成。网络慢的话过一会儿再试")
        if r.returncode not in ok:
            e = (r.stderr + b"\n" + r.stdout).decode("utf-8", "replace").strip()
            for pat, t in SAY:
                if re.search(pat, e, re.I):
                    raise GitError(t)
            raise GitError("Git 没有完成：" + clean(e)[-300:])
        return r.stdout

    def text(self, *a, **k):
        return self.run(*a, **k).decode("utf-8", "replace")

    def soft(self, *a, **k):
        try:
            return self.text(*a, **k)
        except GitError:
            return ""

    def head(self):
        return bool(self.soft("rev-parse", "--verify", "-q", "HEAD").strip())

    # ---------- 看 ----------
    def changes(self):
        raw, out = self.run("status", "--porcelain=v1", "-z", "-uall").split(b"\0"), []
        i = 0
        while i < len(raw):
            e, i = raw[i].decode("utf-8", "replace"), i + 1
            if len(e) < 4:
                continue
            xy, p, old = e[:2], e[3:], ""
            if "R" in xy or "C" in xy:
                old, i = raw[i].decode("utf-8", "replace"), i + 1
            if "R" not in xy:
                old = ""
            k = "U" if "U" in xy or xy in ("AA", "DD") else next((c for c in "?RDA" if c in xy), "M")
            out.append({"p": p, "old": old, "k": k, "x": WORD.get(k, "修改")})
        return out

    def detail(self):
        fs, n = self.changes(), {}
        total = len(fs)
        fs = sorted(fs, key=lambda f: f["p"])[:600]
        if self.head():
            for e in self.soft("diff", "--numstat", "--no-renames", "-z", "HEAD").split("\0"):
                q = e.split("\t", 2)
                if len(q) == 3:
                    n[q[2]] = (int(q[0]), int(q[1])) if q[0].isdigit() else None
        for f in fs:
            p, why = self.path / f["p"], ""
            size = p.stat().st_size if p.is_file() else 0
            if f["p"] in n:
                f["n"] = n[f["p"]]
            elif f["k"] in "?A" and size < 2_000_000 and p.is_file():
                b = p.read_bytes()
                f["n"] = None if b"\0" in b[:8000] else (b.count(b"\n") + (b[-1:] not in (b"\n", b"")), 0)
            if f["k"] != "D":
                if size > BIG:
                    why = "%d MB，太大" % (size // 1_000_000)
                elif KEYS.search(f["p"]):
                    why = "可能是密钥"
                elif PRIVATE.search(f["p"]):
                    why = "像是不公开的稿件或笔记"
                elif 0 < size < 2_000_000 and p.is_file() and SECRET.search(p.read_bytes()):
                    why = "里面有密钥"
            f["why"], f["s"] = why, size
        ab = self.soft("rev-list", "--left-right", "--count", "@{u}...HEAD").split()
        far = set(self.soft("rev-list", "-n", "300", "HEAD", "--not", "--remotes").split()) if self.head() else set()
        logs = []
        for e in self.soft("log", "-n", "60", "--pretty=format:%H%x09%h%x09%at%x09%an%x09%s").splitlines():
            h, s, t, who, m = (e.split("\t", 4) + [""] * 5)[:5]
            if t.isdigit():
                logs.append({"h": s, "t": int(t) * 1000, "who": who, "s": m, "up": h not in far})
        return {"branch": self.soft("rev-parse", "--abbrev-ref", "HEAD").strip(), "remote": web(self.soft("remote", "get-url", self.remote()).strip()) if self.remote() else "",
                "has": bool(self.remote()), "up": len(ab) == 2, "behind": int(ab[0]) if len(ab) == 2 else 0, "ahead": int(ab[1]) if len(ab) == 2 else len(far),
                "files": fs, "total": total, "log": logs}

    def remote(self):
        l = self.soft("remote").split()
        return "origin" if "origin" in l else l[0] if l else ""

    def pick(self, paths):
        """只认现在确实有改动的文件。"""
        now = {f["p"]: f for f in self.changes()}
        l = [now[p] for p in dict.fromkeys(map(str, paths or [])) if p in now]
        if not l:
            raise GitError("选中的文件已经没有改动了，刷新看看")
        return l

    def diff(self, paths, cap=60000):
        l, out = self.pick(paths), []
        each, head = max(500, cap // len(l)), self.head()
        for f in l:
            p = self.path / f["p"]
            if f["k"] == "?" or not head:
                b = p.read_bytes()[:each + 1] if p.is_file() else b""
                t = "（不是文本文件）" if b"\0" in b else "\n".join("+" + x for x in b.decode("utf-8", "replace").splitlines())
            else:
                t = self.soft("diff", "--no-color", "--no-ext-diff", "HEAD", "--", *[x for x in (f["old"], f["p"]) if x])
                t = "\n".join(x for x in t.splitlines() if not re.match(r"(diff --git|index |--- |\+\+\+ |new file|deleted file|similarity|rename )", x)) or "（不是文本文件，或者只改了文件名）"
            out.append({"p": f["p"], "x": f["x"], "t": t[:each] + ("\n…后面省略" if len(t) > each else "")})
        return out

    # ---------- 写：都由按钮触发 ----------
    def spec(self, cmd, paths):
        if sum(map(len, paths)) < 6000:
            return [*cmd, "--", *paths], None
        return [*cmd, "--pathspec-from-file=-", "--pathspec-file-nul"], "\0".join(paths).encode("utf-8")

    def commit(self, paths, msg):
        msg = str(msg or "").replace("\r\n", "\n").strip()
        if not msg:
            raise GitError("先写提交说明")
        l = self.pick(paths)
        if any(f["k"] == "U" for f in l):
            raise GitError("有冲突的文件，请先在 PyCharm 里处理")
        ps = [x for f in l for x in (f["old"], f["p"]) if x]
        new = [f["p"] for f in l if f["k"] == "?"]
        fd, tmp = tempfile.mkstemp(suffix=".txt")
        try:
            with os.fdopen(fd, "wb") as h:
                h.write(msg.encode("utf-8") + b"\n")
            try:
                if new:
                    a, i = self.spec(["add"], new)
                    self.run(*a, write=True, inp=i, wait=120)
                a, i = self.spec(["commit", "-q", "--only", "-F", tmp], ps)   # 只提交勾选的，别处暂存的不动
                self.run(*a, write=True, inp=i, wait=120)
            except GitError:
                if new:                                                         # 没提交成，新文件退回“没加入”的状态
                    a, i = self.spec(["rm", "-q", "--cached", "--ignore-unmatch"], new)
                    self.soft(*a, write=True, inp=i)
                raise
        finally:
            os.unlink(tmp)
        return self.text("rev-parse", "--short", "HEAD").strip()

    def push(self):
        r, b = self.remote(), self.soft("symbolic-ref", "--short", "-q", "HEAD").strip()
        if not r:
            raise GitError("这个仓库还没有连到 GitHub")
        if not b:
            raise GitError("现在不在任何分支上，请先在 PyCharm 里切换到一个分支")
        up = self.soft("rev-parse", "--abbrev-ref", "@{u}").strip()
        if up:
            self.run("push", "-q", write=True, wait=150)
        else:
            self.run("push", "-q", "-u", r, b, write=True, wait=150)

    def fetch(self):
        if not self.remote():
            raise GitError("这个仓库还没有连到 GitHub")
        self.run("fetch", "-q", self.remote(), write=True, wait=90)

    def pull(self):
        self.run("pull", "-q", "--ff-only", write=True, wait=150)


def clean(t):
    return re.sub(r"(https?://)[^/@\s]+@", r"\1", t)


def web(u):
    """远端地址变成能在浏览器里打开的网址，去掉里面的账号和令牌。"""
    m = re.match(r"(?:ssh://)?git@([^:/]+)[:/](.+?)(?:\.git)?/?$", u)
    if m:
        return "https://%s/%s" % m.groups()
    u = clean(u)
    return re.sub(r"(\.git)?/?$", "", u) if u.startswith("https://") else ""
