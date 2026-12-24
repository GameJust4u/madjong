# -*- coding: utf-8 -*-
"""Подсказки. Приоритеты:
1) в лотке 2 -> добрать третью из поля/колод;
2) в лотке 1 -> добрать две (пара/тройка из лотка);
3) пара с участием плитки из лотка;
4) тройка целиком на поле/колодах;
5) пара вне лотка — только если этого типа видно 4 и больше;
6) иначе "тяните колоду".
Затемнённые плитки ходом быть не могут, но в честности считаются видимыми.
"""

from collections import Counter


def _cells_of(name, tray, decks, board):
    out = [("tray", i) for i, t in enumerate(tray) if t == name]
    out += [("deck", i) for i, d in enumerate(decks) if d == name]
    out += [("board", i) for i, (n, dim) in enumerate(board) if n == name and not dim]
    return out


def suggest(tray, decks, board):
    """tray: [name|None], decks: [name], board: [(name, is_dim)] -> план хода."""
    board_names = [n for n, _ in board if n]
    bright = [n for n, dim in board if n and not dim]
    visible = Counter(t for t in tray if t) + Counter(decks) + Counter(board_names)
    unfair = sorted((t, c) for t, c in visible.items() if c % 3)
    outside = Counter(decks) + Counter(bright)          # можно взять прямо сейчас
    seen_total = visible                                # видно вообще (вкл. затемнённые)

    def res(action, cells, text):
        return {"action": action, "cells": cells, "text": text,
                "counts": dict(visible), "unfair": unfair}

    tray_by = Counter(t for t in tray if t)

    # 1) в лотке уже 2 -> нужна третья
    for name, c in tray_by.most_common():
        if c >= 2:
            cells = _cells_of(name, tray, decks, board)
            cells = [x for x in cells if x[0] != "tray"]
            if cells:
                return res("take", cells, "ДОБАВЬТЕ: " + name)
    # 2) в лотке 1 -> добрать две или одну
    for name, c in tray_by.most_common():
        if c == 1:
            cells = [x for x in _cells_of(name, tray, decks, board) if x[0] != "tray"]
            if len(cells) >= 2:
                return res("take", cells[:2], "БЕРИ 2 × " + name)
            if len(cells) == 1:
                return res("take", cells, "ПАРА: " + name + " — доберите вторую")
    # 3) тройка целиком на виду
    for name, c in outside.most_common():
        if c >= 3:
            cells = [x for x in _cells_of(name, tray, decks, board) if x[0] != "tray"][:3]
            return res("take", cells, "ТРОЙКА: " + name)
    # 4) в лотке 2/1, но третьего на виду нет -> честно тянем колоду
    for name, c in tray_by.most_common():
        if c >= 1 and outside.get(name, 0) < 3 - c:
            return res("draw", [], "НУЖЕН ТРЕТИЙ " + name + " — ТЯНИТЕ КОЛОДУ")
    # 5) пара вне лотка — если этого типа видно 4+ (считая затемнённые)
    for name, c in outside.most_common():
        if c >= 2 and seen_total.get(name, 0) >= 4:
            cells = [x for x in _cells_of(name, tray, decks, board) if x[0] != "tray"][:2]
            return res("take", cells, "ПАРА: " + name + " — на виду есть ещё")
    return res("draw", [], "Пар нет — ТЯНИТЕ КОЛОДУ")
