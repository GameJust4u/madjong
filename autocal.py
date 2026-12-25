# -*- coding: utf-8 -*-
"""autocal.py — автокалибровка поля из кадра (python autocal.py)."""
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

import capture
import config
import vision


def main():
    frame = capture.grab_frame()
    if frame is None:
        print("кадр не получен — проверьте capture: python capture.py")
        return 1
    excl = []
    for key in ("TRAY_RECT", "DECK_RECT"):
        r = getattr(config, key, None)
        if r and r[2] > 0 and r[3] > 0:
            excl.append((r[0] - 6, r[1] - 6, r[2] + 12, r[3] + 12))
    tiles, W, H, bg = vision._detect_full(frame, excl, None)
    print("полных плиток: %d (плитка ~%dx%d, фон %.0f)" % (len(tiles), W, H, bg))
    if len(tiles) < 4:
        print("слишком мало плиток — выведите игру на экран и повторите")
        return 1
    half = int(round(max(W, H) / 2.0)) + 2
    pad = half
    x0 = min(int(cx - w / 2) for cx, cy, w, h in tiles) - pad
    y0 = min(int(cy - h / 2) for cx, cy, w, h in tiles) - pad
    x1 = max(int(cx + w / 2) for cx, cy, w, h in tiles) + pad
    y1 = max(int(cy + h / 2) for cx, cy, w, h in tiles) + pad
    rect = [x0, y0, x1 - x0, y1 - y0]
    points = [[int(cx), int(cy), 0] for (cx, cy, w, h) in tiles]
    config.update_config({"BOARD_RECT": rect, "HALF": half, "BOARD": points})
    print("сохранено: рамка %s, HALF=%d, точек %d (для debug)" % (rect, half, len(points)))
    print("проверка: python setup.py debug")
    return 0


if __name__ == "__main__":
    sys.exit(main())
