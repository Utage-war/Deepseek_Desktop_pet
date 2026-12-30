# -*- coding: utf-8 -*-
"""粒子特效：爱心 / 汗滴 / 音符 / 星星 / Zzz / 绕头旋转星星（QPainter 矢量绘制）。

粒子坐标以“脚底锚点”为原点（屏幕像素）：x 向右为正，y 向下为正（头顶为负）。
"""
import math
from dataclasses import dataclass, field
from typing import Dict, List, Optional, Tuple

from PySide6.QtCore import QPointF, Qt
from PySide6.QtGui import QColor, QFont, QPainter, QPainterPath, QPen

from . import config

HEAD_Y = config.HEAD_TOP_1X * config.DISPLAY_SCALE          # 头顶相对脚底锚点的 y（约 -190）
HEAD_CENTER_Y = HEAD_Y + 150.0 * config.DISPLAY_SCALE       # 头部中心参考高度
SIZE_K = config.DISPLAY_SCALE / 0.65                        # 相对原 0.65 缩放的比例（当前 0.5）

KINDS = ("heart", "sweat", "note", "star", "question", "zzz", "orbit")


@dataclass
class Particle:
    kind: str
    x: float
    y: float
    vx: float = 0.0
    vy: float = 0.0
    age: float = 0.0
    life: float = 1.2
    size: float = 16.0
    color: Tuple[int, int, int] = (255, 255, 255)
    rot: float = 0.0
    rot_speed: float = 0.0       # 度/秒
    gravity: float = 0.0
    sway: float = 0.0
    phase: float = 0.0
    extra: dict = field(default_factory=dict)


class EffectSystem:
    def __init__(self, rng=None):
        import random
        self.rng = rng or random.Random()
        self.particles: List[Particle] = []

    # ------------------------------------------------------------ 发射
    def emit(self, kind: str, count: int = 1, origin: Optional[Tuple[float, float]] = None,
             life: Optional[float] = None) -> None:
        rng = self.rng
        if origin is None:
            origin = (0.0, HEAD_Y)
        ox, oy = origin
        for i in range(count):
            if kind == "heart":
                self.particles.append(Particle(
                    "heart", ox + rng.uniform(-38, 38), oy + rng.uniform(-10, 25),
                    vx=rng.uniform(-16, 16), vy=rng.uniform(-58, -36),
                    life=life or rng.uniform(1.1, 1.6), size=rng.uniform(14, 22),
                    color=(255, 118, 164), rot=rng.uniform(-15, 15), sway=rng.uniform(15, 30),
                    phase=rng.uniform(0, 6.28)))
            elif kind == "star":
                self.particles.append(Particle(
                    "star", ox + rng.uniform(-46, 46), oy + rng.uniform(-5, 35),
                    vx=rng.uniform(-14, 14), vy=rng.uniform(-26, -8),
                    life=life or rng.uniform(0.85, 1.2), size=rng.uniform(10, 17),
                    color=(255, 214, 92), rot=rng.uniform(0, 72), rot_speed=rng.uniform(-140, 140),
                    sway=rng.uniform(4, 12), phase=rng.uniform(0, 6.28)))
            elif kind == "question":
                self.particles.append(Particle(
                    "question", ox + rng.uniform(-46, 46), oy + rng.uniform(-5, 30),
                    vx=rng.uniform(-10, 10), vy=rng.uniform(-40, -26),
                    life=life or rng.uniform(1.0, 1.35), size=rng.uniform(17, 23),
                    color=rng.choice([(140, 160, 255), (160, 135, 250), (110, 175, 250)]),
                    rot=rng.uniform(-14, 14), rot_speed=rng.uniform(-70, 70),
                    sway=rng.uniform(10, 20), phase=rng.uniform(0, 6.28)))
            elif kind == "note":
                self.particles.append(Particle(
                    "note", ox + rng.uniform(-30, 30), oy + rng.uniform(0, 20),
                    vx=rng.uniform(-12, 12), vy=rng.uniform(-46, -32),
                    life=life or rng.uniform(1.1, 1.5), size=rng.uniform(16, 22),
                    color=rng.choice([(150, 125, 255), (255, 130, 190), (110, 185, 255)]),
                    rot=rng.uniform(-12, 12), sway=rng.uniform(14, 26), phase=rng.uniform(0, 6.28)))
            elif kind == "sweat":
                sign = -1 if i % 2 == 0 else 1
                self.particles.append(Particle(
                    "sweat", ox + sign * rng.uniform(52, 74), oy + rng.uniform(15, 45),
                    vx=sign * rng.uniform(6, 14), vy=rng.uniform(22, 42),
                    life=life or rng.uniform(0.9, 1.15), size=rng.uniform(9, 14),
                    color=(128, 200, 255), rot=sign * rng.uniform(-12, 4), gravity=40.0))
            elif kind == "zzz":
                self.particles.append(Particle(
                    "zzz", ox + rng.uniform(22, 42), oy + rng.uniform(-4, 8),
                    vx=rng.uniform(10, 18), vy=rng.uniform(-30, -24),
                    life=life or 1.65, size=rng.uniform(13, 16),
                    color=(246, 250, 255), rot=rng.uniform(-8, 8), phase=rng.uniform(0, 6.28),
                    sway=5.0))
            elif kind == "orbit":
                n = max(1, count)
                for j in range(n):
                    ang = 2.0 * math.pi * j / n
                    self.particles.append(Particle(
                        "orbit", 0.0, HEAD_CENTER_Y, age=0.0,
                        life=life or 1.75, size=rng.uniform(11, 15),
                        color=(255, 214, 92), rot=j * 40.0, rot_speed=160.0,
                        extra={"cx": 0.0, "cy": HEAD_CENTER_Y + rng.uniform(-6, 6) * SIZE_K,
                               "rx": 58.0 * SIZE_K, "ry": 17.0 * SIZE_K, "ang": ang, "speed": 4.0}))
                return
            else:
                raise ValueError(f"未知特效类型: {kind}")

    def emit_events(self, events, upto: float, done_count: int) -> int:
        """按动作时间轴发射 t<=upto 的事件，返回新的已处理数量。"""
        n = len(events)
        while done_count < n and events[done_count].t <= upto:
            ev = events[done_count]
            if ev.kind == "orbit":
                self.emit("orbit", ev.count, life=ev.life or (events[-1].t + 1.0))
            else:
                self.emit(ev.kind, ev.count, life=ev.life)
            done_count += 1
        return done_count

    # ------------------------------------------------------------ 更新
    def update(self, dt: float) -> None:
        alive: List[Particle] = []
        for p in self.particles:
            p.age += dt
            if p.age >= p.life:
                continue
            if p.kind == "orbit":
                ex = p.extra
                ex["ang"] += ex["speed"] * dt
                p.x = ex["cx"] + ex["rx"] * math.cos(ex["ang"])
                p.y = ex["cy"] + ex["ry"] * math.sin(ex["ang"])
                p.rot += p.rot_speed * dt
            else:
                p.vy += p.gravity * dt
                p.x += (p.vx + p.sway * math.sin(p.age * 5.5 + p.phase)) * dt
                p.y += p.vy * dt
                p.rot += p.rot_speed * dt
            alive.append(p)
        self.particles = alive

    def clear(self) -> None:
        self.particles.clear()

    def kinds_present(self) -> set:
        return {p.kind for p in self.particles}

    # ------------------------------------------------------------ 绘制
    def draw(self, painter: QPainter, anchor_local: Tuple[float, float]) -> None:
        painter.save()
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        ax, ay = anchor_local
        for p in self.particles:
            u = p.age / p.life
            fade_in = min(1.0, p.age / 0.12)
            fade_out = min(1.0, (p.life - p.age) / 0.28)
            alpha = max(0.0, min(fade_in, fade_out))
            if alpha <= 0.01:
                continue
            pop = 0.45 + 0.55 * (1.0 - (1.0 - min(1.0, p.age / 0.18)) ** 3)
            if p.kind == "zzz":
                scale = p.size * (0.65 + 0.85 * u)
            elif p.kind == "orbit":
                scale = p.size * pop
            else:
                scale = p.size * pop
            painter.save()
            painter.setOpacity(alpha)
            painter.translate(ax + p.x, ay + p.y)
            painter.rotate(p.rot)
            painter.scale(scale, scale)
            self._draw_shape(painter, p, u)
            painter.restore()
        painter.restore()

    @staticmethod
    def _draw_shape(painter: QPainter, p: Particle, u: float) -> None:
        c = QColor(*p.color)
        if p.kind == "heart":
            path = QPainterPath()
            path.moveTo(0, 0.42)
            path.cubicTo(-1.05, -0.18, -0.52, -0.98, 0, -0.36)
            path.cubicTo(0.52, -0.98, 1.05, -0.18, 0, 0.42)
            path.closeSubpath()
            painter.setPen(QPen(QColor(255, 255, 255, 190), 0.09))
            painter.setBrush(c)
            painter.drawPath(path)
        elif p.kind == "star" or p.kind == "orbit":
            path = QPainterPath()
            for i in range(10):
                ang = -math.pi / 2 + i * math.pi / 5
                r = 1.0 if i % 2 == 0 else 0.45
                pt = QPointF(r * math.cos(ang), r * math.sin(ang))
                if i == 0:
                    path.moveTo(pt)
                else:
                    path.lineTo(pt)
            path.closeSubpath()
            painter.setPen(QPen(QColor(255, 255, 255, 200), 0.08))
            painter.setBrush(c)
            painter.drawPath(path)
        elif p.kind == "note":
            painter.setPen(Qt.PenStyle.NoPen)
            painter.setBrush(c)
            painter.drawEllipse(QPointF(-0.18, 0.46), 0.30, 0.22)
            pen = QPen(c, 0.16, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap)
            painter.setPen(pen)
            painter.drawLine(QPointF(0.10, 0.44), QPointF(0.10, -0.62))
            path = QPainterPath()
            path.moveTo(0.10, -0.62)
            path.cubicTo(0.30, -0.50, 0.62, -0.48, 0.52, -0.18)
            painter.setBrush(Qt.BrushStyle.NoBrush)
            painter.drawPath(path)
        elif p.kind == "sweat":
            path = QPainterPath()
            path.moveTo(0, -1.0)
            path.cubicTo(0.55, -0.25, 0.78, 0.15, 0.62, 0.52)
            path.cubicTo(0.45, 0.92, -0.45, 0.92, -0.62, 0.52)
            path.cubicTo(-0.78, 0.15, -0.55, -0.25, 0, -1.0)
            path.closeSubpath()
            painter.setPen(QPen(QColor(255, 255, 255, 210), 0.10))
            painter.setBrush(c)
            painter.drawPath(path)
            painter.setPen(Qt.PenStyle.NoPen)
            painter.setBrush(QColor(255, 255, 255, 180))
            painter.drawEllipse(QPointF(-0.2, 0.3), 0.12, 0.2)
        elif p.kind == "question":
            font = QFont("Arial")
            font.setBold(True)
            font.setPixelSize(100)
            path = QPainterPath()
            path.addText(0, 0, font, "?")
            br = path.boundingRect()
            path.translate(-br.center().x(), -br.center().y())
            painter.scale(0.02, 0.02)
            painter.setPen(QPen(QColor(255, 255, 255, 240), 13, Qt.PenStyle.SolidLine,
                                Qt.PenCapStyle.RoundCap, Qt.PenJoinStyle.RoundJoin))
            painter.setBrush(Qt.BrushStyle.NoBrush)
            painter.drawPath(path)
            painter.setPen(Qt.PenStyle.NoPen)
            painter.setBrush(c)
            painter.drawPath(path)
        elif p.kind == "zzz":
            font = QFont("Arial")
            font.setBold(True)
            font.setPixelSize(100)
            path = QPainterPath()
            path.addText(0, 0, font, "Z")
            br = path.boundingRect()
            path.translate(-br.center().x(), -br.center().y())
            painter.scale(0.02, 0.02)
            painter.setPen(QPen(QColor(125, 191, 255, 235), 11, Qt.PenStyle.SolidLine,
                                Qt.PenCapStyle.RoundCap, Qt.PenJoinStyle.RoundJoin))
            painter.setBrush(Qt.BrushStyle.NoBrush)
            painter.drawPath(path)
            painter.setPen(Qt.PenStyle.NoPen)
            painter.setBrush(c)
            painter.drawPath(path)
