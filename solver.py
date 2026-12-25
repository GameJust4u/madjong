# -*- coding: utf-8 -*-
"""Решатель: приоритеты v13.1 + устойчивость к неопознанным плиткам.

Плитка — словарь {"name", "x", "y", "dim", "src"}; допускаются кортежи
(name, x, y, dim). Принимаются также простые списки имён для tray/decks.

Затемнённая плитка: видима (считается в честности), но ходом быть не может.
Неопознанная "?": считается в честности, ходом не предлагается.
Возвращает {"action": str, "tiles": [плитки для подсветки], "unfair": [...]}.
"""
from collections import Counter


def _tile(t, src):
    if isinstance(t, dict):
        return {
            "name": t.get("name") or "?",
            "x": int(t.get("x", 0) or 0),
            "y": int(t.get("y", 0) or 0),
            "dim": bool(t.get("dim", False)),
            "src": t.get("src", src),
        }
    name, x, y, dim = "?", 0, 0, False
    seq = list(t)
    if seq:
        name = seq[0] or "?"
    if len(seq) > 1 and seq[1] is not None:
        x = int(seq[1])
    if len(seq) > 2 and seq[2] is not None:
        y = int(seq[2])
    if len(seq) > 3 and seq[3] is not None:
        dim = bool(seq[3])
    return {"name": name, "x": x, "y": y, "dim": dim, "src": src}


def _normalize(tray, board):
    tray_t, board_t = [], []
    for t in tray or []:
        if isinstance(t, str) or t is None:
            tray_t.append(_tile((t,), "tray"))
        else:
            tray_t.append(_tile(t, "tray"))
    for t in board or []:
        if isinstance(t, str) or t is None:
            board_t.append(_tile((t,), "board"))
        else:
            board_t.append(_tile(t, "board"))
    return tray_t, board_t


def _unfair(all_tiles):
    counts = Counter(t["name"] for t in all_tiles)
    lst = [(n, c) for n, c in counts.items() if c % 3]
    return sorted(lst, key=lambda nc: (nc[0] == "?", nc[0], -nc[1]))


def suggest(tray, decks, board):
    tray_t, board_t = _normalize(tray, board)
    free = [t for t in tray_t + board_t if t["name"] != "?" and not t["dim"]]
    dim_t = [t for t in board_t if t["dim"]]
    unknown = [t for t in tray_t + board_t if t["name"] == "?"]
    all_t = free + dim_t + unknown
    unfair = _unfair(all_t)

    by = {}
    for t in free:
        by.setdefault(t["name"], []).append(t)
    names = sorted(by)

    def ret(action, tiles):
        return {"action": action, "tiles": tiles, "unfair": unfair}

    # 1) добрать из лотка: пара в лотке + третий где-то свободно
    for n in names:
        ts = by[n]
        tray_pair = [t for t in ts if t["src"] == "tray"]
        third = [t for t in ts if t["src"] == "board"]
        if len(tray_pair) >= 2:
            take = tray_pair[:2]
            if third:
                return ret("добрать из лотка: %s (×3)" % n, take + [third[0]])
            return ret("НУЖЕН ТРЕТИЙ — ТЯНИТЕ КОЛОДУ (%s в лотке)" % n, take)

    # 2) тройка на виду (не считая собранной из лотка выше)
    for n in names:
        ts = by[n]
        if len(ts) >= 3:
            return ret("БЕРИ 3 ×%s" % n, ts[:3])

    # 3) пара с участием лотка
    for n in names:
        ts = by[n]
        intray = [t for t in ts if t["src"] == "tray"]
        onboard = [t for t in ts if t["src"] == "board"]
        if intray and onboard:
            return ret("БЕРИ 2 ×%s" % n, intray[:1] + onboard[:1])

    # 4) пара на поле при 4+ видимых
    visible = len(all_t)
    for n in names:
        ts = [t for t in by[n] if t["src"] == "board"]
        if len(ts) >= 2 and visible >= 4:
            return ret("БЕРИ 2 ×%s" % n, ts[:2])

    # 5) пара на поле, видимых мало: блок того же имени -> ждать, иначе колода
    for n in names:
        ts = [t for t in by[n] if t["src"] == "board"]
        if len(ts) >= 2:
            blocked = any(t["name"] == n for t in dim_t)
            if blocked:
                return ret("ЖДИТЕ: третья %s под верхом" % n, ts[:2])
            if decks:
                return ret("НУЖЕН ТРЕТИЙ — ТЯНИТЕ КОЛОДУ", ts[:2])
            return ret("НУЖЕН ТРЕТИЙ (%s)" % n, ts[:2])

    # 6) ничего свободного
    if dim_t and not free:
        return ret("Пар нет", [])
    if not free:
        return ret("Пар нет", [])
    # 7) есть свободные, но пар нет вовсе
    return ret("Пар нет", free[:1]) if free else ret("Пар нет", [])
