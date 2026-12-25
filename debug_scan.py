# -*- coding: utf-8 -*-
"""debug_scan.py — таблица ровно из того же пути, что получает игра.

Поле, лоток и колоды сканируются через те же функции vision, что и run.py:
детекция компонентами + масочный NCC со смещением. Статические точки из
config больше не используются, фантомных «затемнённых» строк нет —
в таблице только полные (кликабельные) плитки.

Запуск: python setup.py debug
"""
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

import cv2

import capture
import config
import vision


def _rows(frame, rect, skip):
    rect = list(rect) if rect and rect[2] > 0 and rect[3] > 0 else None
    if rect is None:
        return [], 0, 0
    excl = vision._excludes_from_cfg(config, skip)
    tiles, W, H, _ = vision._detect_full(frame, excl, rect)
    if not tiles:
        return [], W, H
    g = cv2.cvtColor(frame, cv2.COLOR_BGR2GRAY)
    tpls = vision._load_templates(vision._tpl_dir())
    rows = []
    for (cx, cy, w, h) in tiles:
        name, score, margin = vision._match_bbox(
            g, int(cx - w / 2.0), int(cy - h / 2.0), int(w), int(h), tpls)
        rows.append((name, int(cx), int(cy), score, margin))
    rows.sort(key=lambda r: (r[2], r[1]))
    return rows, W, H


def _print(rows, label):
    print(label)
    if not rows:
        print("   (плиток не найдено)")
        return
    for i, (name, x, y, score, margin) in enumerate(rows):
        print("%-3d  %-10s (%4d,%4d)  score %.3f  отрыв %.3f"
              % (i, name, x, y, score, margin))
    ok = sum(1 for r in rows if r[0] != "?")
    print("   опознано: %d из %d" % (ok, len(rows)))


def main():
    frame = capture.grab_frame()
    if frame is None:
        print("кадр не получен — проверьте capture: python capture.py")
        return 1
    fh, fw = frame.shape[:2]
    print("=== DEBUG ===")
    print("кадр: %dx%d  шаблонов: %d" % (fw, fh, vision.templates_count()))
    rect = getattr(config, "BOARD_RECT", None)
    print("рамка поля:", list(rect) if rect else None,
          "HALF =", getattr(config, "HALF", "?"))

    rows, W, H = _rows(frame, rect, "BOARD_RECT")
    if W:
        print("плитка ~%dx%d" % (W, H))
    _print(rows, "--- ПОЛЕ (полные плитки) ---")

    tray = _rows(frame, getattr(config, "TRAY_RECT", None), "TRAY_RECT")[0]
    _print(tray, "--- ЛОТОК ---")

    decks = _rows(frame, getattr(config, "DECK_RECT", None), "DECK_RECT")[0]
    _print(decks, "--- КОЛОДЫ ---")

    cv2.imwrite("debug_frame.png", frame)
    print("кадр сохранён: debug_frame.png")
    return 0


if __name__ == "__main__":
    sys.exit(main())
