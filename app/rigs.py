# -*- coding: utf-8 -*-
"""三视图绑骨加载适配：用 importlib 以独立模块名加载三个渲染器（只读复用，不修改绑骨数据）。

仅在离线烘焙 / 自检时使用；运行时只加载烘焙好的 PNG 帧缓存。
"""
import importlib.util
import sys
from pathlib import Path

import numpy as np

from . import config


def _load_module(name: str, path: Path):
    if name in sys.modules:
        return sys.modules[name]
    spec = importlib.util.spec_from_file_location(name, str(path))
    mod = importlib.util.module_from_spec(spec)
    sys.modules[name] = mod
    spec.loader.exec_module(mod)
    return mod


def view_meta():
    """各视图帧画布尺寸、脚底锚点（1x 像素）与相对正视脚底的 y 补偿。"""
    bw = int(round(1032 * config.BACK_SCALE))
    bh = int(round(1254 * config.BACK_SCALE))
    bx = 479.0 * config.BACK_SCALE
    by = 1234.0 * config.BACK_SCALE
    return {
        "front": {"size": [545, 620], "anchor": [257.0, 600.0], "foot_dy": 0.0},
        "side": {"size": [420, 615], "anchor": [149.0, 605.0], "foot_dy": 0.0},
        "back": {"size": [bw, bh], "anchor": [round(bx, 4), round(by, 4)], "foot_dy": config.BACK_FOOT_DY},
    }


def _front_arms_above_face(rig) -> None:
    """仅在内存中调整正视图槽位绘制顺序（不改动 dragonbones/ 下的任何绑骨文件）：

    从后到前：… body → ear_r → ear_l → slot_face(脸) → arm_r → arm_l → hair_strand_r → hair_strand_l → ahoge
    - 抬臂招手/开心/伸懒腰时手臂显示在脸之上；
    - 常态下胸前两侧发丝（hair_strand）显示在手臂之上，不被手臂压住。
    """
    by_name = {s["name"]: s for s in rig.slots}
    order = ["slot_hair_back_r", "slot_hair_back_l", "slot_tail", "slot_leg_r", "slot_leg_l",
             "slot_body", "slot_ear_r", "slot_ear_l", "slot_face", "slot_arm_r", "slot_arm_l",
             "slot_hair_strand_r", "slot_hair_strand_l", "slot_ahoge"]
    if all(n in by_name for n in order) and len(order) == len(rig.slots):
        rig.slots = [by_name[n] for n in order]


class Rigs:
    """懒加载三套骨架；模块名固定，互不冲突。"""

    def __init__(self):
        self._front_mod = None
        self._side_mod = None
        self._back_mod = None
        self._front = None
        self._side = None
        self._back = None

    @property
    def front_mod(self):
        if self._front_mod is None:
            self._front_mod = _load_module("whale_front_rig", config.FRONT_DIR / "rig_check.py")
        return self._front_mod

    @property
    def side_mod(self):
        if self._side_mod is None:
            self._side_mod = _load_module("whale_side_rig", config.SIDE_DIR / "rig_check.py")
        return self._side_mod

    @property
    def back_mod(self):
        if self._back_mod is None:
            self._back_mod = _load_module("whale_back_runtime", config.BACK_DIR / "rig_runtime.py")
        return self._back_mod

    @property
    def front(self):
        if self._front is None:
            self._front = self.front_mod.WhaleFrontRig(str(config.FRONT_DIR))
            _front_arms_above_face(self._front)
        return self._front

    @property
    def side(self):
        if self._side is None:
            self._side = self.side_mod.WhaleSideRig(str(config.SIDE_DIR))
        return self._side

    @property
    def back(self):
        if self._back is None:
            self._back = self.back_mod.BackRig(str(config.BACK_RIG_JSON))
        return self._back

    # ------------------------------------------------------------ 统一 RGBA uint8 输出
    def render_front(self, pose=None) -> np.ndarray:
        # WhaleFrontRig 内部用 OpenCV，裁出的通道顺序是 BGRA；这里换回 RGBA 再交给 PIL 保存
        rgba = self.front.render(pose=pose or {}, bg=None)
        arr = np.clip(rgba, 0, 255).astype(np.uint8)
        return np.ascontiguousarray(arr[..., [2, 1, 0, 3]])

    def render_side(self, pose=None) -> np.ndarray:
        return self.side.render(pose or {}, scale=1.0, bg=None)

    def render_back(self, pose=None) -> np.ndarray:
        img = self.back.render(pose or {}, scale=config.BACK_SCALE)
        return np.asarray(img)

    def render_view(self, view: str, pose=None) -> np.ndarray:
        if view == "front":
            return self.render_front(pose)
        if view == "side":
            return self.render_side(pose)
        if view == "back":
            return self.render_back(pose)
        raise ValueError(f"未知视图: {view}")


def anchor_map() -> dict:
    """{视图: (anchor_x, anchor_y)}（1x 像素）。"""
    return {k: tuple(v["anchor"]) for k, v in view_meta().items()}
