# -*- coding: utf-8 -*-
"""Рабочий режим: кадр + отдельное окно подсказок (русский текст).

Кадр: только пульсирующая подсветка предложенной пары.
Панель: белое окно с чёрным текстом — действие, пара, счётчики,
неопознанные плитки, список сомнительных видов.
Текст рисуется через PIL системным шрифтом Windows (кириллица);
если pillow не установлен — откат к латинскому транслиту (cv2).
s — сохранить текущий кадр, q — выход.
"""
import math
import os
import time

import cv2
import numpy as np

import capture
import vision
import solver
import config

PANEL_W, PANEL_H = 520, 720
MARGIN = 14

_T = (0, 0, 0)          # основной текст
_DIM = (110, 110, 110)  # вторичный
_OK = (0, 110, 0)       # действие без проблем
_WARN = (0, 0, 180)     # предупреждение
_HDR = (150, 60, 0)     # заголовок панели
_SEP = "-" * 34

_FONT_CANDIDATES = [
    "pt_sansregular.ttf",
    "C:/Windows/Fonts/segoeui.ttf",
    "C:/Windows/Fonts/arial.ttf",
    "C:/Windows/Fonts/times.ttf",
]
_fonts = {}
_pil_ok = None
_fallback_warned = False

_RU = {"а": "a", "б": "b", "в": "v", "г": "g", "д": "d", "е": "e", "ё": "e",
       "ж": "zh", "з": "z", "и": "i", "й": "y", "к": "k", "л": "l", "м": "m",
       "н": "n", "о": "o", "п": "p", "р": "r", "с": "s", "т": "t", "у": "u",
       "ф": "f", "х": "h", "ц": "c", "ч": "ch", "ш": "sh", "щ": "sch",
       "ъ": "", "ы": "y", "ь": "", "э": "e", "ю": "yu", "я": "ya"}


def _ascii(txt):
    out = []
    for ch in str(txt):
        lo = ch.lower()
        if lo in _RU:
            tr = _RU[lo]
            out.append(tr.upper() if ch.isupper() and tr else tr)
        elif ord(ch) < 128:
            out.append(ch)
        else:
            out.append("?")
    return "".join(out)


def _wrap_ascii(text, limit):
    words = str(text).split()
    lines, cur = [], ""
    for w in words:
        cand = (cur + " " + w).strip()
        if len(cand) > limit and cur:
            lines.append(cur)
            cur = w
        else:
            cur = cand
    if cur:
        lines.append(cur)
    return lines or [""]


def _pil():
    global _pil_ok, _fallback_warned
    if _pil_ok is None:
        try:
            import PIL  # noqa: F401
            _pil_ok = True
        except ImportError:
            _pil_ok = False
            if not _fallback_warned:
                print("run: pillow не найден — панель на транслите. "
                      "Установите: pip install pillow")
                _fallback_warned = True
    return _pil_ok


def _size(scale):
    return max(14, int(round(36 * scale)))


def _font(px):
    if px in _fonts:
        return _fonts[px]
    from PIL import ImageFont
    f = None
    for cand in _FONT_CANDIDATES:
        try:
            f = ImageFont.truetype(cand, px)
            break
        except Exception:
            continue
    _fonts[px] = f
    return f


def _wrap_px(draw, text, font, maxw):
    words = str(text).split()
    lines, cur = [], ""
    for w in words:
        cand = (cur + " " + w).strip()
        if cur and draw.textlength(cand, font=font) > maxw:
            lines.append(cur)
            cur = w
        else:
            cur = cand
    if cur:
        lines.append(cur)
    return lines or [""]


def _panel_pil(lines):
    from PIL import Image, ImageDraw
    img = Image.new("RGB", (PANEL_W, PANEL_H), (255, 255, 255))
    d = ImageDraw.Draw(img)
    y = MARGIN + 4
    overflow = False
    for text, scale, color in lines:
        px = _size(scale)
        f = _font(px) or _font(_size(0.5))
        if f is None:
            return None
        col = (color[2], color[1], color[0])
        for row in _wrap_px(d, text, f, PANEL_W - 2 * MARGIN):
            if y + px > PANEL_H - 10:
                overflow = True
                break
            d.text((MARGIN, y), row, font=f, fill=col)
            y += px + 5
        if overflow:
            break
        y += 3
    if overflow:
        d.text((MARGIN, PANEL_H - 28), "...",
               font=_font(_size(0.5)), fill=(120, 120, 120))
    return cv2.cvtColor(np.asarray(img), cv2.COLOR_RGB2BGR)


def _panel_cv(lines):
    img = np.full((PANEL_H, PANEL_W, 3), 255, np.uint8)
    y = MARGIN + 16
    for text, scale, color in lines:
        cv2.putText(img, _ascii(text), (MARGIN, y), cv2.FONT_HERSHEY_SIMPLEX,
                    scale, color, 1 if scale < 0.52 else 2, cv2.LINE_AA)
        y += 22
        if y > PANEL_H - 12:
            break
    return img


def _panel(lines):
    if _pil():
        img = _panel_pil(lines)
        if img is not None:
            return img
    return _panel_cv(lines)


def _panel_lines(sug, board, tray):
    lines = [("ПОДСКАЗКА", 0.75, _HDR),
             (_SEP, 0.5, _DIM),
             (sug.get("action", "?"), 0.72,
              _WARN if sug.get("unfair") else _OK)]
    if sug.get("tiles"):
        lines.append(("Пара:", 0.65, _T))
        for t in sug["tiles"]:
            lines.append(("  %s  (%d,%d)" % (t.get("name", "?"),
                                             t.get("x", 0), t.get("y", 0)),
                          0.65, _T))
    lines.append((_SEP, 0.5, _DIM))
    unk = [b for b in board if b[0] == "?"]
    lines.append(("Поле: %d    Лоток: %d" % (len(board), len(tray)), 0.65, _T))
    if unk:
        coords = " ".join("(%d,%d)" % (b[1], b[2]) for b in unk)
        lines.append(("Неопознано: %d" % len(unk), 0.65, _WARN))
        for row in _wrap_ascii(coords, 38):
            lines.append(("  " + row, 0.5, _DIM))
    else:
        lines.append(("Неопознано: 0", 0.65, _OK))
    if sug.get("unfair"):
        lines.append(("Сомнительно:", 0.7, _WARN))
        for nm, c in sug["unfair"]:
            lines.append(("  %s (%d)" % (nm, c), 0.65, _WARN))
    lines.append((_SEP, 0.5, _DIM))
    lines.append(("s — сохранить кадр    q — выход", 0.5, _DIM))
    return lines


def _scaled(frame, maxside=900):
    h, w = frame.shape[:2]
    s = min(1.0, float(maxside) / max(h, w))
    if s < 1.0:
        return cv2.resize(frame, (int(w * s), int(h * s))), s
    return frame.copy(), 1.0


def main():
    frame = capture.grab_frame()
    if frame is None:
        print("run: кадр не получен — проверьте python capture.py")
        return
    cv2.namedWindow("run")
    cv2.namedWindow("hints")
    print("run: s — сохранить кадр, q — выход")
    n = 0
    while True:
        frame = capture.grab_frame()
        if frame is None:
            time.sleep(0.2)
            continue
        board = vision.scan_board(frame)
        tray = vision.scan_tray(frame)
        try:
            decks = vision.scan_decks(frame)
        except Exception:
            decks = []
        sug = solver.suggest(tray, decks, board)

        disp, s = _scaled(frame)
        pulse = 0.5 + 0.5 * abs(math.sin(time.time() * 3))
        for t in sug["tiles"]:
            cx, cy = int(t["x"] * s), int(t["y"] * s)
            col = (0, int(90 + 140 * pulse), int(255 - 90 * pulse))
            cv2.rectangle(disp, (cx - config.HALF - 3, cy - config.HALF - 3),
                          (cx + config.HALF + 3, cy + config.HALF + 3),
                          col, 3)
        cv2.imshow("run", disp)
        cv2.moveWindow("run", 0, 0)
        cv2.imshow("hints", _panel(_panel_lines(sug, board, tray)))
        cv2.moveWindow("hints", disp.shape[1] + 20, 0)
        k = cv2.waitKey(60) & 0xFF
        if k == ord("q"):
            break
        elif k == ord("s"):
            fn = "run_frame_%d.png" % n
            cv2.imwrite(fn, frame)
            n += 1
    cv2.destroyAllWindows()


if __name__ == "__main__":
    main()
