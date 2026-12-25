# -*- coding: utf-8 -*-
"""Пусковой модуль: python setup.py [calib|run|grab|debug]."""
import os
import shutil
import sys


def ensure_config():
    """Импортирует config; при порче откладывает его в config_broken_N.py
    и создаёт чистый из _default_config.py."""
    try:
        import config
        return config
    except Exception as e:
        print("config не читается (%s)" % e)
        here = os.path.dirname(os.path.abspath(__file__))
        broken = os.path.join(here, "config_broken.py")
        i = 1
        while os.path.exists(broken):
            broken = os.path.join(here, "config_broken_%d.py" % i)
            i += 1
        path = os.path.join(here, "config.py")
        if os.path.exists(path):
            shutil.move(path, broken)
            print("старый config сохранён как %s" % os.path.basename(broken))
        src = os.path.join(here, "_default_config.py")
        shutil.copyfile(src, path)
        import importlib
        import config as fresh
        importlib.reload(fresh)
        print("создан чистый config.py")
        return fresh


def main():
    cmd = sys.argv[1] if len(sys.argv) > 1 else ""
    if not cmd:
        print("использование: python setup.py calib | run | grab | debug")
        return
    cfg = ensure_config()
    if cmd == "calib":
        import calibrate
        calibrate.main()
    elif cmd == "run":
        import run
        run.main()
    elif cmd == "grab":
        import grab_templates
        grab_templates.main()
    elif cmd == "autocal":
        import autocal
        autocal.main()
    elif cmd == "debug":
        import debug_scan
        debug_scan.main()
    else:
        print("неизвестная команда: %s" % cmd)
        print("использование: python setup.py calib | run | grab | debug")


if __name__ == "__main__":
    main()
