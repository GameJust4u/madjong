# -*- coding: utf-8 -*-
"""Точка входа: python setup.py [calib | run | debug | grab]"""

import os
import sys


def ensure_config():
    global config
    try:
        import config
        return config
    except SyntaxError as e:
        print("config.py повреждён (%s). Сохраняю копию и создаю заново." % e)
        if os.path.exists("config.py"):
            os.replace("config.py", "config_broken.py")
        from _default_config import write_default
        write_default()
        import config
        return config


def ensure_serial(config):
    if getattr(config, "ADB_SERIAL", ""):
        return
    try:
        import capture
        serial = capture.find_serial()
    except Exception:
        serial = ""
    if serial:
        print("adb-устройство: " + serial)
        config.ADB_SERIAL = serial
    else:
        print("adb не найден — будет использован захват mss (окно ПК).")


def frame_check(config):
    import cv2
    import capture
    frame = capture.grab_frame(getattr(config, "ADB_SERIAL", ""))
    cv2.imwrite("frame_check.png", frame)
    print("пробный кадр сохранён: frame_check.png (%dx%d)" %
          (frame.shape[1], frame.shape[0]))


def main():
    config = ensure_config()
    cmd = sys.argv[1] if len(sys.argv) > 1 else ""
    if cmd == "calib":
        import calibrate
        calibrate.main()
    elif cmd == "run":
        import run
        run.main()
    elif cmd == "debug":
        import debug_scan
        debug_scan.main()
    elif cmd == "grab":
        import grab_templates
        grab_templates.main()
    else:
        print("режимы: python setup.py calib | run | debug | grab")
        print("без аргумента: проверка окружения")
        ensure_serial(config)
        try:
            frame_check(config)
        except Exception as e:
            print("захват не удался: %s" % e)
            print("проверьте adb devices или запустите игру в окне для mss")


if __name__ == "__main__":
    main()
