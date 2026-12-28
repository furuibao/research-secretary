"""任务栏图标。浏览器只把网页的小图标交给 Windows，任务栏放大后会糊；
这里按屏幕缩放比例从 web/icon.ico 取正好大小的一张，交给本应用自己的窗口。只在 Windows 上用。
单独运行 python taskicon.py 可以看现在的情况，不改动任何东西；加 --set 会设一次。"""
import ctypes, sys, time
from ctypes import wintypes as w

GETICON, SETICON, SMALL, BIG = 0x7F, 0x80, 0, 1


def _api():
    u = ctypes.WinDLL("user32", use_last_error=True)
    L, P = ctypes.c_ssize_t, ctypes.c_size_t
    proc = ctypes.WINFUNCTYPE(w.BOOL, w.HWND, L)
    for name, res, args in (
            ("EnumWindows", w.BOOL, [proc, L]),
            ("IsWindowVisible", w.BOOL, [w.HWND]),
            ("GetClassNameW", ctypes.c_int, [w.HWND, w.LPWSTR, ctypes.c_int]),
            ("GetWindowTextW", ctypes.c_int, [w.HWND, w.LPWSTR, ctypes.c_int]),
            ("GetDpiForWindow", w.UINT, [w.HWND]),
            ("LoadImageW", w.HANDLE, [w.HINSTANCE, w.LPCWSTR, w.UINT, ctypes.c_int, ctypes.c_int, w.UINT]),
            ("SendMessageTimeoutW", L, [w.HWND, w.UINT, P, L, w.UINT, w.UINT, ctypes.POINTER(P)])):
        f = getattr(u, name)
        f.restype, f.argtypes = res, args
    return u, proc


class Icons:
    def __init__(self, ico, titles):
        """titles() 返回本应用窗口可能用的标题。"""
        self.ico, self.titles, self.made = str(ico), titles, {}
        self.u, self.proc = _api()

    def windows(self):
        out, want = [], set(self.titles())

        def one(h, _):
            if self.u.IsWindowVisible(h):
                c, t = ctypes.create_unicode_buffer(64), ctypes.create_unicode_buffer(300)
                self.u.GetClassNameW(h, c, 64)
                if c.value.startswith("Chrome_WidgetWin"):       # Edge 和 Chrome 的窗口
                    self.u.GetWindowTextW(h, t, 300)
                    if t.value in want:
                        out.append(h)
            return True
        self.u.EnumWindows(self.proc(one), 0)
        return out

    def ask(self, h, msg, kind, val=0):
        r = ctypes.c_size_t(0)
        ok = self.u.SendMessageTimeoutW(h, msg, kind, val, 2, 500, ctypes.byref(r))
        return r.value if ok else None

    def icon(self, size):
        if size not in self.made:                                # 一直留着，窗口还在用
            self.made[size] = self.u.LoadImageW(None, self.ico, 1, size, size, 0x10) or 0
        return self.made[size]

    def fix(self):
        n = 0
        for h in self.windows():
            dpi = self.u.GetDpiForWindow(h) or 96
            for kind, base in ((BIG, 24), (SMALL, 16)):          # 任务栏 24，标题栏 16，再乘缩放比例
                i = self.icon(round(base * dpi / 96))
                if i and self.ask(h, GETICON, kind) not in (i, None):
                    self.ask(h, SETICON, kind, i)
                    n += 1
        return n


def keep(ico, titles, log=lambda *a: None):
    """后台一直看着：新开了窗口，或者浏览器把图标换回去了，就再设一次。"""
    if sys.platform != "win32":
        return
    try:
        k = Icons(ico, titles)
        while True:
            k.fix()
            time.sleep(1.5)
    except Exception as e:                                       # 图标不影响使用，出错就算了
        log("任务栏图标", repr(e))


if __name__ == "__main__":
    from pathlib import Path
    names = [a for a in sys.argv[1:] if not a.startswith("--")] or ["我的科研管理系统"]
    k = Icons(Path(__file__).resolve().parent / "web" / "icon.ico", lambda: names)
    for h in k.windows():
        print("窗口", h, "缩放", k.u.GetDpiForWindow(h), "现在的图标", k.ask(h, GETICON, BIG), k.ask(h, GETICON, SMALL))
    if "--set" in sys.argv:
        print("改了", k.fix(), "处")
        for h in k.windows():
            print("窗口", h, "改后", k.ask(h, GETICON, BIG), k.ask(h, GETICON, SMALL), "应为", k.made)
        time.sleep(20)                                           # 程序退出后图标会失效，留时间看一眼
