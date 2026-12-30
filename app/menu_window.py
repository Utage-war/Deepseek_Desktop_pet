# -*- coding: utf-8 -*-
"""内置 Vue 菜单面板：QWebEngineView 透明无边框窗口 + QWebChannel 与前端直接通信（同进程，无 HTTP）。"""
import json
import os
import sys
from pathlib import Path
from typing import List, Optional

from PySide6.QtCore import QEvent, QObject, QPoint, QTimer, QUrl, Qt, Signal, Slot
from PySide6.QtGui import QColor, QGuiApplication, QKeySequence, QShortcut
from PySide6.QtWebChannel import QWebChannel
from PySide6.QtWebEngineCore import QWebEnginePage
from PySide6.QtWebEngineWidgets import QWebEngineView
from PySide6.QtWidgets import QFileDialog, QVBoxLayout, QWidget

from . import ai_chat, ai_memory, config, knowledge

WINDOW_W = 380


def menu_dist_index() -> Path:
    """Vue 构建产物 index.html：源码运行读 menu-app/dist，打包后读内置 menu/dist。"""
    if getattr(sys, "frozen", False):
        base = Path(getattr(sys, "_MEIPASS", Path(sys.executable).resolve().parent))
        return base / "menu" / "dist" / "index.html"
    return config.ROOT_DIR / "menu-app" / "dist" / "index.html"


class _MenuPage(QWebEnginePage):
    def javaScriptConsoleMessage(self, level, message, line, source):
        print(f"{config.LOG_PREFIX} [menu-js] {message} (line {line})", flush=True)


class MenuBridge(QObject):
    """暴露给 Vue 的桥接对象（JS 侧：channel.objects.menu）。"""
    shown = Signal()
    chatDelta = Signal(str)
    chatDone = Signal(str)
    chatError = Signal(str)

    def __init__(self, controller, window: "MenuWindow"):
        super().__init__(window if isinstance(window, QObject) else None)
        self.controller = controller
        self.window = window
        # AI 对话（API Key 只存在于请求参数里，不在桌宠侧存储）
        self._task: Optional[ai_chat.ChatTask] = None
        self._reply_parts: List[str] = []
        self._last_user = ""
        self._memory_ready = False       # 每次都首次对话前初始化知识库记忆
        self._session_pairs: List[tuple] = []
        self._poll_timer = QTimer(self)
        self._poll_timer.setInterval(40)
        self._poll_timer.timeout.connect(self._poll_chat)

    # ---------------- 桌宠联动
    @Slot(result=str)
    def getStatus(self) -> str:
        data = self.controller.status_dict()
        data["ok"] = True
        return json.dumps(data, ensure_ascii=False)

    @Slot(str)
    def sendCmd(self, payload: str) -> None:
        try:
            cmd = json.loads(payload or "{}")
        except Exception:
            return
        self.controller.handle_command(cmd if isinstance(cmd, dict) else {})

    # ---------------- 知识库
    @Slot(str, str, result=str)
    def importMd(self, name: str, content: str) -> str:
        return json.dumps(knowledge.import_doc(name, content), ensure_ascii=False)

    @Slot(result=str)
    def pickMd(self) -> str:
        self.window._modal = True
        try:
            path, _ = QFileDialog.getOpenFileName(
                self.window, "选择 Markdown 知识文档", str(knowledge.knowledge_dir()),
                "Markdown (*.md *.markdown)")
        finally:
            self.window._modal = False
            self.window.raise_()
            self.window.activateWindow()
        if not path:
            return "null"
        try:
            p = Path(path)
            data = {"name": p.name, "content": p.read_text(encoding="utf-8")}
        except OSError:
            return "null"
        return json.dumps(data, ensure_ascii=False)

    @Slot(result=str)
    def listDocs(self) -> str:
        return json.dumps(knowledge.list_docs(), ensure_ascii=False)

    @Slot(str, result=str)
    def readDoc(self, name: str) -> str:
        return json.dumps(knowledge.read_doc(name), ensure_ascii=False)

    @Slot(str, result=bool)
    def removeDoc(self, name: str) -> bool:
        return knowledge.remove_doc(name)

    @Slot(result=str)
    def getKnowledgeDir(self) -> str:
        return str(knowledge.knowledge_dir())

    @Slot()
    def openDir(self) -> None:
        try:
            os.startfile(str(knowledge.knowledge_dir()))
        except OSError as exc:
            print(f"{config.LOG_PREFIX} 打开知识库目录失败: {exc}", flush=True)

    # ---------------- AI 对话
    @Slot(str, str, str, str)
    def chat(self, api_key: str, base_url: str, model: str, messages_json: str) -> None:
        api_key = (api_key or "").strip()
        if not api_key:
            self.chatError.emit("请先填写 API Key")
            return
        try:
            messages = json.loads(messages_json or "[]")
            if not isinstance(messages, list):
                messages = []
        except Exception:
            self.chatError.emit("对话数据格式错误")
            return
        if self._task is not None:
            self.cancelChat()
        memory = ""
        if not self._memory_ready:               # 首次对话前初始化：读取/创建知识库记忆 md
            try:
                memory = ai_memory.memory_context()
            except Exception as exc:
                print(f"{config.LOG_PREFIX} 读取 AI 对话记忆失败: {exc}", flush=True)
            self._memory_ready = True
        self._last_user = ""
        for m in reversed(messages):
            if isinstance(m, dict) and m.get("role") == "user":
                self._last_user = str(m.get("content") or "").strip()
                break
        self._reply_parts = []
        self._task = ai_chat.ChatTask(api_key, base_url, model, messages, memory=memory)
        self._task.start()
        self._poll_timer.start()

    @Slot()
    def cancelChat(self) -> None:
        if self._task is not None:
            self._task.cancel.set()

    def _poll_chat(self) -> None:
        task = self._task
        if task is None:
            self._poll_timer.stop()
            return
        while True:
            ev = task.poll()
            if ev is None:
                return
            kind, payload = ev
            if kind == "delta":
                self._reply_parts.append(payload)
                self.chatDelta.emit(payload)
            elif kind in ("done", "cancelled"):
                text = payload or "".join(self._reply_parts)
                if self._last_user or text:
                    self._session_pairs.append((self._last_user, text))
                self.chatDone.emit(text)
            elif kind == "error":
                self.chatError.emit(payload)
            elif kind == "end":
                self._task = None
                self._poll_timer.stop()
                return

    def flush_memory(self) -> None:
        """进程结束/面板收起前强制整理：把本轮对话写入知识库 AI对话记忆.md。"""
        if not self._session_pairs:
            return
        pairs, self._session_pairs = self._session_pairs, []
        try:
            ai_memory.save_session(pairs)
        except Exception as exc:
            print(f"{config.LOG_PREFIX} 保存 AI 对话记忆失败: {exc}", flush=True)

    def on_panel_hidden(self) -> None:
        if self._task is not None:
            self._task.cancel.set()
        self.flush_memory()
        self._memory_ready = False               # 下次打开面板后的首次对话重新初始化记忆

    def shutdown(self) -> None:
        """桌宠退出时调用：停止生成并强制保存对话记忆。"""
        if self._task is not None:
            self._task.cancel.set()
        self.flush_memory()

    # ---------------- 窗口控制
    @Slot()
    def hidePanel(self) -> None:
        self.window.hide()

    @Slot(result=bool)
    def startDrag(self) -> bool:
        """标题栏按下时调用：交给系统原生窗口拖动（frameless 窗口也能平滑拖动）。"""
        return self.window.start_drag()

    @Slot(int, int)
    def moveBy(self, dx: int, dy: int) -> None:
        """拖动兜底：按屏幕像素增量移动窗口。"""
        self.window.move(self.window.x() + int(dx), self.window.y() + int(dy))

    @Slot(int, int)
    def resizePanel(self, w: int, h: int) -> None:
        self.window.apply_size(w, h)


class MenuWindow(QWidget):
    def __init__(self, controller):
        super().__init__(None, Qt.WindowType.FramelessWindowHint | Qt.WindowType.WindowStaysOnTopHint
                         | Qt.WindowType.Tool)
        self.controller = controller
        self.setWindowTitle("鲸鱼菜单")
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground, True)
        self._anchor: Optional[QPoint] = None
        self._size = (360, 620)
        self._modal = False
        self.setFixedSize(*self._size)

        self.view = QWebEngineView(self)
        self.view.setContextMenuPolicy(Qt.ContextMenuPolicy.NoContextMenu)
        page = _MenuPage(self.view)
        page.setBackgroundColor(QColor(0, 0, 0, 0))
        self.view.setPage(page)

        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.addWidget(self.view)

        self.channel = QWebChannel(self)
        self.bridge = MenuBridge(controller, self)
        self.channel.registerObject("menu", self.bridge)
        page.setWebChannel(self.channel)

        index = menu_dist_index()
        if index.exists():
            self.view.load(QUrl.fromLocalFile(str(index)))
        else:
            print(f"{config.LOG_PREFIX} 未找到 Vue 菜单构建产物: {index}"
                  f"（请先运行 cd menu-app && npm run build:web）", flush=True)

        QShortcut(QKeySequence(Qt.Key.Key_Escape), self, activated=self.hide)

    # ---------------- 显示 / 定位
    def _screen_at_anchor(self):
        if self._anchor is not None:
            screen = QGuiApplication.screenAt(self._anchor)
            if screen is not None:
                return screen
        return QGuiApplication.primaryScreen()

    def show_at(self, x: Optional[int] = None, y: Optional[int] = None) -> None:
        if x is None or y is None:
            pos = QGuiApplication.primaryScreen().cursor().pos()
            self._anchor = QPoint(pos.x(), pos.y())
        else:
            self._anchor = QPoint(int(x), int(y))
        self.reposition()
        self.show()
        self.raise_()
        self.activateWindow()
        self.bridge.shown.emit()

    def apply_size(self, w: int, h: int) -> None:
        avail = self._screen_at_anchor().availableGeometry()
        w = max(320, min(WINDOW_W, int(w) or WINDOW_W))
        h = max(320, min(int(h) or 620, avail.height() - 12))
        self._size = (w, h)
        self.setFixedSize(w, h)
        self.reposition()

    def reposition(self) -> None:
        avail = self._screen_at_anchor().availableGeometry()
        w, h = self._size
        pt = self._anchor or QPoint(avail.center())
        x = min(max(pt.x() + 10, avail.left() + 6), max(avail.left() + 6, avail.right() - w - 5))
        y = min(max(pt.y() + 10, avail.top() + 6), max(avail.top() + 6, avail.bottom() - h - 5))
        self.move(int(x), int(y))

    def event(self, event):
        if (event.type() == QEvent.Type.WindowDeactivate and self.isVisible()
                and not self._modal):
            self.hide()
        return super().event(event)

    def hideEvent(self, event):
        # 面板收起：停止生成、把本轮对话整理进知识库记忆、通知前端清空 API Key
        self.bridge.on_panel_hidden()
        try:
            self.view.page().runJavaScript("window.__onPanelHidden && window.__onPanelHidden()")
        except Exception:
            pass
        super().hideEvent(event)

    def shutdown(self) -> None:
        self.bridge.shutdown()
        self.hide()

    def start_drag(self) -> bool:
        """用系统原生移动循环拖动窗口（Windows 下由 startSystemMove 实现）。"""
        handle = self.windowHandle()
        if handle is None:
            return False
        try:
            return bool(handle.startSystemMove())
        except Exception:
            return False
