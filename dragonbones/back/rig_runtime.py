# -*- coding: utf-8 -*-
"""鲸鱼女仆·后视图 纯 Python 骨架加载/渲染器（仅依赖 numpy + Pillow）。

用法:
    from rig_runtime import BackRig
    rig = BackRig(r"E:\\projects\\whale-pet2\\dragonbones\\back\\whale_back_rig.json")
    # 静止姿态（RGBA，rig 画布 1032x1254）
    img = rig.render()
    # 摆姿态：每根骨头可给 angle(度，屏幕坐标下正值=顺时针)、dx、dy、sx、sy
    pose = {"head": {"angle": 6}, "ear_L": {"angle": 10}, "ahoge": {"angle": -12},
            "tail": {"angle": 8}, "bow": {"angle": -4}, "root": {"dy": -6}}
    img2 = rig.render(pose, scale=0.5)
    img2.save("pose.png")
"""
from __future__ import annotations

import json
import math
import os
from typing import Dict, Iterable, List, Optional, Tuple

import numpy as np
from PIL import Image

Matrix3 = np.ndarray  # shape (3, 3), 列向量约定：p' = M @ [x, y, 1]^T


def _T(tx: float, ty: float) -> Matrix3:
    return np.array([[1.0, 0.0, tx], [0.0, 1.0, ty], [0.0, 0.0, 1.0]], np.float64)


def _R(deg: float) -> Matrix3:
    """屏幕坐标系(y 向下)：正值 = 顺时针。"""
    th = math.radians(deg)
    c, s = math.cos(th), math.sin(th)
    return np.array([[c, -s, 0.0], [s, c, 0.0], [0.0, 0.0, 1.0]], np.float64)


def _S(sx: float, sy: float) -> Matrix3:
    return np.array([[sx, 0.0, 0.0], [0.0, sy, 0.0], [0.0, 0.0, 1.0]], np.float64)


class BackRig:
    def __init__(self, rig_path: str):
        self.rig_path = os.path.abspath(rig_path)
        self.base_dir = os.path.dirname(self.rig_path)
        with open(self.rig_path, "r", encoding="utf-8") as f:
            self.data = json.load(f)
        self.canvas_w = int(self.data["canvas"]["width"])
        self.canvas_h = int(self.data["canvas"]["height"])
        self.bones: List[dict] = self.data["bones"]
        self.bone_by_name = {b["name"]: b for b in self.bones}
        self.slots: List[dict] = self.data["slots"]
        self._textures: Dict[str, Image.Image] = {}
        self._slot_images: Dict[str, Image.Image] = {}
        self._slot_matrices: Dict[str, Matrix3] = {}
        self._prepare()

    # ---------- 资源准备 ----------
    def _load_texture(self, key: str) -> Image.Image:
        if key not in self._textures:
            info = self.data["textures"][key]
            path = os.path.normpath(os.path.join(self.base_dir, info["file"]))
            self._textures[key] = Image.open(path).convert("RGBA")
        return self._textures[key]

    def _prepare(self) -> None:
        for slot in self.slots:
            img = self._load_texture(slot["texture"])
            rect = slot.get("src_rect")
            m = slot["matrix"]  # [a,b,c,d,tx,ty] 局部像素 -> rig 坐标
            M = np.array([[m[0], m[1], m[4]], [m[2], m[3], m[5]], [0.0, 0.0, 1.0]], np.float64)
            if rect is not None:
                rx, ry, rw, rh = rect
                img = img.crop((rx, ry, rx + rw, ry + rh))
            self._slot_images[slot["name"]] = img
            self._slot_matrices[slot["name"]] = M

    # ---------- 姿态 -> 每根骨头的世界增量矩阵 ----------
    def bone_world_matrices(self, pose: Optional[Dict[str, dict]] = None) -> Dict[str, Matrix3]:
        pose = pose or {}
        worlds: Dict[str, Matrix3] = {}
        for b in self.bones:
            name = b["name"]
            px, py = b["pivot"]
            p = pose.get(name, {}) or {}
            angle = float(p.get("angle", 0.0))
            dx = float(p.get("dx", 0.0))
            dy = float(p.get("dy", 0.0))
            sx = float(p.get("sx", 1.0))
            sy = float(p.get("sy", 1.0))
            local = _T(px + dx, py + dy) @ _R(angle) @ _S(sx, sy) @ _T(-px, -py)
            parent = b.get("parent")
            if parent:
                worlds[name] = worlds[parent] @ local
            else:
                worlds[name] = local
        return worlds

    def posed_points(self, pose: Optional[Dict[str, dict]] = None) -> Dict[str, Tuple[Tuple[float, float], Tuple[float, float]]]:
        """返回每根骨头摆姿态后的 (pivot_xy, tip_xy)，用于调试图/命中检测。"""
        worlds = self.bone_world_matrices(pose)
        out = {}
        for b in self.bones:
            W = worlds[b["name"]]
            pv = W @ np.array([b["pivot"][0], b["pivot"][1], 1.0])
            tp = W @ np.array([b["tip"][0], b["tip"][1], 1.0])
            out[b["name"]] = ((float(pv[0]), float(pv[1])), (float(tp[0]), float(tp[1])))
        return out

    # ---------- 渲染 ----------
    @staticmethod
    def _warp_premultiplied(img: Image.Image, inv: np.ndarray, size: Tuple[int, int]) -> Image.Image:
        """用 output->input 的仿射矩阵把 RGBA 图层变换到 size 画布；预乘 alpha 避免透明边发黑。"""
        arr = np.asarray(img).astype(np.float32) / 255.0
        a = arr[..., 3:4]
        pm = np.concatenate([arr[..., :3] * a, a], axis=2)
        pm_u8 = np.clip(pm * 255.0 + 0.5, 0, 255).astype(np.uint8)
        coeff = (float(inv[0, 0]), float(inv[0, 1]), float(inv[0, 2]),
                 float(inv[1, 0]), float(inv[1, 1]), float(inv[1, 2]))
        warped = Image.fromarray(pm_u8, "RGBA").transform(size, Image.Transform.AFFINE, coeff, resample=Image.Resampling.BICUBIC)
        w = np.asarray(warped).astype(np.float32)
        wa = w[..., 3:4]
        safe = np.maximum(wa, 1e-3)
        rgb = np.clip(w[..., :3] * 255.0 / safe, 0, 255)
        out = np.concatenate([rgb, wa], axis=2)
        return Image.fromarray(out.astype(np.uint8), "RGBA")

    def render(self, pose: Optional[Dict[str, dict]] = None, scale: float = 1.0,
               offset: Tuple[float, float] = (0.0, 0.0), background: Optional[Tuple[int, int, int]] = None,
               hide_slots: Iterable[str] = ()) -> Image.Image:
        """按姿态渲染。
        scale: 输出缩放（rig 单位 -> 像素）；默认输出画布为 canvas宽高*scale；offset 为输出像素平面上给 rig 原点加的像素平移。
        background: 给 RGB 底色；None 输出透明 RGBA。
        """
        hide = set(hide_slots)
        out_w = max(1, int(round(self.canvas_w * scale)))
        out_h = max(1, int(round(self.canvas_h * scale)))
        S = np.array([[scale, 0.0, offset[0]], [0.0, scale, offset[1]], [0.0, 0.0, 1.0]], np.float64)
        worlds = self.bone_world_matrices(pose)
        canvas = Image.new("RGBA", (out_w, out_h), (0, 0, 0, 0))
        for slot in self.slots:
            name = slot["name"]
            if name in hide:
                continue
            W = worlds[slot["bone"]]
            M_out = S @ W @ self._slot_matrices[name]  # local -> output
            inv = np.linalg.inv(M_out)
            layer = self._warp_premultiplied(self._slot_images[name], inv, (out_w, out_h))
            canvas.alpha_composite(layer)
        if background is not None:
            bg = Image.new("RGBA", (out_w, out_h), tuple(background) + (255,))
            bg.alpha_composite(canvas)
            return bg.convert("RGB")
        return canvas