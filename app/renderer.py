# -*- coding: utf-8 -*-
"""运行时渲染：烘焙帧 QPixmap 缓存、按脚底锚点绘制、镜像、压暗挤出层转身、落地压缩、命中检测。"""
import json
from collections import OrderedDict
from pathlib import Path
from typing import Dict, List, Optional, Tuple

import numpy as np
from PySide6.QtCore import QPointF, Qt
from PySide6.QtGui import QColor, QImage, QPainter, QPixmap

from . import anim, config


class FrameStore:
    """加载 app/assets/frames 下的 PNG 帧缓存；按片段懒加载 + LRU 淘汰控制常驻内存。"""

    MAX_CACHED_FRAMES = 104     # 常驻帧数上限（约 135MB；需容纳 idle 48 + sleep 48 + 转身 3）
    MAX_DARK = 48               # 转身压暗层缓存上限

    def __init__(self, frames_dir=None):
        self.dir = Path(frames_dir or config.FRAMES_DIR)
        with open(self.dir / "meta.json", "r", encoding="utf-8") as f:
            self.meta = json.load(f)
        self.views: Dict[str, dict] = self.meta["views"]
        self.clips: Dict[str, dict] = self.meta["clips"]
        self._frames: "OrderedDict[str, List[QPixmap]]" = OrderedDict()
        self._dark: "OrderedDict[Tuple[str, int, float], QPixmap]" = OrderedDict()
        self._alpha: Dict[Tuple[str, int], np.ndarray] = {}

    def _cached_frames(self) -> int:
        return sum(len(v) for v in self._frames.values())

    def _evict(self, keep: str) -> None:
        while self._cached_frames() > self.MAX_CACHED_FRAMES and len(self._frames) > 1:
            old_key = next(iter(self._frames))
            if old_key == keep:
                self._frames.move_to_end(old_key)
                continue
            self._frames.pop(old_key)
            for k in [k for k in self._alpha if k[0] == old_key]:
                self._alpha.pop(k, None)
            for k in [k for k in self._dark if k[0] == old_key]:
                self._dark.pop(k, None)

    def clip_frames(self, key: str) -> List[QPixmap]:
        if key in self._frames:
            self._frames.move_to_end(key)
            return self._frames[key]
        view, name = key.split("/", 1)
        n = int(self.clips[key]["frames"])
        pms: List[QPixmap] = []
        for i in range(n):
            path = self.dir / view / name / f"{i:03d}.png"
            pm = QPixmap(str(path))
            if pm.isNull():
                raise FileNotFoundError(f"帧缓存缺失: {path}（请运行 python -m app.bake）")
            pms.append(pm)
        self._frames[key] = pms
        self._evict(keep=key)
        return pms

    def frame(self, key: str, idx: int) -> QPixmap:
        pms = self.clip_frames(key)
        return pms[max(0, min(len(pms) - 1, int(idx)))]

    def preload(self) -> None:
        """只预加载初始常用片段（idle / walk / 三视图转身帧），其余按需加载。"""
        for key in ("front/idle", "side/walk", "front/turn", "side/turn", "back/turn"):
            if key in self.clips:
                self.clip_frames(key)

    def dark(self, key: str, idx: int, factor: float) -> QPixmap:
        """返回压暗到 factor 亮度的剪影帧（SourceAtop 叠黑，保留 alpha）。"""
        k = (key, int(idx), round(float(factor), 3))
        pm = self._dark.get(k)
        if pm is None:
            pm = QPixmap(self.frame(key, idx))
            p = QPainter(pm)
            p.setCompositionMode(QPainter.CompositionMode.CompositionMode_SourceAtop)
            p.fillRect(pm.rect(), QColor(0, 0, 0, int(round(255 * (1.0 - factor)))))
            p.end()
            self._dark[k] = pm
            while len(self._dark) > self.MAX_DARK:
                self._dark.popitem(last=False)
        else:
            self._dark.move_to_end(k)
        return pm

    def alpha_mask(self, key: str, idx: int) -> np.ndarray:
        k = (key, int(idx))
        m = self._alpha.get(k)
        if m is None:
            img = self.frame(key, idx).toImage().convertToFormat(QImage.Format.Format_RGBA8888)
            w, h = img.width(), img.height()
            arr = np.frombuffer(img.constBits(), np.uint8).reshape((h, img.bytesPerLine()))
            arr = arr[:, : w * 4].reshape(h, w, 4)
            m = arr[..., 3] > 24
            self._alpha[k] = m
        return m


# ================================================================== 绘制
def _draw_sprite(painter: QPainter, pm: QPixmap, anchor_local, info: dict,
                 sx: float = 1.0, sy: float = 1.0, mirror: bool = False,
                 offset: Tuple[float, float] = (0.0, 0.0)) -> None:
    s = config.DISPLAY_SCALE
    anchor = info["anchor"]
    foot_dy = float(info.get("foot_dy", 0.0))
    ax = anchor_local[0] + offset[0]
    ay = anchor_local[1] + offset[1] + foot_dy * s
    painter.save()
    painter.translate(ax, ay)
    painter.scale(s * sx * (-1.0 if mirror else 1.0), s * sy)
    painter.translate(-anchor[0], -anchor[1])
    painter.drawPixmap(0, 0, pm)
    painter.restore()


def _max_extrude_offset(sx: float, info: dict, behind: int) -> float:
    size, anchor = info["size"], info["anchor"]
    half_w = max(float(anchor[0]), float(size[0]) - float(anchor[0]))
    return anim.turn_extrude_offset(sx, half_w, behind)


def draw_extruded(painter: QPainter, store: FrameStore, clip_key: str, idx: int, view: str,
                  sx: float, behind: int, mirror: bool, anchor_local,
                  offset: Tuple[float, float] = (0.0, 0.0)) -> None:
    """压扁/展开 + 背后 N 层逐层压暗的挤出剪影，再画正常亮度的当前帧。"""
    info = store.views[view]
    layers = config.EXTRUDE_LAYERS
    max_off = _max_extrude_offset(sx, info, behind)
    # 从最远最暗层画到最近最亮层
    for i in range(layers, 0, -1):
        bright = anim.extrude_brightness(i, layers)
        frac = i / layers
        dpm = store.dark(clip_key, idx, bright)
        _draw_sprite(painter, dpm, anchor_local, info, sx=sx, sy=1.0, mirror=mirror,
                     offset=(offset[0] + behind * frac * max_off, offset[1]))
    _draw_sprite(painter, store.frame(clip_key, idx), anchor_local, info, sx=sx, sy=1.0, mirror=mirror,
                 offset=offset)


def draw_visual(painter: QPainter, store: FrameStore, vis, anchor_local) -> None:
    if vis is None:
        return
    if vis.kind == "turn" and vis.turn:
        t = vis.turn
        sx, phase, _h = anim.turn_sx(t["u"])
        if phase == 0:
            view, mirror, behind = t["from_view"], bool(t["from_mirror"]), int(t["behind"])
        else:
            view, mirror, behind = t["to_view"], bool(t["to_mirror"]), int(t["behind"])
        draw_extruded(painter, store, f"{view}/turn", 0, view, sx, behind, mirror, anchor_local, vis.offset)
    else:
        info = store.views[vis.view]
        pm = store.frame(vis.clip, vis.frame)
        _draw_sprite(painter, pm, anchor_local, info, sx=vis.sx, sy=vis.sy, mirror=vis.mirror, offset=vis.offset)


# ================================================================== 命中检测
def _hit_mask(store: FrameStore, clip: str, idx: int, view: str, lx: float, ly: float,
              anchor_local, sx: float, sy: float, mirror: bool, offset, pad_px: float = 3.0) -> bool:
    s = config.DISPLAY_SCALE
    info = store.views[view]
    anchor = info["anchor"]
    foot_dy = float(info.get("foot_dy", 0.0))
    ax = anchor_local[0] + offset[0]
    ay = anchor_local[1] + offset[1] + foot_dy * s
    mx = -1.0 if mirror else 1.0
    px = anchor[0] + (lx - ax) * mx / max(1e-6, s * sx)
    py = anchor[1] + (ly - ay) / max(1e-6, s * sy)
    pad_x = pad_px / max(1e-6, s * sx)
    pad_y = pad_px / max(1e-6, s * sy)
    mask = store.alpha_mask(clip, idx)
    h, w = mask.shape
    x0 = max(0, int(px - pad_x))
    x1 = min(w - 1, int(px + pad_x))
    y0 = max(0, int(py - pad_y))
    y1 = min(h - 1, int(py + pad_y))
    if x0 > x1 or y0 > y1:
        return False
    return bool(mask[y0:y1 + 1, x0:x1 + 1].any())


def visual_hit(store: FrameStore, vis, local_pt: Tuple[float, float], anchor_local) -> bool:
    """判断窗口局部坐标点是否落在角色不透明像素上（透明区域返回 False -> 点击穿透）。"""
    if vis is None:
        return False
    lx, ly = float(local_pt[0]), float(local_pt[1])
    if vis.kind == "turn" and vis.turn:
        t = vis.turn
        sx, phase, _h = anim.turn_sx(t["u"])
        if phase == 0:
            view, mirror, behind = t["from_view"], bool(t["from_mirror"]), int(t["behind"])
        else:
            view, mirror, behind = t["to_view"], bool(t["to_mirror"]), int(t["behind"])
        clip = f"{view}/turn"
        if _hit_mask(store, clip, 0, view, lx, ly, anchor_local, sx, 1.0, mirror, vis.offset):
            return True
        # 挤出剪影也算命中
        max_off = _max_extrude_offset(sx, store.views[view], behind)
        for frac in (0.25, 0.5, 0.75, 1.0):
            off = (vis.offset[0] + frac * max_off, vis.offset[1])
            if _hit_mask(store, clip, 0, view, lx, ly, anchor_local, sx, 1.0, mirror, off):
                return True
        return False
    return _hit_mask(store, vis.clip, vis.frame, vis.view, lx, ly, anchor_local,
                     vis.sx, vis.sy, vis.mirror, vis.offset)
