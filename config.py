# -*- coding: utf-8 -*-
# tile-solver: настройки. Этот файл можно править вручную;
# калибровка дописывает сюда значения сама.

import re as _re
from pathlib import Path as _Path

# ---- окно захвата ----
WINDOW_TITLE = 'BlueStacks'
ADB_PATH = "adb"              # путь к adb (для фолбэка захвата)
ADB_SERIAL = ""               # серийник устройства, напр. "emulator-5554"

# ---- детектор ----
HALF = 34
EMPTY_MEAN = 60        # средняя яркость клетки ниже этого = пустая
DIM_LO = 55            # нижняя граница яркости затемнённого слоя
DIM_HI = 128           # верхняя граница яркости затемнённого слоя
BRIGHT_THR = 165       # порог яркости светлой плитки
RECOGNIZE_THRESH = 38  # макс. средняя разница с шаблоном, ниже = опознано

# ---- рамки (x, y, w, h) в координатах кадра ----
TRAY_RECT = [62, 791, 469, 96]
DECK_RECT = [102, 597, 357, 74]
BOARD_RECT = [70, 163, 418, 423]
BOARD = [[230, 228, 0], [359, 228, 0], [134, 301, 0], [230, 301, 0], [295, 301, 0], [391, 301, 0], [230, 374, 0], [359, 374, 0], [166, 447, 0], [230, 447, 0], [295, 447, 0], [359, 447, 0], [423, 447, 0], [198, 520, 0], [359, 520, 0]]
_CONFIG_PATH = _Path(__file__).resolve()


def update_config(*args):
    """Перезаписывает ключи config.py, сохраняя комментарии и посторонние ключи.

    Форматы вызова: update_config("KEY", value) или update_config({"KEY": value}).
    Значение записывается repr()-ом целиком; многострочные значения заменяются
    от присваивания до следующего присваивания.
    """
    updates = {}
    if args and isinstance(args[-1], dict):
        updates = dict(args[-1])
    if not updates and len(args) == 2 and isinstance(args[0], str):
        updates = {args[0]: args[1]}
    if not updates:
        raise ValueError("update_config: ожидается ('KEY', value) или {'KEY': value}")
    text = _CONFIG_PATH.read_text(encoding="utf-8")
    for key, value in updates.items():
        line = "%s = %r" % (key, value)
        pat = _re.compile(
            r"(?ms)^" + _re.escape(key) + r"\s*=.*?(?=^[A-Za-z_]\w*\s*=|\Z)")
        if pat.search(text):
            text = pat.sub(lambda m: line + "\n", text, count=1)
        else:
            if text and not text.endswith("\n"):
                text += "\n"
            text += line + "\n"
    _CONFIG_PATH.write_text(text, encoding="utf-8")
    for key, value in updates.items():
        globals()[key] = value
    return True
MARK_TEST = 123
CANON_SIZE = [590, 1079]
