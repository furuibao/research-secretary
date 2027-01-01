# -*- coding: utf-8 -*-
"""接入不同的 AI。三种方式：
  账号登录  用电脑上官方的命令行工具（Claude Code、Codex），费用算在自己的订阅里
  密钥      任何提供 OpenAI 兼容接口或 Anthropic 接口的服务
  本机模型  Ollama、LM Studio 等，不联网
连接存在 data/ai.json。密钥用系统自带的加密保存（Windows 是 DPAPI，Mac 是钥匙串），只有本机的这个账号能解开；不进同步、备份和日志，也不会发给网页。
"""
import base64, datetime, ipaddress, json, os, queue, re, secrets, threading, time, urllib.error, urllib.parse, urllib.request
from pathlib import Path

import mac

WIN = os.name == "nt"
# 编号: (名称, 分组, 接口类型, 地址, 优先选的模型, 获取密钥的页面)
VENDORS = {
    "claude": ("Claude Code", "login", "claude", "", "", "https://claude.com/claude-code"),
    "codex": ("ChatGPT（Codex）", "login", "codex", "", "", "https://developers.openai.com/codex/cli"),
    "deepseek": ("DeepSeek", "key", "openai", "https://api.deepseek.com", "deepseek-flash", "https://platform.deepseek.com/api_keys"),
    "qwen": ("通义千问", "key", "openai", "https://dashscope.aliyuncs.com/compatible-mode/v1", "qwen-plus", "https://bailian.console.aliyun.com/"),
    "glm": ("智谱 GLM", "key", "openai", "https://open.bigmodel.cn/api/paas/v4", "glm-5.4", "https://open.bigmodel.cn/"),
    "kimi": ("Kimi", "key", "openai", "https://api.moonshot.cn/v1", "kimi-k3.1-pro", "https://platform.kimi.com/"),
    "doubao": ("豆包", "key", "openai", "https://ark.cn-beijing.volces.com/api/v3", "doubao-seed-2-2-turbo-261215", "https://console.volcengine.com/ark"),
    "openai": ("OpenAI", "key", "openai", "https://api.openai.com/v1", "", "https://platform.openai.com/api-keys"),
    "gemini": ("Gemini", "key", "openai", "https://generativelanguage.googleapis.com/v1beta/openai", "gemini-3.8-flash", "https://aistudio.google.com/apikey"),
    "anthropic": ("Claude API", "key", "anthropic", "https://api.anthropic.com/v1", "claude-opus-5-6", "https://platform.claude.com/"),
    "ollama": ("Ollama", "local", "openai", "http://127.0.0.1:11434/v1", "", "https://ollama.com/download"),
    "lmstudio": ("LM Studio", "local", "openai", "http://127.0.0.1:1234/v1", "", "https://lmstudio.ai/"),
    "other": ("其他", "key", "openai", "", "", ""),
}
USES = ("chat", "write", "sort")                      # 问答；简报、日志和报告；提炼与拆解
SRC = {"rec": ("search_records", "read_upload"), "file": ("find_files", "read_file"), "lit": ("search_papers", "read_paper"),
       "note": ("search_notes", "read_note", "search_thesis", "read_thesis")}
NOT_CHAT = re.compile(r"embed|tts|whisper|dall-e|rerank|moderation|speech|asr|realtime|transcri|image-gen|gpt-image|imagen|veo|sora|wanx|cogview|cogvideo|seedream|seedance|[-_](image|audio)\b", re.I)
SYSTEM = "You are a careful research assistant for a researcher. Follow the instructions in the message. Reply in Simplified Chinese."


class AiError(Exception):
    def __init__(self, msg, code="ai"):
        super().__init__(msg)
        self.code = code


# ---------- 密钥 ----------
def _dpapi(b, lock):
    import ctypes
    from ctypes import wintypes as w

    class Blob(ctypes.Structure):
        _fields_ = [("n", w.DWORD), ("p", ctypes.POINTER(ctypes.c_char))]
    buf = ctypes.create_string_buffer(b, len(b))
    src, out = Blob(len(b), ctypes.cast(buf, ctypes.POINTER(ctypes.c_char))), Blob()
    f = getattr(ctypes.WinDLL("crypt32"), "CryptProtectData" if lock else "CryptUnprotectData")
    if not f(ctypes.byref(src), None, None, None, None, 1, ctypes.byref(out)):      # 1：不弹窗口
        raise OSError("系统加密失败")
    r = ctypes.string_at(out.p, out.n)
    free = ctypes.WinDLL("kernel32").LocalFree
    free.argtypes = [ctypes.c_void_p]
    free(ctypes.cast(out.p, ctypes.c_void_p))
    return r


def lock(key):
    if not key:
        return ""
    if mac.ON:
        return "kc:" + mac.put_key(key)
    return "dp:" + base64.b64encode(_dpapi(key.encode(), True)).decode() if WIN else "b:" + base64.b64encode(key.encode()).decode()


def unlock(s):
    if not s:
        return ""
    k, _, v = s.partition(":")
    try:
        if k == "kc":
            return mac.get_key(v)
        b = base64.b64decode(v)
        return (_dpapi(b, False) if k == "dp" else b).decode()
    except (OSError, ValueError, AttributeError):
        raise AiError("密钥无法读取，请重新填写", "key")


# ---------- 连接 ----------
class Box:
    def __init__(self, path):
        self.file, self.count, self.lock = path, path.with_name("ai_usage.json"), threading.RLock()

    def load(self):
        try:
            d = json.loads(self.file.read_text("utf-8"))
        except (OSError, ValueError):
            d = {}
        d = d if isinstance(d, dict) else {}
        return {"list": d.get("list") or [], "on": d.get("on") or "", "use": d.get("use") or {}, "src": {k: (d.get("src") or {}).get(k, True) for k in SRC}, "init": bool(d.get("init"))}

    def _save(self, path, d):
        path.parent.mkdir(parents=True, exist_ok=True)
        tmp = path.with_name(path.name + ".tmp")
        tmp.write_text("", "utf-8")
        if not WIN:
            os.chmod(tmp, 0o600)
        tmp.write_text(json.dumps(d, ensure_ascii=False, indent=1), "utf-8")
        os.replace(tmp, path)

    def save(self, d):
        with self.lock:
            was = {c.get("key") for c in self.load()["list"]} if mac.ON else set()
            self._save(self.file, d)
            for k in was - {c.get("key") for c in d["list"]}:      # 不再用的密钥从钥匙串里删掉
                if str(k).startswith("kc:"):
                    mac.drop_key(k[3:])

    def public(self):
        """给网页看的，不含密钥。"""
        d = self.load()
        d["list"] = [{**{k: c.get(k) or "" for k in ("id", "v", "kind", "name", "url", "model")}, "models": c.get("models") or [], "key": bool(c.get("key"))} for c in d["list"]]
        d["vendors"] = [{"v": v, "name": x[0], "group": x[1], "kind": x[2], "url": x[3], "page": x[5]} for v, x in VENDORS.items()]
        d["usage"] = self.usage()
        return d

    def pick(self, use="chat", conn="", model=""):
        d = self.load()
        u = d["use"].get(use) or {}
        by = {c["id"]: c for c in d["list"]}
        c = by.get(conn) or by.get(u.get("c")) or by.get(d["on"]) or (d["list"][0] if d["list"] else None)
        if not c:
            raise AiError("未连接 AI", "missing")
        return c, model or (u.get("m") if u.get("c") == c["id"] and not conn else "") or c.get("model") or ""

    def put(self, b):
        """新增或修改一个连接。没有重新填密钥就用原来的；换了地址必须重填，免得把密钥发到别处。"""
        v = b.get("v") if b.get("v") in VENDORS else "other"
        name, _, kind, url, _, _ = VENDORS[v]
        kind = b["kind"] if v == "other" and b.get("kind") in ("openai", "anthropic") else kind
        with self.lock:
            d = self.load()
            old = next((c for c in d["list"] if c["id"] == b.get("id")), None)
            c = dict(old or {"id": secrets.token_hex(4)})
            c.update(v=v, kind=kind, name=str(b.get("name") or c.get("name") or name)[:30], model=str(b.get("model") or "")[:120])
            if kind in ("openai", "anthropic"):
                c["url"] = clean_url(b.get("url") or url)
                if b.get("key"):
                    c["key"] = lock(str(b["key"]).strip())
                elif old and old.get("url") != c["url"]:
                    c["key"] = ""
                c["models"] = [str(m)[:120] for m in b.get("models") or c.get("models") or []][:400]
            d["list"] = [c if x["id"] == c["id"] else x for x in d["list"]] if old else d["list"] + [c]
            d["on"] = d["on"] if any(x["id"] == d["on"] for x in d["list"]) else c["id"]
            d["init"] = True
            self.save(d)
            return c["id"]

    def change(self, b):
        op = b.get("op")
        with self.lock:
            d = self.load()
            ids = {c["id"] for c in d["list"]}
            if op == "del":
                d["list"] = [c for c in d["list"] if c["id"] != b.get("id")]
                d["use"] = {k: u for k, u in d["use"].items() if u.get("c") != b.get("id")}
                if d["on"] == b.get("id"):
                    d["on"] = d["list"][0]["id"] if d["list"] else ""
            elif op == "on" and b.get("id") in ids:
                d["on"] = b["id"]
            elif op == "model" and b.get("id") in ids:
                for c in d["list"]:
                    if c["id"] == b["id"]:
                        c["model"] = str(b.get("model") or "")[:120]
            elif op == "use" and b.get("use") in USES:
                d["use"].pop(b["use"], None)
                if b.get("c") in ids:
                    d["use"][b["use"]] = {"c": b["c"], "m": str(b.get("m") or "")[:120]}
            elif op == "src" and b.get("k") in SRC:
                d["src"][b["k"]] = bool(b.get("v"))
            else:
                raise AiError("没有这个操作")
            d["init"] = True
            self.save(d)

    def first(self, tools):
        """第一次用，电脑上又已经登录了官方工具：直接接上，不用再设置。"""
        d = self.load()
        if d["init"] or d["list"]:
            return
        for v in ("claude", "codex"):
            if tools.get(v) == "ok":
                self.put({"v": v})
                return

    # 用量：{日期: {连接: [次数, 输入, 输出]}}
    def usage(self):
        try:
            d = json.loads(self.count.read_text("utf-8"))
            return d if isinstance(d, dict) else {}
        except (OSError, ValueError):
            return {}

    def add(self, cid, i, o):
        with self.lock:
            d, t = self.usage(), datetime.date.today().isoformat()
            x = d.setdefault(t, {}).setdefault(cid, [0, 0, 0])
            d[t][cid] = [x[0] + 1, x[1] + int(i or 0), x[2] + int(o or 0)]
            try:
                self._save(self.count, dict(sorted(d.items())[-400:]))
            except OSError:
                pass


# ---------- 网络 ----------
def is_local(host):
    if host == "localhost":
        return True
    try:
        a = ipaddress.ip_address(host)
        return a.is_loopback or a.is_private
    except ValueError:
        return False


def clean_url(u):
    u = re.sub(r"/(chat/completions|messages|models|responses)/?$", "", str(u or "").strip().rstrip("/"))
    if u and "://" not in u:
        u = ("http://" if is_local(u.split("/")[0].split(":")[0]) else "https://") + u
    p = urllib.parse.urlsplit(u)
    if p.scheme not in ("http", "https") or not p.hostname or p.username or p.query or p.fragment:
        raise AiError("接口地址无效", "url")
    if p.scheme == "http" and not is_local(p.hostname):
        raise AiError("接口地址需以 https 开头", "url")
    return u


class _Stay(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *a):                   # 不跟着跳转，免得密钥被带到别的网站
        return None


def call(c, key, path, body=None, timeout=60):
    host = urllib.parse.urlsplit(c["url"]).hostname
    h = {"Content-Type": "application/json", "User-Agent": "research-secretary"}
    if c["kind"] == "anthropic":
        h["anthropic-version"] = "2026-10-21" if host == "api.anthropic.com" else "2023-06-01"
        if key:
            h["x-api-key"] = key
    elif key:
        h["Authorization"] = "Bearer " + key
    op = urllib.request.build_opener(_Stay, *([urllib.request.ProxyHandler({})] if is_local(host) else []))
    try:
        req = urllib.request.Request(c["url"] + path, None if body is None else json.dumps(body, ensure_ascii=False).encode("utf-8"), h)
        return op.open(req, timeout=timeout)
    except urllib.error.HTTPError as e:
        try:
            t = e.read(20000).decode("utf-8", "replace")
        except OSError:
            t = ""
        raise http_error(e.code, t, key)
    except ValueError:                                # 密钥里混进了中文或换行
        raise AiError("密钥含有无效字符，请重新复制", "key")
    except OSError as e:
        r = str(getattr(e, "reason", e))
        if is_local(host):
            raise AiError("本机模型服务未启动", "net")
        raise AiError("连接超时" if "timed out" in r else "网络连接失败，请检查网络或接口地址", "net")


def http_error(code, text, key=""):
    try:
        j = json.loads(text)
        j = j[0] if isinstance(j, list) and j else j
        m = j.get("error", j) if isinstance(j, dict) else text
        m = (m.get("message") or m.get("msg") or json.dumps(m, ensure_ascii=False)) if isinstance(m, dict) else str(m)
    except ValueError:
        m = "" if "<html" in text.lower() else text
    m = re.sub(r"\s+", " ", m).strip()[:300]
    if key:
        m = m.replace(key, "***")
    m = re.sub(r"\b(sk|ak|key)-[\w*.\-]{6,}", "***", m)
    low = m.lower()
    if code == 402 or re.search(r"insufficient|balance|quota|billing|credit|余额|欠费", low):
        e = AiError("账户余额或额度不足", "credits")
    elif code in (401, 403) or "api key" in low and "invalid" in low:
        e = AiError("密钥无效，或没有使用该模型的权限", "key")
    elif code == 429:
        e = AiError("请求过于频繁，请稍后重试", "limit")
    elif code == 404:
        e = AiError("接口地址或模型不存在", "model")
    elif code in (413,) or re.search(r"context.{0,20}(length|window)|too long|maximum.{0,20}tokens", low):
        e = AiError("内容超出该模型的长度上限", "long")
    elif code >= 500:
        e = AiError("服务商暂时不可用（%d）" % code, "busy")
    else:
        e = AiError(m or "请求失败（%d）" % code)
    e.status, e.raw = code, low
    return e


def models(c, key):
    with call(c, key, "/models" + ("?limit=1000" if c["kind"] == "anthropic" else ""), timeout=25) as r:
        try:
            d = json.loads(r.read(5_000_000))
        except ValueError:
            raise AiError("接口地址不正确", "url")
    l = d.get("data") if isinstance(d, dict) else d
    ids = [str(x.get("id") or "") if isinstance(x, dict) else str(x) for x in l or []] if isinstance(l or [], list) else []
    return sorted({re.sub(r"^models/", "", i) for i in ids if i and not NOT_CHAT.search(i)})


def connect(box, b):
    """新增连接时点“连接”：核对密钥，读出模型列表。地址少写了 /v1 时自动补上。"""
    v = b.get("v") if b.get("v") in VENDORS else "other"
    x = VENDORS[v]
    c = {"kind": b["kind"] if v == "other" and b.get("kind") in ("openai", "anthropic") else x[2], "url": clean_url(b.get("url") or x[3])}
    key = str(b.get("key") or "").strip()
    if not key and b.get("id"):
        old = next((o for o in box.load()["list"] if o["id"] == b["id"]), None)
        key = unlock(old.get("key")) if old and old.get("url") == c["url"] else ""
    if not key and x[1] == "key" and not is_local(urllib.parse.urlsplit(c["url"]).hostname):
        raise AiError("请输入密钥", "key")
    tries, err = [c["url"]] + ([c["url"] + "/v1"] if not re.search(r"/v\d", c["url"]) else []), None
    for u in tries:
        c["url"] = u
        try:
            l = models(c, key)
            return {"url": u, "models": l, "model": x[4] if x[4] in l else "" if v == "other" else l[0] if l else x[4]}
        except AiError as e:
            if e.code not in ("model", "url"):
                raise
            err = err or e
    if v == "other" and err.code == "url":
        raise err
    return {"url": tries[0], "models": [], "model": x[4]}      # 有的服务不提供模型列表，自己填模型名称


# ---------- 对话 ----------
def sse(r, q):
    try:
        for raw in r:
            s = raw.decode("utf-8", "replace").strip()
            if s.startswith("data:"):
                s = s[5:].strip()
                if s and s != "[DONE]":
                    try:
                        q.put(json.loads(s))
                    except ValueError:
                        pass
        q.put(None)
    except Exception as e:                            # 连接中断，或用户点了“停止”
        q.put(e)


def stream(c, key, path, body, end):
    """逐条产出服务商发来的事件；没有新内容时产出 None，好让外面能随时停下来。"""
    box = queue.Queue()

    def go():
        try:
            box.put(call(c, key, path, body, timeout=300))
        except Exception as e:
            box.put(e)
    threading.Thread(target=go, daemon=True).start()
    r = None
    try:
        while r is None:
            try:
                r = box.get(timeout=2)
            except queue.Empty:
                if time.monotonic() > end:
                    raise AiError("响应超时", "timeout")
                yield None
        if isinstance(r, Exception):
            raise r
        q = queue.Queue()
        threading.Thread(target=sse, args=(r, q), daemon=True).start()
        while True:
            if time.monotonic() > end:
                raise AiError("响应超时", "timeout")
            try:
                m = q.get(timeout=2)
            except queue.Empty:
                yield None
                continue
            if m is None:
                return
            if isinstance(m, Exception):
                raise AiError("连接中断，请重试", "net")
            if isinstance(m, dict):
                if m.get("error"):
                    raise http_error(400, json.dumps(m, ensure_ascii=False), key)
                yield m
    finally:
        if r is not None and not isinstance(r, Exception):
            threading.Thread(target=r.close, daemon=True).start()


def visible(t):
    """有的本机模型把思考过程写在 <think> 里，不显示。"""
    t = re.sub(r"<think>[\s\S]*?</think>\s*", "", t)
    return t.split("<think>")[0]


def loosen(body, e, on):
    """服务商不认某个参数时去掉它再试一次。返回去掉了什么。"""
    if getattr(e, "status", 0) not in (400, 404, 422, 500, 501):
        return ""
    raw = e.raw
    if "stream_options" in body and "stream_options" in raw:
        return body.pop("stream_options") and "stream_options"
    for k in ("reasoning_effort", "output_config"):
        if k in body and ("effort" in raw or "reasoning" in raw or k in raw):
            body.pop(k)
            return k
    if on("web") and re.search(r"web_search", raw):
        body["tools"] = [t for t in body["tools"] if t.get("name") != "web_search"] or None
        if not body["tools"]:
            body.pop("tools")
        return "web"
    if "max_tokens" in raw and body.get("max_tokens", 0) > 8192:
        body["max_tokens"] = 8192
        return "max_tokens"
    if body.get("tools") and re.search(r"tool|function", raw):
        body.pop("tools")
        return "tools"
    return ""


def ask(c, model, key, prompt, pics, tools, run, effort="", web=False, timeout=600):
    """tools 是 [{name, description, inputSchema}]，run(名称, 参数) 返回文字。
    产出和 server.py 里 Claude Code 一样的格式：model、step、text、done、error；另有 tok=[输入, 输出]。"""
    if not model:
        yield {"error": "请先在“设置”中选择模型", "code": "model"}
        return
    end, a, web = time.monotonic() + timeout, c["kind"] == "anthropic", web and "api.anthropic.com" in c["url"]
    if a:
        parts = [{"type": "text", "text": prompt}]
        for n, mt, b in pics:
            parts += [{"type": "text", "text": "图：" + n}, {"type": "image", "source": {"type": "base64", "media_type": mt, "data": b}}]
        body = {"model": model, "max_tokens": 32000, "stream": True, "system": SYSTEM, "messages": [{"role": "user", "content": parts}]}
        tl = [{"name": t["name"], "description": t["description"], "input_schema": t["inputSchema"]} for t in tools] + ([{"type": "web_search_20260318", "name": "web_search", "max_uses": 6}] if web else [])
        if effort:
            body["output_config"] = {"effort": effort}
    else:
        parts = prompt
        if pics:
            parts = [{"type": "text", "text": prompt}]
            for n, mt, b in pics:
                parts += [{"type": "text", "text": "图：" + n}, {"type": "image_url", "image_url": {"url": "data:%s;base64,%s" % (mt, b)}}]
        body = {"model": model, "stream": True, "stream_options": {"include_usage": True}, "messages": [{"role": "system", "content": SYSTEM}, {"role": "user", "content": parts}]}
        tl = [{"type": "function", "function": {"name": t["name"], "description": t["description"], "parameters": t["inputSchema"]}} for t in tools]
        if effort:
            body["reasoning_effort"] = effort
    if tl:
        body["tools"] = tl
    msgs, tok, names, pre = body["messages"], [0, 0], {t["name"] for t in tools}, ""
    yield {"model": model}
    try:
        for turn in range(14):
            if turn == 12 and body.get("tools"):      # 查得够多了，直接回答
                msgs.append({"role": "user", "content": "资料已经够了，不要再查，直接回答。"}) if not a else msgs[-1]["content"].append({"type": "text", "text": "资料已经够了，不要再查，直接回答。"})
            text, use, box = "", [0, 0], {}
            while True:
                try:
                    if a:
                        blocks, stop = {}, ""
                        for m in stream(c, key, "/messages", body, end):
                            if m is None:
                                yield None
                                continue
                            t = m.get("type")
                            if t == "message_start":
                                u = (m.get("message") or {}).get("usage") or {}
                                use[0] = sum(int(u.get(k) or 0) for k in ("input_tokens", "cache_read_input_tokens", "cache_creation_input_tokens"))
                            elif t == "content_block_start":
                                b = dict(m.get("content_block") or {})
                                blocks[m["index"]] = b
                                if b.get("type") == "server_tool_use":
                                    yield {"step": "WebSearch", "arg": ""}
                            elif t == "content_block_delta":
                                b, d = blocks.setdefault(m["index"], {"type": "text", "text": ""}), m.get("delta") or {}
                                k = d.get("type")
                                if k == "text_delta":
                                    b["text"] = b.get("text", "") + d["text"]
                                    text += d["text"]
                                    yield {"text": visible(pre + text)}
                                elif k == "input_json_delta":
                                    b["_j"] = b.get("_j", "") + d["partial_json"]
                                elif k == "thinking_delta":
                                    b["thinking"] = b.get("thinking", "") + d["thinking"]
                                elif k == "signature_delta":
                                    b["signature"] = d["signature"]
                                elif k == "citations_delta":
                                    b.setdefault("citations", None)
                                    b["citations"] = (b["citations"] or []) + [d["citation"]]
                            elif t == "message_delta":
                                stop = (m.get("delta") or {}).get("stop_reason") or stop
                                use[1] = int((m.get("usage") or {}).get("output_tokens") or use[1])
                    else:
                        say, stop = {"role": "assistant", "content": ""}, ""
                        for m in stream(c, key, "/chat/completions", body, end):
                            if m is None:
                                yield None
                                continue
                            u = m.get("usage") or {}
                            if u:
                                use = [int(u.get("prompt_tokens") or 0), int(u.get("completion_tokens") or 0)]
                            ch = (m.get("choices") or [{}])[0] or {}
                            d = ch.get("delta") or {}
                            stop = ch.get("finish_reason") or stop
                            if d.get("reasoning_content"):      # DeepSeek 等要求原样传回去
                                say["reasoning_content"] = say.get("reasoning_content", "") + d["reasoning_content"]
                            if isinstance(d.get("content"), str) and d["content"]:
                                text += d["content"]
                                yield {"text": visible(pre + text)}
                            for x in d.get("tool_calls") or []:
                                i = x.get("index")
                                if i is None:                    # 有的服务不给序号，用编号区分
                                    i = next((k for k, y in box.items() if y["id"] == x.get("id")), len(box)) if x.get("id") else max(len(box) - 1, 0)
                                y = box.setdefault(i, {"id": "", "type": "function", "function": {"name": "", "arguments": ""}})
                                f = x.get("function") or {}
                                y["id"] = x.get("id") or y["id"]
                                y["function"]["name"] = y["function"]["name"] or f.get("name") or ""
                                y["function"]["arguments"] += f.get("arguments") or ""
                                if x.get("extra_content"):       # Gemini 的签名，必须原样传回去
                                    y["extra_content"] = x["extra_content"]
                    break
                except AiError as e:
                    if text or box or not loosen(body, e, lambda k: web):
                        raise AiError("该模型不支持图片，请更换模型", "ai") if pics and re.search(r"image|vision|multimodal", getattr(e, "raw", "")) else e
            tok = [tok[0] + use[0], tok[1] + use[1]]
            if a:
                out = []
                for b in (blocks[i] for i in sorted(blocks)):
                    j = b.pop("_j", None)
                    if j is not None:
                        try:
                            b["input"] = json.loads(j or "{}")
                        except ValueError:
                            b["input"] = {}
                    if b.get("type") != "text" or b.get("text"):
                        out.append(b)
                if stop == "refusal":
                    raise AiError("模型拒绝回答该问题")
                calls = [(b["id"], b["name"], b.get("input") or {}) for b in out if b.get("type") == "tool_use"] if stop == "tool_use" else []
                if stop == "pause_turn":
                    msgs.append({"role": "assistant", "content": out})
                    pre += text
                    continue
            else:
                calls = []
                for y in (box[i] for i in sorted(box)):
                    y["id"] = y["id"] or "call_" + secrets.token_hex(6)
                    try:
                        v = json.loads(y["function"]["arguments"] or "{}")
                    except ValueError:
                        v = None
                        y["function"]["arguments"] = "{}"
                    calls.append((y["id"], y["function"]["name"], v))
            if not calls or turn >= 12:
                t = visible(pre + text).strip()
                if not t:
                    raise AiError("内容超出长度上限，未生成回答" if stop in ("length", "max_tokens") else "模型没有返回内容")
                yield {"tok": tok}
                tok = None
                yield {"done": t}
                return
            res = []
            for i, n, v in calls:
                v = v if isinstance(v, dict) else None
                yield {"step": n, "arg": str(next((v[k] for k in ("query", "path", "key", "id", "kind") if v and v.get(k)), ""))[:200]}
                try:
                    r = "参数格式不对，请重新调用" if v is None else run(n, v) if n in names else "没有这个工具"
                except Exception as e:
                    r = "出错：%s" % e
                res.append((i, str(r)[:24000]))
            if a:
                msgs += [{"role": "assistant", "content": out}, {"role": "user", "content": [{"type": "tool_result", "tool_use_id": i, "content": r or "（空）"} for i, r in res]}]
            else:
                msgs += [{**say, "content": text, "tool_calls": [box[i] for i in sorted(box)]}] + [{"role": "tool", "tool_call_id": i, "content": r or "（空）"} for i, r in res]
    except AiError as e:
        yield {"error": str(e), "code": e.code}
    finally:
        if tok and any(tok):                          # 中途停下的也算用量
            c["_tok"] = tok
