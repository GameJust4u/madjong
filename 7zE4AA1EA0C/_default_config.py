# -*- coding: utf-8 -*-
"""Чистый шаблон config.py — используется при восстановлении после порчи."""

DEFAULTS = {
    "SCREENSHOT_MODE": repr("auto"),
    "ADB_SERIAL": repr(""),
    "TPL_DIR": repr("tpl"),
    "MATCH_THRESHOLD": "0.86",
    "HALF": "32",
    "EMPTY_MEAN": "90.0",
    "TRAY_RECT": "None",
    "TRAY_COLS": "7",
    "DECK_RECT": "None",
    "DECK_COLS": "2",
    "BOARD": "[]",
    "BOARD_RECT": "None",
}


def write_default(path="config.py"):
    lines = [
        "# config.py — создан автоматически из _default_config.",
        "# Пройдите python setup.py calib, чтобы записать зоны.",
        "",
    ]
    for k, v in DEFAULTS.items():
        lines.append(k + " = " + v)
    with open(path, "w", encoding="utf-8") as f:
        f.write("\n".join(lines) + "\n")
