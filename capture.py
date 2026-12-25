# -*- coding: utf-8 -*-
"""Захват кадра из окна BlueStacks с фолбэком методов и каноническим размером.

Порядок: PrintWindow (через ctypes, с PW_RENDERFULLCONTENT) -> mss -> adb.
Первый удачный метод запоминается и дальше не перебирается. Все кадры
приводятся к каноническому размеру (config.CANON_SIZE) — шаблоны, калибровка
и распознавание живут в одной системе координат.

Диагностика: python capture.py — сохранит cap_test_*.png по каждому методу.
"""
import subprocess

import numpy as np

LAST_METHOD = None
_EXCLUDE = ("overlay", "keymap", "status", "tool")
_CANON = None          # (h, w) канонического кадра
_DPI_DONE = False


def _ensure_dpi():
    """DPI-awareness: GetClientRect и mss начинают работать в одних пикселях."""
    global _DPI_DONE
    if _DPI_DONE:
        return
    _DPI_DONE = True
    try:
        import ctypes
        try:
            ctypes.windll.shcore.SetProcessDpiAwareness(2)
        except Exception:
            ctypes.windll.user32.SetProcessDPIAware()
    except Exception:
        pass


_ensure_dpi()


def _win():
    """Окно игры: служебные исключаются, «App Player» в приоритете,
    далее самый короткий совпавший заголовок."""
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
    pool.sort(key=lambda ht: (0 if "app player" in ht[1].lower() else 1,
                              len(ht[1])))
    return pool[0]


def _client_rect(hwnd):
    import win32gui
    l, t, r, b = win32gui.GetClientRect(hwnd)
    x, y = win32gui.ClientToScreen(hwnd, (0, 0))
    return x, y, r - l, b - t


def _cap_printwindow(hwnd):
    """PrintWindow напрямую через user32 — работает на любых сборках pywin32."""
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
    try:
        import ctypes
        ok = bool(ctypes.windll.user32.PrintWindow(
            hwnd, save_dc.GetSafeHdc(), PW_RENDERFULLCONTENT))
    except Exception:
        ok = False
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
    try:
        sct = mss.MSS()
    except Exception:
        sct = mss.mss()
    try:
        with sct:
            shot = sct.grab({"left": x, "top": y, "width": w, "height": h})
        img = np.asarray(shot)
    finally:
        pass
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


def _canon_size():
    global _CANON
    if _CANON is not None:
        return _CANON
    try:
        import config as cfg
        cs = list(getattr(cfg, "CANON_SIZE", []) or [])
        if len(cs) == 2 and cs[0] > 0 and cs[1] > 0:
            _CANON = (int(cs[1]), int(cs[0]))   # [w, h] -> (h, w)
    except Exception:
        pass
    return _CANON


def _save_canon(size):
    try:
        import config as cfg
        cfg.update_config("CANON_SIZE", [int(size[1]), int(size[0])])
    except Exception:
        pass


def _sane(frame):
    if frame is None or getattr(frame, "size", 0) == 0:
        return None
    if float(frame.mean()) < 1.0:
        return None
    return _normalize(frame)


def _normalize(frame):
    """Приводит кадр к каноническому размеру; первый кадр задаёт канон."""
    global _CANON
    canon = _canon_size()
    h, w = frame.shape[:2]
    if canon is None:
        _CANON = (h, w)
        _save_canon(_CANON)
        return frame
    if (h, w) == canon:
        return frame
    if (w < canon[1] * 0.5) or (h < canon[0] * 0.5):
        return frame                     # слишком мелкий мусор — не трогаем
    import cv2
    return cv2.resize(frame, (canon[1], canon[0]), interpolation=cv2.INTER_AREA)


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
    canon = _canon_size()
    if canon:
        print("канонический размер кадра: %dx%d" % (canon[1], canon[0]))
    else:
        print("канонический размер кадра: не задан")


if __name__ == "__main__":
    main()
