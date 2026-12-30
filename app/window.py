# -*- coding: utf-8 -*-
"""透明无边框置顶窗口 + 主循环控制器：鼠标单击/拖拽/右键菜单、点击穿透、与状态机/渲染/表情气泡协作。"""
import ctypes
import random
import sys
import time
from collections import deque
from typing import Optional, Tuple

from PySide6.QtCore import QElapsedTimer, QObject, QPoint, QRect, Qt, QTimer
from PySide6.QtGui import QGuiApplication, QPainter
from PySide6.QtWidgets import QApplication, QMenu, QWidget

from . import actions, config, knowledge
from .character import (ACTION, Character, DRAGGED, FALLING, HIDDEN, IDLE, LANDING,
                        WALK_LEFT, WALK_RIGHT)
from .renderer import FrameStore, draw_visual, visual_hit
from .sticker import BubbleWindow, StickerBank, StickerController
from .tray import TrayController


class PetWindow(QWidget):
    WM_NCHITTEST = 0x0084
    HTTRANSPARENT = -1
    HTCLIENT = 1

    def __init__(self, controller):
        super().__init__(None, Qt.WindowType.FramelessWindowHint | Qt.WindowType.WindowStaysOnTopHint
                         | Qt.WindowType.Tool | Qt.WindowType.WindowDoesNotAcceptFocus)
        self.controller = controller
        self.setWindowTitle("鲸鱼女仆桌宠")
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground, True)
        self.setAttribute(Qt.WidgetAttribute.WA_ShowWithoutActivating, True)
        self.setAttribute(Qt.WidgetAttribute.WA_NoSystemBackground, True)
        self.setFixedSize(config.WIN_W, config.WIN_H)
        self._win32_applied = False

    # ------------------------------------------------------------ Win32 扩展样式
    def showEvent(self, event):
        super().showEvent(event)
        if not self._win32_applied:
            self._win32_applied = True
            self._apply_win32()

    def _apply_win32(self) -> None:
        if sys.platform != "win32":
            return
        try:
            user32 = ctypes.windll.user32
            hwnd = ctypes.c_void_p(int(self.winId()))
            GWL_EXSTYLE = -20
            WS_EX_TOOLWINDOW = 0x00000080
            WS_EX_NOACTIVATE = 0x08000000
            WS_EX_APPWINDOW = 0x00040000
            get = user32.GetWindowLongPtrW
            get.restype = ctypes.c_longlong
            get.argtypes = [ctypes.c_void_p, ctypes.c_int]
            setf = user32.SetWindowLongPtrW
            setf.restype = ctypes.c_longlong
            setf.argtypes = [ctypes.c_void_p, ctypes.c_int, ctypes.c_longlong]
            ex = get(hwnd, GWL_EXSTYLE)
            ex = (ex | WS_EX_TOOLWINDOW | WS_EX_NOACTIVATE) & ~WS_EX_APPWINDOW
            setf(hwnd, GWL_EXSTYLE, ex)
        except Exception as exc:
            print(f"{config.LOG_PREFIX} 设置窗口扩展样式失败: {exc}")

    def nativeEvent(self, eventType, message):
        """透明像素穿透：WM_NCHITTEST 命中角色不透明像素返回 HTCLIENT，否则 HTTRANSPARENT。"""
        try:
            et = bytes(eventType).decode("ascii", "ignore")
        except Exception:
            et = ""
        if sys.platform == "win32" and et in ("windows_generic_MSG", "windows_dispatcher_MSG"):
            from ctypes import wintypes
            msg = wintypes.MSG.from_address(int(message))
            if msg.message == self.WM_NCHITTEST:
                x = ctypes.c_short(msg.lParam & 0xFFFF).value
                y = ctypes.c_short((msg.lParam >> 16) & 0xFFFF).value
                # WM_NCHITTEST 的 lParam 是物理屏幕像素；Qt 的 mapFromGlobal 用逻辑像素，需按 DPI 换算
                dpr = self.devicePixelRatioF()
                if dpr <= 0:
                    dpr = 1.0
                local = self.mapFromGlobal(QPoint(int(round(x / dpr)), int(round(y / dpr))))
                if (self.controller.dragging or
                        (0 <= local.x() < self.width() and 0 <= local.y() < self.height()
                         and self.controller.hit_test(local.x(), local.y()))):
                    return True, self.HTCLIENT
                return True, self.HTTRANSPARENT
        return super().nativeEvent(eventType, message)

    # ------------------------------------------------------------ 事件
    def paintEvent(self, event):
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        painter.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform, True)
        self.controller.paint(painter)
        painter.end()

    def mousePressEvent(self, event):
        if event.button() == Qt.MouseButton.LeftButton:
            self.controller.on_press(event.globalPosition().toPoint(), event.position().toPoint())
        elif event.button() == Qt.MouseButton.RightButton:
            self.controller.show_menu(event.globalPosition().toPoint())
        event.accept()

    def mouseMoveEvent(self, event):
        self.controller.on_move(event.globalPosition().toPoint())
        event.accept()

    def mouseReleaseEvent(self, event):
        if event.button() == Qt.MouseButton.LeftButton:
            self.controller.on_release(event.globalPosition().toPoint())
        event.accept()


class PetController(QObject):
    def __init__(self, app: QApplication):
        super().__init__()
        self.app = app
        self.screen = QGuiApplication.primaryScreen()
        self.avail: QRect = self.screen.availableGeometry()
        self.screen_rect: QRect = self.screen.geometry()
        self.screen_w = self.avail.width()
        self.ground_y = self.avail.bottom() + 1

        self.rng = random.Random()
        self.char = Character(self.screen_w, self.ground_y, self.rng)
        self.char.walk_min_x = config.EDGE_MARGIN_X
        self.char.walk_max_x = self.screen_w - config.EDGE_MARGIN_X

        self.store = FrameStore()
        self.win = PetWindow(self)
        self.sticker = StickerController(StickerBank(), self.rng, BubbleWindow())
        self.tray: Optional[TrayController] = None

        self.timer = QTimer(self)
        self.timer.setTimerType(Qt.TimerType.PreciseTimer)
        self.timer.timeout.connect(self.tick)
        self.clock = QElapsedTimer()
        self.clock.start()
        self._cur_fps = config.FPS
        self._menu: Optional[QMenu] = None
        self.menu = None            # 内置 Vue 菜单面板（首次打开时创建）
        self._actions_meta = [{"id": s.id, "name": s.name} for s in actions.list_actions()]

        self.hidden = False
        self.pressed = False
        self.dragging = False
        self.press_global = QPoint()
        self.press_local = QPoint()
        self.press_clock = 0.0
        self.grab_dx = 0.0
        self.grab_dy = 0.0
        self.samples = deque(maxlen=16)

    # ============================================================ 生命周期
    def start(self) -> None:
        # 恢复上次在菜单面板里改过的参数（如表情间隔）
        iv = knowledge.load_settings().get("STICKER_INTERVAL")
        self._apply_interval(iv)
        self.tray = TrayController(self)
        self.store.preload()
        self.win.show()
        self._position_window()
        self.clock.restart()
        self.timer.start(int(1000 / config.FPS))
        print(f"{config.LOG_PREFIX} 已启动：帧缓存 {len(self.store.clips)} 个片段，主循环 {config.FPS}fps；"
              f"表情包目录 {config.STICKER_DIR}（用户 {len(self.sticker.bank.user_stickers)} 个 / "
              f"内置 {len(self.sticker.bank.builtin_stickers)} 个）", flush=True)

    def quit(self) -> None:
        print(f"{config.LOG_PREFIX} 退出", flush=True)
        self.timer.stop()
        if self.menu is not None:
            self.menu.shutdown()
        self.sticker.pause()
        if self.tray is not None:
            self.tray.hide()
        self.win.close()
        self.app.quit()

    # ============================================================ 坐标
    def foot_screen(self) -> Tuple[float, float]:
        return self.avail.left() + self.char.x, self.char.y

    def _window_pos(self) -> Tuple[int, int]:
        fx, fy = self.foot_screen()
        return int(round(fx - config.ANCHOR_LOCAL_X)), int(round(fy - config.ANCHOR_LOCAL_Y))

    def _position_window(self) -> None:
        x, y = self._window_pos()
        if self.win.pos() != QPoint(x, y):
            self.win.move(x, y)
        # 气泡与宠物窗口同一时刻同步移动（拖拽/下落时鼠标事件直接改窗口位置，也保持严格跟随不抖动）
        if self.sticker.visible:
            fx, _fy = self.foot_screen()
            self.sticker.reposition(fx, float(y), self.screen_rect)

    # ============================================================ 主循环
    def tick(self) -> None:
        ms = self.clock.restart()
        dt = max(0.0, min(0.1, ms / 1000.0))
        if self.hidden:
            return
        prev_state = self.char.state
        self.char.update(dt)
        if prev_state == FALLING and self.char.state == ACTION:
            self.sticker.trigger(self.char.state_tag())   # 高处落地懵圈：触地即弹对应表情
        self._position_window()
        self.win.update()
        self._update_sticker(dt)
        self._sync_timer_rate()

    def _sync_timer_rate(self) -> None:
        interactive = self.dragging or self.char.state in (DRAGGED, FALLING, LANDING)
        target = config.INTERACT_FPS if interactive else config.FPS
        if target != self._cur_fps:
            self._cur_fps = target
            self.timer.setInterval(int(1000 / target))

    def _update_sticker(self, dt: float) -> None:
        tag = self.char.state_tag()
        fx, _fy = self.foot_screen()
        self.sticker.update(dt, tag, self.char.state_key(), fx, float(self.win.y()), self.screen_rect)

    # ============================================================ 绘制 / 命中
    def paint(self, painter: QPainter) -> None:
        vis = self.char.visual()
        draw_visual(painter, self.store, vis, config.ANCHOR_LOCAL)
        self.char.effects.draw(painter, config.ANCHOR_LOCAL)

    def hit_test(self, lx: float, ly: float) -> bool:
        if self.hidden:
            return False
        vis = self.char.visual()
        return visual_hit(self.store, vis, (lx, ly), config.ANCHOR_LOCAL)

    # ============================================================ 鼠标
    @staticmethod
    def _now() -> float:
        return time.monotonic()

    def on_press(self, gpos: QPoint, lpos: QPoint) -> None:
        self.pressed = True
        self.dragging = False
        self.press_global = QPoint(gpos)
        self.press_local = QPoint(lpos)
        self.press_clock = self._now()
        self.samples.clear()
        self.samples.append((self.press_clock, gpos.x(), gpos.y()))

    def on_move(self, gpos: QPoint) -> None:
        if not self.pressed:
            return
        t = self._now()
        if not self.dragging:
            dx = gpos.x() - self.press_global.x()
            dy = gpos.y() - self.press_global.y()
            if dx * dx + dy * dy < config.DRAG_THRESHOLD ** 2:
                return
            self.dragging = True
            fx, fy = self.foot_screen()
            self.grab_dx = fx - self.press_global.x()
            self.grab_dy = fy - self.press_global.y()
            self.char.begin_drag()
            self.sticker.trigger(self.char.state_tag())     # 拎起时弹一张“被拎”表情
            self.samples.append((t, gpos.x(), gpos.y()))
            self._drag_to(gpos)
            self._sync_timer_rate()
        else:
            self.samples.append((t, gpos.x(), gpos.y()))
            self._drag_to(gpos)

    def _drag_to(self, gpos: QPoint) -> None:
        sx = gpos.x() + self.grab_dx - self.avail.left()
        sy = gpos.y() + self.grab_dy
        self.char.set_drag_pos(sx, sy)
        self._position_window()
        self.win.update()

    def on_release(self, gpos: QPoint) -> None:
        if not self.pressed:
            return
        self.pressed = False
        t = self._now()
        if self.dragging:
            self.dragging = False
            vx, vy = self._release_velocity(t)
            self.char.end_drag(vx, vy)
            self._sync_timer_rate()
            return
        moved = (gpos.x() - self.press_global.x()) ** 2 + (gpos.y() - self.press_global.y()) ** 2
        if (t - self.press_clock) * 1000.0 < config.CLICK_MAX_MS and moved < config.DRAG_THRESHOLD ** 2:
            before = self.char.state
            self.char.click()
            if self.char.state != before:
                self.sticker.trigger(self.char.state_tag())  # 单击互动：弹一张对应动作的表情
            self._sync_timer_rate()

    def _release_velocity(self, now: float) -> Tuple[float, float]:
        if not self.samples:
            return 0.0, 0.0
        recent = [s for s in self.samples if now - s[0] <= 0.09]
        if len(recent) < 2:
            recent = list(self.samples)[-2:]
        t0, x0, y0 = recent[0]
        t1, x1, y1 = recent[-1]
        dt = t1 - t0
        if dt <= 1e-4:
            return 0.0, 0.0
        return (x1 - x0) / dt, (y1 - y0) / dt

    # ============================================================ 菜单动作
    def play_action(self, action_id: str) -> None:
        if self.hidden or self.dragging:
            return
        if self.char.state in (DRAGGED, FALLING, LANDING, HIDDEN):
            return
        self.char.play_action(action_id)
        if self.char.state == ACTION:
            self.sticker.trigger(self.char.state_tag())    # 互动：弹一张对应动作的表情

    def menu_walk(self) -> None:
        if not self.hidden and self.char.state == IDLE:
            before = self.char.state
            self.char.start_walk()
            if self.char.state != before:
                self.sticker.trigger(self.char.state_tag())

    def menu_sleep(self) -> None:
        if not self.hidden and not self.dragging:
            before = self.char.state
            self.char.toggle_sleep()
            if self.char.state != before:
                self.sticker.trigger(self.char.state_tag())

    def menu_sticker(self) -> None:
        if not self.hidden:
            self.sticker.pop(force=True)

    # ============================================================ 内置 Vue 菜单面板
    def status_dict(self) -> dict:
        """给菜单面板的实时状态快照。"""
        action = self.char.action
        return {
            "running": True,
            "hidden": self.hidden,
            "state": self.char.state,
            "tag": self.char.state_tag(),
            "action": action.name if action is not None else "",
            "sticker_interval": list(config.STICKER_INTERVAL),
            "sticker_user": len(self.sticker.bank.user_stickers),
            "sticker_builtin": len(self.sticker.bank.builtin_stickers),
            "actions": self._actions_meta,
        }

    def handle_command(self, cmd: dict) -> None:
        """菜单面板发来的命令（同进程直接调用）。"""
        kind = cmd.get("cmd")
        if kind == "action":
            self.play_action(str(cmd.get("id", "")))
        elif kind == "walk":
            self.menu_walk()
        elif kind == "sleep":
            self.menu_sleep()
        elif kind == "sticker":
            self.menu_sticker()
        elif kind == "hide":
            self.hide_to_tray()
        elif kind == "show":
            self.show_from_tray()
        elif kind == "quit":
            self.quit()
        elif kind == "set":
            self._apply_setting(str(cmd.get("key", "")), cmd.get("value"))

    def _apply_interval(self, value) -> None:
        interval = knowledge.normalize_interval(value) if value is not None else None
        if interval is None:
            return
        config.STICKER_INTERVAL = interval
        self.sticker.next_timer = min(self.sticker.next_timer, interval[1])

    def _apply_setting(self, key: str, value) -> None:
        if key != "STICKER_INTERVAL":
            return
        self._apply_interval(value)
        knowledge.save_settings({"STICKER_INTERVAL": list(config.STICKER_INTERVAL)})

    def show_menu(self, gpos: QPoint) -> None:
        """右键桌宠的小菜单：动作 / 散步 / 睡觉 / 发表情 / 打开 Vue 菜单 / 隐藏 / 退出。"""
        menu = QMenu(self.win)
        sub = menu.addMenu("动作")
        for spec in actions.list_actions():
            act = sub.addAction(spec.name)
            act.triggered.connect(lambda checked=False, aid=spec.id: self.play_action(aid))
        menu.addAction("散步", self.menu_walk)
        menu.addAction("睡觉", self.menu_sleep)
        menu.addAction("发表情", self.menu_sticker)
        menu.addSeparator()
        menu.addAction("打开 Vue 菜单", lambda: self.open_vue_menu(gpos))
        menu.addAction("隐藏到托盘", self.hide_to_tray)
        menu.addAction("退出", self.quit)
        self._menu = menu
        menu.exec(gpos)

    def open_vue_menu(self, gpos: QPoint = None) -> None:
        """打开内置 Vue 菜单面板（首次打开时延迟加载 WebEngine）。"""
        if self.menu is None:
            from .menu_window import MenuWindow
            self.menu = MenuWindow(self)
        if gpos is not None:
            self.menu.show_at(gpos.x(), gpos.y())
        else:
            self.menu.show_at()

    # ============================================================ 托盘显示 / 隐藏
    def hide_to_tray(self) -> None:
        if self.hidden:
            return
        self.timer.stop()
        self.hidden = True
        self.pressed = False
        self.dragging = False
        self.char.hide()
        self.sticker.pause()
        self.win.hide()
        if self.tray is not None:
            self.tray.update_text()
        print(f"{config.LOG_PREFIX} 已隐藏到托盘：主循环定时器已停止（running={self.timer.isActive()}）", flush=True)

    def show_from_tray(self) -> None:
        if not self.hidden:
            return
        self.hidden = False
        self.char.show()
        self.sticker.resume()
        self._position_window()
        self.win.show()
        self.clock.restart()
        self._cur_fps = config.FPS
        self.timer.start(int(1000 / config.FPS))
        if self.tray is not None:
            self.tray.update_text()
        print(f"{config.LOG_PREFIX} 已从托盘恢复：主循环继续（running={self.timer.isActive()}）", flush=True)

    def toggle_visible(self) -> None:
        if self.hidden:
            self.show_from_tray()
        else:
            self.hide_to_tray()
