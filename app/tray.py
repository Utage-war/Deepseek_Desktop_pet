# -*- coding: utf-8 -*-
"""系统托盘：显示/隐藏、发表情、退出；双击（兼容单击 Trigger）恢复显示并重启主循环。"""
from PySide6.QtCore import QObject
from PySide6.QtGui import QIcon
from PySide6.QtWidgets import QMenu, QSystemTrayIcon, QStyle

from . import config


class TrayController(QObject):
    def __init__(self, controller):
        super().__init__(controller)
        self.controller = controller

        if config.TRAY_ICON_PATH.exists():
            icon = QIcon(str(config.TRAY_ICON_PATH))
        else:
            icon = controller.app.style().standardIcon(QStyle.StandardPixmap.SP_ComputerIcon)

        self.tray = QSystemTrayIcon(icon, self)
        self.tray.setToolTip("鲸鱼女仆桌宠")

        menu = QMenu()
        self.act_toggle = menu.addAction("隐藏到托盘")
        self.act_toggle.triggered.connect(lambda checked=False: controller.toggle_visible())
        self.act_sticker = menu.addAction("发表情")
        self.act_sticker.triggered.connect(lambda checked=False: controller.menu_sticker())
        menu.addSeparator()
        self.act_quit = menu.addAction("退出")
        self.act_quit.triggered.connect(lambda checked=False: controller.quit())
        self._menu = menu
        self.tray.setContextMenu(menu)
        self.tray.activated.connect(self._on_activated)
        self.tray.show()

    def _on_activated(self, reason) -> None:
        if reason in (QSystemTrayIcon.ActivationReason.DoubleClick, QSystemTrayIcon.ActivationReason.Trigger):
            if self.controller.hidden:
                self.controller.show_from_tray()

    def update_text(self) -> None:
        self.act_toggle.setText("显示" if self.controller.hidden else "隐藏到托盘")

    def hide(self) -> None:
        self.tray.hide()
