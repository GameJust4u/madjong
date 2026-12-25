# -*- coding: utf-8 -*-
"""Калибровка: только рамки. Поле детектируется из кадра само.

1/2 LOTOK: Esc — оставить прежний TRAY_RECT.
2/2 POLE:  r — рамка заново, Enter — сохранить, Esc — выход без сохранения.
"""
import cv2

import capture
import config
import vision


def _scaled(frame, maxside=900):
    h, w = frame.shape[:2]
    s = min(1.0, float(maxside) / max(h, w))
    if s < 1.0:
        return cv2.resize(frame, (int(w * s), int(h * s))), s
    return frame.copy(), 1.0


def _pick_roi(frame, title):
    disp, s = _scaled(frame)
    x, y, w, h = cv2.selectROI(title, disp, showCrosshair=False)
    if w == 0 or h == 0:
        return None
    return [int(round(x / s)), int(round(y / s)),
            int(round(w / s)), int(round(h / s))]


def save_board(frame, rect):
    if not rect:
        print("рамка поля не задана — сохранён только лоток")
        return
    config.update_config("BOARD_RECT", list(rect))
    excl = [(config.TRAY_RECT[0] - 6, config.TRAY_RECT[1] - 6,
             config.TRAY_RECT[2] + 12, config.TRAY_RECT[3] + 12)]
    tiles, W, H, bg = vision._detect_full(frame, excl, list(rect))
    if tiles:
        half = int(round(max(W, H) / 2.0)) + 2
        points = [[int(cx), int(cy), 0] for (cx, cy, w, h) in tiles]
        config.update_config({"HALF": half, "BOARD": points})
        print("поле: плиток %d (~%dx%d), HALF=%d, рамка %s" % (len(tiles), W, H, half, rect))
    else:
        print("в рамке поля плитки не найдены — сохранена только рамка; запустите autocal")


def main():
    frame = capture.grab_frame()
    if frame is None:
        print("кадр не получен: запустите python capture.py для диагностики")
        return
    tray = _pick_roi(frame, "1/2 LOTOK (Esc = ostatit staryy)")
    if tray:
        config.update_config("TRAY_RECT", tray)
        print("лоток сохранён:", tray)
    else:
        print("лоток: оставлен прежний", config.TRAY_RECT)

    rect = list(config.BOARD_RECT) if config.BOARD_RECT[2] > 0 else None
    cv2.namedWindow("pole")
    while True:
        disp, s = _scaled(frame)
        if rect:
            x, y, w, h = [int(v * s) for v in rect]
            cv2.rectangle(disp, (x, y), (x + w, y + h), (0, 255, 0), 2)
        cv2.putText(disp, "r-ramka zanovo  Enter-sohranit  Esc-vyhod",
                    (5, 18), cv2.FONT_HERSHEY_SIMPLEX, 0.45, (255, 255, 255), 1, cv2.LINE_AA)
        cv2.imshow("pole", disp)
        k = cv2.waitKey(30) & 0xFF
        if k in (13, 10):
            save_board(frame, rect)
            break
        elif k == 27:
            print("выход без сохранения поля")
            break
        elif k == ord("r"):
            r = _pick_roi(frame, "2/2 POLE")
            if r:
                rect = r
    cv2.destroyAllWindows()


if __name__ == "__main__":
    main()
