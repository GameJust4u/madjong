# -*- coding: utf-8 -*-
"""autotpl.py — автосъём шаблонов плиток (v16.1).

Отличие от v15: приём шаблона стал строже — имя присваивается только
при сильном совпадении (score >= 0.85) ЛИБО при умеренном совпадении
с заметным отрывом от второго шаблона. Плитка вида, которого нет в
tpl/, честно уходит в кандидаты вместо ошибочной «похожести».
"""
import sys
from pathlib import Path

import numpy as np
import cv2

ROOT = Path(__file__).resolve().parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

import config
import capture

TPL_DIR = ROOT / "tpl"
NEW_DIR = TPL_DIR / "_new"

MIN_COMP_AREA = 900
FULL_K = 0.78
CREAM_SAT, CREAM_VAL, CREAM_FRAC = 70, 85, 0.30
STRONG = 0.85          # безусловное совпадение
MATCH_KNOWN = 0.60     # умеренное совпадение
LEAD_GAP = 0.10        # ...но только с явным отрывом от 2-го шаблона
GROUP_NCC = 0.62
GROUP_COLOR = 0.70


def _zones():
    zones = []
    for key, label in (("BOARD_RECT", "поле"), ("TRAY_RECT", "лоток")):
        rect = getattr(config, key, None)
        if rect:
            zones.append((label, key, tuple(int(v) for v in rect)))
        else:
            print(f"зона «{label}»: нет {key} в config — пропускаю")
    return zones


def _tile_like(patch):
    hsv = cv2.cvtColor(patch, cv2.COLOR_BGR2HSV)
    s, v = hsv[..., 1], hsv[..., 2]
    return float(((s < CREAM_SAT) & (v > CREAM_VAL)).mean()) >= CREAM_FRAC


def _detect(roi):
    info = {"bg": 0.0, "W": 0, "H": 0, "полных": 0, "обрывков": 0}
    if roi is None or roi.size == 0 or min(roi.shape[:2]) < 40:
        return [], info
    gray = cv2.cvtColor(roi, cv2.COLOR_BGR2GRAY).astype(np.float32)
    bg = float(np.percentile(gray, 8))
    info["bg"] = bg
    m = ((gray > bg + 15.0) * 255).astype(np.uint8)
    m = cv2.morphologyEx(m, cv2.MORPH_OPEN, np.ones((3, 3), np.uint8))
    if m.mean() / 255.0 < 0.02:
        return [], info
    ff = cv2.bitwise_not(m)
    tmp = np.zeros((m.shape[0] + 2, m.shape[1] + 2), np.uint8)
    cv2.floodFill(ff, tmp, (0, 0), 255)
    filled = cv2.bitwise_or(m, cv2.bitwise_not(ff))
    filled = cv2.morphologyEx(filled, cv2.MORPH_OPEN, np.ones((3, 3), np.uint8))

    n, labels, stats, cents = cv2.connectedComponentsWithStats(filled, 8)
    comps = [tuple(int(v) for v in stats[i][:4]) for i in range(1, n)
             if stats[i][4] >= MIN_COMP_AREA]
    if not comps:
        return [], info
    max_w = max(c[2] for c in comps)
    max_h = max(c[3] for c in comps)
    ws = [c[2] for c in comps if c[2] >= 0.55 * max_w]
    hs = [c[3] for c in comps if c[3] >= 0.55 * max_h]
    W = int(round(float(np.median(ws)))) if ws else max_w
    H = int(round(float(np.median(hs)))) if hs else max_h
    info["W"], info["H"] = W, H

    tiles = []
    for (bx, by, bw, bh) in comps:
        if bw < FULL_K * W or bh < FULL_K * H:
            info["обрывков"] += 1
            continue
        if _tile_like(roi[by:by + bh, bx:bx + bw]):
            tiles.append((bx, by, bw, bh))
    info["полных"] = len(tiles)
    return tiles, info


def _gray(p):
    return cv2.cvtColor(p, cv2.COLOR_BGR2GRAY).astype(np.float32)


def _build_mask(bgr):
    g = cv2.cvtColor(bgr, cv2.COLOR_BGR2GRAY)
    bg = float(np.percentile(g, 8))
    mask = ((g > bg + 15.0) * 255).astype(np.uint8)
    mask = cv2.dilate(mask, np.ones((3, 3), np.uint8))
    if mask.mean() < 0.12 * 255:
        h, w = bgr.shape[:2]
        mask = np.zeros((h, w), np.uint8)
        k = int(h * 0.10), int(w * 0.10)
        mask[k[0]:h - k[0], k[1]:w - k[1]] = 1
    return mask


def _masked_ncc(a, b, m):
    am, bm = a[m > 0], b[m > 0]
    if am.size < 30:
        return -1.0
    a0, b0 = am - am.mean(), bm - bm.mean()
    d = np.sqrt((a0 * a0).sum() * (b0 * b0).sum()) + 1e-6
    return float(np.clip((a0 * b0).sum() / d, -1.0, 1.0))


_MATCH_CACHE = {}
SELF_CHECK = 0.90  # шаблон обязан совпасть со своим источником


def _scale_var(name, tbgr, tmask, pw, ph):
    """Шаблон -> [(серый, маска)] вариантов под вырезку pw×ph (с кешем).

    Шаблоны сняты с 3D-боковиной (выше плитки), поэтому масштабируем
    по ширине с сохранением пропорций и перебираем вертикальные срезы.
    """
    key = (name, tbgr.shape[1], tbgr.shape[0], int(pw), int(ph))
    hit = _MATCH_CACHE.get(key)
    if hit is not None:
        return hit
    th = max(ph, int(round(tbgr.shape[0] * float(pw) / tbgr.shape[1])))
    t = cv2.resize(tbgr, (pw, th), interpolation=cv2.INTER_AREA)
    m8 = tmask if tmask.max() > 1 else (tmask * 255)
    tm = cv2.resize(m8.astype(np.uint8), (pw, th),
                    interpolation=cv2.INTER_NEAREST) > 127
    tg = _gray(t)
    variants = []
    step = 1 if th <= ph + 3 else 2
    for dy in range(0, th - ph + 1, step):
        variants.append((tg[dy:dy + ph], tm[dy:dy + ph]))
    if not variants:
        variants = [(_gray(cv2.resize(tbgr, (pw, ph),
                                      interpolation=cv2.INTER_AREA)),
                     np.ones((ph, pw), bool))]
    _MATCH_CACHE[key] = variants
    return variants


def _match(patch, known):
    pg = _gray(patch)
    pm = _build_mask(patch) > 0
    ph, pw = pg.shape
    scores = []
    for name, tbgr, tmask in known:
        best = -1.0
        for tg_s, tm_s in _scale_var(name, tbgr, tmask, pw, ph):
            m = tm_s & pm
            if int(m.sum()) < 40:
                continue
            v = _masked_ncc(pg, tg_s, m)
            if v > best:
                best = v
        scores.append((best, name))
    if not scores:
        return -1.0, "?", -1.0
    scores.sort(key=lambda s: -s[0])
    return scores[0][0], scores[0][1], (scores[1][0] if len(scores) > 1 else -1.0)


def _huesig(patch):
    hsv = cv2.cvtColor(patch, cv2.COLOR_BGR2HSV)
    h, w = hsv.shape[:2]
    roi = hsv[h // 4:h * 3 // 4, w // 4:w * 3 // 4]
    hue, sat = roi[..., 0], roi[..., 1]
    m = (sat > 40).astype(np.uint8)
    hist = cv2.calcHist([hue], [0], m, [18], [0, 180]).ravel().astype(np.float32)
    n = hist.sum()
    return (hist / n) if n > 0 else np.zeros(18, np.float32)


def _similar_color(a, b):
    return max(cv2.compareHist(a, np.roll(b, s), cv2.HISTCMP_CORREL)
               for s in (-1, 0, 1))


def _best_pair(pa, pb):
    ag, bg_ = _gray(pa), _gray(pb)
    if ag.shape != bg_.shape:
        bg_ = cv2.resize(bg_, (ag.shape[1], ag.shape[0]),
                         interpolation=cv2.INTER_AREA)
    return float(np.clip(cv2.matchTemplate(ag, bg_, cv2.TM_CCOEFF_NORMED).max(),
                         -1.0, 1.0))


def _group(cands):
    groups = []
    for patch, bright, label in cands:
        sig = _huesig(patch)
        placed = False
        for g in groups:
            rep = g[0][0]
            if _best_pair(patch, rep) >= GROUP_NCC and \
                    _similar_color(sig, _huesig(rep)) >= GROUP_COLOR:
                g.append((patch, bright, label))
                placed = True
                break
        if not placed:
            groups.append([(patch, bright, label)])
    return groups


def _save_template(patch):
    alpha = _build_mask(patch)
    return np.dstack([patch, alpha])


def _load_templates():
    known, n_alpha, bad = [], 0, []
    files = sorted(TPL_DIR.glob("*.png"))
    for p in files:
        img = cv2.imread(str(p), cv2.IMREAD_UNCHANGED)
        if img is None or img.ndim < 2 or min(img.shape[:2]) < 16:
            bad.append(p.name)
            continue
        if img.ndim == 2:
            img = cv2.cvtColor(img, cv2.COLOR_GRAY2BGR)
        if img.shape[2] == 4:
            alpha, bgr = img[:, :, 3], img[:, :, :3]
            mask = (alpha > 128).astype(np.uint8)
            n_alpha += 1
        else:
            bgr = img
            hh, ww = img.shape[:2]
            k = int(hh * 0.10), int(ww * 0.10)
            mask = np.zeros((hh, ww), np.uint8)
            mask[k[0]:hh - k[0], k[1]:ww - k[1]] = 1
        known.append((p.stem, bgr, mask))
    print(f"известных шаблонов: {len(known)} (с альфа-маской: {n_alpha}) "
          f"(папка: {TPL_DIR})")
    if bad:
        print(f"  не прочитались: {', '.join(bad)}")
    if not known:
        print("  ни один файл не загрузился — проверьте, на месте ли tpl\\*.png (dir tpl)")
    return known


def main():
    NEW_DIR.mkdir(parents=True, exist_ok=True)
    frame = capture.grab_frame()
    if frame is None:
        print("кадр не получен — проверьте capture: python capture.py")
        return 1
    fh, fw = frame.shape[:2]
    known = _load_templates()

    zone_tiles = {}
    board_size = None
    for label, key, rect in _zones():
        x, y, w, h = rect
        if w <= 10 or h <= 10:
            print(f"зона «{label}»: некорректный {key}={rect} — перекалибруйте")
            continue
        if x >= fw or y >= fh:
            print(f"зона «{label}»: {key} {rect} за пределами кадра ({fw}x{fh}) — перекалибруйте")
            continue
        x0, y0, x1, y1 = max(0, x), max(0, y), min(fw, x + w), min(fh, y + h)
        if x1 - x0 < 40 or y1 - y0 < 40:
            print(f"зона «{label}»: {key} почти не попадает в кадр — перекалибруйте")
            continue
        tiles, info = _detect(frame[y0:y1, x0:x1])
        if info["полных"]:
            if board_size is None:
                board_size = (info["W"], info["H"])
            elif info["W"]:
                dw = abs(info["W"] - board_size[0]) / board_size[0]
                dh = abs(info["H"] - board_size[1]) / board_size[1]
                if dw > 0.45 or dh > 0.45:
                    print(f"  !! {key}, похоже, устарел: плитка {info['W']}x{info['H']} "
                          f"против {board_size[0]}x{board_size[1]} на поле — перекалибруйте")
            size_txt = f"размер ~{info['W']}x{info['H']}"
        else:
            size_txt = "размер не определён"
        zone_tiles[label] = [(bx + x0, by + y0, bw, bh) for bx, by, bw, bh in tiles]
        print(f"зона «{label}»: полных плиток {info['полных']} "
              f"({size_txt}, обрывков {info['обрывков']}, фон {info['bg']:.0f})")

    cands = []
    for label, _, rect in _zones():
        for (bx, by, bw, bh) in zone_tiles.get(label, []):
            px0, py0 = max(0, bx - 2), max(0, by - 2)
            px1, py1 = min(fw, bx + bw + 2), min(fh, by + bh + 2)
            patch = frame[py0:py1, px0:px1]
            score, name, second = _match(patch, known)
            ok = (score >= STRONG) or \
                 (score >= MATCH_KNOWN and score - second >= LEAD_GAP)
            print(f"  {label} ({bx + bw // 2:>3},{by + bh // 2:>3}) "
                  f"{name if ok else '?':<12} score {score:.2f} (2-й {second:.2f})")
            if not ok:
                cands.append((patch, float(_gray(patch).mean()), label))

    print(f"кандидатов новых видов: {len(cands)}")
    if not cands:
        print("новых видов нет — tpl/ покрывает всё найденное")
        return 0
    groups = _group(cands)
    print(f"сгруппировано в видов: {len(groups)}")
    for i, g in enumerate(groups):
        patch = max(g, key=lambda t: t[1])[0]
        out = NEW_DIR / f"tile_{i:02d}.png"
        cv2.imwrite(str(out), _save_template(patch))
        check = _match(patch, [(out.stem, patch, _build_mask(patch))])
        verdict = "OK" if check[0] >= SELF_CHECK else "БРАК"
        zones = sorted(set(t[2] for t in g))
        print(f"  {out.name}  (экземпляров: {len(g)}, зоны: {', '.join(zones)}) "
              f"самопроверка {check[0]:.2f} {verdict}")
    print(f"\nготово: {len(groups)} файлов в {NEW_DIR}")
    print("переименуйте по видам (ball.png, socks.png, ...) и перенесите в tpl/")
    return 0


if __name__ == "__main__":
    sys.exit(main())
