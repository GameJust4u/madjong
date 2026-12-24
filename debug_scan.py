# -*- coding: utf-8 -*-
"""Диагностика: тот же скан, что в run, но с таблицей счётов по каждой ячейке."""

import cv2

import config
import capture
import vision
import run as runner


def main():
    templates = vision.load_templates()
    if not templates:
        raise SystemExit("tpl/ пуст — сначала python setup.py grab")
    half = int(getattr(config, "HALF", 32))
    frame = capture.grab_frame(getattr(config, "ADB_SERIAL", ""))
    (tray, tray_pos), (decks, deck_pos), (board, board_pos) = \
        runner._scan_game(frame, templates, half)
    sug = runner.solver.suggest(tray, decks, board)

    def fmt(i, name, score, extra=""):
        return "  #%-2d %-12s %5.2f %s" % (i, name or "-", score, extra)

    print("ЛОТОК")
    for i, (n, (x, y)) in enumerate(zip(tray, tray_pos)):
        _, sc = vision.classify_cell(frame, x, y, half, templates)
        print(fmt(i, n, sc, "" if n else "(пусто)"))
    print("КОЛОДЫ")
    for i, (n, (x, y)) in enumerate(zip(decks, deck_pos)):
        _, sc = vision.classify_cell(frame, x, y, half, templates)
        print(fmt(i, n, sc, "" if n else "(пусто)"))
    print("ПОЛЕ")
    for i, ((n, dim), (x, y, _)) in enumerate(zip(board, board_pos)):
        _, sc = vision.classify_cell(frame, x, y, half, templates)
        print(fmt(i, n, sc, "[затемнена]" if dim else ""))

    print("СЧЁТ: " + ", ".join("%s(%d)" % (k, v) for k, v in sorted(sug["counts"].items())))
    if sug["unfair"]:
        print("UNFAIR? " + ", ".join("%s(%d)" % (n, c) for n, c in sug["unfair"]))
    print("ПОДСКАЗКА: " + sug["text"])

    for (x, y, dim) in board_pos:
        cv2.circle(frame, (x, y), 5, (0, 140, 255) if dim else (0, 255, 0), 2)
    for (x, y) in runner._idx_cells(sug, tray_pos, deck_pos, board_pos):
        cv2.rectangle(frame, (x - half, y - half), (x + half, y + half), (0, 255, 0), 3)
    cv2.imwrite("debug_scan.png", frame)
    print("сохранено debug_scan.png")
