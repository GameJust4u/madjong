# -*- coding: utf-8 -*-
"""Диагностика: таблица найденных плиток: имя, score, масштаб, слой.

python setup.py debug  (или python debug_scan.py)
"""
import cv2

import capture
import vision
import config


def main():
    frame = capture.grab_frame()
    if frame is None:
        print("кадр не получен: python capture.py")
        return
    rect = getattr(config, "BOARD_RECT", None)
    print("рамка поля:", rect, "HALF =", config.HALF,
          "шаблонов:", vision.templates_count())
    pts = vision.detect_tiles(frame, rect, config)
    tiles = vision.recognize(frame, pts, config.HALF, vision._tpl_dir(),
                             with_score=True)
    print("%-4s %-14s %-11s %-8s %-6s %-6s %s"
          % ("N", "имя", "центр", "средняя", "score", "масшт", "слой"))
    for i, (name, x, y, dim, sc, ssc) in enumerate(tiles):
        m = vision.brightness_at(frame, x, y, config.HALF)
        print("%-4d %-14s (%4d,%4d) %6.1f  %.3f  %.2f  %s"
              % (i, name, x, y, m, sc, ssc,
                 "[затемнена]" if dim else "светлая"))
    if not tiles:
        print("плиток не найдено — проверьте рамку (calib)")
    tray = vision.scan_tray(frame, config)
    decks = vision.scan_decks(frame, config)
    print("лоток:", [(t[0], t[1], t[2]) for t in tray])
    print("колоды:", [(t[0], t[1], t[2]) for t in decks])
    cv2.imwrite("debug_frame.png", frame)
    print("кадр сохранён: debug_frame.png")


if __name__ == "__main__":
    main()
