# -*- coding: utf-8 -*-
"""一次性小动作注册表与播放调度（9 个动作，顺序与需求文档一致）。"""
from dataclasses import dataclass, field
from typing import Callable, Dict, List, Optional, Sequence, Tuple

from . import anim


@dataclass(frozen=True)
class FxEvent:
    """动作时间轴上的特效发射事件。t 为动作内秒数。"""
    t: float
    kind: str                  # heart / sweat / note / star / zzz / orbit
    count: int = 1
    life: Optional[float] = None


@dataclass(frozen=True)
class ActionSpec:
    id: str
    name: str                  # 中文名
    duration: float
    view: str                  # front / back / dance
    clip: Optional[str]        # 烘焙帧片段，如 "front/happy"；转圈舞无
    fps: int
    loop: bool
    effects: Tuple[FxEvent, ...]
    weight: float
    next_id: Optional[str] = None     # 结束后自动衔接的动作（doze -> stretch）
    description: str = ""


# 各动作姿态函数（烘焙时使用，前端动画按帧序列播放）
ACTION_POSE_FNS: Dict[str, Callable[[float, float], dict]] = {
    "happy": anim.front_happy_pose,
    "wave": anim.front_wave_pose,
    "curious": anim.front_curious_pose,
    "stretch": anim.front_stretch_pose,
    "doze": anim.front_doze_pose,
    "wag": anim.front_wag_pose,
    "dizzy": anim.front_dizzy_pose,
}

_DOZE_ZZZ = tuple(FxEvent(round(0.25 + 0.55 * i, 2), "zzz", 1) for i in range(6))

ACTIONS: Tuple[ActionSpec, ...] = (
    ActionSpec("happy", "开心", 1.8, "front", "front/happy", 20, False,
               (FxEvent(0.15, "heart", 3), FxEvent(0.25, "star", 2), FxEvent(0.95, "heart", 2)),
               1.2, description="快速轻跳 4 次、双臂上扬、尾巴加快摆动，爱心+星星"),
    ActionSpec("wave", "招手", 1.8, "front", "front/wave", 15, False,
               (FxEvent(0.20, "note", 1), FxEvent(0.60, "note", 1), FxEvent(1.00, "note", 1)),
               1.0, description="抬臂招手 3~4 次，音符上飘"),
    ActionSpec("curious", "歪头好奇", 1.6, "front", "front/curious", 20, False,
               (FxEvent(0.15, "question", 2), FxEvent(0.55, "question", 1), FxEvent(0.95, "question", 2)),
               1.0, description="全程仰着歪头张望，耳朵扇动、呆毛弹跳，冒出问号"),
    ActionSpec("shy", "害羞", 2.1, "back", None, 15, False,
               (FxEvent(0.40, "sweat", 2), FxEvent(1.00, "heart", 1)),
               1.0, description="正→背翻面，低头缩身扭捏，背→正翻回"),
    ActionSpec("stretch", "伸懒腰", 1.4, "front", "front/stretch", 15, False,
               (FxEvent(0.35, "star", 2),),
               1.0, description="纵向舒展 1.05 倍、双臂上举、抬头，星星微闪"),
    ActionSpec("doze", "打瞌睡", 3.5, "front", "front/doze", 12, False,
               _DOZE_ZZZ, 1.0, next_id="stretch",
               description="低头垂肩晃悠点头，Zzz 冒出，结束后自动伸懒腰"),
    ActionSpec("wag", "摇尾巴", 2.0, "front", "front/wag", 20, False,
               (FxEvent(0.20, "star", 2), FxEvent(0.48, "star", 1), FxEvent(0.95, "note", 2),
                FxEvent(1.45, "star", 2), FxEvent(1.72, "note", 1)),
               1.1, description="猛摇两下→跳起抬左手→再猛摇两下，星星+音符"),
    ActionSpec("dance", "转圈舞", 2.4, "dance", None, 15, False,
               (FxEvent(0.35, "note", 1), FxEvent(0.62, "star", 1), FxEvent(0.80, "note", 1),
                FxEvent(1.05, "star", 1), FxEvent(1.25, "note", 1), FxEvent(1.50, "star", 1),
                FxEvent(1.72, "note", 1), FxEvent(1.95, "star", 1)),
               0.8, description="正→侧(左)→背→侧(右)→正 360° 转圈，边转边跳"),
    ActionSpec("dizzy", "懵逼", 1.8, "front", "front/dizzy", 15, False,
               (FxEvent(0.05, "orbit", 4, life=1.75), FxEvent(0.45, "sweat", 2)),
               0.7, description="头部左右摇晃渐衰、双臂耷拉，星星绕头旋转 + 汗滴"),
)

_BY_ID: Dict[str, ActionSpec] = {a.id: a for a in ACTIONS}
_BY_NAME: Dict[str, ActionSpec] = {a.name: a for a in ACTIONS}


def list_actions() -> List[ActionSpec]:
    """按右键菜单顺序返回 9 个动作。"""
    return list(ACTIONS)


def get_action(key: str) -> ActionSpec:
    """按 id 或中文名取动作。"""
    if key in _BY_ID:
        return _BY_ID[key]
    if key in _BY_NAME:
        return _BY_NAME[key]
    raise KeyError(f"未知动作: {key}")


def play(name: str, controller=None, rng=None) -> ActionSpec:
    """播放动作：有 controller 时调度到角色；无 controller 时仅返回 ActionSpec（便于自检）。"""
    spec = get_action(name)
    if controller is not None:
        controller.play_action(spec.id)
    return spec


def random_action(rng, exclude: Sequence[str] = ()) -> ActionSpec:
    """按权重随机抽一个动作。"""
    pool = [a for a in ACTIONS if a.id not in exclude] or list(ACTIONS)
    total = sum(a.weight for a in pool)
    r = rng.random() * total
    acc = 0.0
    for a in pool:
        acc += a.weight
        if r <= acc:
            return a
    return pool[-1]


def action_lift(spec: ActionSpec, t: float) -> float:
    """动作播放到 t 秒时的整体向上抬升（屏幕像素）。"""
    if spec.id == "happy":
        return anim.front_happy_lift(t, spec.duration)
    if spec.id == "wag":
        return anim.front_wag_lift(t, spec.duration)
    return 0.0


def action_scale(spec: ActionSpec, t: float) -> Tuple[float, float]:
    """动作播放到 t 秒时的整体缩放 (sx, sy)，绕脚底锚点。"""
    if spec.id == "stretch":
        return anim.front_stretch_scale(t, spec.duration)
    return 1.0, 1.0


def effect_coverage() -> Dict[str, List[str]]:
    """特效类型 -> 使用它的动作 id 列表。"""
    out: Dict[str, List[str]] = {}
    for a in ACTIONS:
        for fx in a.effects:
            kinds = ("star", "orbit") if fx.kind == "orbit" else (fx.kind,)
            for kind in kinds:
                out.setdefault(kind, [])
                if a.id not in out[kind]:
                    out[kind].append(a.id)
    return out
