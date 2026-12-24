# -*- coding: utf-8 -*-
"""Калибровка: 1/3 лоток (рамка), 2/3 колоды (рамка), 3/3 поле (рамка + s).

Клавиши на этапах рамок:  +/– число ячеек, r — рамка заново,
Enter — записать и дальше, q/ESC — выход без записи.
На этапе поля: s — найти плитки автоматически, клик рядом с точкой — передвинуть,
клик по пустому — добавить точку, t — перекрасить ближайшую (светлая/затемнённая),
u — отменить последнее действие, c — очистить, +/- — окно поиска HALF.
"""

import sys

import cv2
import numpy as np

import config
from config import update_config


def _rect_cells(rect, cols):
    x0, y0, x1, y1 = rect
    step = (x1 - x0) / max(1, cols)
    cy = int((y0 + y1) / 2)
    return [(int(x0 + step * (i + 0.5)), cy) for i in range(cols)]


def _hud(img, lines):
    for i, s in enumerate(lines):
        cv2.putText(img, s, (10, 24 + 22 * i), cv2.FONT_HERSHEY_SIMPLEX,
                    0.55, (0, 0, 0), 3, cv2.LINE_AA)
        cv2.putText(img, s, (10, 24 + 22 * i), cv2.FONT_HERSHEY_SIMPLEX,
                    0.55, (0, 255, 255), 1, cv2.LINE_AA)


def _stage_rect(win, frame, title, start_rect, cols):
    rect = start_rect
    if rect is None or rect[2] - rect[0] < 40:
        r = cv2.selectROI(win, frame, showCrosshair=True)
        rect = tuple(int(v) for v in r)
    while True:
        img = frame.copy()
        if rect[2] - rect[0] > 0:
            cv2.rectangle(img, rect[:2], rect[2:], (0, 255, 0), 2)
            for i, (cx, cy) in enumerate(_rect_cells(rect, cols)):
                cv2.circle(img, (cx, cy), 6, (0, 200, 255), 2)
                cv2.putText(img, str(i), (cx + 8, cy - 8),
                            cv2.FONT_HERSHEY_SIMPLEX, 0.5, (0, 200, 255), 1)
        _hud(img, [title, "+/- yacheek: %d   r - ramka zanovo   Enter - ok" % cols])
        cv2.imshow(win, img)
        k = cv2.waitKey(30) & 0xFF
        if k in (ord("+"), ord("=")):
            cols += 1
        elif k == ord("-"):
            cols = max(1, cols - 1)
        elif k == ord("r"):
            r = cv2.selectROI(win, frame, showCrosshair=True)
            if r[2] and r[3]:
                rect = tuple(int(v) for v in r)
        elif k in (13, 10):
            return rect, cols
        elif k in (27, ord("q")):
            sys.exit("выход без записи")


class _BoardEditor:
    def __init__(self, frame, rect, pts, half):
        self.frame = frame
        self.rect = rect
        self.pts = [list(p) for p in pts]      # [x, y, is_dim]
        self.half = half
        self.drag = -1
        self.history = []
        self.mx, self.my = 0, 0

    def _nearest(self, x, y, r=28):
        best, bd = -1, r * r
        for i, p in enumerate(self.pts):
            d = (p[0] - x) ** 2 + (p[1] - y) ** 2
            if d < bd:
                bd, best = d, i
        return best

    def on_mouse(self, event, x, y, flags, param):
        self.mx, self.my = x, y
        if event == cv2.EVENT_LBUTTONDOWN:
            i = self._nearest(x, y)
            if i >= 0:
                self.history.append(["move", list(self.pts[i])])
                self.drag = i
        elif event == cv2.EVENT_MOUSEMOVE and self.drag >= 0:
            self.pts[self.drag][0], self.pts[self.drag][1] = x, y
        elif event == cv2.EVENT_LBUTTONUP:
            if self.drag >= 0:
                self.pts[self.drag][0], self.pts[self.drag][1] = x, y
                self.drag = -1
            else:
                gray = cv2.cvtColor(self.frame, cv2.COLOR_BGR2GRAY)
                g = int(gray[min(y, gray.shape[0]-1), min(x, gray.shape[1]-1)])
                is_dim = int(55 <= g < 130)
                self.history.append(["add"])
                self.pts.append([x, y, is_dim])

    def draw(self, img):
        cv2.rectangle(img, self.rect[:2], self.rect[2:], (0, 255, 0), 2)
        for i, (x, y, dim) in enumerate(self.pts):
            color = (0, 140, 255) if dim else (0, 255, 0)
            cv2.circle(img, (x, y), 5, color, 2)
            cv2.rectangle(img, (x - self.half, y - self.half),
                          (x + self.half, y + self.half), color, 1)
            cv2.putText(img, str(i), (x + 6, y - 6),
                        cv2.FONT_HERSHEY_SIMPLEX, 0.45, color, 1)


def _stage_board(win, frame):
    fh, fw = frame.shape[:2]
    start_rect = getattr(config, "BOARD_RECT", None)
    if start_rect and len(start_rect) == 4 and start_rect[2] - start_rect[0] > 50:
        rect = tuple(int(v) for v in start_rect)
    else:
        rect = (40, 130, fw - 40, fh - 320)
    half = int(getattr(config, "HALF", 32))
    pts = [[int(p[0]), int(p[1]), int(bool(p[2]))]
           for p in (getattr(config, "BOARD", None) or [])]
    ed = _BoardEditor(frame, rect, pts, half)
    cv2.setMouseCallback(win, ed.on_mouse)
    while True:
        img = frame.copy()
        ed.draw(img)
        _hud(img, [
            "3/3 POLE: s - plitki najduts sami; tyagaj tochki myshju",
            "s - poisk  t - perekrait blizhajshuju  u - undo  c - ochistit",
            "+/- HALF=%d   Enter - zapisat   q - vyhod bez zapisi" % half])
        cv2.imshow(win, img)
        k = cv2.waitKey(30) & 0xFF
        if k == ord("s"):
            found = vision_detect(frame, rect)
            ed.history.append(["replace", list(ed.pts)])
            ed.pts = [[int(x), int(y), int(dim)] for x, y, dim in found]
        elif k == ord("t"):
            i = ed._nearest(ed.mx, ed.my)
            if i >= 0:
                ed.history.append(["move", list(ed.pts[i])])
                ed.pts[i][2] = int(not ed.pts[i][2])
        elif k == ord("u"):
            if ed.history:
                act = ed.history.pop()
                if act[0] == "replace":
                    ed.pts = [list(p) for p in act[1]]
                elif act[0] == "add":
                    if ed.pts:
                        ed.pts.pop()
                elif act[0] == "move":
                    i = ed._nearest(*act[1][:2], r=2000)
                    if i >= 0:
                        ed.pts[i] = list(act[1])
        elif k == ord("c"):
            ed.history.append(["replace", list(ed.pts)])
            ed.pts = []
        elif k in (ord("+"), ord("=")):
            half = min(120, half + 2)
            ed.half = half
        elif k == ord("-"):
            half = max(10, half - 2)
            ed.half = half
        elif k in (13, 10):
            return [tuple(p) for p in ed.pts], rect, half
        elif k in (27, ord("q")):
            sys.exit("выход без записи")


def vision_detect(frame, rect):
    import vision
    return vision.detect_board_tiles(frame, rect)


def main():
    win = "calibrate"
    cv2.namedWindow(win, cv2.WINDOW_NORMAL)
    frame = None
    if frame is None:
        import capture
        frame = capture.grab_frame(getattr(config, "ADB_SERIAL", ""))
    fh, fw = frame.shape[:2]
    scale = min(1.0, 1000 / max(fh, 1))
    if scale < 1.0:
        frame = cv2.resize(frame, (int(fw * scale), int(fh * scale)))

    tray_rect, tray_cols = _stage_rect(
        win, frame, "1/3 LOTOK",
        getattr(config, "TRAY_RECT", None), int(getattr(config, "TRAY_COLS", 7)))
    deck_rect, deck_cols = _stage_rect(
        win, frame, "2/3 KOLODY (obe srazu)",
        getattr(config, "DECK_RECT", None), int(getattr(config, "DECK_COLS", 2)))
    board_pts, board_rect, half = _stage_board(win, frame)
    cv2.destroyAllWindows()

    update_config("TRAY_RECT", tray_rect)
    update_config("TRAY_COLS", tray_cols)
    update_config("DECK_RECT", deck_rect)
    update_config("DECK_COLS", deck_cols)
    update_config("BOARD", [list(map(int, p)) for p in board_pts])
    update_config("BOARD_RECT", board_rect)
    update_config("HALF", half)
    print("config.py записан: лоток %d ячеек, колоды %d, поле %d плиток" %
          (tray_cols, deck_cols, len(board_pts)))
