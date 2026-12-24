# -*- coding: utf-8 -*-
"""Снятие шаблонов: клик по центру плитки сохраняет клетку в tpl/<имя>.png.

Клавиши: n — следующее имя, p — предыдущее, b — вернуться к свежему кадру,
q — выход. Список имён внизу окна.
"""

import os

import cv2

import config
import capture

NAMES = ["ball", "gift", "hat", "sock", "bell", "snowglobe", "lantern",
         "cup", "wreath", "gingerbread", "bag", "holly", "candy",
         "mitten", "stocking"]


def _next_path(name):
    d = getattr(config, "TPL_DIR", "tpl")
    os.makedirs(d, exist_ok=True)
    i = 1
    while True:
        p = os.path.join(d, "%s_%d.png" % (name, i))
        if not os.path.exists(p):
            return p
        i += 1


def main():
    win = "grab templates"
    cv2.namedWindow(win, cv2.WINDOW_NORMAL)
    state = {"ni": 0, "frame": None}
    half = int(getattr(config, "HALF", 32))

    def on_mouse(event, x, y, flags, param):
        if event == cv2.EVENT_LBUTTONDOWN and state["frame"] is not None:
            name = NAMES[state["ni"] % len(NAMES)]
            crop = state["frame"][max(0, y - half):y + half,
                                  max(0, x - half):x + half]
            if crop.size:
                p = _next_path(name)
                cv2.imwrite(p, crop)
                print("сохранено", p)

    cv2.setMouseCallback(win, on_mouse)
    state["frame"] = capture.grab_frame(getattr(config, "ADB_SERIAL", ""))
    while True:
        img = state["frame"].copy()
        msg = "%d/%d  %s   n - sledujushee  p - predydushee  b - novyj kadr  q - vyhod" % (
            state["ni"] % len(NAMES) + 1, len(NAMES), NAMES[state["ni"] % len(NAMES)])
        cv2.rectangle(img, (0, img.shape[0] - 34), (img.shape[1], img.shape[0]), (0, 0, 0), -1)
        cv2.putText(img, msg, (10, img.shape[0] - 12),
                    cv2.FONT_HERSHEY_SIMPLEX, 0.55, (0, 255, 255), 1)
        cv2.imshow(win, img)
        k = cv2.waitKey(50) & 0xFF
        if k == ord("n"):
            state["ni"] += 1
        elif k == ord("p"):
            state["ni"] -= 1
        elif k == ord("b"):
            state["frame"] = capture.grab_frame(getattr(config, "ADB_SERIAL", ""))
        elif k in (27, ord("q")):
            break
    cv2.destroyAllWindows()
