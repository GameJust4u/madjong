# -*- coding: utf-8 -*-
"""Захват кадра из окна BlueStacks с фолбэком методов.

Порядок: PrintWindow (с GPU-флагом) -> mss по области окна -> adb screencap.
Первый удачный метод запоминается и дальше не перебирается.
Диагностика: python capture.py — сохранит cap_test_*.png по каждому методу.
"""
import subprocess

import numpy as np

LAST_METHOD = None
_EXCLUDE = ("overlay", "keymap", "status", "tool")


def _win():
    """Ищет окно игры: исключает служебные (Overlay/Keymap), берёт самый
    короткий совпавший заголовок."""
    try:
        import win32gui
    except ImportError:
        return None, None
    title = "BlueStacks"
    try:
        import config as cfg
        title = getattr(cfg, "WINDOW_TITLE", title)
    except Exception:
        pass
    cands = []

    def cb(h, _):
        t = win32gui.GetWindowText(h)
        if t and win32gui.IsWindowVisible(h):
            cands.append((h, t))

    try:
        win32gui.EnumWindows(cb, None)
    except Exception:
        return None, None
    low = title.lower()
    pool = [(h, t) for h, t in cands if low in t.lower()]
    pool = [(h, t) for h, t in pool
            if not any(x in t.lower() for x in _EXCLUDE)]
    if not pool:
        return None, None
    pool.sort(key=lambda ht: len(ht[1]))
    return pool[0]


def _client_rect(hwnd):
    import win32gui
    l, t, r, b = win32gui.GetClientRect(hwnd)
    x, y = win32gui.ClientToScreen(hwnd, (0, 0))
    return x, y, r - l, b - t


def _cap_printwindow(hwnd):
    import cv2
    import win32gui
    import win32ui
    x, y, w, h = _client_rect(hwnd)
    if w <= 0 or h <= 0:
        return None
    hwnd_dc = win32gui.GetWindowDC(hwnd)
    mfc_dc = win32ui.CreateDCFromHandle(hwnd_dc)
    save_dc = mfc_dc.CreateCompatibleDC()
    bmp = win32ui.CreateBitmap()
    bmp.CreateCompatibleBitmap(mfc_dc, w, h)
    save_dc.SelectObject(bmp)
    PW_RENDERFULLCONTENT = 2
    ok = win32gui.PrintWindow(hwnd, save_dc.GetSafeHdc(), PW_RENDERFULLCONTENT)
    info = bmp.GetInfo()
    buf = bmp.GetBitmapBits(True)
    img = np.frombuffer(buf, dtype=np.uint8)
    img = img.reshape(info["bmHeight"], info["bmWidth"], 4)
    save_dc.DeleteDC()
    mfc_dc.DeleteDC()
    win32gui.DeleteObject(bmp.GetHandle())
    win32gui.ReleaseDC(hwnd, hwnd_dc)
    if not ok:
        return None
    return _sane(cv2.cvtColor(img, cv2.COLOR_BGRA2BGR))


def _cap_mss(hwnd):
    import cv2
    x, y, w, h = _client_rect(hwnd)
    if w <= 0 or h <= 0:
        return None
    try:
        import mss
    except ImportError:
        return None
    with mss.mss() as sct:
        shot = sct.grab({"left": x, "top": y, "width": w, "height": h})
        img = np.asarray(shot)
    return _sane(cv2.cvtColor(img, cv2.COLOR_BGRA2BGR))


def _cap_adb():
    import cv2
    try:
        import config as cfg
        adb = getattr(cfg, "ADB_PATH", "adb")
        serial = getattr(cfg, "ADB_SERIAL", "")
    except Exception:
        adb, serial = "adb", ""
    cmd = [adb]
    if serial:
        cmd += ["-s", serial]
    cmd += ["exec-out", "screencap", "-p"]
    try:
        p = subprocess.run(cmd, capture_output=True, timeout=15)
    except Exception:
        return None
    if p.returncode != 0 or not p.stdout:
        return None
    arr = np.frombuffer(p.stdout, dtype=np.uint8)
    return _sane(cv2.imdecode(arr, cv2.IMREAD_COLOR))


def _sane(frame):
    if frame is None or getattr(frame, "size", 0) == 0:
        return None
    if float(frame.mean()) < 1.0:
        return None
    return frame


def grab_frame(cfg=None):
    """Кадр BGR (ndarray) или None. Имя удачного метода — capture.LAST_METHOD."""
    global LAST_METHOD
    methods = []
    hwnd, title = _win()
    if hwnd is not None:
        methods.append(("PrintWindow", lambda: _cap_printwindow(hwnd)))
        methods.append(("mss", lambda: _cap_mss(hwnd)))
    methods.append(("adb", _cap_adb))
    if LAST_METHOD:
        methods.sort(key=lambda m: m[0] != LAST_METHOD)
    for name, fn in methods:
        try:
            frame = fn()
        except Exception:
            frame = None
        if frame is not None:
            LAST_METHOD = name
            return frame
    LAST_METHOD = None
    return None


def main():
    import cv2
    hwnd, title = _win()
    print("— видимые окна:")
    try:
        import win32gui

        def cb(h, _):
            t = win32gui.GetWindowText(h)
            if t and win32gui.IsWindowVisible(h):
                mark = "  <== " if hwnd == h else ""
                print("  hwnd=%d  «%s»%s" % (h, t, mark))

        win32gui.EnumWindows(cb, None)
    except ImportError:
        print("  (pywin32 не установлен)")
    if hwnd is None:
        print("окно не найдено — PrintWindow и mss будут пропущены")
    else:
        print("окно найдено: «%s»" % title)
    tests = []
    if hwnd is not None:
        tests.append(("PrintWindow", lambda: _cap_printwindow(hwnd)))
        tests.append(("mss", lambda: _cap_mss(hwnd)))
    tests.append(("adb", _cap_adb))
    for name, fn in tests:
        try:
            frame = fn()
        except Exception as e:
            print("  %s: ошибка %r" % (name, e))
            continue
        if frame is None:
            print("  %s: не удался" % name)
        else:
            path = "cap_test_%s.png" % name
            cv2.imwrite(path, frame)
            print("  %s: OK %dx%d -> %s" % (name, frame.shape[1], frame.shape[0], path))


if __name__ == "__main__":
    main()
