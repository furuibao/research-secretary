"""在应用里预览、修改本地文件。只有点了“保存”“新增”“重命名”“移到回收站”才会写硬盘，改之前先留一份。"""
import codecs
import datetime
import difflib
import hashlib
import io
import os
import posixpath
import re
import shutil
import sys
import xml.etree.ElementTree as ET
import zipfile
from pathlib import Path

import mac

WIN = sys.platform == "win32"
TEXT = set("md markdown txt log tex bib ris cls sty bst py pyw pyi js mjs cjs ts jsx tsx json geojson r rmd qmd m jl c h cpp hpp cc cs java go rs rb php pl lua sh bash zsh bat cmd ps1 sql "
           "yaml yml toml ini cfg conf env properties xml html htm css scss svg csv tsv dat asc prj cpg gitignore gitattributes editorconfig makefile dockerfile nsi vbs vb f f90 for pro".split())
IMG = {"png": "image/png", "jpg": "image/jpeg", "jpeg": "image/jpeg", "jfif": "image/jpeg", "webp": "image/webp", "gif": "image/gif", "bmp": "image/bmp", "svg": "image/svg+xml", "ico": "image/x-icon", "avif": "image/avif"}
TIFF = ("tif", "tiff")
EDIT_MAX = 5_000_000
NB_MAX = 60_000_000
RAW_MAX = 300_000_000


class FileError(Exception):
    def __init__(self, m, code="file"):
        super().__init__(m)
        self.code = code


def ext(name):
    return name.rsplit(".", 1)[-1].lower() if "." in name else ""


def sig(b):
    return hashlib.sha1(b).hexdigest()


def need(p):
    if not p.is_file():
        raise FileError("文件已移动或重命名", "ENOENT")
    return p


def load(p):
    try:
        return p.read_bytes()
    except PermissionError:
        raise FileError("“%s”正被其他软件占用，请关闭后重试" % p.name)
    except OSError:
        raise FileError("“%s”读取失败，如在同步盘中，请先启动同步软件" % p.name)


# ---------- 文字：认编码和换行，存回去时保持原样 ----------
BOMS = [(codecs.BOM_UTF8, "utf-8-sig"), (codecs.BOM_UTF16_LE, "utf-16-le"), (codecs.BOM_UTF16_BE, "utf-16-be")]


def decode(b, cut=False):
    """返回 (文字, 编码)；不是文字就返回 (None, "")。cut 表示只读了开头，最后一个字可能不完整。"""
    for bom, enc in BOMS:
        if b.startswith(bom):
            body = b[len(bom):]
            if enc.startswith("utf-16") and cut:
                body = body[:len(body) // 2 * 2]
            try:
                return codecs.getincrementaldecoder("utf-8" if enc == "utf-8-sig" else enc)().decode(body, not cut), enc
            except UnicodeDecodeError:
                return None, ""
    if b"\0" in b[:65536]:
        return None, ""
    for enc in ("utf-8", "gb18030"):
        try:
            return codecs.getincrementaldecoder(enc)().decode(b, not cut), enc
        except UnicodeDecodeError:
            pass
    return None, ""


def encode(t, enc):
    if enc not in ("utf-8", "utf-8-sig", "utf-16-le", "utf-16-be", "gb18030"):
        raise FileError("不支持的文字编码")
    bom = next((b for b, e in BOMS if e == enc), b"")
    try:
        return bom + t.encode("utf-8" if enc == "utf-8-sig" else enc)
    except UnicodeEncodeError:
        raise FileError("内容含有无法保存的字符")


NL = re.compile("\r\n|\r|\n")
flat = lambda s: NL.sub("\n", s)


def same_nl(old, new):
    """new 只有 \\n；没改过的行沿用 old 原来的换行，其余用 old 里最多的那种。"""
    ends = NL.findall(old)
    if not ends:
        return new.replace("\n", os.linesep) if not old else new
    top = max(set(ends), key=ends.count)
    if len(set(ends)) == 1:
        return new.replace("\n", top)
    a, b = NL.split(old), new.split("\n")
    end = [top] * len(b)
    for i, j, n in difflib.SequenceMatcher(None, a, b, autojunk=False).get_matching_blocks() if len(a) * len(b) < 4_000_000 else []:
        for k in range(n):
            if i + k < len(ends):
                end[j + k] = ends[i + k]
    return "".join(x + (end[i] if i < len(b) - 1 else "") for i, x in enumerate(b))


# ---------- 读 ----------
def view(p, sheet=0):
    need(p)
    st, x = p.stat(), ext(p.name) or p.name.lower()
    o = {"name": p.name, "abs": str(p), "ext": x, "s": st.st_size, "t": round(st.st_mtime * 1000), "kind": "other"}
    if x in TIFF or x in IMG and x != "svg":
        return dict(o, kind="tiff" if x in TIFF else "img") if st.st_size <= RAW_MAX else o
    if x in ("pdf", "docx", "docm", "dotx"):
        return dict(o, kind="pdf" if x == "pdf" else "docx") if st.st_size <= RAW_MAX else o
    try:
        if x in ("xlsx", "xlsm"):
            return dict(o, kind="sheet", **xlsx(p, sheet))
        if x in ("pptx", "ppsx", "potx"):
            return dict(o, kind="slides", **pptx(p))
    except FileError:
        raise
    except (OSError, zipfile.BadZipFile, KeyError, ValueError, ET.ParseError, IndexError):
        return dict(o, bad=True)                      # 加密、损坏或同步盘上的占位文件
    top = NB_MAX if x == "ipynb" else EDIT_MAX
    if x not in TEXT and x != "ipynb" and st.st_size > top:
        return o
    cut = st.st_size > top
    try:
        with p.open("rb") as f:
            b = f.read(1_000_000 if cut else top + 1)
    except OSError:
        load(p)
        raise
    t, enc = decode(b, cut)
    if t is None:
        return o
    return dict(o, kind="nb" if x == "ipynb" else "text", text=flat(t), enc=enc, sig=sig(b), cut=cut)


def raw(p):
    need(p)
    x = ext(p.name)
    if p.stat().st_size > RAW_MAX:
        raise FileError("文件过大，请用默认程序打开")
    return load(p), IMG.get(x) or ("application/pdf" if x == "pdf" else "application/octet-stream")


def part(p, name):
    """PPT 里的一张图。"""
    if ext(name) not in IMG or not name.startswith("ppt/media/"):
        raise FileError("没有这张图")
    try:
        with zipfile.ZipFile(need(p)) as z:
            return z.read(name), IMG[ext(name)]
    except (KeyError, zipfile.BadZipFile, OSError):
        raise FileError("没有这张图")


tag = lambda e: e.tag.rsplit("}", 1)[-1]
kid = lambda e, n: next((x for x in e if tag(x) == n), None) if e is not None else None
RID = "{http://schemas.openxmlformats.org/officeDocument/2006/relationships}id"
EMB = "{http://schemas.openxmlformats.org/officeDocument/2006/relationships}embed"


def rels(z, f):
    d, n = posixpath.split(f)
    r = "%s/_rels/%s.rels" % (d, n)
    if r not in z.NameToInfo:
        return {}
    return {e.get("Id"): (e.get("Type", "").rsplit("/", 1)[-1], posixpath.normpath(posixpath.join("/" + d, e.get("Target", "")))[1:]) for e in ET.fromstring(z.read(r)) if e.get("TargetMode") != "External"}


# ---------- Excel ----------
ROWS, COLS = 2000, 200
DATEF = set(range(14, 23)) | set(range(27, 37)) | set(range(45, 48)) | set(range(50, 59))


def col(ref):
    n = 0
    for c in ref:
        if not c.isalpha():
            break
        n = n * 26 + ord(c.upper()) - 64
    return n - 1


def show(v, f, base):
    """按单元格格式把数写成人看的样子：日期、百分比、去掉浮点尾巴。"""
    try:
        n = float(v)
    except ValueError:
        return v
    code = re.sub(r'"[^"]*"|\[[^\]]*\]|\\.|_.', "", f[1]).split(";")[0]
    if f[0] in DATEF or f[0] > 163 and re.search(r"[ymdhs]", code, re.I) and "0" not in code.replace(".0", ""):
        try:
            d = base + datetime.timedelta(seconds=round(n * 86400))
            return d.strftime("%H:%M" if n < 1 else "%Y-%m-%d" if n == int(n) else "%Y-%m-%d %H:%M")
        except OverflowError:
            return v
    if f[0] in (9, 10) or "%" in code:
        return "%.*f%%" % (2 if f[0] == 10 else len((re.search(r"\.(0+)", code) or [0, ""])[1]), n * 100)
    m = re.search(r"0\.(0+)(?![#E])", code) if f[0] > 163 else None
    if f[0] in (2, 4) or m and "E" not in code:
        return "%.*f" % (len(m[1]) if m else 2, n)
    return "%.10g" % n


def xlsx(p, i):
    with zipfile.ZipFile(p) as z:
        book, rl = ET.fromstring(z.read("xl/workbook.xml")), rels(z, "xl/workbook.xml")
        pr = kid(book, "workbookPr")
        base = datetime.datetime(1904, 1, 1) if pr is not None and pr.get("date1904") in ("1", "true") else datetime.datetime(1899, 12, 30)
        names = [(s.get("name"), rl.get(s.get(RID), ("", ""))) for s in kid(book, "sheets") if s.get("state", "visible") == "visible"]
        names = [(n, f) for n, (k, f) in names if k == "worksheet"]
        if not names:
            return {"sheets": [], "i": 0, "rows": [], "more": False}
        i = min(max(i, 0), len(names) - 1)
        fm = [(0, "")]
        if "xl/styles.xml" in z.NameToInfo:
            sty = ET.fromstring(z.read("xl/styles.xml"))
            own = {int(e.get("numFmtId")): e.get("formatCode", "") for e in kid(sty, "numFmts") or []}
            fm = [(int(e.get("numFmtId") or 0), own.get(int(e.get("numFmtId") or 0), "")) for e in kid(sty, "cellXfs") or []] or fm
        ss = []
        if "xl/sharedStrings.xml" in z.NameToInfo:
            with z.open("xl/sharedStrings.xml") as f:
                for _, e in ET.iterparse(f):
                    if tag(e) == "si":
                        ss.append("".join(t.text or "" for q in e for t in ([q] if tag(q) == "t" else [y for y in q if tag(y) == "t"] if tag(q) == "r" else [])))
                        e.clear()
        rows, wide, more = {}, 0, False
        with z.open(names[i][1]) as f:
            at = 0
            for _, e in ET.iterparse(f):
                if tag(e) != "row":
                    continue
                at = int(e.get("r") or at + 1)
                if at > ROWS:
                    more = True
                    break
                r, c = [], -1
                for x in e:
                    c = col(x.get("r")) if x.get("r") else c + 1
                    if c >= COLS:
                        more = True
                        break
                    v, k = kid(x, "v"), x.get("t")
                    t = v.text or "" if v is not None else ""
                    if k == "s":
                        t = ss[int(t)] if t else ""
                    elif k == "inlineStr":
                        t = "".join(y.text or "" for y in x.iter() if tag(y) == "t")
                    elif k == "b":
                        t = "TRUE" if t == "1" else "FALSE"
                    elif t and k in (None, "n"):
                        t = show(t, fm[min(int(x.get("s") or 0), len(fm) - 1)], base)
                    if t:
                        r += [""] * (c - len(r)) + [t]
                if r:
                    rows[at], wide = r, max(wide, len(r))
                e.clear()
    return {"sheets": [n for n, _ in names], "i": i, "rows": [rows.get(k, []) for k in range(1, max(rows, default=0) + 1)], "wide": wide, "more": more}


# ---------- PPT：每页的文字和图片，按原来的位置摆 ----------
def pptx(p):
    with zipfile.ZipFile(p) as z:
        f = "ppt/presentation.xml"
        pres, rl = ET.fromstring(z.read(f)), rels(z, f)
        size = kid(pres, "sldSz")
        W, H = int(size.get("cx")), int(size.get("cy"))
        out, seen = [], {}

        def xf(e):
            x = next((y for y in e.iter() if tag(y) == "xfrm"), None)
            o, s = kid(x, "off"), kid(x, "ext")
            return (int(o.get("x")), int(o.get("y")), int(s.get("cx")), int(s.get("cy"))) if o is not None and s is not None else None

        def ph(e):
            x = next((y for y in e.iter() if tag(y) == "ph"), None)
            return None if x is None else (x.get("type") or "body", x.get("idx") or "0")

        def spots(f):
            """版式里每个占位框的位置，本页没写位置时用。"""
            if f not in seen:
                r = rels(z, f)
                up = next((t for k, t in r.values() if k in ("slideLayout", "slideMaster")), None) if "slideMasters" not in f else None
                m = dict(spots(up)) if up else {}
                for e in ET.fromstring(z.read(f)).iter():
                    if tag(e) == "sp" and ph(e):
                        k, a = ph(e), xf(e)
                        a = a or m.get(k) or m.get(k[0])
                        if a:
                            m[k] = m["#" + k[1]] = a
                            m.setdefault(k[0], a)
                seen[f] = m
            return seen[f]

        def paras(e):
            l = []
            for q in e.iter():
                if tag(q) == "p":
                    t, sz, b = "", 0, False
                    for y in q.iter():
                        if tag(y) == "t":
                            t += y.text or ""
                        elif tag(y) == "br":
                            t += "\n"
                        elif tag(y) == "rPr":
                            sz, b = max(sz, int(y.get("sz") or 0)), b or y.get("b") == "1"
                    if t.strip():
                        l.append({"t": t, "z": sz / 100, "b": b})
            return l

        def walk(tree, r, m, to, l):
            for e in tree:
                k = tag(e)
                if k == "grpSp":
                    g = kid(kid(e, "grpSpPr"), "xfrm")
                    o, s, co, cs = (kid(g, n) for n in ("off", "ext", "chOff", "chExt"))
                    f2 = to
                    if cs is not None and int(cs.get("cx")) and int(cs.get("cy")):
                        a, b = int(s.get("cx")) / int(cs.get("cx")), int(s.get("cy")) / int(cs.get("cy"))
                        f2 = lambda q, a=a, b=b, o=o, co=co: to((int(o.get("x")) + (q[0] - int(co.get("x"))) * a, int(o.get("y")) + (q[1] - int(co.get("y"))) * b, q[2] * a, q[3] * b))
                    walk(e, r, m, f2, l)
                    continue
                if k not in ("sp", "pic", "graphicFrame"):
                    continue
                h, at = ph(e), xf(e)
                if h and h[0] in ("dt", "ftr", "sldNum"):
                    continue
                at = to(at) if at else (m.get(h) or m.get("#" + h[1]) or m.get(h[0]) or m.get({"ctrTitle": "title", "title": "ctrTitle"}.get(h[0]))) if h else None
                x = {"at": [round(v / (W if n % 2 == 0 else H) * 100, 2) for n, v in enumerate(at)]} if at else {}
                if k == "pic":
                    b = next((y for y in e.iter() if tag(y) == "blip"), None)
                    f = r.get(b.get(EMB), ("", ""))[1] if b is not None else ""
                    if ext(f) in IMG:
                        l.append(dict(x, img=f))
                    elif f:
                        l.append(dict(x, no=1))
                elif k == "graphicFrame":
                    tb = next((y for y in e.iter() if tag(y) == "tbl"), None)
                    if tb is not None:
                        l.append(dict(x, tb=[["\n".join(q["t"] for q in paras(c)) for c in row if tag(c) == "tc"] for row in tb if tag(row) == "tr"]))
                    else:
                        l.append(dict(x, no=1))
                else:
                    ps = paras(e)
                    if ps:
                        l.append(dict(x, ps=ps, h=1 if h and h[0] in ("title", "ctrTitle") else 0))

        for s in kid(pres, "sldIdLst") or []:
            f = rl[s.get(RID)][1]
            r, l = rels(z, f), []
            lay = next((t for k, t in r.values() if k == "slideLayout"), None)
            walk(kid(kid(ET.fromstring(z.read(f)), "cSld"), "spTree"), r, spots(lay) if lay else {}, lambda q: q, l)
            out.append(l)
    return {"ratio": round(W / H, 4), "w": round(W / 12700), "slides": out}


# ---------- 写 ----------
def stash(keep, p):
    """改之前留一份，最近 300 份；总共不超过 1 GB。"""
    keep.mkdir(parents=True, exist_ok=True)
    f = keep / (datetime.datetime.now().strftime("%Y%m%d_%H%M%S_%f_") + p.name[-120:])
    shutil.copy2(p, f)
    n = size = 0
    for x in sorted((x for x in keep.iterdir() if x.is_file()), reverse=True):
        n, size = n + 1, size + x.stat().st_size
        if n > 300 or n > 1 and size > 1_000_000_000:
            try:
                x.unlink()
            except OSError:                           # 只读的旧备份删不掉就留着
                pass
    return f


def put(p, b):
    tmp = p.with_name(p.name + ".tmp~")
    try:
        tmp.write_bytes(b)
        if not WIN and p.exists():
            shutil.copymode(p, tmp)
        os.replace(tmp, p)
    except OSError as e:
        tmp.unlink(missing_ok=True)
        raise FileError("“%s”正被其他软件占用或为只读，未保存" % p.name if isinstance(e, PermissionError) else "“%s”保存失败：%s" % (p.name, e.strerror or e))


def writable(p):
    if any(x.lower() == ".git" for x in p.parts):
        raise FileError("不能修改 Git 内部文件")
    return p


def save(p, text, old, keep, force=False):
    """old 是打开时的记号；对不上说明别处改过，不覆盖，除非用户选了仍然保存。"""
    if not writable(p).exists():
        raise FileError("文件已移动或重命名", "ENOENT")
    b = load(p)
    if sig(b) != old and not force:
        raise FileError("文件已被其他软件修改", "changed")
    if len(b) > EDIT_MAX or not isinstance(text, str):
        raise FileError("文件过大，请用默认程序修改")
    was, enc = decode(b)
    if was is None:
        raise FileError("不是文字文件")
    n = encode(same_nl(was, flat(text)), enc)
    if n != b:
        stash(keep, p)
        put(p, n)
    st = p.stat()
    return {"sig": sig(n), "s": st.st_size, "t": round(st.st_mtime * 1000), "old": flat(was)}


def good(name):
    name = str(name or "").strip()
    if not name or len(name) > 200 or re.search(r'[\\/:*?"<>|\x00-\x1f]', name) or name[-1] == "." or name[0] == "~":
        raise FileError('文件名不能为空，也不能包含 \\ / : * ? " < > |')
    if re.fullmatch(r"(?i)(con|prn|aux|nul|com\d|lpt\d)(\..*)?", name):
        raise FileError("此名称由系统保留，请更换")
    return name


def blank_docx():
    b = io.BytesIO()
    P = "http://schemas.openxmlformats.org/package/2006/"
    with zipfile.ZipFile(b, "w", zipfile.ZIP_DEFLATED) as z:
        z.writestr("[Content_Types].xml", '<?xml version="1.0" encoding="UTF-8" standalone="yes"?><Types xmlns="%scontent-types"><Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/><Default Extension="xml" ContentType="application/xml"/><Override PartName="/word/document.xml" ContentType="application/vnd.openxmlformats-officedocument.wordprocessingml.document.main+xml"/></Types>' % P)
        z.writestr("_rels/.rels", '<?xml version="1.0" encoding="UTF-8" standalone="yes"?><Relationships xmlns="%srelationships"><Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/officeDocument" Target="word/document.xml"/></Relationships>' % P)
        z.writestr("word/document.xml", '<?xml version="1.0" encoding="UTF-8" standalone="yes"?><w:document xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main"><w:body><w:p/><w:sectPr><w:pgSz w:w="11906" w:h="16838"/><w:pgMar w:top="1440" w:right="1800" w:bottom="1440" w:left="1800" w:header="851" w:footer="992" w:gutter="0"/></w:sectPr></w:body></w:document>')
    return b.getvalue()


def create(folder, name):
    if not writable(folder).is_dir():
        raise FileError("文件夹不存在")
    p = folder / good(name)
    x = ext(p.name)
    b = blank_docx() if x == "docx" else b""
    if x not in TEXT and x != "docx":
        raise FileError("不支持新增 .%s 文件" % x if x else "请填写文件后缀")
    try:
        with p.open("xb") as f:
            f.write(b)
    except FileExistsError:
        raise FileError("已有同名文件")
    except OSError as e:
        raise FileError("新增失败：%s" % (e.strerror or e))
    return p


def rename(p, name):
    need(writable(p))
    q = p.with_name(good(name))
    if q == p:
        return p
    if q.exists() and not (q.name.lower() == p.name.lower() and q.samefile(p)):
        raise FileError("已有同名文件")
    try:
        p.rename(q)
    except OSError:
        raise FileError("“%s”正被其他软件占用，请关闭后重试" % p.name)
    return q


def trash(p, keep):
    """移到系统回收站。100 MB 以内的另留一份，用来撤销。"""
    need(writable(p))
    f = stash(keep, p) if p.stat().st_size <= 100_000_000 else None
    if WIN:
        import ctypes
        from ctypes import wintypes

        class Op(ctypes.Structure):
            _fields_ = [("hwnd", wintypes.HWND), ("func", wintypes.UINT), ("src", wintypes.LPCWSTR), ("dst", wintypes.LPCWSTR), ("flags", ctypes.c_ushort),
                        ("aborted", wintypes.BOOL), ("maps", ctypes.c_void_p), ("title", wintypes.LPCWSTR)]
        # 允许撤销、不出进度和确认；没有回收站的磁盘会由系统先问一句，不会悄悄永久删除
        op = Op(None, 3, str(p) + "\0", None, 0x40 | 0x10 | 0x4 | 0x400 | 0x4000, False, None, None)
        r = ctypes.windll.shell32.SHFileOperationW(ctypes.byref(op))
        if r or op.aborted or p.exists():
            raise FileError("未移到回收站，文件可能正被其他软件占用")
    elif mac.ON:
        if not mac.trash(p):
            raise FileError("未移到废纸篓，文件可能正被其他软件占用")
    else:
        d = Path(os.environ.get("XDG_DATA_HOME") or Path.home() / ".local/share") / "Trash" / "files"
        d.mkdir(parents=True, exist_ok=True)
        shutil.move(str(p), str(d / (datetime.datetime.now().strftime("%H%M%S_%f_") + p.name)))
    return f


def restore(f, p):
    if p.exists():
        raise FileError("原位置已有同名文件，未恢复")
    p.parent.mkdir(parents=True, exist_ok=True)
    shutil.copy2(f, p)
