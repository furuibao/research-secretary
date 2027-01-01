# -*- coding: utf-8 -*-
"""选择文件夹：弹出 Windows 自带的窗口。只返回路径，不读里面的东西。"""
import ctypes, os, subprocess, threading
from pathlib import Path

import mac

WIN = os.name == "nt"
_one = threading.Lock()


def sharp():
    """告诉 Windows 按屏幕缩放画窗口，不然高分屏上是放大的，发糊。"""
    if not WIN:
        return
    u32 = ctypes.WinDLL("user32")
    try:                                              # Win10 1703 起；再早的用后一种
        u32.SetProcessDpiAwarenessContext.argtypes = [ctypes.c_void_p]
        if u32.SetProcessDpiAwarenessContext(-4):
            return
    except AttributeError:
        pass
    try:
        ctypes.WinDLL("shcore").SetProcessDpiAwareness(2)
    except (AttributeError, OSError):
        u32.SetProcessDPIAware()


def common():
    """常用位置，给首次设置时直接点选。"""
    out, home = [], Path.home()
    doc, desk = (known(5), known(16)) if WIN else (home / "Documents", home / "Desktop")
    for n, p in (("文档", doc), ("桌面", desk)):
        if p and Path(p).is_dir():
            out.append({"name": n, "path": str(p)})
    return out


def known(csidl):
    b = ctypes.create_unicode_buffer(300)
    return b.value if ctypes.windll.shell32.SHGetFolderPathW(None, csidl, None, 0, b) == 0 else ""


def pick(title="", at=""):
    if not _one.acquire(blocking=False):
        return ""                                     # 已经开着一个了
    try:
        if WIN:
            return _dialog(title or "选择文件夹", at)
        if mac.ON:
            return mac.pick(title, at)
        try:
            r = subprocess.run(["zenity", "--file-selection", "--directory"], stdout=subprocess.PIPE)
            return r.stdout.decode().strip()
        except OSError:
            return ""
    finally:
        _one.release()


def _dialog(title, at):
    """IFileOpenDialog，和资源管理器同一种窗口。以当前窗口为父窗口，免得藏在后面。"""
    from ctypes import wintypes as w
    ole, u32, sh = ctypes.WinDLL("ole32"), ctypes.WinDLL("user32"), ctypes.WinDLL("shell32")
    P, HR = ctypes.c_void_p, ctypes.c_long
    u32.GetForegroundWindow.restype = w.HWND

    class GUID(ctypes.Structure):
        _fields_ = [("a", w.DWORD), ("b", w.WORD), ("c", w.WORD), ("d", ctypes.c_ubyte * 8)]

    def guid(t):
        g = GUID()
        ole.CLSIDFromString(ctypes.c_wchar_p(t), ctypes.byref(g))
        return g

    def fn(o, i, *t):                                 # 虚函数表里的第 i 个
        v = ctypes.cast(o, ctypes.POINTER(ctypes.POINTER(P))).contents
        f = ctypes.WINFUNCTYPE(HR, P, *t)(v[i])
        return lambda *a: f(o, *a)
    try:                                              # 进程那次没设上时，至少这个窗口是清楚的
        u32.SetThreadDpiAwarenessContext.argtypes = [P]
        u32.SetThreadDpiAwarenessContext(-4)
    except AttributeError:
        pass
    ole.CoInitializeEx(None, 2)
    d, item, s = P(), P(), P()
    try:
        ole.CoCreateInstance.argtypes = [P, P, w.DWORD, P, P]
        cls, iid, shi = guid("{DC1C5A9C-E88A-4DDE-A5A1-60F82A20AEF7}"), guid("{D57C7288-D4AD-4768-BE02-9D969532D960}"), guid("{43826D1E-E718-42EE-BC55-A1E261C37BFE}")
        if ole.CoCreateInstance(ctypes.byref(cls), None, 1, ctypes.byref(iid), ctypes.byref(d)) < 0:
            return ""
        o = w.DWORD()
        fn(d, 10, P)(ctypes.byref(o))                 # GetOptions
        fn(d, 9, w.DWORD)(o.value | 0x20 | 0x40)      # SetOptions：只选文件夹，只要磁盘上的
        fn(d, 17, ctypes.c_wchar_p)(title)            # SetTitle
        if at and os.path.isdir(at):
            sh.SHCreateItemFromParsingName.argtypes = [ctypes.c_wchar_p, P, P, P]
            if sh.SHCreateItemFromParsingName(at, None, ctypes.byref(shi), ctypes.byref(s)) >= 0:
                fn(d, 12, P)(s)                       # SetFolder
        if fn(d, 3, w.HWND)(u32.GetForegroundWindow()) < 0:      # Show；点了取消
            return ""
        if fn(d, 20, P)(ctypes.byref(item)) < 0:      # GetResult
            return ""
        t = ctypes.c_wchar_p()
        fn(item, 5, w.DWORD, P)(0x80058000, ctypes.byref(t))     # GetDisplayName：完整路径
        r = t.value or ""
        ole.CoTaskMemFree(t)
        return r
    finally:
        for x in (item, s, d):
            if x:
                fn(x, 2)()                            # Release
        ole.CoUninitialize()
