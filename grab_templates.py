# -*- coding: utf-8 -*-
"""Сбор шаблонов плиток в tpl/.

Клик по плитке на превью -> введите имя -> шаблон сохранён в tpl/<имя>.png.
Клавиша q — выход.
"""
import os

import cv2

import capture
import config


def _scaled(frame, maxside=900):
    h, w = frame.shape[:2]
    s = min(1.0, float(maxside) / max(h, w))
    if s < 1.0:
        return cv2.resize(frame, (int(w * s), int(h * s))), s
    return frame.copy(), 1.0


def main():
    frame = capture.grab_frame()
    if frame is None:
        print("кадр не получен: python capture.py")
        return
    tpl_dir = os.path.join(os.path.dirname(os.path.abspath(__file__)), "tpl")
    os.makedirs(tpl_dir, exist_ok=True)
    state = {"scale": 1.0}

    def on_mouse(event, mx, my, flags, param):
        if event != cv2.EVENT_LBUTTONDOWN:
            return
        fx, fy = int(mx / state["scale"]), int(my / state["scale"])
        half = int(config.HALF)
        side = 2 * half
        crop = frame[fy - half:fy - half + side, fx - half:fx - half + side]
        if crop.size == 0:
            print("клик вне кадра")
            return
        cv2.imshow("grab: crop", crop)
        name = input("имя плитки (пусто = отмена): ").strip()
        if not name:
            return
        path = os.path.join(tpl_dir, name + ".png")
        cv2.imwrite(path, crop)
        print("сохранён шаблон:", path)

    disp, s = _scaled(frame)
    state["scale"] = s
    cv2.namedWindow("grab_templates")
    cv2.setMouseCallback("grab_templates", on_mouse)
    print("клик по плитке -> ввести имя; q — выход")
    while True:
        cv2.imshow("grab_templates", disp)
        k = cv2.waitKey(50) & 0xFF
        if k == ord("q"):
            break
    cv2.destroyAllWindows()
