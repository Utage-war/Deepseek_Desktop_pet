# -*- coding: utf-8 -*-
"""角色状态机 + 物理：发呆调度、走动、拖拽、重力下落、落地回弹、隐藏暂停。

本模块不依赖 Qt（可无窗口自检）；绘制由 window.py + renderer.py 根据 visual() 完成。
"""
import random
from dataclasses import dataclass, field
from typing import Dict, List, Optional, Tuple

from . import actions as actions_mod
from . import anim, bake, config
from .effects import EffectSystem

IDLE = "IDLE"
TURNING = "TURNING"
WALK_LEFT = "WALK_LEFT"
WALK_RIGHT = "WALK_RIGHT"
SLEEP = "SLEEP"
ACTION = "ACTION"
DRAGGED = "DRAGGED"
FALLING = "FALLING"
LANDING = "LANDING"
HIDDEN = "HIDDEN"

ALL_STATES = (IDLE, TURNING, WALK_LEFT, WALK_RIGHT, SLEEP, ACTION, DRAGGED, FALLING, LANDING, HIDDEN)


@dataclass
class Visual:
    """当前帧的显示描述（由 renderer 负责绘制）。"""
    kind: str = "frame"            # "frame" 单帧 / "turn" 转身过渡
    view: str = "front"
    clip: str = ""
    frame: int = 0
    mirror: bool = False
    offset: Tuple[float, float] = (0.0, 0.0)   # 相对脚底的屏幕像素偏移（向上为负）
    sx: float = 1.0
    sy: float = 1.0
    turn: Optional[dict] = None    # 转身：from_view/to_view/from_mirror/to_mirror/u/behind


@dataclass
class TurnInfo:
    from_view: str
    to_view: str
    from_mirror: bool
    to_mirror: bool
    behind: int                    # +1 挤出向画面右 / -1 向画面左
    kind: str = "walk_start"       # walk_start / walk_stop
    pending_dir: int = 0
    pending_time: float = 0.0
    after_action: bool = False
    then_walk_dir: int = 0
    elapsed: float = 0.0


class Character:
    def __init__(self, screen_w: float, ground_y: float, rng: random.Random = None,
                 clip_meta: Optional[dict] = None,
                 walk_min_x: Optional[float] = None, walk_max_x: Optional[float] = None):
        self.screen_w = float(screen_w)
        self.ground_y = float(ground_y)
        self.rng = rng or random.Random()
        self.clip_meta = clip_meta if clip_meta is not None else bake.load_meta()["clips"]
        self.effects = EffectSystem(self.rng)
        margin = config.EDGE_MARGIN_X
        self.walk_min_x = float(margin if walk_min_x is None else walk_min_x)
        self.walk_max_x = float(self.screen_w - margin if walk_max_x is None else walk_max_x)
        self.speed = config.WALK_SPEED

        self.x = self.screen_w / 2.0
        self.y = self.ground_y
        self.anim_t = 0.0
        self.view = "front"
        self.mirror = False

        self.turn: Optional[TurnInfo] = None
        self.action: Optional[actions_mod.ActionSpec] = None
        self.action_t = 0.0
        self.action_fx_done = 0

        self.idle_t = 0.0
        self.idle_dur = 4.0
        self.sleep_t = 0.0
        self.sleep_dur = 0.0
        self.zzz_t = 0.0
        self.walk_dir = 0
        self.walk_time = 0.0
        self.walk_clock = 0.0
        self.fall_from_y = self.ground_y
        self.fall_high = False
        self.fall_vy = 0.0
        self.land_t = 0.0
        self.land_high = False
        self.state = IDLE
        self.state_t = 0.0
        self.reset_to_idle()

    # ============================================================ 状态切换
    def _set_state(self, state: str) -> None:
        self.state = state
        self.state_t = 0.0

    def reset_to_idle(self) -> None:
        self.turn = None
        self.action = None
        self.view = "front"
        self.mirror = False
        self.idle_t = 0.0
        self.idle_dur = self.rng.uniform(*config.IDLE_DURATION)
        self.land_high = False
        self._set_state(IDLE)

    def _roll_idle_event(self) -> str:
        r = self.rng.random()
        acc = 0.0
        for key in ("walk", "action", "sleep", "idle"):
            acc += config.EVENT_WEIGHTS.get(key, 0.0)
            if r <= acc:
                return key
        return "idle"

    def _choose_idle_event(self) -> None:
        ev = self._roll_idle_event()
        if ev == "walk":
            self.start_walk()
        elif ev == "action":
            self.play_action(actions_mod.random_action(self.rng))
        elif ev == "sleep":
            self.enter_sleep()
        else:  # 继续发呆
            self.idle_t = 0.0
            self.idle_dur = self.rng.uniform(*config.IDLE_DURATION)

    # ============================================================ 动作播放
    def play_action(self, spec) -> None:
        if self.state in (DRAGGED, FALLING, LANDING, HIDDEN):
            return
        if isinstance(spec, str):
            spec = actions_mod.get_action(spec)
        self.turn = None
        self.action = spec
        self.action_t = 0.0
        self.action_fx_done = 0
        self.view = "front" if spec.view == "front" else self.view
        self.mirror = False
        self._set_state(ACTION)

    def _emit_action_fx(self) -> None:
        spec = self.action
        if spec is None:
            return
        while self.action_fx_done < len(spec.effects):
            ev = spec.effects[self.action_fx_done]
            if ev.t > self.action_t:
                break
            if ev.kind == "orbit":
                self.effects.emit("orbit", ev.count, life=ev.life or spec.duration)
            else:
                self.effects.emit(ev.kind, ev.count, life=ev.life)
            self.action_fx_done += 1

    # ============================================================ 散步
    def start_walk(self, direction: Optional[int] = None, duration: Optional[float] = None) -> None:
        if self.state in (DRAGGED, FALLING, LANDING, HIDDEN, SLEEP):
            return
        if direction is None:
            direction = self.rng.choice((-1, 1))
        if self.x <= self.walk_min_x + 1.0 and direction < 0:
            direction = 1
        if self.x >= self.walk_max_x - 1.0 and direction > 0:
            direction = -1
        if duration is None:
            duration = self.rng.uniform(*config.WALK_DURATION)
        self.action = None
        self.view = "front"
        self.mirror = False
        # 面朝左：身后在画面右侧(+1)；面朝右：身后在画面左侧(-1)
        behind = 1 if direction < 0 else -1
        self.turn = TurnInfo("front", "side", False, direction > 0, behind,
                             kind="walk_start", pending_dir=direction, pending_time=duration)
        self._set_state(TURNING)

    def _begin_stop_walk(self, after_action: bool = False, then_walk_dir: int = 0) -> None:
        d = self.walk_dir if self.walk_dir else -1
        from_mirror = d > 0
        behind = 1 if d < 0 else -1
        self.turn = TurnInfo("side", "front", from_mirror, False, behind,
                             kind="walk_stop", after_action=after_action, then_walk_dir=then_walk_dir)
        self._set_state(TURNING)

    def stop_walk(self, after_action: bool = False) -> None:
        if self.state in (WALK_LEFT, WALK_RIGHT):
            self._begin_stop_walk(after_action=after_action)

    def _finish_turn(self) -> None:
        t = self.turn
        self.turn = None
        if t is None:
            self.reset_to_idle()
            return
        if t.kind == "walk_start":
            self.walk_dir = t.pending_dir
            self.walk_time = t.pending_time
            self.walk_clock = 0.0
            self.view = "side"
            self.mirror = t.pending_dir > 0
            self._set_state(WALK_LEFT if t.pending_dir < 0 else WALK_RIGHT)
        else:
            self.view = "front"
            self.mirror = False
            if t.then_walk_dir:
                self.reset_to_idle()
                self.start_walk(direction=t.then_walk_dir)
            elif t.after_action:
                self.reset_to_idle()
                self.play_action(actions_mod.random_action(self.rng))
            else:
                self.reset_to_idle()

    # ============================================================ 睡觉 / 唤醒 / 单击
    def enter_sleep(self) -> None:
        if self.state in (DRAGGED, FALLING, LANDING, HIDDEN):
            return
        self.turn = None
        self.action = None
        self.view = "front"
        self.mirror = False
        self.sleep_t = 0.0
        self.sleep_dur = self.rng.uniform(*config.SLEEP_DURATION)
        self.zzz_t = 0.0
        self._set_state(SLEEP)

    def wake_up(self) -> None:
        if self.state == SLEEP:
            self.play_action("stretch")

    def toggle_sleep(self) -> None:
        if self.state == SLEEP:
            self.wake_up()
        elif self.state in (DRAGGED, FALLING, LANDING, HIDDEN):
            return
        else:
            self.enter_sleep()

    def click(self) -> None:
        s = self.state
        if s == SLEEP:
            self.wake_up()
        elif s == IDLE:
            self.play_action(actions_mod.random_action(self.rng))
        elif s in (WALK_LEFT, WALK_RIGHT):
            self._begin_stop_walk(after_action=True)
        # TURNING / ACTION / DRAGGED / FALLING / LANDING：忽略

    # ============================================================ 拖拽 / 下落 / 落地
    def begin_drag(self) -> None:
        if self.state == HIDDEN:
            return
        self.turn = None
        self.action = None
        self.view = "front"
        self.mirror = False
        self._set_state(DRAGGED)

    def set_drag_pos(self, x: float, y: float) -> None:
        self.x = max(0.0, min(self.screen_w, x))
        self.y = max(config.DRAG_TOP_LIMIT, min(self.ground_y, y))

    def end_drag(self, vx: float = 0.0, vy: float = 0.0) -> None:
        if self.state != DRAGGED:
            return
        self.fall_from_y = self.y
        self.fall_high = (self.ground_y - self.y) > config.HIGH_FALL_PX
        limit = config.DROP_VY_LIMIT
        self.fall_vy = max(-limit, min(limit, vy))
        self._set_state(FALLING)

    # ============================================================ 隐藏 / 恢复
    def hide(self) -> None:
        if self.state != HIDDEN:
            self._set_state(HIDDEN)

    def show(self) -> None:
        if self.state == HIDDEN:
            self.x = max(self.walk_min_x, min(self.walk_max_x, self.x))
            self.y = self.ground_y
            self.effects.clear()
            self.reset_to_idle()

    # ============================================================ 主更新
    def update(self, dt: float) -> None:
        if self.state == HIDDEN:
            return
        dt = max(0.0, min(float(dt), 0.1))
        self.anim_t += dt
        self.state_t += dt
        self.effects.update(dt)
        s = self.state

        if s == IDLE:
            self.idle_t += dt
            if self.idle_t >= self.idle_dur:
                self._choose_idle_event()

        elif s == TURNING:
            self.turn.elapsed += dt
            if self.turn.elapsed >= config.TURN_DURATION:
                self.turn.elapsed = config.TURN_DURATION
                self._finish_turn()

        elif s in (WALK_LEFT, WALK_RIGHT):
            self.walk_clock += dt
            self.walk_time -= dt
            self.x += self.walk_dir * self.speed * dt
            hit_edge = False
            if self.x <= self.walk_min_x and self.walk_dir < 0:
                self.x = self.walk_min_x
                hit_edge = True
            elif self.x >= self.walk_max_x and self.walk_dir > 0:
                self.x = self.walk_max_x
                hit_edge = True
            if hit_edge:
                self._begin_stop_walk(then_walk_dir=-self.walk_dir)
            elif self.walk_time <= 0.0:
                self._begin_stop_walk()

        elif s == SLEEP:
            self.sleep_t += dt
            self.zzz_t -= dt
            if self.zzz_t <= 0.0:
                self.zzz_t = config.ZZZ_INTERVAL
                self.effects.emit("zzz", 1)
            if self.sleep_t >= self.sleep_dur:
                self.wake_up()

        elif s == ACTION:
            self.action_t += dt
            self.land_t += dt
            self._emit_action_fx()
            if self.action_t >= self.action.duration:
                nxt = self.action.next_id
                if nxt:
                    self.play_action(nxt)
                else:
                    self.reset_to_idle()

        elif s == FALLING:
            self.fall_vy += config.GRAVITY * dt
            self.y += self.fall_vy * dt
            if self.y >= self.ground_y:
                self.y = self.ground_y
                self.land_t = 0.0
                self.land_high = self.fall_high
                if self.land_high:
                    # 高处落地：触地瞬间直接懵圈（不再等 LANDING 缓冲），落地压扁叠加在动作开头
                    self._set_state(IDLE)       # play_action 在 FALLING 状态会被忽略，先离开 FALLING
                    self.play_action("dizzy")
                else:
                    self._set_state(LANDING)

        elif s == LANDING:
            self.land_t += dt
            if self.land_t >= anim.LAND_TOTAL:
                self.reset_to_idle()

        # DRAGGED：位置由鼠标驱动

    # ============================================================ 帧选择 / 显示描述
    def _frame_at(self, clip: str, t: float, loop: bool = True) -> int:
        info = self.clip_meta[clip]
        n = int(info["frames"])
        if n <= 1:
            return 0
        fps = float(info["fps"])
        if loop:
            return int(max(0.0, t) * fps) % n
        return max(0, min(n - 1, int(max(0.0, t) * fps)))

    def state_tag(self) -> str:
        """当前状态对应的表情包标签。"""
        s = self.state
        if s == ACTION and self.action is not None:
            return self.action.id
        if s in (WALK_LEFT, WALK_RIGHT):
            return "walk"
        if s == SLEEP:
            return "sleep"
        if s in (DRAGGED, FALLING, LANDING):
            return "drag"
        if s == TURNING:
            return "walk" if (self.turn and self.turn.kind == "walk_start") else "idle"
        return "idle"

    def state_key(self) -> str:
        return f"{self.state}:{self.state_tag()}"

    def visual(self) -> Optional[Visual]:
        s = self.state
        if s == HIDDEN:
            return None

        if s == IDLE:
            return Visual(view="front", clip="front/idle", frame=self._frame_at("front/idle", self.anim_t))

        if s == SLEEP:
            return Visual(view="front", clip="front/sleep", frame=self._frame_at("front/sleep", self.anim_t))

        if s in (WALK_LEFT, WALK_RIGHT):
            return Visual(view="side", clip="side/walk", frame=self._frame_at("side/walk", self.walk_clock),
                          mirror=(s == WALK_RIGHT))

        if s == TURNING and self.turn is not None:
            t = self.turn
            u = max(0.0, min(1.0, t.elapsed / config.TURN_DURATION))
            return Visual(kind="turn", turn={
                "from_view": t.from_view, "to_view": t.to_view,
                "from_mirror": t.from_mirror, "to_mirror": t.to_mirror,
                "u": u, "behind": t.behind,
            })

        if s == ACTION and self.action is not None:
            return self._action_visual()

        if s in (DRAGGED, FALLING):
            return Visual(view="front", clip="front/drag", frame=self._frame_at("front/drag", self.anim_t))

        if s == LANDING:
            sx, sy = anim.landing_scale(self.land_t)
            return Visual(view="front", clip="front/turn", frame=0, sx=sx, sy=sy)

        return Visual(view="front", clip="front/turn", frame=0)

    def _action_visual(self) -> Visual:
        spec = self.action
        t = self.action_t
        if spec.id == "shy":
            T1 = anim.SHY_TURN_IN
            TB = anim.SHY_BACK_END
            if t < T1:
                return Visual(kind="turn", turn={
                    "from_view": "front", "to_view": "back", "from_mirror": False, "to_mirror": False,
                    "u": t / T1, "behind": 1})
            if t < TB:
                return Visual(view="back", clip="back/shy", frame=self._frame_at("back/shy", t - T1))
            u = max(0.0, min(1.0, (t - TB) / (anim.SHY_TOTAL - TB)))
            return Visual(kind="turn", turn={
                "from_view": "back", "to_view": "front", "from_mirror": False, "to_mirror": False,
                "u": u, "behind": 1})

        if spec.id == "dance":
            seg = anim.dance_segment(t)
            off = (0.0, -seg["lift"])
            if seg["kind"] == "turn":
                return Visual(kind="turn", offset=off, turn={
                    "from_view": seg["from_view"], "to_view": seg["to_view"],
                    "from_mirror": seg["from_mirror"], "to_mirror": seg["to_mirror"],
                    "u": seg["u"], "behind": seg["behind"]})
            view = seg["view"]
            return Visual(view=view, clip=f"{view}/turn", frame=0, mirror=seg["mirror"], offset=off)

        lift = actions_mod.action_lift(spec, t)
        sx, sy = actions_mod.action_scale(spec, t)
        if spec.id == "dizzy" and self.land_high and self.land_t < anim.LAND_TOTAL:
            # 高处落地懵圈：动作开头叠加落地压扁→回弹
            lsx, lsy = anim.landing_scale(self.land_t)
            sx *= lsx
            sy *= lsy
        return Visual(view="front", clip=spec.clip, frame=self._frame_at(spec.clip, t, loop=False),
                      offset=(0.0, -lift), sx=sx, sy=sy)
