# -*- coding: utf-8 -*-
"""Захват кадра: mss (окно ПК) или adb screencap (эмулятор/телефон)."""

import subprocess

import numpy as np
import cv2


def find_serial():
    """Первое доступное устройство из adb devices, иначе пустая строка."""
    try:
        out = subprocess.run(
            ["adb", "devices"], capture_output=True, text=True, timeout=10
        ).stdout
    except Exception:
        return ""
    for line in out.splitlines()[1:]:
        line = line.strip()
        if line and not line.startswith("*") and "offline" not in line:
            return line.split()[0]
    return ""


def _grab_mss():
    import mss
    with mss.mss() as sct:
        mon = sct.monitors[1]
        img = np.array(sct.grab(mon))[:, :, :3]
    return cv2.cvtColor(img, cv2.COLOR_RGB2BGR)


def _grab_adb(serial=""):
    cmd = (["adb", "-s", serial] if serial else ["adb"]) + ["exec-out", "screencap", "-p"]
    raw = subprocess.run(cmd, capture_output=True, timeout=20).stdout
    arr = np.frombuffer(raw, np.uint8)
    frame = cv2.imdecode(arr, cv2.IMREAD_COLOR)
    if frame is None:
        raise RuntimeError("adb вернул пустой кадр — проверьте эмулятор")
    return frame


def grab_frame(serial=""):
    mode = "auto"
    try:
        import config
        mode = getattr(config, "SCREENSHOT_MODE", "auto")
    except Exception:
        pass
    if mode in ("auto", "mss"):
        try:
            return _grab_mss()
        except Exception:
            if mode == "mss":
                raise
    return _grab_adb(serial)
