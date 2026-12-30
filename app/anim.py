# -*- coding: utf-8 -*-
"""程序化姿态库：三视图各状态/动作姿态函数 + 转身/落地等纯数学曲线。

姿态格式：
  front 视图 {骨名: 角度}（仅旋转）
  side  视图 {骨名: 角度} 或 {骨名: {"rot", "dx", "dy"}}
  back  视图 {骨名: {"angle", "dx", "dy", "sx", "sy"}}
"""
import math

from . import config

TAU = 2.0 * math.pi


def ease_in_out(u):
    u = max(0.0, min(1.0, u))
    return u * u * (3.0 - 2.0 * u)


def lerp(a, b, t):
    return a + (b - a) * t


def pulse(t, t0, ramp, hold):
    """t0 起 ramp 上升 -> hold 保持 -> ramp 回落，返回 0..1。"""
    if t < t0:
        return 0.0
    if t < t0 + ramp:
        return ease_in_out((t - t0) / ramp)
    if t < t0 + ramp + hold:
        return 1.0
    if t < t0 + 2 * ramp + hold:
        return 1.0 - ease_in_out((t - t0 - ramp - hold) / ramp)
    return 0.0


# ================================================================== 转身 / 落地曲线
def turn_sx(u, min_sx=None):
    """转身总进度 u∈[0,1] -> (sx, phase, h)。phase 0 = 压扁（旧视图），1 = 展开（新视图）。"""
    if min_sx is None:
        min_sx = config.TURN_MIN_SX
    u = max(0.0, min(1.0, u))
    if u < 0.5:
        h = u / 0.5
        return 1.0 - (1.0 - min_sx) * ease_in_out(h), 0, h
    h = (u - 0.5) / 0.5
    return min_sx + (1.0 - min_sx) * ease_in_out(h), 1, h


def turn_extrude_offset(sx, half_w_1x, behind, k=None):
    """挤出层最大偏移（屏幕像素）。behind: +1 向画面右 / -1 向画面左。"""
    if k is None:
        k = config.EXTRUDE_OFFSET_K
    return behind * (1.0 - sx) * half_w_1x * k * config.DISPLAY_SCALE


def extrude_brightness(layer_idx, layers=None):
    """layer_idx 1..N：1 = 贴近主体的最亮层（0.72），N = 最远最暗层（0.30）。"""
    if layers is None:
        layers = config.EXTRUDE_LAYERS
    idx = max(1, min(layers, int(layer_idx)))
    if layers <= 1:
        return config.EXTRUDE_BRIGHT_NEAR
    f = (idx - 1) / (layers - 1)
    return lerp(config.EXTRUDE_BRIGHT_NEAR, config.EXTRUDE_BRIGHT_FAR, f)


LAND_TOTAL = config.LAND_SQUASH[0] + config.LAND_STRETCH[0] + config.LAND_SETTLE


def landing_scale(t):
    """落地压缩回弹：t 秒 -> (sx, sy)。脚底锚点贴地不穿地。"""
    d1, sx1, sy1 = config.LAND_SQUASH
    d2, sx2, sy2 = config.LAND_STRETCH
    d3 = config.LAND_SETTLE
    if t <= 0.0:
        return 1.0, 1.0
    if t < d1:
        u = ease_in_out(t / d1)
        return lerp(1.0, sx1, u), lerp(1.0, sy1, u)
    if t < d1 + d2:
        u = ease_in_out((t - d1) / d2)
        return lerp(sx1, sx2, u), lerp(sy1, sy2, u)
    if t < d1 + d2 + d3:
        u = ease_in_out((t - d1 - d2) / d3)
        return lerp(sx2, 1.0, u), lerp(sy2, 1.0, u)
    return 1.0, 1.0


# ================================================================== 正视图（front）
def front_idle_pose(p):
    """呼吸发呆循环 p∈[0,1)。"""
    w = TAU * p
    return {
        "body": 1.2 * math.sin(w),
        "head": 1.4 * math.sin(w + 0.6),
        "arm_r": 3.0 * math.sin(w + 0.4),
        "arm_l": -3.0 * math.sin(w + 0.4),
        "ear_r": 3.0 * math.sin(w - 1.0),
        "ear_l": -3.0 * math.sin(w - 1.0),
        "ahoge": 6.0 * math.sin(w - 1.1),
        "tail": 7.0 * math.sin(w - 0.5),
        "hair_strand_r": 2.0 * math.sin(w - 0.3),
        "hair_strand_l": -2.0 * math.sin(w - 0.3),
    }


def front_sleep_pose(p):
    """打瞌睡：低头垂肩、身体缓慢前后晃 ±1.5°。"""
    w = TAU * p
    return {
        "body": 1.5 * math.sin(w),
        "head": 10.0 + 1.5 * math.sin(w + 0.5),
        "arm_r": -5.0 + 1.0 * math.sin(w),
        "arm_l": 5.0 - 1.0 * math.sin(w),
        "ear_r": -7.0 + 2.0 * math.sin(w - 0.4),
        "ear_l": 7.0 - 2.0 * math.sin(w - 0.4),
        "ahoge": 14.0 + 3.0 * math.sin(w - 0.8),
        "tail": 4.0 * math.sin(w - 1.0),
    }


def stretch_env(t, d=1.4):
    """伸懒腰包络：0.3s 舒展到 1，保持到 0.95s，回落。"""
    if t < 0.30:
        return ease_in_out(t / 0.30)
    if t < 0.95:
        return 1.0
    return 1.0 - ease_in_out(max(0.0, min(1.0, (t - 0.95) / (d - 0.95))))


def front_stretch_pose(t, d=1.4):
    e = stretch_env(t, d)
    wob = math.sin(TAU * 2.0 * t)
    return {
        # 抬臂角度刻意收小：手掌停在脸侧，不压住眼睛/脸颊（手臂层在脸之上）
        "arm_r": 50.0 * e + 3.0 * wob * e,
        "arm_l": -88.0 * e - 3.0 * wob * e,
        "head": -7.0 * e,
        "body": 2.0 * e,
        "ahoge": -14.0 * e + 3.0 * wob * e,
        "ear_r": 10.0 * e,
        "ear_l": -10.0 * e,
        "tail": 8.0 * e * math.sin(TAU * t),
        "leg_r": 0.0,
        "leg_l": 0.0,
    }


def front_stretch_scale(t, d=1.4):
    """整体纵向舒展 1.0 → 1.05 → 1.0，并略微收窄。"""
    e = stretch_env(t, d)
    return 1.0 - 0.02 * e, 1.0 + 0.05 * e


HAPPY_JUMPS = 4      # 1.8s 内轻跳次数（每跳约 0.45s）
HAPPY_TAIL_CYCLES = 6  # 尾巴摆动周期数（约 3.3Hz，抖得更快）


def front_happy_lift(t, d=1.8):
    """开心：1.8s 内快速轻跳 4 次（每次约 0.45s），返回向上抬升的屏幕像素。"""
    period = d / HAPPY_JUMPS
    u = (t / period) % 1.0
    return 10.0 * math.sin(math.pi * u)


def front_happy_pose(t, d=1.8):
    w = TAU * t / d
    j = front_happy_lift(t, d) / 10.0
    sj = math.sin(HAPPY_JUMPS * w)                 # 与跳跃同频
    return {
        "arm_r": 26.0 + 8.0 * sj,
        "arm_l": -26.0 - 8.0 * sj,
        "head": 7.0 * math.sin(2.0 * w - 0.4),
        "body": 2.0 * sj,
        "ear_r": 4.0 + 10.0 * math.sin(HAPPY_JUMPS * w - 0.8),
        "ear_l": -4.0 - 10.0 * math.sin(HAPPY_JUMPS * w - 0.8),
        "ahoge": 14.0 * math.sin((HAPPY_JUMPS + 1) * w - 1.2),
        "tail": 18.0 * math.sin(HAPPY_TAIL_CYCLES * w - 0.5),
        "leg_r": -3.0 * j,
        "leg_l": 3.0 * j,
    }


def front_wave_pose(t, d=1.8):
    """招手：用角色左手（arm_l = 画面右侧手臂）抬至头侧左右摆动；右手自然下垂。"""
    env = ease_in_out(min(1.0, t / 0.20)) * (1.0 - ease_in_out(max(0.0, (t - (d - 0.25)) / 0.25)))
    swing = math.sin(TAU * 2.0 * t / d)       # 1.8s 内约 3.6 次左右摆动
    return {
        # 手臂抬到脸侧 (-54°~-90°)，头向另一侧微歪让位，避免手掌压住眼睛
        "arm_l": -env * (72.0 + 18.0 * swing),
        "arm_r": 4.0 * env,
        "head": -8.0 * env,
        "body": 1.5 * env,
        "ear_r": 4.0 * env * math.sin(2.0 * TAU * t / d),
        "ear_l": -4.0 * env * math.sin(2.0 * TAU * t / d),
        "ahoge": 8.0 * env * math.sin(TAU * 2.0 * t / d - 0.5),
        "tail": 9.0 * env * math.sin(TAU * 1.5 * t / d),
    }


def front_curious_pose(t, d=1.6):
    """歪头好奇：动作期间全程仰着/歪着头不低下（只做小幅左右张望），耳朵扇动、呆毛弹跳、尾巴轻摆。"""
    env = ease_in_out(min(1.0, t / 0.15)) * (1.0 - ease_in_out(max(0.0, (t - (d - 0.20)) / 0.20)))
    look = math.sin(TAU * 1.25 * t)          # 头部小幅左右找答案
    return {
        "head": env * (13.0 + 2.5 * look),                  # 全程保持仰头/歪头
        "body": env * (-2.5 + 1.5 * math.sin(TAU * 1.25 * t + 0.6)),
        "ear_l": env * (-18.0 - 6.0 * math.sin(TAU * 3.0 * t)),   # 歪头一侧耳朵竖起扇动
        "ear_r": env * (6.0 + 3.0 * math.sin(TAU * 3.0 * t + 1.0)),
        "ahoge": env * (-14.0 + 6.0 * math.sin(TAU * 4.0 * t)),
        "tail": env * (9.0 * math.sin(TAU * 2.0 * t)),
        "arm_r": env * (7.0 + 3.0 * math.sin(TAU * 2.0 * t)),
        "arm_l": env * (-7.0 - 3.0 * math.sin(TAU * 2.0 * t)),
        "hair_strand_r": env * (3.0 * look),
        "hair_strand_l": env * (-3.0 * look),
    }


# 摇尾巴动作时间轴：猛摇两下 -> 跳起抬左手 -> 再猛摇两下（总时长 2.0s）
WAG_DURATION = 2.0
WAG_BURST1 = (0.12, 0.72)      # 第一段猛摇（0.60s 内 2 个来回）
WAG_JUMP_START = 0.72          # 起跳 + 抬手
WAG_JUMP_DUR = 0.55
WAG_BURST2 = (1.32, 1.92)      # 第二段猛摇（0.60s 内 2 个来回）
WAG_SHAKE_AMP = 22.0           # 尾巴猛摇幅度（度）
WAG_JUMP_H = 12.0              # 跳跃高度（屏幕像素）


def _wag_burst(t, t0, t1):
    """在 [t0, t1] 内做 2 个完整来回（起止为 0），返回 -1..1。"""
    if t <= t0 or t >= t1:
        return 0.0
    return math.sin(TAU * 2.0 * (t - t0) / (t1 - t0))


def front_wag_lift(t, d=WAG_DURATION):
    """摇尾巴中途跳一下：返回向上抬升的屏幕像素。"""
    u = (t - WAG_JUMP_START) / WAG_JUMP_DUR
    if 0.0 <= u <= 1.0:
        return WAG_JUMP_H * math.sin(math.pi * u)
    return 0.0


def front_wag_pose(t, d=WAG_DURATION):
    env = ease_in_out(min(1.0, t / 0.08)) * (1.0 - ease_in_out(max(0.0, (t - (d - 0.06)) / 0.06)))
    b1 = _wag_burst(t, *WAG_BURST1)
    b2 = _wag_burst(t, *WAG_BURST2)
    shake = env * (b1 + b2)
    shake_lag = env * (_wag_burst(t - 0.06, *WAG_BURST1) + _wag_burst(t - 0.06, *WAG_BURST2))
    ju = (t - WAG_JUMP_START) / WAG_JUMP_DUR
    jump_env = math.sin(math.pi * ju) if 0.0 <= ju <= 1.0 else 0.0
    arm_raise = ease_in_out(jump_env)
    # 跳跃时尾巴轻快翘起摆动
    tail_jump = jump_env * (-8.0 + 8.0 * math.sin(TAU * (t - WAG_JUMP_START) / 0.27))
    return {
        "tail": WAG_SHAKE_AMP * shake + tail_jump,
        "body": 3.5 * shake + 2.0 * jump_env,
        "head": 3.0 * shake_lag + 5.0 * arm_raise,
        "ear_r": 8.0 * abs(shake) + 10.0 * arm_raise,
        "ear_l": -8.0 * abs(shake) - 10.0 * arm_raise,
        "ahoge": 12.0 * shake_lag - 10.0 * arm_raise,
        "arm_l": -76.0 * arm_raise - 6.0 * abs(shake),     # 跳起时抬左手
        "arm_r": 8.0 * arm_raise + 6.0 * abs(shake),
        "leg_r": -5.0 * jump_env,
        "leg_l": 5.0 * jump_env,
        "hair_strand_r": 3.0 * shake_lag,
        "hair_strand_l": -3.0 * shake_lag,
    }


def front_dizzy_pose(t, d=1.8):
    dec = max(0.0, 1.0 - t / d) ** 1.1
    w = TAU * 2.0 * t
    s = math.sin(w)
    return {
        "head": 10.0 * dec * s,
        "body": 4.0 * dec * math.sin(w - 0.5),
        "arm_r": 6.0,
        "arm_l": -6.0,
        "ahoge": 16.0 + 6.0 * dec * math.sin(w - 1.0),
        "ear_r": -8.0 + 3.0 * dec * s,
        "ear_l": 8.0 - 3.0 * dec * s,
        "tail": 6.0 * dec * math.sin(w - 0.8),
    }


def front_doze_pose(t, d=3.5):
    w = TAU * t / 1.75
    nod = 4.0 * max(0.0, math.sin(TAU * t / 0.875))   # 间歇点头
    return {
        "body": 1.5 * math.sin(w),
        "head": 10.0 + 1.5 * math.sin(w + 0.5) + nod,
        "arm_r": -5.0 + 1.0 * math.sin(w),
        "arm_l": 5.0 - 1.0 * math.sin(w),
        "ear_r": -7.0 + 2.0 * math.sin(w - 0.4),
        "ear_l": 7.0 - 2.0 * math.sin(w - 0.4),
        "ahoge": 14.0 + 3.0 * math.sin(w - 0.8),
        "tail": 4.0 * math.sin(w - 1.0),
    }


def front_drag_pose(p):
    """被拎起 / 空中：双臂下垂，身体随速度轻微摇摆 ±8°，腿/呆毛/尾巴下垂晃动。"""
    w = TAU * p
    sw = math.sin(w)
    return {
        "body": 8.0 * sw,
        "head": 4.0 * math.sin(w - 0.4),
        "arm_r": 16.0 + 6.0 * sw,
        "arm_l": -16.0 + 6.0 * sw,
        "leg_r": -9.0 * sw,
        "leg_l": 9.0 * sw,
        "ahoge": 18.0 + 8.0 * math.sin(w - 1.0),
        "tail": -14.0 + 8.0 * math.sin(w - 0.6),
        "ear_r": -10.0 + 4.0 * math.sin(w - 0.8),
        "ear_l": 10.0 - 4.0 * math.sin(w - 0.8),
        "hair_strand_r": 4.0 * sw,
        "hair_strand_l": 4.0 * sw,
    }


# ================================================================== 侧视图（side，原生面朝画面左）
def side_idle_pose(p):
    w = TAU * p
    return {
        "body": {"dy": 2.2 * math.sin(w)},
        "head": 1.4 * math.sin(w + 0.6),
        "arm_near": 3.0 * math.sin(w + 0.4),
        "arm_far": 2.0 * math.sin(w + 0.4),
        "tail": 6.0 * math.sin(w - 0.5),
        "ahoge": 6.0 * math.sin(w - 1.1),
        "ear": 3.0 * math.sin(w - 1.0),
        "far_strand": 3.0 * math.sin(w - 0.4),
    }


def side_walk_pose(p, lean=None):
    """侧视行走（周期 p∈[0,1) 含左右各一步）。朝行进方向前倾 lean 度 + 头部反向补偿。"""
    if lean is None:
        lean = config.WALK_LEAN_DEG
    w = TAU * p
    sw = math.sin(w)
    return {
        "leg_near": 24.0 * sw,
        "leg_far": -24.0 * sw,
        "arm_near": -18.0 * sw,
        "arm_far": 18.0 * sw,
        "body": {"dy": -3.0 - 3.0 * abs(math.sin(w)), "rot": 1.5 * math.sin(2.0 * w) - lean},
        "head": -2.0 * math.sin(2.0 * w) + 1.0 + lean * 0.9,
        "tail": 9.0 * math.sin(w - 0.6),
        "ahoge": 10.0 * math.sin(w - 1.0),
        "ear": 5.0 * math.sin(w - 0.9),
        "far_strand": 7.0 * math.sin(w - 0.5),
    }


# ================================================================== 后视图（back，2x 画布，姿态用 {"angle":..}）
def back_idle_pose(p):
    w = TAU * p
    return {
        "root": {"sy": 1.0 + 0.004 * math.sin(w)},
        "hip": {"angle": 1.0 * math.sin(w)},
        "head": {"angle": 1.6 * math.sin(w + 0.4)},
        "ahoge": {"angle": 5.0 * math.sin(w - 1.0)},
        "ear_L": {"angle": 3.0 * math.sin(w - 0.9)},
        "ear_R": {"angle": -3.0 * math.sin(w - 0.9)},
        "bow": {"angle": 3.0 * math.sin(w - 0.6)},
        "tail": {"angle": 6.0 * math.sin(w - 0.5)},
        "hair_front": {"angle": 2.0 * math.sin(w - 0.3)},
    }


def back_shy_pose(p):
    """害羞后视：低头 ~9°、身体略缩 sy≈0.97、左右扭捏轻摇（约 1.9Hz）、蝴蝶结/尾巴轻颤。"""
    w = TAU * p
    shiver = math.sin(TAU * 3.0 * p)      # 片段时长 1.62s 下约 1.85Hz（放慢到轻柔扭捏）
    return {
        "root": {"sy": 0.97 + 0.004 * math.sin(w)},
        "hip": {"angle": 1.5 * shiver},
        "spine": {"angle": 1.0 * shiver},
        "head": {"angle": 9.0 + 0.8 * shiver},
        "ahoge": {"angle": 6.0 + 4.0 * math.sin(TAU * 3.0 * p - 0.8)},
        "ear_L": {"angle": -6.0 + 3.0 * shiver},
        "ear_R": {"angle": 6.0 - 3.0 * shiver},
        "bow": {"angle": 6.0 * math.sin(TAU * 2.0 * p)},
        "tail": {"angle": 5.0 * math.sin(TAU * 2.0 * p - 0.5)},
        "hair_front": {"angle": 2.0 * shiver},
    }


# ================================================================== 害羞 / 转圈舞 时间轴
SHY_TURN_IN = config.TURN_DURATION          # 0.24
SHY_BACK_END = 1.86                         # 背面姿态结束
SHY_TOTAL = SHY_BACK_END + config.TURN_DURATION   # 2.10

DANCE_TOTAL = 2.4
# (开始, 结束, 类型, 参数)
#   转身段：from_view, to_view, from_mirror, to_mirror, behind
#   停留段：view, mirror
DANCE_SEGMENTS = (
    (0.00, 0.30, "hold", ("front", False)),
    (0.30, 0.54, "turn", ("front", "side", False, False, +1)),
    (0.54, 0.75, "hold", ("side", False)),
    (0.75, 0.99, "turn", ("side", "back", False, False, +1)),
    (0.99, 1.20, "hold", ("back", False)),
    (1.20, 1.44, "turn", ("back", "side", False, True, -1)),
    (1.44, 1.65, "hold", ("side", True)),
    (1.65, 1.89, "turn", ("side", "front", True, False, -1)),
    (1.89, 2.40, "hold", ("front", False)),
)


def dance_segment(t):
    """返回当前舞步段信息 dict。t 秒。"""
    t = max(0.0, min(DANCE_TOTAL, t))
    for t0, t1, kind, args in DANCE_SEGMENTS:
        if t < t1 or (t1 == DANCE_TOTAL and t <= t1):
            u = 0.0 if t1 <= t0 else (t - t0) / (t1 - t0)
            if kind == "turn":
                fv, tv, fm, tm, behind = args
                lift = 6.0 * math.sin(math.pi * max(0.0, min(1.0, u)))
                return {"kind": "turn", "u": u, "from_view": fv, "to_view": tv,
                        "from_mirror": fm, "to_mirror": tm, "behind": behind, "lift": lift}
            view, mirror = args
            return {"kind": "hold", "u": u, "view": view, "mirror": mirror, "lift": 0.0}
    return {"kind": "hold", "u": 0.0, "view": "front", "mirror": False, "lift": 0.0}
