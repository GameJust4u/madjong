# -*- coding: utf-8 -*-
"""Детектор плиток и распознавание по шаблонам (v14.0).

Главное отличие от v13.x: scan_board больше НЕ читает статические точки
из config — плитки поля каждый кадр находятся прямо в кадре тем же
механизмом, что в autotpl (тело плитки -> компоненты -> размер -> центры).
Смена размера окна или уровня больше не ломает поле; перекалибровка
сводится к рамке (autocal / calibrate).

Распознавание: масочный NCC, как в autotpl. Шаблоны читаются с альфа-
каналом (IMREAD_UNCHANGED); старые BGR-шаблоны получают маску тела
автоматически (Otsu). Шаблон приводится к размеру вырезки — HALF на
совпадение не влияет.

Слои: затемнённые полоски (закрытые другими плитками) не кликабельны
и в scan_board не возвращаются — только полные плитки.

Сохранён прежний API: detect_tiles (масочная детекция по точкам — для
calibrate/debug), recognize, scan_tray, scan_decks, brightness_at,
templates_count, reload_templates.
"""
import os

import cv2
import numpy as np

_TPL_CACHE = {"dir": None, "items": None}

MIN_COMP_AREA = 250          # нижняя граница площади компонента-кандидата
FULL_K = 0.78                # компонент меньше, чем 0.78 от размера плитки — обрывок
CREAM_SAT, CREAM_FRAC = 70, 0.30   # критерий «похожа на плитку»
SCORE_FULL = 0.85            # безусловное принятие имени
SCORE_SOFT, MARGIN_SOFT = 0.60, 0.10  # принятие с отрывом от второго шаблона


def _cfgget(cfg, name, default):
    return getattr(cfg, name, default) if cfg is not None else default


def _rects_overlap(a, b):
    ax, ay, aw, ah = a
    bx, by, bw, bh = b
    return ax < bx + bw and ax + aw > bx and ay < by + bh and ay + ah > by


def _tile_like(patch, bg):
    hsv = cv2.cvtColor(patch, cv2.COLOR_BGR2HSV)
    s, v = hsv[..., 1], hsv[..., 2]
    v_min = max(60.0, bg * 2.0)          # светлые и затемнённые плитки
    return float(((s < CREAM_SAT) & (v > v_min)).mean()) >= CREAM_FRAC


def _detect_full(frame, exclude=None, rect=None):
    """Полные плитки в кадре: (tiles, W, H, bg).

    tiles: [(cx, cy, w, h)] в координатах кадра; центры берутся из рамок
    компонент, поэтому у нахлёстнутых плиток не «плывут».
    exclude: список прямоугольников (x, y, w, h), чьи плитки не возвращать.
    """
    fh, fw = frame.shape[:2]
    if rect is not None:
        x, y, w, h = rect
        x, y = max(0, int(x)), max(0, int(y))
        w, h = min(int(w), fw - x), min(int(h), fh - y)
        if w <= 20 or h <= 20:
            return [], 0, 0, 0.0
        roi = frame[y:y + h, x:x + w]
        off_x, off_y = x, y
    else:
        roi = frame
        off_x, off_y = 0, 0

    gray = cv2.cvtColor(roi, cv2.COLOR_BGR2GRAY).astype(np.float32)
    bg = float(np.percentile(gray, 8))
    # маска «кремового лица»: низкая насыщенность + достаточная яркость.
    # Красные бары, зелёные стопки и тёмный фон отсекаются по построению,
    # поэтому плитки не сливаются с декором в один компонент.
    hsv = cv2.cvtColor(roi, cv2.COLOR_BGR2HSV)
    s_ch, v_ch = hsv[..., 1].astype(np.float32), hsv[..., 2].astype(np.float32)
    v_min = max(60.0, bg * 2.0)
    m = ((s_ch < CREAM_SAT) & (v_ch > v_min)).astype(np.uint8) * 255
    m = cv2.morphologyEx(m, cv2.MORPH_OPEN, np.ones((3, 3), np.uint8))
    ff = cv2.bitwise_not(m)
    tmp = np.zeros((m.shape[0] + 2, m.shape[1] + 2), np.uint8)
    cv2.floodFill(ff, tmp, (0, 0), 255)
    filled = cv2.bitwise_or(m, cv2.bitwise_not(ff))
    filled = cv2.morphologyEx(filled, cv2.MORPH_OPEN, np.ones((3, 3), np.uint8))

    n, _, stats, _ = cv2.connectedComponentsWithStats(filled, 8)
    comps = [tuple(int(v) for v in stats[i][:4]) for i in range(1, n)
             if stats[i][4] >= MIN_COMP_AREA]
    if not comps:
        return [], 0, 0, bg

    # размер плитки: высота — по полноростовым компонентам, ширина — только
    # среди «почти квадратных» (полоски-обрывки шириной в полплитки медиану
    # не тянут); слитые пары отсекаются верхней границей.
    heights = [c[3] for c in comps if c[3] >= 40]
    if not heights:
        return [], 0, 0, bg
    H0 = float(np.median(heights))
    cands = [c for c in comps
             if c[3] >= 0.7 * H0 and 0.7 * H0 <= c[2] <= 1.3 * H0]
    if not cands:
        return [], 0, 0, bg
    W = int(round(float(np.median([c[2] for c in cands]))))
    H = int(round(float(np.median([c[3] for c in cands]))))
    if not (20 <= W <= fw // 3 and 20 <= H <= fh // 3):
        return [], 0, 0, bg

    excl = exclude or []
    tiles = []
    for (bx, by, bw, bh) in comps:
        if bw < FULL_K * W or bh < FULL_K * H or bw > 1.7 * W or bh > 1.7 * H:
            continue
        cx, cy = off_x + bx + bw / 2.0, off_y + by + bh / 2.0
        if any(_rects_overlap((off_x + bx, off_y + by, bw, bh), e) for e in excl):
            continue
        if _tile_like(roi[by:by + bh, bx:bx + bw], bg):
            tiles.append((cx, cy, bw, bh))
    return tiles, W, H, bg


# ----------------------- распознавание -----------------------

def _ncc_masked(a, b, sel):
    a = a[sel].astype(np.float32)
    b = b[sel].astype(np.float32)
    if a.size < 40:
        return 0.0
    a -= float(a.mean())
    b -= float(b.mean())
    d = float(np.sqrt((a * a).sum() * (b * b).sum()))
    return float((a * b).sum() / d) if d > 1e-6 else 0.0


def _load_templates(tpl_dir):
    if _TPL_CACHE["dir"] == tpl_dir and _TPL_CACHE["items"] is not None:
        return _TPL_CACHE["items"]
    items = []
    if tpl_dir and os.path.isdir(tpl_dir):
        for fn in sorted(os.listdir(tpl_dir)):
            if not fn.lower().endswith((".png", ".jpg", ".jpeg", ".bmp")):
                continue
            img = cv2.imread(os.path.join(tpl_dir, fn), cv2.IMREAD_UNCHANGED)
            if img is None:
                continue
            name = os.path.splitext(fn)[0]
            if img.ndim == 3 and img.shape[2] == 4:
                bgr = img[..., :3]
                alpha = img[..., 3]
                mask = ((alpha > 0).astype(np.uint8) * 255 if alpha.max() <= 1
                        else (alpha > 127).astype(np.uint8) * 255)
            else:
                bgr = img if img.ndim == 3 else cv2.cvtColor(img, cv2.COLOR_GRAY2BGR)
                g = cv2.cvtColor(bgr, cv2.COLOR_BGR2GRAY)
                _, mask = cv2.threshold(g, 0, 255,
                                        cv2.THRESH_BINARY + cv2.THRESH_OTSU)
            g = cv2.cvtColor(bgr, cv2.COLOR_BGR2GRAY)
            items.append((name, g, mask))
    _TPL_CACHE["dir"] = tpl_dir
    _TPL_CACHE["items"] = items
    return items


def templates_count():
    return len(_load_templates(_tpl_dir()))


def reload_templates():
    _TPL_CACHE["dir"] = None
    _TPL_CACHE["items"] = None


_SCALE_CACHE = {}


def _scale_variants(name, tg, tm, w, h):
    """Шаблон -> варианты масштаба под вырезку w×h (с кешем).

    Шаблоны сняты вместе с 3D-боковиной (выше плитки), поэтому
    масштабируем по ширине с сохранением пропорций и даём матчеру
    выбрать лучший вертикальный срез.
    """
    key = (name, int(w), int(h))
    hit = _SCALE_CACHE.get(key)
    if hit is not None:
        return hit
    th = max(h, int(round(tg.shape[0] * float(w) / tg.shape[1])))
    t = cv2.resize(tg, (w, th), interpolation=cv2.INTER_AREA)
    m = cv2.resize(tm, (w, th), interpolation=cv2.INTER_NEAREST)
    m = cv2.erode(m, np.ones((5, 5), np.uint8))   # кант из сравнения прочь
    sel = m > 0
    if int(sel.sum()) < 40:
        sel = np.ones((th, w), bool)
    variants = []
    step = 1 if th <= h + 3 else 2
    for dy in range(0, th - h + 1, step):
        variants.append((t[dy:dy + h], sel[dy:dy + h]))
    if not variants:
        variants = [(cv2.resize(tg, (w, h), interpolation=cv2.INTER_AREA),
                     np.ones((h, w), bool))]
    _SCALE_CACHE[key] = variants
    return variants


def _match_bbox(frame, x, y, w, h, tpls):
    """Сравнение вырезки (рамка тела плитки) со всеми шаблонами.

    Возвращает (name, score, margin). Имя даётся при score >= 0.85 либо
    при score >= 0.60 с отрывом от второго шаблона >= 0.10.
    """
    crop = frame[y:y + h, x:x + w]
    if crop.size == 0 or not tpls:
        return "?", 0.0, 0.0
    g = cv2.cvtColor(crop, cv2.COLOR_BGR2GRAY)
    best_name, best_v, second = "?", -1.0, -1.0
    for (name, tg, tm) in tpls:
        for (t, sel) in _scale_variants(name, tg, tm, w, h):
            v = _ncc_masked(t, g, sel)
            if v > best_v:
                second, best_v, best_name = best_v, v, name
            elif v > second:
                second = v
    margin = best_v - second if second >= 0 else 1.0
    ok = best_v >= SCORE_FULL or (best_v >= SCORE_SOFT and margin >= MARGIN_SOFT)
    return (best_name if ok else "?"), round(best_v, 3), round(margin, 3)


def recognize(frame, points, half, tpl_dir, thresh=None, with_score=False):
    """points: [(x, y, is_dim)] -> [(name, x, y, is_dim[, score, scale])].

    Совместим со старым API, но сравнение теперь масочное: вокруг точки
    заново ищется тело плитки, поэтому полуточки не сбивают результат.
    Параметр thresh ниже 1.0 трактуется как минимальный score; прежний
    целочисленный порог разницы игнорируется (логика другая).
    """
    tpls = _load_templates(tpl_dir)
    side = max(8, 2 * int(half))
    out = []
    for (x, y, dim) in points:
        x0, y0 = int(x - half), int(y - half)
        box = frame[max(0, y0):y0 + side, max(0, x0):x0 + side]
        tiles, _, _, _ = _detect_full(box) if box.size else ([], 0, 0, 0.0)
        if tiles:
            cx, cy, w, h = max(tiles, key=lambda t: t[2] * t[3])
            bx = max(0, x0) + int(cx - w / 2.0)
            by = max(0, y0) + int(cy - h / 2.0)
            bw, bh = w, h
        else:
            bx, by, bw, bh = max(0, x0), max(0, y0), side, side
        name, score, margin = _match_bbox(frame, bx, by, bw, bh, tpls)
        if thresh is not None and 0.0 < thresh <= 1.0:
            if score < thresh:
                name = "?"
        if with_score:
            out.append((name, int(x), int(y), bool(dim),
                        score, round(min(2.0, bw / float(side)), 2)))
        else:
            out.append((name, int(x), int(y), bool(dim)))
    return out


# ----------------------- сканирование зон -----------------------

def _excludes_from_cfg(cfg, *skip):
    excl = []
    for key, getter in (("TRAY_RECT", "TRAY_RECT"), ("DECK_RECT", "DECK_RECT"),
                        ("BOARD_RECT", "BOARD_RECT")):
        if key in skip:
            continue
        r = getattr(cfg, getter, None)
        if r and r[2] > 0 and r[3] > 0:
            excl.append((int(r[0]) - 6, int(r[1]) - 6,
                         int(r[2]) + 12, int(r[3]) + 12))
    return excl


def _board_rect(cfg):
    rect = getattr(cfg, "BOARD_RECT", None) if cfg is not None else None
    if rect is None:
        import config as _c
        rect = _c.BOARD_RECT
    return list(rect) if rect and rect[2] > 0 and rect[3] > 0 else None


def scan_board(frame, cfg=None):
    """Плитки поля из кадра: [(name, x, y, is_dim=False)]."""
    if cfg is None:
        import config as _c
        cfg = _c
    rect = _board_rect(cfg)
    excl = _excludes_from_cfg(cfg, "BOARD_RECT")
    tiles, W, H, bg = _detect_full(frame, excl, rect)
    if not tiles:
        return []
    # HALF обновляется в памяти под фактический размер плитки;
    # записать его в config навсегда — autocal или calibrate.
    half_new = int(round(max(W, H) / 2.0)) + 2
    try:
        if abs(int(getattr(cfg, "HALF", 0)) - half_new) >= 2:
            setattr(cfg, "HALF", half_new)
    except Exception:
        pass
    tpls = _load_templates(_tpl_dir())
    out = []
    for (cx, cy, w, h) in tiles:
        name, _, _ = _match_bbox(frame, int(cx - w / 2.0), int(cy - h / 2.0),
                                 w, h, tpls)
        out.append((name, int(cx), int(cy), False))
    return out


def _scan_zone(frame, rect, cfg, own):
    """Детекция полных плиток в зоне; если компонентный способ не сработал
    (зона с плотным декором) — откат на старую масочную детекцию по точкам."""
    if not rect or rect[2] <= 0 or rect[3] <= 0:
        return []
    tiles, _, _, _ = _detect_full(frame, _excludes_from_cfg(cfg, own), list(rect))
    tpls = _load_templates(_tpl_dir())
    if tiles:
        out = []
        for (cx, cy, w, h) in tiles:
            name, _, _ = _match_bbox(frame, int(cx - w / 2.0), int(cy - h / 2.0),
                                     w, h, tpls)
            out.append((name, int(cx), int(cy), False))
        return out
    half = int(_cfgget(cfg, "HALF", 32))
    pts = detect_tiles(frame, list(rect), cfg, forced_dim=False)
    return recognize(frame, pts, half, _tpl_dir())


def scan_tray(frame, cfg=None):
    if cfg is None:
        import config as _c
        cfg = _c
    return _scan_zone(frame, getattr(cfg, "TRAY_RECT", None), cfg, "TRAY_RECT")


def scan_decks(frame, cfg=None):
    if cfg is None:
        import config as _c
        cfg = _c
    return _scan_zone(frame, getattr(cfg, "DECK_RECT", None), cfg, "DECK_RECT")

# ----------------------- старая детекция по точкам -----------------------

def _tile_area(half):
    return (2 * half) ** 2


def _cell_mean(mask_or_gray, cx, cy, half):
    x0 = max(0, int(cx - half))
    y0 = max(0, int(cy - half))
    cell = mask_or_gray[y0:y0 + 2 * half, x0:x0 + 2 * half]
    if cell.size == 0:
        return 0.0
    return float(cell.mean())


def _dedupe(points, min_dist):
    out = []
    for p in sorted(points, key=lambda q: (q[1], q[0])):
        if all((p[0] - q[0]) ** 2 + (p[1] - q[1]) ** 2 >= min_dist ** 2 for q in out):
            out.append(p)
    return out


def _centers_from_mask(mask, half, min_frac, max_frac, gray, empty_mean):
    area_t = _tile_area(half)
    cnts, _ = cv2.findContours(mask, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
    out = []
    for c in cnts:
        a = cv2.contourArea(c)
        if a < area_t * min_frac:
            continue
        x, y, w, h = cv2.boundingRect(c)
        if a > area_t * max_frac:
            cols = max(1, int(round(w / (2.0 * half))))
            rows = max(1, int(round(h / (2.0 * half))))
            px, py = w / cols, h / rows
            for r in range(rows):
                for cc in range(cols):
                    cx = x + (cc + 0.5) * px
                    cy = y + (r + 0.5) * py
                    if _cell_mean(mask, cx, cy, half) > 64:
                        if _cell_mean(gray, cx, cy, half) >= empty_mean:
                            out.append((int(cx), int(cy)))
        else:
            m = cv2.moments(c)
            if m["m00"]:
                out.append((int(m["m10"] / m["m00"]), int(m["m01"] / m["m00"])))
    return _dedupe(out, half)


def detect_tiles(frame, rect=None, cfg=None, forced_dim=None):
    """Масочная детекция по статическим точкам (для calibrate/debug)."""
    half = int(_cfgget(cfg, "HALF", 32))
    empty_mean = int(_cfgget(cfg, "EMPTY_MEAN", 60))
    if rect is not None:
        x, y, w, h = rect
        roi = frame[y:y + h, x:x + w]
    else:
        roi = frame
    if roi.size == 0:
        return []
    gray = cv2.cvtColor(roi, cv2.COLOR_BGR2GRAY)

    bg = float(np.percentile(gray, 8))
    bright_thr = int(min(int(_cfgget(cfg, "BRIGHT_THR", 165)), max(60.0, bg * 3.2)))
    dim_hi = int(min(int(_cfgget(cfg, "DIM_HI", 128)), bright_thr - 15))
    dim_lo = int(max(20, min(int(_cfgget(cfg, "DIM_LO", 55)), bg * 1.3)))

    kernel = np.ones((5, 5), np.uint8)
    mb = cv2.morphologyEx((gray >= bright_thr).astype(np.uint8) * 255,
                          cv2.MORPH_CLOSE, kernel)
    mb = cv2.morphologyEx(mb, cv2.MORPH_OPEN, np.ones((3, 3), np.uint8))
    bright = _centers_from_mask(mb, half, 0.25, 2.2, gray, empty_mean)

    md = ((gray >= dim_lo) & (gray <= dim_hi)).astype(np.uint8) * 255
    md = cv2.morphologyEx(md, cv2.MORPH_CLOSE, kernel)
    md = cv2.morphologyEx(md, cv2.MORPH_OPEN, np.ones((3, 3), np.uint8))
    if mb.any():
        grown = cv2.dilate(mb, np.ones((9, 9), np.uint8))
        md = cv2.bitwise_and(md, cv2.bitwise_not(grown))
    dim = _centers_from_mask(md, half, 0.20, 2.2, gray, empty_mean)

    bright_arr = np.array(bright, dtype=np.int32).reshape(-1, 2) if bright else np.zeros((0, 2))
    res = []
    for (px, py) in dim:
        if bright_arr.size:
            d2 = ((bright_arr - [px, py]) ** 2).sum(axis=1)
            if d2.min() < (half * half):
                continue
        res.append((px, py, True))
    for (bx, by) in bright:
        res.append((bx, by, False))
    if rect is not None:
        res = [(px + rect[0], py + rect[1], d) for (px, py, d) in res]
    if forced_dim is not None:
        res = [(px, py, bool(forced_dim)) for (px, py, d) in res]
    return res


def brightness_at(frame, x, y, half):
    x0, y0 = max(0, x - half), max(0, y - half)
    cell = frame[y0:y0 + 2 * half, x0:x0 + 2 * half]
    if cell.size == 0:
        return 0.0
    return float(cv2.cvtColor(cell, cv2.COLOR_BGR2GRAY).mean())


def _tpl_dir():
    here = os.path.dirname(os.path.abspath(__file__))
    return os.path.join(here, "tpl")
