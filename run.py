# -*- coding: utf-8 -*-
"""Основной цикл: захват -> распознавание -> подсказка с подсветкой.

Клавиши: d — подписи всех плиток, s — сохранить кадр scan.png, q — выход.
"""

import time

import cv2
import numpy as np

import config
import capture
import vision
import solver


def _cells(rect, cols):
    x0, y0, x1, y1 = [int(v) for v in rect]
    step = (x1 - x0) / max(1, cols)
    cy = int((y0 + y1) / 2)
    return [(int(x0 + step * (i + 0.5)), cy) for i in range(cols)]


def _scan_game(frame, templates, half):
    tray, tray_pos = [], []
    if getattr(config, "TRAY_RECT", None):
        for cx, cy in _cells(config.TRAY_RECT, config.TRAY_COLS):
            if vision.is_empty_cell(frame, cx, cy, half):
                tray.append(None)
            else:
                name, sc = vision.classify_cell(frame, cx, cy, half, templates)
                tray.append(name if sc >= config.MATCH_THRESHOLD else None)
            tray_pos.append((cx, cy))

    decks, deck_pos = [], []
    if getattr(config, "DECK_RECT", None):
        for cx, cy in _cells(config.DECK_RECT, config.DECK_COLS):
            if vision.is_empty_cell(frame, cx, cy, half):
                decks.append(None)
            else:
                name, sc = vision.classify_cell(frame, cx, cy, half, templates)
                decks.append(name if sc >= config.MATCH_THRESHOLD else None)
            deck_pos.append((cx, cy))

    board, board_pos = [], []
    for p in (getattr(config, "BOARD", None) or []):
        x, y, dim = int(p[0]), int(p[1]), bool(int(p[2]))
        if not dim and vision.is_empty_cell(frame, x, y, half):
            board.append((None, dim))
        else:
            name, sc = vision.classify_cell(frame, x, y, half, templates)
            board.append((name if sc >= config.MATCH_THRESHOLD else None, dim))
        board_pos.append((x, y, dim))
    return (tray, tray_pos), (decks, deck_pos), (board, board_pos)


def _idx_cells(sug, tray_pos, deck_pos, board_pos):
    pts = []
    for kind, i in sug.get("cells", []):
        if kind == "tray" and i < len(tray_pos):
            pts.append(tray_pos[i])
        elif kind == "deck" and i < len(deck_pos):
            pts.append(deck_pos[i])
        elif kind == "board" and i < len(board_pos):
            pts.append(board_pos[i][:2])
    return pts


def main():
    templates = vision.load_templates()
    if not templates:
        raise SystemExit("tpl/ пуст — сначала python setup.py grab")
    half = int(getattr(config, "HALF", 32))
    show_labels = False
    print("run: d - podpisi, s - kadr, q - vyhod")
    while True:
        t0 = time.time()
        frame = capture.grab_frame(getattr(config, "ADB_SERIAL", ""))
        (tray, tray_pos), (decks, deck_pos), (board, board_pos) = \
            _scan_game(frame, templates, half)
        sug = solver.suggest(tray, decks, board)

        # фон-затемнение и подсветка
        overlay = frame.copy()
        m = np.zeros(frame.shape[:2], np.uint8)
        phase = 0.5 + 0.5 * np.sin(time.time() * 4)
        alpha = int(120 * phase)
        color = (0, 255, 0)
        for x, y in _idx_cells(sug, tray_pos, deck_pos, board_pos):
            cv2.rectangle(m, (x - half, y - half), (x + half, y + half), 255, 3)
            cv2.rectangle(m, (x - half + 3, y - half + 3),
                          (x + half - 3, y + half - 3), 255, int(2 + 3 * phase))
        frame[m > 0] = color

        for (x, y, dim) in board_pos:
            cv2.circle(frame, (x, y), 4, (0, 140, 255) if dim else (0, 255, 0), 1)
            if show_labels:
                i = board_pos.index((x, y, dim))
                n = board[i][0] or "?"
                cv2.putText(frame, n, (x - 20, y + half + 14),
                            cv2.FONT_HERSHEY_SIMPLEX, 0.4, (255, 255, 255), 1)

        bar = " | ".join("%s(%d)" % (k, v) for k, v in sorted(sug["counts"].items()))
        cv2.rectangle(frame, (0, frame.shape[0] - 60), (frame.shape[1], frame.shape[0]), (0, 0, 0), -1)
        cv2.putText(frame, sug["text"], (10, frame.shape[0] - 38),
                    cv2.FONT_HERSHEY_SIMPLEX, 0.6, (0, 255, 120), 2)
        unfair = ", ".join("%s(%d)" % (n, c) for n, c in sug.get("unfair", []))
        cv2.putText(frame, "UNFAIR? " + unfair, (10, frame.shape[0] - 14),
                    cv2.FONT_HERSHEY_SIMPLEX, 0.5, (0, 200, 255), 1)

        cv2.putText(frame, "scan %.2fs" % (time.time() - t0), (frame.shape[1] - 130, 24),
                    cv2.FONT_HERSHEY_SIMPLEX, 0.5, (200, 200, 200), 1)
        cv2.imshow("run", frame)
        k = cv2.waitKey(400) & 0xFF
        if k == ord("d"):
            show_labels = not show_labels
        elif k == ord("s"):
            cv2.imwrite("scan.png", frame)
            print("сохранено scan.png")
        elif k in (27, ord("q")):
            break
    cv2.destroyAllWindows()
