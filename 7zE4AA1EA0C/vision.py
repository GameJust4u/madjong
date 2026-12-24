# -*- coding: utf-8 -*-
"""Распознавание: шаблоны, матчинг по ячейкам, автообнаружение плиток поля."""

import glob
import os
import re

import cv2
import numpy as np

try:
    import config
except Exception:
    config = None


def _cfg(name, default):
    return getattr(config, name, default) if config is not None else default


def load_templates(tpl_dir=None):
    tpl_dir = tpl_dir or _cfg("TPL_DIR", "tpl")
    out = {}
    for path in sorted(glob.glob(os.path.join(tpl_dir, "*.png"))):
        stem = os.path.splitext(os.path.basename(path))[0]
        name = re.sub(r"[_-]?\d+$", "", stem)
        img = cv2.imread(path, cv2.IMREAD_COLOR)
        if img is None or img.size == 0:
            continue
        out.setdefault(name, []).append(img)
    return out


def _match_one(region, tpl):
    rh, rw = region.shape[:2]
    th, tw = tpl.shape[:2]
    if th > rh or tw > rw:
        s = min(rh / th, rw / tw)
        if s < 0.55:
            return -1.0
        tpl = cv2.resize(tpl, (max(1, int(tw * s)), max(1, int(th * s))))
    best = -1.0
    for s in (0.8, 0.9, 1.0, 1.1):
        h, w = tpl.shape[:2]
        t2 = cv2.resize(tpl, (max(1, int(w * s)), max(1, int(h * s))))
        if t2.shape[0] > rh or t2.shape[1] > rw:
            continue
        res = cv2.matchTemplate(region, t2, cv2.TM_CCOEFF_NORMED)
        m = float(res.max())
        if m > best:
            best = m
    return best


def classify_cell(frame, cx, cy, half, templates):
    """Лучшее совпадение в окне поиска вокруг центра. -> (name|None, score)"""
    H, W = frame.shape[:2]
    r = int(half * 1.5)
    x0, y0 = max(0, cx - r), max(0, cy - r)
    x1, y1 = min(W, cx + r), min(H, cy + r)
    if x1 - x0 < 8 or y1 - y0 < 8 or not templates:
        return None, -1.0
    region = frame[y0:y1, x0:x1]
    best_name, best_score = None, -1.0
    for name, variants in templates.items():
        sc = max(_match_one(region, t) for t in variants)
        if sc > best_score:
            best_score, best_name = sc, name
    return best_name, best_score


def is_empty_cell(frame, cx, cy, half):
    """Тёмная однородная ячейка = пусто."""
    H, W = frame.shape[:2]
    x0, y0 = max(0, cx - half), max(0, cy - half)
    x1, y1 = min(W, cx + half), min(H, cy + half)
    cell = frame[y0:y1, x0:x1]
    if cell.size == 0:
        return True
    g = cv2.cvtColor(cell, cv2.COLOR_BGR2GRAY)
    return float(g.mean()) < float(_cfg("EMPTY_MEAN", 90.0))


def _grid_split(mask, bbox, single_area, min_fill=0.30):
    """Слипшийся кластер режется сеткой; пустые клетки отбрасываются."""
    x, y, w, h = bbox
    n = max(1, int(round(cv2.contourArea(np.array([[x,y],[x+w,y],[x+w,y+h],[x,y+h]], np.float32))) / single_area))
    cols = int(np.ceil(np.sqrt(n)))
    rows = int(np.ceil(n / cols))
    cw, ch = w / cols, h / rows
    pts = []
    for r in range(rows):
        for c in range(cols):
            sx, sy = int(x + c * cw), int(y + r * ch)
            cell = mask[sy:int(y + (r + 1) * ch), sx:int(x + (c + 1) * cw)]
            if cell.size and cell.mean() / 255.0 >= min_fill:
                pts.append((sx + int(cw / 2), sy + int(ch / 2)))
    return pts


def detect_board_tiles(frame, rect):
    """Плитки поля в рамке. -> [(x, y, is_dim), ...] в координатах кадра."""
    x0, y0, x1, y1 = [int(v) for v in rect]
    x0, y0 = max(0, x0), max(0, y0)
    roi = frame[y0:y1, x0:x1]
    if roi.size == 0:
        return []
    gray = cv2.cvtColor(roi, cv2.COLOR_BGR2GRAY)
    sat = cv2.cvtColor(roi, cv2.COLOR_BGR2HSV)[:, :, 1]

    bright = ((gray >= 135) & (sat < 95)).astype(np.uint8) * 255
    dim = ((gray >= 55) & (gray < 130) & (sat < 95)).astype(np.uint8) * 255
    # у затемнённого слоя вырезаем светлые зоны с запасом
    dim[cv2.dilate(bright, np.ones((9, 9), np.uint8)) > 0] = 0

    kernel = np.ones((5, 5), np.uint8)
    pts = []
    for mask, is_dim in ((bright, False), (dim, True)):
        m = cv2.morphologyEx(mask, cv2.MORPH_CLOSE, kernel)
        contours, _ = cv2.findContours(m, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
        if not contours:
            continue
        areas = sorted(cv2.contourArea(c) for c in contours)
        single = areas[len(areas) // 2] if areas else 0
        for c in contours:
            a = cv2.contourArea(c)
            if a < 0.35 * single:
                continue
            x, y, w, h = cv2.boundingRect(c)
            if a > 1.6 * single:
                pts += _grid_split(m, (x, y, w, h), single)
            else:
                pts.append((x + w // 2, y + h // 2))
    return [(px + x0, py + y0, is_dim) for px, py in pts]
