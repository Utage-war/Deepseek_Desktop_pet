# -*- coding: utf-8 -*-
"""对话气泡 + GIF 表情包：按角色当前状态随机弹出表情气泡。

- 表情来源：用户目录 `项目根/表情包/`（.gif/.png/.webp，自动扫描）；为空时退回内置 GIF（app/assets/gifs）。
- 文件名/子目录名含关键词即自动归类到对应状态（见 config.STICKER_TAG_RULES），否则作为通用表情。
- 气泡窗口透明无边框、置顶、点击穿透，跟随宠物移动。
"""
import random
import time
from dataclasses import dataclass
from pathlib import Path
from typing import List, Optional, Set

from PySide6.QtCore import QPoint, QRect, QRectF, QSize, Qt
from PySide6.QtGui import (QColor, QImageReader, QMovie, QPainter, QPainterPath,
                           QPen, QPixmap)
from PySide6.QtWidgets import QWidget

from . import config


# ================================================================== 表情库
@dataclass(frozen=True)
class Sticker:
    path: Path
    tags: frozenset
    source: str     # "user" / "builtin"


def classify_tags(path: Path) -> frozenset:
    """按文件名 + 所在子目录名匹配关键词，命中第一个规则即归类；都不命中归为 "any"。"""
    text = f"{path.parent.name} {path.stem}".lower()
    tags: Set[str] = set()
    for tag, keywords in config.STICKER_TAG_RULES:
        for kw in keywords:
            if kw.lower() in text:
                tags.add(tag)
                break
    if not tags:
        tags.add("any")
    return frozenset(tags)


class StickerBank:
    def __init__(self, user_dir=None, builtin_dir=None):
        self.user_dir = Path(user_dir or config.STICKER_DIR)
        self.builtin_dir = Path(builtin_dir or config.BUILTIN_GIFS_DIR)
        self._user: List[Sticker] = []
        self._builtin: List[Sticker] = []
        self._last_scan = -1e9
        self._snapshot = None
        self.rescan(force=True)

    def _scan_dir(self, d: Path, source: str) -> List[Sticker]:
        if not d.is_dir():
            return []
        out: List[Sticker] = []
        max_bytes = config.STICKER_MAX_MB * 1024 * 1024
        try:
            files = sorted(p for p in d.rglob("*") if p.is_file() and p.suffix.lower() in config.STICKER_EXTENSIONS)
        except OSError:
            return []
        for p in files:
            try:
                size = p.stat().st_size
            except OSError:
                continue
            if size <= 0 or size > max_bytes:
                continue
            out.append(Sticker(p, classify_tags(p), source))
        return out

    def _take_snapshot(self):
        items = []
        for d in (self.user_dir, self.builtin_dir):
            if not d.is_dir():
                continue
            try:
                for p in d.rglob("*"):
                    if p.is_file() and p.suffix.lower() in config.STICKER_EXTENSIONS:
                        try:
                            st = p.stat()
                            items.append((str(p), st.st_mtime_ns, st.st_size))
                        except OSError:
                            pass
            except OSError:
                pass
        return tuple(sorted(items))

    def rescan(self, force: bool = False, now: Optional[float] = None) -> bool:
        """节流扫描；目录内容变化（新增/删除/修改）时刷新列表。"""
        now = time.monotonic() if now is None else now
        if not force and now - self._last_scan < config.STICKER_SCAN_SECONDS:
            return False
        self._last_scan = now
        snap = self._take_snapshot()
        if not force and snap == self._snapshot:
            return False
        self._snapshot = snap
        self._user = self._scan_dir(self.user_dir, "user")
        self._builtin = self._scan_dir(self.builtin_dir, "builtin")
        return True

    @property
    def user_stickers(self) -> List[Sticker]:
        return list(self._user)

    @property
    def builtin_stickers(self) -> List[Sticker]:
        return list(self._builtin)

    def active(self) -> List[Sticker]:
        """用户目录非空时只用用户的，否则用内置兜底。"""
        return self._user if self._user else self._builtin

    def pick(self, tag: str, rng: random.Random, avoid: Optional[Path] = None) -> Optional[Sticker]:
        """按状态标签挑选：同标签 → 近义标签 → 通用 → 内置/任意兜底；用户目录优先。"""
        tags = (tag,) + tuple(config.STICKER_TAG_ALIASES.get(tag, ()))

        def choose(pool: List[Sticker], match) -> Optional[Sticker]:
            cand = [s for s in pool if match(s)]
            if not cand:
                return None
            if avoid is not None and len(cand) > 1:
                cand2 = [s for s in cand if s.path != avoid]
                if cand2:
                    cand = cand2
            return rng.choice(cand)

        for pool in (self._user, self._builtin):
            if not pool:
                continue
            s = choose(pool, lambda x: any(t in x.tags for t in tags))
            if s:
                return s
            s = choose(pool, lambda x: "any" in x.tags)
            if s:
                return s
        everything = self._user + self._builtin
        return rng.choice(everything) if everything else None


# ================================================================== 气泡窗口
class BubbleWindow(QWidget):
    """跟随角色头顶的对话气泡：透明无边框、置顶、点击穿透、不抢焦点。"""

    TAIL = 10
    PAD = 10
    TAIL_T = 0.62          # 侧边气泡：小尾巴在气泡右边竖向上所处比例（与头部中心对齐）
    MODE_RIGHT = "right"   # 气泡在角色左侧，尾巴朝右指向角色
    MODE_BOTTOM = "bottom" # 兜底：气泡在头顶上方，尾巴朝下

    def __init__(self):
        super().__init__(None, Qt.WindowType.FramelessWindowHint | Qt.WindowType.WindowStaysOnTopHint
                         | Qt.WindowType.Tool | Qt.WindowType.WindowTransparentForInput
                         | Qt.WindowType.WindowDoesNotAcceptFocus)
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground, True)
        self.setAttribute(Qt.WidgetAttribute.WA_ShowWithoutActivating, True)
        self.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents, True)
        self.movie: Optional[QMovie] = None
        self.pixmap: Optional[QPixmap] = None
        self.content_size = QSize(120, 120)
        self.source_path: Optional[Path] = None
        self.tail_mode = self.MODE_RIGHT
        self.hide()

    def clear_content(self) -> None:
        if self.movie is not None:
            try:
                self.movie.frameChanged.disconnect(self.update)
            except Exception:
                pass
            self.movie.stop()
            self.movie.deleteLater()
            self.movie = None
        self.pixmap = None

    def load(self, path: Path, max_px: int, tail_mode: str = MODE_RIGHT) -> None:
        """加载静态图或 GIF；无法解析时抛 ValueError。tail_mode: right=左侧气泡(尾巴朝右) / bottom=头顶气泡。"""
        self.clear_content()
        self.tail_mode = tail_mode
        path = Path(path)
        reader = QImageReader(str(path))
        size = reader.size()
        if not size.isValid() or size.width() <= 0 or size.height() <= 0:
            raise ValueError(f"无法读取表情图片: {path}")
        w0, h0 = size.width(), size.height()
        scale = max_px / float(max(w0, h0)) if max(w0, h0) > max_px else 1.0
        cw = max(1, int(round(w0 * scale)))
        ch = max(1, int(round(h0 * scale)))
        self.content_size = QSize(cw, ch)
        if path.suffix.lower() == ".gif":
            movie = QMovie(str(path))
            if not movie.isValid():
                raise ValueError(f"无效 GIF: {path}")
            movie.setCacheMode(QMovie.CacheMode.CacheAll)
            movie.setScaledSize(self.content_size)
            movie.frameChanged.connect(self.update)
            self.movie = movie
            movie.start()
        else:
            img = reader.read()
            if img.isNull():
                raise ValueError(f"无法解码图片: {path}")
            pm = QPixmap.fromImage(img).scaled(cw, ch, Qt.AspectRatioMode.IgnoreAspectRatio,
                                               Qt.TransformationMode.SmoothTransformation)
            self.pixmap = pm
        self.source_path = path
        if self.tail_mode == self.MODE_RIGHT:
            self.setFixedSize(cw + 2 * self.PAD + self.TAIL, ch + 2 * self.PAD)
        else:
            self.setFixedSize(cw + 2 * self.PAD, ch + 2 * self.PAD + self.TAIL)
        self.update()

    def pause(self) -> None:
        if self.movie is not None:
            self.movie.setPaused(True)
        self.hide()

    def resume(self) -> None:
        if self.movie is not None:
            self.movie.setPaused(False)

    def tail_center_y(self) -> float:
        """侧边气泡小尾巴尖在当前窗口内的 y 坐标。"""
        return 2.0 + (self.height() - 4.0) * self.TAIL_T

    def paintEvent(self, event) -> None:
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        p.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform, True)
        w, h = self.width(), self.height()
        shape = QPainterPath()
        tail = QPainterPath()
        if self.tail_mode == self.MODE_RIGHT:
            # 气泡在角色左侧：小尾巴在右边指向角色
            body = QRectF(2.0, 2.0, w - self.TAIL - 4.0, h - 4.0)
            shape.addRoundedRect(body, 18.0, 18.0)
            cy = self.tail_center_y()
            tail.moveTo(body.right() - 2.0, cy - 9.0)
            tail.lineTo(body.right() - 2.0, cy + 9.0)
            tail.lineTo(w - 2.0, cy)
            tail.closeSubpath()
        else:
            body = QRectF(2.0, 2.0, w - 4.0, h - self.TAIL - 4.0)
            shape.addRoundedRect(body, 18.0, 18.0)
            cx = w / 2.0
            tail.moveTo(cx - 9.0, body.bottom() - 2.0)
            tail.lineTo(cx + 9.0, body.bottom() - 2.0)
            tail.lineTo(cx, h - 2.0)
            tail.closeSubpath()
        shape = shape.united(tail)
        p.setPen(QPen(QColor(255, 166, 202), 3.0))
        p.setBrush(QColor(255, 252, 254, 244))
        p.drawPath(shape)

        x, y = self.PAD, self.PAD
        if self.movie is not None:
            pix = self.movie.currentPixmap()
            if not pix.isNull():
                if pix.size() != self.content_size:
                    pix = pix.scaled(self.content_size, Qt.AspectRatioMode.IgnoreAspectRatio,
                                     Qt.TransformationMode.SmoothTransformation)
                p.drawPixmap(x, y, pix)
        elif self.pixmap is not None:
            p.drawPixmap(x, y, self.pixmap)
        p.end()


# ================================================================== 随机触发控制
class StickerController:
    def __init__(self, bank: StickerBank, rng: random.Random, bubble: Optional[BubbleWindow] = None):
        self.bank = bank
        self.rng = rng
        self.bubble = bubble if bubble is not None else BubbleWindow()
        self.next_timer = rng.uniform(*config.STICKER_INTERVAL)
        self.visible = False
        self.hold = 0.0
        self.cur_tag = "idle"
        self.paused = False
        self.total_pops = 0
        self._pending: Optional[float] = None
        self._last_key = None
        self._last_path: Optional[Path] = None
        self._geo = None    # 最近一次 update 传入的 (脚底锚点x, 窗口顶y, 屏幕矩形)

    def update(self, dt: float, tag: str, state_key: str, anchor_screen_x: float,
               window_top_y: float, screen_rect: QRect) -> None:
        if self.paused:
            return
        self._geo = (anchor_screen_x, window_top_y, screen_rect)
        self.cur_tag = tag
        self.bank.rescan()
        if state_key != self._last_key:
            self._last_key = state_key
            delay = config.STICKER_STATE_DELAY.get(tag, 0.4)
            if self._pending is None:   # 互动触发的表情优先，不被状态切换覆盖
                self._pending = self.next_timer + delay   # 自动状态切换不绕过间隔，走完间隔后再稍等
        if self.visible:
            self.hold -= dt
            if self.hold <= 0.0:
                self.hide_bubble()
        if self._pending is not None:
            self._pending -= dt
            if self._pending <= 0.0:
                self._pending = None
                self.pop(tag)
        else:
            self.next_timer -= dt
            if self.next_timer <= 0.0:
                self.pop(tag)
        if self.visible:
            self.reposition(anchor_screen_x, window_top_y, screen_rect)

    @staticmethod
    def _left_mode_fits(anchor_screen_x: float, screen_rect: QRect) -> bool:
        """角色左侧是否有足够空间放气体框（否则回退到头顶上方）。"""
        est_w = config.STICKER_MAX_PX + 2 * BubbleWindow.PAD + BubbleWindow.TAIL
        char_left = anchor_screen_x - 244.0 * config.DISPLAY_SCALE - 4.0
        return char_left - est_w >= screen_rect.left() + 4

    def trigger(self, tag: Optional[str] = None, delay: Optional[float] = None) -> None:
        """互动（点击 / 拖拽 / 菜单动作）时立即安排一张对应状态的表情，不影响随机间隔。"""
        if self.paused:
            return
        if tag:
            self.cur_tag = tag
        if delay is None:
            delay = config.STICKER_STATE_DELAY.get(self.cur_tag, 0.4)
        self._pending = max(0.05, float(delay))

    def pop(self, tag: Optional[str] = None, force: bool = False) -> Optional[Sticker]:
        """立刻弹出一个当前状态的随机表情；force=True 时可替换正在显示的气泡。气泡默认在角色左侧。"""
        if self.paused:
            return None
        tag = tag or self.cur_tag
        self.cur_tag = tag
        if self.visible and not force:
            return None
        sticker = self.bank.pick(tag, self.rng, avoid=self._last_path)
        if sticker is None:
            self.next_timer = self.rng.uniform(*config.STICKER_INTERVAL)
            return None
        geo = self._geo
        mode = BubbleWindow.MODE_RIGHT
        if geo is not None and not self._left_mode_fits(geo[0], geo[2]):
            mode = BubbleWindow.MODE_BOTTOM
        try:
            self.bubble.load(sticker.path, config.STICKER_MAX_PX, tail_mode=mode)
        except Exception as exc:
            print(f"{config.LOG_PREFIX} 表情加载失败，已跳过: {sticker.path} ({exc})")
            self.next_timer = self.rng.uniform(*config.STICKER_INTERVAL)
            return None
        self._last_path = sticker.path
        self._last_key = None
        self.visible = True
        self.hold = self.rng.uniform(*config.STICKER_DURATION)
        self.total_pops += 1
        if geo is not None:
            self.reposition(*geo)
        self.bubble.show()
        self.next_timer = self.rng.uniform(*config.STICKER_INTERVAL)
        self._pending = None
        return sticker

    def reposition(self, anchor_screen_x: float, window_top_y: float, screen_rect: QRect) -> None:
        """气泡位置 = 宠物窗口整数坐标 + 固定整数偏移，保证与角色保持严格固定间距、不抖动。"""
        if not self.visible:
            return
        bw, bh = self.bubble.width(), self.bubble.height()
        # 宠物窗口左上角（与 PetController._window_pos 相同的取整方式）
        wx = int(round(anchor_screen_x - config.ANCHOR_LOCAL_X))
        wy = int(round(window_top_y))
        if self.bubble.tail_mode == BubbleWindow.MODE_RIGHT:
            # 角色左侧：尾巴尖对着头部中心左侧
            off_x = config.ANCHOR_LOCAL_X - 244.0 * config.DISPLAY_SCALE - 4.0 - bw
            off_y = config.ANCHOR_LOCAL_Y - 445.0 * config.DISPLAY_SCALE - self.bubble.tail_center_y()
            x = wx + int(round(off_x))
            y = wy + int(round(off_y))
        else:
            x = wx + int(round(config.ANCHOR_LOCAL_X - bw / 2.0))
            y = wy + int(round(config.FX_MARGIN_TOP - 6 - bh))
        x = max(screen_rect.left(), min(screen_rect.right() - bw, x))
        y = max(screen_rect.top(), min(screen_rect.bottom() - bh, y))
        if self.bubble.pos() != QPoint(x, y):
            self.bubble.move(x, y)

    def hide_bubble(self) -> None:
        if self.visible:
            self.visible = False
            self.bubble.pause()

    def pause(self) -> None:
        self.paused = True
        if self.visible:
            self.visible = False
        self.bubble.pause()

    def resume(self) -> None:
        self.paused = False
        self.visible = False
        self._pending = None
        self._last_key = None
        self.next_timer = self.rng.uniform(*config.STICKER_INTERVAL)
