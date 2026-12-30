# -*- coding: utf-8 -*-
"""启动入口：python -m app [--selftest] [--rebake]。"""
import sys

from . import config


def main(argv=None) -> int:
    argv = list(sys.argv if argv is None else argv)

    if "--selftest" in argv:
        from .self_test import run
        return run()

    if "--rebake" in argv or "--bake" in argv:
        from . import bake
        bake.bake(force=True)
        return 0

    from PySide6.QtWidgets import QApplication
    from . import bake as bake_mod

    app = QApplication(argv)
    app.setQuitOnLastWindowClosed(False)
    app.setApplicationName("鲸鱼女仆桌宠")

    if not bake_mod.is_cache_valid():
        print(f"{config.LOG_PREFIX} 未发现帧缓存，开始离线烘焙（首次约需 1 分钟，之后秒开）…", flush=True)
        bake_mod.bake(force=False)

    from .window import PetController
    ctrl = PetController(app)
    ctrl.start()
    if "--open-menu" in argv:          # 启动后顺便打开内置 Vue 菜单面板
        from PySide6.QtCore import QTimer
        QTimer.singleShot(800, ctrl.open_vue_menu)
    return app.exec()
