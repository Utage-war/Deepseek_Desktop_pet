# -*- coding: utf-8 -*-
"""无窗口自检：python -m app --selftest（或 python -m app.self_test）。

覆盖：三视图加载与统一尺度换算、烘焙缓存、9 个动作注册表、转身时长与缩放曲线、
状态机关键转移、特效类型覆盖、表情包库（用户目录 / 内置兜底）、离屏渲染与命中检测。
退出码 0 表示全部通过。
"""
import os
import sys

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

import math
import random
import shutil
import tempfile
import time
from pathlib import Path

from . import actions, anim, bake, config
from . import rigs as rigs_mod
from .character import Character


class Report:
    def __init__(self):
        self.fails = []
        self.passes = 0

    def check(self, cond, msg):
        if cond:
            self.passes += 1
        else:
            self.fails.append(msg)
            print(f"  [FAIL] {msg}")
        return bool(cond)

    def section(self, title):
        print(f"-- {title}")


def test_rigs(rep: Report):
    rep.section("三视图加载与统一尺度换算")
    rigs = rigs_mod.Rigs()
    front = rigs.render_front({})
    side = rigs.render_side({})
    back = rigs.render_back({})
    rep.check(front.shape == (620, 545, 4) and front.dtype.name == "uint8", f"正视图尺寸/类型异常: {front.shape} {front.dtype}")
    rep.check(side.shape == (615, 420, 4) and side.dtype.name == "uint8", f"侧视图尺寸/类型异常: {side.shape} {side.dtype}")
    rep.check(back.shape == (621, 511, 4) and back.dtype.name == "uint8", f"后视图归一化尺寸异常: {back.shape} {back.dtype}")
    for name, arr in (("front", front), ("side", side), ("back", back)):
        rep.check(int(arr[..., 3].max()) > 200 and int((arr[..., 3] > 24).sum()) > 5000, f"{name} 渲染结果为空白")
    rep.check(sys.modules.get("whale_front_rig") is not None and sys.modules.get("whale_side_rig") is not None
              and sys.modules.get("whale_back_runtime") is not None, "三套渲染器未以独立模块名加载")
    rep.check(sys.modules["whale_front_rig"].__name__ != sys.modules["whale_side_rig"].__name__, "模块重名冲突")
    meta = rigs_mod.view_meta()
    rep.check(meta["front"]["size"] == [545, 620] and meta["front"]["anchor"] == [257.0, 600.0], "正视画布/锚点不符")
    rep.check(meta["side"]["size"] == [420, 615] and meta["side"]["anchor"] == [149.0, 605.0], "侧视画布/锚点不符")
    rep.check(abs(config.BACK_SCALE - 602.0 / 1216.0) < 1e-9, "后视归一化比例应为 602/1216")
    # 后视锚点相对正视锚点下移 11.03：归一后脚底对齐
    back_foot_y = meta["back"]["anchor"][1] - meta["back"]["foot_dy"]
    rep.check(abs(back_foot_y - meta["front"]["anchor"][1]) < 0.5,
              f"后视归一化锚点未与正视脚底对齐: {back_foot_y} vs {meta['front']['anchor'][1]}")
    # 显示尺度：后视 0.65 × 602/1216
    back_h = 1216 * config.BACK_SCALE * config.DISPLAY_SCALE
    front_h = 602 * config.DISPLAY_SCALE
    rep.check(abs(back_h - front_h) / front_h < 0.005, f"后视显示高度与正视不一致: {back_h:.1f} vs {front_h:.1f}")
    rep.check(len(rigs.front.bones) == 15 and len(rigs.front.slots) == 14, "正视图骨/槽位数量不符")
    slot_names = [s["name"] for s in rigs.front.slots]
    rep.check(slot_names.index("slot_arm_l") > slot_names.index("slot_face")
              and slot_names.index("slot_arm_r") > slot_names.index("slot_face"),
              "正视图手臂层应在脸(slot_face)之上")
    rep.check(slot_names.index("slot_hair_strand_r") > slot_names.index("slot_arm_l")
              and slot_names.index("slot_hair_strand_l") > slot_names.index("slot_arm_l"),
              "正视图发丝层(hair_strand)应在手臂之上")
    rep.check(len(rigs.side.bones) == 12 and len(rigs.side.slots) == 11, "侧视图骨/槽位数量不符")
    rep.check(len(rigs.back.bones) == 11 and len(rigs.back.slots) == 8, "后视图骨/槽位数量不符")


def test_bake(rep: Report):
    rep.section("帧缓存")
    rep.check(bake.is_cache_valid(), "帧缓存缺失或版本不匹配（请运行 python -m app.bake）")
    if not bake.is_cache_valid():
        return
    meta = bake.load_meta()
    need = ["front/idle", "front/sleep", "front/drag", "front/happy", "front/wave", "front/curious",
            "front/stretch", "front/doze", "front/wag", "front/dizzy", "front/turn",
            "side/walk", "side/idle", "side/turn", "back/idle", "back/shy", "back/turn"]
    for key in need:
        rep.check(key in meta["clips"] and meta["clips"][key]["frames"] > 0, f"缺少烘焙片段 {key}")
    rep.check(meta["clips"]["side/walk"]["frames"] >= 12, "side/walk 帧数不足")
    rep.check(meta["clips"]["front/idle"]["fps"] >= 20.0, f"front/idle 帧率过低: {meta['clips']['front/idle']['fps']}fps")
    rep.check(meta["clips"]["front/sleep"]["fps"] >= 10.0, f"front/sleep 帧率过低: {meta['clips']['front/sleep']['fps']}fps")
    rep.check(meta["clips"]["side/walk"]["fps"] >= 24.0, f"side/walk 帧率过低: {meta['clips']['side/walk']['fps']}fps")
    rep.check(abs(meta["clips"]["side/walk"]["duration"] - config.WALK_CYCLE) < 1e-3, "side/walk 周期应为 WALK_CYCLE")
    rep.check(config.TRAY_ICON_PATH.exists(), "缺少托盘图标 app/assets/tray_icon.png")
    gifs = list(config.BUILTIN_GIFS_DIR.glob("*.gif")) if config.BUILTIN_GIFS_DIR.exists() else []
    rep.check(len(gifs) >= 4, "内置 GIF 表情不足")


def test_actions(rep: Report):
    rep.section("动作注册表（9 个）")
    lst = actions.list_actions()
    names = [a.name for a in lst]
    ids = [a.id for a in lst]
    expect_names = ["开心", "招手", "歪头好奇", "害羞", "伸懒腰", "打瞌睡", "摇尾巴", "转圈舞", "懵逼"]
    expect_ids = ["happy", "wave", "curious", "shy", "stretch", "doze", "wag", "dance", "dizzy"]
    rep.check(len(lst) == 9, f"动作数量应为 9，实际 {len(lst)}")
    rep.check(names == expect_names, f"动作顺序/名称不符: {names}")
    rep.check(ids == expect_ids, f"动作 id 不符: {ids}")
    rep.check(len(set(ids)) == 9, "动作 id 重复")
    expect_dur = {"happy": 1.8, "wave": 1.8, "curious": 1.6, "shy": 2.1, "stretch": 1.4,
                  "doze": 3.5, "wag": 2.0, "dance": 2.4, "dizzy": 1.8}
    for a in lst:
        rep.check(abs(a.duration - expect_dur[a.id]) < 0.101, f"{a.id} 时长不符: {a.duration}")
        rep.check(a.weight > 0, f"{a.id} 权重无效")
        rep.check(len(a.effects) > 0, f"{a.id} 缺少特效时间轴")
    cov = actions.effect_coverage()
    for kind in ("heart", "sweat", "note", "star", "question", "zzz"):
        rep.check(kind in cov and len(cov[kind]) > 0, f"特效类型 {kind} 未被任何动作使用")
    rep.check("shy" in cov.get("heart", []) and "happy" in cov.get("heart", []), "爱心应覆盖 开心/害羞")
    rep.check("shy" in cov.get("sweat", []) and "dizzy" in cov.get("sweat", []), "汗滴应覆盖 害羞/懵逼")
    for aid in ("wave", "dance", "wag"):
        rep.check(aid in cov.get("note", []), f"音符应覆盖 {aid}")
    for aid in ("happy", "dance", "dizzy", "stretch", "wag"):
        rep.check(aid in cov.get("star", []), f"星星应覆盖 {aid}")
    rep.check("curious" in cov.get("question", []) and "curious" not in cov.get("star", []),
              "歪头好奇应冒问号而不是星星")
    # 好奇动作期间应全程仰/歪着头（中段不回到 0）
    heads = [anim.front_curious_pose(t, 1.6)["head"] for t in (0.3, 0.6, 0.9, 1.2)]
    rep.check(all(h > 8.0 for h in heads), f"歪头好奇应全程仰着头: {[round(h, 1) for h in heads]}")
    rep.check(actions.get_action("shy").name == "害羞" and actions.get_action("害羞").id == "shy", "get_action 失败")
    rep.check(actions.play("wag").id == "wag", "play 返回动作失败")
    rep.check(actions.get_action("doze").next_id == "stretch", "打瞌睡结束应衔接伸懒腰")
    rep.check(actions.get_action("shy").view == "back" and actions.get_action("dance").view == "dance", "视图配置不符")
    wp = anim.front_wave_pose(0.9, 1.8)
    rep.check(-95.0 < wp["arm_l"] < -60.0 and abs(wp["arm_r"]) < 20.0,
              f"招手应使用左手(arm_l)抬至脸侧: {wp['arm_l']:.1f}, {wp['arm_r']:.1f}")
    # 抬臂不挡脸：手臂层排在脸之上，以下角度上限由正视图逐帧渲染实测得到（超过即手掌压到脸/眼睛）
    wave_ps = [anim.front_wave_pose(t, 1.8) for t in (0.20 + 0.05 * i for i in range(28))]
    wave_max = max(abs(p["arm_l"]) for p in wave_ps)
    rep.check(wave_max <= 92.0 and all(p["head"] <= 0.0 for p in wave_ps),
              f"招手摆角过大或头未向反侧歪让位，手掌会挡住脸: max|arm_l|={wave_max:.1f}")
    st_ps = [anim.front_stretch_pose(t, 1.4) for t in (0.10 + 0.04 * i for i in range(30))]
    st_max_r = max(abs(p["arm_r"]) for p in st_ps)
    st_max_l = max(abs(p["arm_l"]) for p in st_ps)
    rep.check(st_max_r <= 54.0 and st_max_l <= 92.0,
              f"伸懒腰抬臂角度过大，手掌会挡住脸: arm_r={st_max_r:.1f}, arm_l={st_max_l:.1f}")
    # 摇尾巴：猛摇两下 -> 跳起抬左手 -> 再猛摇两下
    wg_peak = anim.front_wag_pose(anim.WAG_BURST1[0] + 0.6 / 8.0, anim.WAG_DURATION)
    rep.check(abs(wg_peak["tail"]) > 18.0, f"摇尾巴第一段应猛摇(尾巴幅度>=18°): {wg_peak['tail']:.1f}")
    wg_mid = anim.WAG_JUMP_START + anim.WAG_JUMP_DUR * 0.5
    wg_jump = anim.front_wag_pose(wg_mid, anim.WAG_DURATION)
    rep.check(anim.front_wag_lift(wg_mid, anim.WAG_DURATION) > 10.0, "摇尾巴中途应跳起")
    rep.check(wg_jump["arm_l"] < -60.0, f"跳起时应抬起左手: {wg_jump['arm_l']:.1f}")
    wg_peak2 = anim.front_wag_pose(anim.WAG_BURST2[0] + 0.6 / 8.0, anim.WAG_DURATION)
    rep.check(abs(wg_peak2["tail"]) > 18.0, f"摇尾巴第二段应猛摇: {wg_peak2['tail']:.1f}")
    try:
        actions.get_action("nope")
        rep.check(False, "get_action 未知动作应抛 KeyError")
    except KeyError:
        rep.check(True, "")
    rng = random.Random(2026)
    seen = set()
    for _ in range(3000):
        seen.add(actions.random_action(rng).id)
    rep.check(seen == set(expect_ids), f"random_action 未覆盖全部动作: {seen}")
    # 转身/舞蹈时间轴
    rep.check(abs(anim.SHY_TOTAL - 2.1) < 1e-6 and abs(anim.SHY_TURN_IN - 0.24) < 1e-6, "害羞时间轴不符")
    rep.check(abs(anim.SHY_TOTAL - anim.SHY_BACK_END - 0.24) < 1e-6, "害羞翻回应为 0.24s")
    segs = anim.DANCE_SEGMENTS
    rep.check(abs(segs[-1][1] - 2.4) < 1e-6, "转圈舞总时长应为 2.4s")
    turns = [s for s in segs if s[2] == "turn"]
    rep.check(len(turns) == 4 and all(abs((s[1] - s[0]) - 0.24) < 1e-6 for s in turns), "转圈舞应含 4 次 0.24s 转身")
    order = [(s[3][0], s[3][1]) for s in turns]
    rep.check(order == [("front", "side"), ("side", "back"), ("back", "side"), ("side", "front")],
              f"转圈舞视角顺序不符: {order}")
    rep.check(turns[2][3][4] == -1 and turns[3][3][4] == -1 and turns[2][3][3] is True, "转圈舞后半圈应镜像且挤出在左侧")
    mid = anim.dance_segment(1.50)
    rep.check(mid["kind"] == "hold" and mid["view"] == "side" and mid["mirror"] is True, "转圈舞第三段应朝右侧视(镜像)")


def test_turn_curve(rep: Report):
    rep.section("转身时长与缩放曲线")
    rep.check(abs(config.TURN_DURATION - 0.24) < 1e-9, "TURN_DURATION 应为 0.24")
    rep.check(abs(config.TURN_MIN_SX - 0.06) < 1e-9, "TURN_MIN_SX 应为 0.06")
    s0, p0, _ = anim.turn_sx(0.0)
    sh, ph, _ = anim.turn_sx(0.5)
    s1, p1, _ = anim.turn_sx(1.0)
    rep.check(abs(s0 - 1.0) < 1e-9 and p0 == 0, "转身起点 sx 应为 1（旧视图）")
    rep.check(abs(sh - config.TURN_MIN_SX) < 1e-9 and ph == 1, "转身中点 sx 应为 0.06（切到新视图）")
    rep.check(abs(s1 - 1.0) < 1e-9 and p1 == 1, "转身终点 sx 应为 1")
    us = [i / 100.0 for i in range(101)]
    vals = [anim.turn_sx(u) for u in us]
    dec = [vals[i][0] for i in range(51)]
    inc = [vals[i][0] for i in range(50, 101)]
    rep.check(all(dec[i] >= dec[i + 1] - 1e-9 for i in range(len(dec) - 1)), "压扁段应单调递减")
    rep.check(all(inc[i] <= inc[i + 1] + 1e-9 for i in range(len(inc) - 1)), "展开段应单调递增")
    rep.check(all(vals[i][1] == 0 for i in range(50)) and all(vals[i][1] == 1 for i in range(50, 101)), "前后半段视图切换点错误")
    t_half = config.TURN_DURATION * 0.5
    rep.check(abs(config.TURN_DURATION - 2 * t_half) < 1e-9 and abs(t_half - 0.12) < 1e-9, "两段各应为 0.12s")
    n = config.EXTRUDE_LAYERS
    bs = [anim.extrude_brightness(i, n) for i in range(1, n + 1)]
    rep.check(abs(bs[0] - 0.72) < 1e-6 and abs(bs[-1] - 0.30) < 1e-6, f"挤出层亮度端点不符: {bs[0]}, {bs[-1]}")
    rep.check(all(bs[i] > bs[i + 1] for i in range(n - 1)), "挤出层亮度应逐层降低")
    rep.check(anim.turn_extrude_offset(0.06, 300.0, +1) > 0 and anim.turn_extrude_offset(0.06, 300.0, -1) < 0, "挤出方向符号错误")
    rep.check(abs(anim.turn_extrude_offset(1.0, 300.0, +1)) < 1e-9, "未压扁时挤出偏移应为 0")


def _advance(ch, seconds: float, dt: float = 0.02) -> None:
    """按小步长推进状态机（模拟真实帧间隔，避免单步 dt 被限幅）。"""
    t = 0.0
    while t < seconds - 1e-9:
        step = min(dt, seconds - t)
        ch.update(step)
        t += step


def test_state_machine(rep: Report):
    rep.section("状态机关键转移")
    clips = bake.load_meta()["clips"]
    rng = random.Random(11)
    ch = Character(1920, 1040, rng, clip_meta=clips)
    ch.walk_min_x = 120
    ch.walk_max_x = 1800
    ch.x = 900
    rep.check(ch.state == "IDLE" and ch.visual().clip == "front/idle", "初始应为 IDLE 正视图")

    # 发呆事件权重分布
    cnt = {"walk": 0, "action": 0, "sleep": 0, "idle": 0}
    r2 = random.Random(5)
    ch2 = Character(1920, 1040, r2, clip_meta=clips)
    for _ in range(8000):
        cnt[ch2._roll_idle_event()] += 1
    for k, w in config.EVENT_WEIGHTS.items():
        rep.check(abs(cnt[k] / 8000.0 - w) < 0.025, f"发呆事件权重 {k} 偏差: {cnt[k] / 8000.0:.3f} vs {w}")

    # 出发：IDLE -> TURNING(0.24s) -> WALK_LEFT
    ch.start_walk(-1, duration=1.0)
    rep.check(ch.state == "TURNING" and ch.turn.from_view == "front" and ch.turn.to_view == "side", "散步应先进入正面→侧面转身")
    v = ch.visual()
    rep.check(v.kind == "turn" and v.turn["behind"] == 1, "面向左时挤出方向应在画面右侧")
    x_turn = ch.x
    _advance(ch, 0.12)
    rep.check(ch.state == "TURNING", "0.12s 时仍在转身")
    _advance(ch, 0.125)
    rep.check(ch.state == "WALK_LEFT" and ch.view == "side" and ch.visual().mirror is False, "0.24s 后应进入向左行走(侧视原向)")
    rep.check(abs(ch.x - x_turn) < 2.0, "转身过渡期间脚底位置不应漂移")
    x0 = ch.x
    _advance(ch, 0.2)
    rep.check(ch.x < x0 - 5, "向左行走 x 应减小")
    rep.check(ch.visual().clip == "side/walk", "行走应播放 side/walk")
    # 停下：WALK -> TURNING(side->front) -> 正视图
    ch.stop_walk()
    rep.check(ch.state == "TURNING" and ch.turn.from_view == "side" and ch.turn.to_view == "front", "停下应侧→正转身")
    _advance(ch, 0.25)
    rep.check(ch.state == "IDLE" and ch.view == "front" and ch.visual().clip == "front/idle", "停下转身后应回正视图 IDLE")

    # 向右走：镜像 + 挤出在左侧
    ch.start_walk(+1, duration=1.0)
    rep.check(ch.turn.behind == -1 and ch.turn.to_mirror is True, "向右走转向应镜像且挤出在左侧")
    _advance(ch, 0.26)
    rep.check(ch.state == "WALK_RIGHT" and ch.visual().mirror is True, "向右走侧视图应水平镜像")
    x0 = ch.x
    _advance(ch, 0.2)
    rep.check(ch.x > x0 + 5, "向右行走 x 应增大")

    # 行走中点击：停下转身后随机播放动作
    ch.click()
    rep.check(ch.state == "TURNING" and ch.turn.after_action, "行走中单击应停下转身并衔接动作")
    _advance(ch, 0.25)
    rep.check(ch.state == "ACTION" and ch.action is not None, "停步转身后应播放随机动作")
    # 动作中单击忽略
    cur_action = ch.action
    t_before = ch.action_t
    ch.click()
    rep.check(ch.state == "ACTION" and ch.action is cur_action and ch.action_t == t_before, "动作播放中单击应忽略")
    _advance(ch, ch.action.duration + 0.05)
    rep.check(ch.state == "IDLE", "动作结束后应回 IDLE")

    # IDLE 单击随机动作
    ch.click()
    rep.check(ch.state == "ACTION" and ch.action is not None, "IDLE 单击应播放随机动作")
    _advance(ch, ch.action.duration + 0.05)
    rep.check(ch.state == "IDLE", "动作结束回 IDLE")

    # 打瞌睡(手动) -> 点击唤醒 -> 自动伸懒腰 -> IDLE
    ch.enter_sleep()
    rep.check(ch.state == "SLEEP" and ch.visual().clip == "front/sleep", "应进入 SLEEP 正视图")
    _advance(ch, 0.7)
    rep.check("zzz" in ch.effects.kinds_present(), "SLEEP 期间应持续冒出 Zzz 粒子")
    ch.click()
    rep.check(ch.state == "ACTION" and ch.action.id == "stretch", "睡眠中单击应唤醒并播放 stretch")
    _advance(ch, 1.5)
    rep.check(ch.state == "IDLE", "伸懒腰结束应回 IDLE")

    # 自然醒同样先 stretch
    ch.enter_sleep()
    ch.sleep_dur = 0.3
    _advance(ch, 0.35)
    rep.check(ch.state == "ACTION" and ch.action is not None and ch.action.id == "stretch", "自然醒应先播放 stretch")
    _advance(ch, 1.5)
    rep.check(ch.state == "IDLE", "自然醒伸懒腰后回 IDLE")

    # doze 结束自动衔接 stretch
    ch.play_action("doze")
    _advance(ch, 3.55)
    rep.check(ch.state == "ACTION" and ch.action is not None and ch.action.id == "stretch", "打瞌睡动作结束应自动接 stretch")
    _advance(ch, 1.5)
    rep.check(ch.state == "IDLE", "doze+stretch 后回 IDLE")

    # 拖拽 -> 松手 -> 高落差下落 -> 落地压缩回弹 -> 懵逼
    ch.reset_to_idle()
    ch.x = 800
    ch.y = ch.ground_y
    ch.begin_drag()
    rep.check(ch.state == "DRAGGED" and ch.visual().clip == "front/drag", "拖拽应切正视图被拎姿态")
    ch.set_drag_pos(1000, ch.ground_y - 300)
    rep.check(abs(ch.y - (ch.ground_y - 300)) < 1e-6, "拖拽应跟随鼠标位置")
    ch.end_drag(0.0, 0.0)
    rep.check(ch.state == "FALLING" and ch.fall_high is True, "高落差松手应进入 FALLING 并标记高落差")
    steps = 0
    while ch.state == "FALLING" and steps < 600:
        ch.update(1 / 60.0)
        steps += 1
    rep.check(ch.state == "ACTION" and ch.action is not None and ch.action.id == "dizzy" and ch.y == ch.ground_y,
              "高落差触地应立即进入 ACTION 并播放 dizzy（脚底贴在 ground_y）")
    rep.check(ch.visual().clip == "front/dizzy", "高落差触地瞬间应显示懵逼动作帧")
    sx, sy = anim.landing_scale(0.001)
    rep.check(abs(sx - 1.0) < 0.02 and abs(sy - 1.0) < 0.02, "落地起始缩放应接近 (1,1)")
    sxm, sym = anim.landing_scale(config.LAND_SQUASH[0] * 0.9)
    rep.check(sxm > 1.08 and sym < 0.86, f"落地压扁阶段应 sx>1.08, sy<0.86: {sxm:.2f}, {sym:.2f}")
    sxb, syb = anim.landing_scale(config.LAND_SQUASH[0] + 0.001)
    rep.check(abs(sxb - 1.12) < 1e-3 and abs(syb - 0.82) < 1e-3, "落地压扁极值应为 sx=1.12 sy=0.82")
    sx3, sy3 = anim.landing_scale(config.LAND_SQUASH[0] + config.LAND_STRETCH[0] + 0.001)
    rep.check(abs(sx3 - 0.97) < 1e-3 and abs(sy3 - 1.05) < 1e-3, "回弹极值应为 sx=0.97 sy=1.05")
    rep.check(anim.landing_scale(anim.LAND_TOTAL + 0.01) == (1.0, 1.0), "落地结束应回到 (1,1)")
    rep.check(abs(anim.LAND_TOTAL - 0.27) < 1e-6, "落地总时长应为 0.07+0.08+0.12")
    _advance(ch, config.LAND_SQUASH[0] * 0.9)
    v = ch.visual()
    rep.check(v.sx > 1.08 and v.sy < 0.86, f"落地压扁应叠加在懵逼动作开头: sx={v.sx:.2f}, sy={v.sy:.2f}")
    _advance(ch, anim.LAND_TOTAL)
    v2 = ch.visual()
    rep.check(abs(v2.sx - 1.0) < 1e-6 and abs(v2.sy - 1.0) < 1e-6, f"落地压缩结束后应恢复正常缩放: {v2.sx:.2f},{v2.sy:.2f}")
    rep.check(ch.state == "ACTION" and ch.action is not None and ch.action.id == "dizzy", "落地压缩结束后仍在播放 dizzy")
    _advance(ch, 2.0)
    rep.check(ch.state == "IDLE", "懵逼结束回 IDLE")

    # 低落差落地 -> 直接回 IDLE
    ch.begin_drag()
    ch.set_drag_pos(1000, ch.ground_y - 40)
    ch.end_drag(0.0, 0.0)
    rep.check(ch.fall_high is False, "低落差不应标记高落差")
    steps = 0
    while ch.state == "FALLING" and steps < 300:
        ch.update(1 / 60.0)
        steps += 1
    rep.check(ch.state == "LANDING", "低落差触地应进入 LANDING")
    _advance(ch, anim.LAND_TOTAL + 0.02)
    rep.check(ch.state == "IDLE", "低落差落地结束应直接回 IDLE")

    # 走到边界自动转身返回
    ch.reset_to_idle()
    ch.x = ch.walk_min_x + 2.0
    ch.start_walk(-1, duration=3.0)
    _advance(ch, 0.25)
    rep.check(ch.state == "WALK_LEFT", "应先进入向左行走")
    _advance(ch, 0.1)
    rep.check(ch.state == "TURNING" and ch.turn.kind == "walk_stop" and ch.turn.then_walk_dir == 1, "到达左边界应停下转身并准备向右走")
    _advance(ch, 0.25)
    rep.check(ch.state == "TURNING" and ch.turn.kind == "walk_start" and ch.turn.pending_dir == 1, "转身后应出发向右走")
    _advance(ch, 0.25)
    rep.check(ch.state == "WALK_RIGHT", "最终应向右行走")

    # 隐藏 / 恢复
    ch.hide()
    rep.check(ch.state == "HIDDEN" and ch.visual() is None, "隐藏后应为 HIDDEN 且无显示帧")
    x_h = ch.x
    st_h = ch.state_t
    ch.update(1.0)
    rep.check(ch.state == "HIDDEN" and ch.state_t == st_h and ch.x == x_h, "隐藏期间状态机应暂停")
    ch.show()
    rep.check(ch.state == "IDLE" and ch.visual() is not None, "恢复显示后应回到 IDLE")

    # 害羞确实切到背面并翻回
    ch.play_action("shy")
    _advance(ch, 0.1)
    v = ch.visual()
    rep.check(v.kind == "turn" and v.turn["from_view"] == "front" and v.turn["to_view"] == "back" and v.turn["behind"] == 1,
              "害羞开始应正面→背面翻转且挤出向 +x")
    _advance(ch, 0.2)
    v = ch.visual()
    rep.check(v.kind == "frame" and v.view == "back" and v.clip == "back/shy", "害羞中段应显示后视 shy 帧")
    _advance(ch, 1.6)
    v = ch.visual()
    rep.check(v.kind == "turn" and v.turn["from_view"] == "back" and v.turn["to_view"] == "front", "害羞结束应背→正翻回")
    _advance(ch, 0.3)
    rep.check(ch.state == "IDLE", "害羞结束回 IDLE")

    # 转圈舞视角序列 正→侧(左)→背→侧(右,镜像)→正
    ch.play_action("dance")
    seen_views = []
    t_acc = 0.0
    while ch.state == "ACTION" and t_acc < 3.0:
        v = ch.visual()
        if v.kind == "frame":
            key = (v.view, v.mirror, "hold")
        else:
            key = (v.turn["from_view"], v.turn["from_mirror"], "turn_out")
        if not seen_views or seen_views[-1] != key:
            seen_views.append(key)
        ch.update(1 / 60.0)
        t_acc += 1 / 60.0
    views_seq = []
    for view, mirror, _k in seen_views:
        item = (view, mirror)
        if not views_seq or views_seq[-1] != item:
            views_seq.append(item)
    expect_seq = [("front", False), ("side", False), ("back", False), ("side", True), ("front", False)]
    rep.check(views_seq == expect_seq, f"转圈舞视角序列不符: {views_seq}")
    rep.check(ch.state == "IDLE", "转圈舞结束回 IDLE")

    # 动作播放时自动调度被锁定（ACTION 期间不会进入 SLEEP/WALK）
    ch.play_action("happy")
    for _ in range(100):
        ch.update(0.02)
    rep.check(ch.state == "IDLE", "动作结束后才恢复 IDLE 调度")

    # 隐藏期间不触发任何自动事件
    ch.hide()
    _advance(ch, 10.0, dt=0.1)
    rep.check(ch.state == "HIDDEN", "隐藏期间不应触发自动行为")


def test_effects(rep: Report):
    rep.section("特效系统")
    from PySide6.QtGui import QGuiApplication, QImage, QPainter
    app = QGuiApplication.instance() or QGuiApplication([])
    from .effects import EffectSystem
    rng = random.Random(3)
    fx = EffectSystem(rng)
    kinds = ("heart", "sweat", "note", "star", "question", "zzz", "orbit")
    for k in kinds:
        n0 = len(fx.particles)
        fx.emit(k, 3, life=1.2)
        rep.check(len(fx.particles) > n0, f"发射 {k} 失败")
    rep.check(fx.kinds_present() >= {"heart", "sweat", "note", "star", "question", "zzz", "orbit"}, "粒子类型覆盖不全")
    img = QImage(config.WIN_W, config.WIN_H, QImage.Format.Format_ARGB32_Premultiplied)
    img.fill(0)
    p = QPainter(img)
    fx.draw(p, config.ANCHOR_LOCAL)
    p.end()
    fx.clear()
    for k in kinds:
        fx.emit(k, 4, life=1.6)
    in_bounds = True
    for _ in range(60):
        fx.update(1 / 60.0)
        for pt in fx.particles:
            lx = config.ANCHOR_LOCAL[0] + pt.x
            ly = config.ANCHOR_LOCAL[1] + pt.y
            if not (0 <= lx <= config.WIN_W and 0 <= ly <= config.WIN_H):
                in_bounds = False
                rep.check(False, f"粒子 {pt.kind} 超出窗口: ({lx:.1f}, {ly:.1f})")
                break
    rep.check(in_bounds, "粒子超出窗口特效边距")
    for _ in range(200):
        fx.update(1 / 60.0)
    rep.check(len(fx.particles) == 0, "粒子超过寿命后应全部消失")
    fx2 = EffectSystem(rng)
    spec = actions.get_action("dizzy")
    done = 0
    for _ in range(30):
        done = fx2.emit_events(spec.effects, 1.8, done)
        fx2.update(0.1)
    rep.check(done == len(spec.effects), "dizzy 时间轴事件未全部发射")


def test_stickers(rep: Report):
    rep.section("表情包库（对话气泡）")
    from .sticker import StickerBank, classify_tags
    rep.check(classify_tags(Path("睡觉_晚安.gif")) == frozenset({"sleep"}), "关键词归类: 睡觉_晚安 -> sleep")
    rep.check(classify_tags(Path("开心_爱心.gif")) == frozenset({"happy"}), "关键词归类: 开心_爱心 -> happy")
    rep.check(classify_tags(Path("随便起名.gif")) == frozenset({"any"}), "无关键词应归为 any")
    rep.check("shy" in classify_tags(Path("害羞_摸摸头.gif")), "关键词归类: 害羞 -> shy")
    rep.check("dizzy" in classify_tags(Path("表情包/懵逼/疑问.gif")), "子目录名关键词应参与归类")

    rng = random.Random(9)
    with tempfile.TemporaryDirectory() as td:
        empty = Path(td) / "empty_user_dir"
        bank = StickerBank(user_dir=empty, builtin_dir=config.BUILTIN_GIFS_DIR)
        rep.check(len(bank.user_stickers) == 0 and len(bank.builtin_stickers) > 0, "用户目录为空时应使用内置 GIF 兜底")
        for tag in ("idle", "walk", "sleep", "happy", "curious", "shy", "dizzy"):
            s = bank.pick(tag, rng)
            rep.check(s is not None and s.source == "builtin" and tag in s.tags, f"内置库缺少 {tag} 类表情")
        udir = Path(td) / "表情包"
        udir.mkdir()
        shutil.copy(config.BUILTIN_GIFS_DIR / "开心_爱心.gif", udir / "我的开心表情.gif")
        bank2 = StickerBank(user_dir=udir, builtin_dir=config.BUILTIN_GIFS_DIR)
        rep.check(len(bank2.user_stickers) == 1 and bank2.user_stickers[0].source == "user", "用户目录表情未被扫描到")
        s = bank2.pick("happy", rng)
        rep.check(s is not None and s.source == "user" and "happy" in s.tags, "同标签应优先用用户表情")
        # 通用（无关键词）用户表情可被任意状态抽到
        shutil.copy(config.BUILTIN_GIFS_DIR / "开心_爱心.gif", udir / "普通的图.gif")
        bank3 = StickerBank(user_dir=udir, builtin_dir=config.BUILTIN_GIFS_DIR)
        s_any = bank3.pick("sleep", rng)
        rep.check(s_any is not None and s_any.source == "user" and "any" in s_any.tags, "通用用户表情应可被未匹配状态抽到")
        # 近义标签回退：招手没有专属表情时用开心类；打瞌睡用睡觉类（内置兜底）
        s_wave = bank3.pick("wave", rng)
        rep.check(s_wave is not None and s_wave.source == "user" and "happy" in s_wave.tags,
                  f"招手应回退到开心类关键词表情: {s_wave.path.name if s_wave else None}")
        s_doze = bank2.pick("doze", rng)
        rep.check(s_doze is not None and "sleep" in s_doze.tags,
                  f"打瞌睡应回退到睡觉类关键词表情: {s_doze.path.name if s_doze else None}")
        s_stretch = bank2.pick("stretch", rng)
        rep.check(s_stretch is not None and "idle" in s_stretch.tags,
                  f"伸懒腰应回退到日常类关键词表情: {s_stretch.path.name if s_stretch else None}")
        # 新增文件自动扫描
        shutil.copy(config.BUILTIN_GIFS_DIR / "睡觉_晚安.gif", udir / "晚安.gif")
        changed = bank2.rescan(force=False, now=time.monotonic() + 100)
        rep.check(changed and len(bank2.user_stickers) == 3, "新增 GIF 后应自动重新扫描")


def test_sticker_trigger(rep: Report):
    rep.section("表情包触发（互动立即弹 / 随机间隔不绕过）")
    from PySide6.QtCore import QPoint, QRect
    from PySide6.QtWidgets import QApplication
    from .sticker import StickerBank, StickerController

    app = QApplication.instance() or QApplication([])

    class FakeBubble:
        tail_mode = 0

        def __init__(self):
            self.shown = False

        def load(self, path, max_px, tail_mode=0):
            self.tail_mode = tail_mode

        def show(self):
            self.shown = True

        def hide(self):
            self.shown = False

        def pause(self):
            pass

        def pos(self):
            return QPoint(0, 0)

        def move(self, *a):
            pass

        def width(self):
            return 120

        def height(self):
            return 120

        def tail_center_y(self):
            return 10

    rect = QRect(0, 0, 1920, 1080)
    with tempfile.TemporaryDirectory() as td:
        # 1) 互动触发：trigger 后延迟很短就弹出当前状态的表情
        bubble = FakeBubble()
        bank = StickerBank(user_dir=Path(td) / "empty", builtin_dir=config.BUILTIN_GIFS_DIR)
        ctl = StickerController(bank, random.Random(3), bubble)
        ctl.update(0.1, "idle", "IDLE:idle", 900, 300, rect)
        rep.check(not ctl.visible, "未触发时不应立即弹表情")
        ctl.trigger("happy", delay=0.3)
        ctl.update(0.02, "happy", "ACTION:happy", 900, 300, rect)   # 状态切换不应覆盖互动触发
        rep.check(ctl._pending is not None and ctl._pending <= 0.3,
                  f"互动触发的等待时间被状态切换覆盖: {ctl._pending}")
        ctl.update(0.35, "happy", "ACTION:happy", 900, 300, rect)
        rep.check(ctl.visible and ctl.total_pops == 1 and bubble.shown, "互动触发后应按当前状态弹出表情")
        rep.check(ctl._last_path is not None and ctl._last_path.exists(), "应记录弹出的表情文件")

        # 2) 自动状态切换不绕过 30~60s 随机间隔
        ctl2 = StickerController(StickerBank(user_dir=Path(td) / "empty", builtin_dir=config.BUILTIN_GIFS_DIR),
                                 random.Random(4), FakeBubble())
        ctl2.next_timer = 30.0
        ctl2.update(0.1, "happy", "ACTION:happy", 900, 300, rect)
        rep.check(not ctl2.visible and ctl2._pending is not None and ctl2._pending > 29.0,
                  f"自动状态切换不应立即弹表情: visible={ctl2.visible}, pending={ctl2._pending}")


def test_ai_chat(rep: Report):
    rep.section("AI 对话（流式请求 / 知识库记忆）")
    import json
    import threading
    import time
    from datetime import datetime
    from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
    from PySide6.QtWidgets import QApplication
    from . import ai_chat, ai_memory, knowledge, menu_window

    app = QApplication.instance() or QApplication([])

    rep.check(ai_chat.normalize_endpoint("https://api.deepseek.com") == "https://api.deepseek.com/v1/chat/completions",
              "默认 Base URL 应补全为 /v1/chat/completions")
    rep.check(ai_chat.normalize_endpoint("https://api.deepseek.com/v1/") == "https://api.deepseek.com/v1/chat/completions",
              "带 /v1 的 Base URL 规范化异常")
    rep.check(ai_chat.normalize_endpoint("http://x/chat/completions") == "http://x/chat/completions",
              "已含 /chat/completions 时不应重复拼接")
    payload = ai_chat.build_payload("deepseek-chat", [{"role": "user", "content": "你好"},
                                                      {"role": "assistant", "content": "你好呀"}],
                                    ai_chat.DEFAULT_SYSTEM, "记忆内容")
    rep.check(payload["stream"] is True and payload["messages"][0]["role"] == "system"
              and "记忆内容" in payload["messages"][0]["content"] and payload["messages"][1]["content"] == "你好",
              f"请求体组装异常: {payload}")
    pieces = list(ai_chat.iter_sse_text([
        b'data: {"choices":[{"delta":{"content":"\\u4f60"}}]}', b"", b": keep-alive",
        b'data: {"choices":[{"delta":{"content":"\\u597d"}}]}', b"data: [DONE]",
        b'data: {"choices":[{"delta":{"content":"after"}}]}',
    ]))
    rep.check(pieces == ["你", "好"], f"SSE 解析异常: {pieces}")
    rep.check("401" in ai_chat.explain_error(401, '{"error":{"message":"bad key"}}')
              and "bad key" in ai_chat.explain_error(401, '{"error":{"message":"bad key"}}'), "401 错误提示异常")

    # 本地假模型服务：流式 SSE + 401
    received_req = []

    class Handler(BaseHTTPRequestHandler):
        def log_message(self, *args):
            pass

        def do_POST(self):
            n = int(self.headers.get("Content-Length", "0") or 0)
            body = json.loads(self.rfile.read(n) or b"{}")
            received_req.append(body)
            if self.headers.get("Authorization") == "Bearer bad":
                data = b'{"error":{"message":"invalid api key"}}'
                self.send_response(401)
                self.send_header("Content-Type", "application/json")
                self.send_header("Content-Length", str(len(data)))
                self.end_headers()
                self.wfile.write(data)
                return
            self.send_response(200)
            self.send_header("Content-Type", "text/event-stream")
            self.end_headers()
            for piece in ("你好", "，", "主人"):
                chunk = {"choices": [{"delta": {"content": piece}}]}
                self.wfile.write(("data: " + json.dumps(chunk) + "\n\n").encode("utf-8"))
                self.wfile.flush()
                time.sleep(0.01)
            self.wfile.write(b"data: [DONE]\n\n")
            self.wfile.flush()

    fake = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
    threading.Thread(target=fake.serve_forever, daemon=True).start()
    base = f"http://127.0.0.1:{fake.server_address[1]}"
    try:
        deltas = []
        text = ai_chat.stream_chat("good", base, "mock-model", [{"role": "user", "content": "hi"}],
                                   on_delta=deltas.append)
        rep.check(text == "你好，主人" and "".join(deltas) == text, f"流式对话结果异常: {text} / {deltas}")
        rep.check(bool(received_req) and received_req[0]["model"] == "mock-model"
                  and received_req[0]["messages"][0]["role"] == "system", "请求参数未正确发送到模型服务")
        try:
            ai_chat.stream_chat("bad", base, "mock-model", [{"role": "user", "content": "hi"}])
            rep.check(False, "401 应抛出异常")
        except RuntimeError as exc:
            rep.check("401" in str(exc) and "invalid api key" in str(exc), f"401 错误信息异常: {exc}")
    finally:
        fake.shutdown()
        fake.server_close()

    # 知识库记忆：首次初始化创建 md，退出前整理写入
    with tempfile.TemporaryDirectory() as td:
        kd = Path(td) / "知识库"
        rep.check(ai_memory.memory_context(kd=kd).startswith("# AI 对话记忆"), "首次初始化应创建记忆 md")
        saved = ai_memory.save_session([("如何定义变量？", "用 = 赋值。"), ("", "")], kd=kd,
                                       stamp=datetime(2026, 12, 30, 10, 0))
        rep.check(saved and (kd / ai_memory.MEMORY_FILE).exists(), "进程结束前应写入知识库记忆 md")
        text = (kd / ai_memory.MEMORY_FILE).read_text(encoding="utf-8")
        rep.check("## 2026-12-30 10:00 对话" in text and "如何定义变量？" in text and "用 = 赋值。" in text,
                  "记忆 md 内容格式异常")
        rep.check("（空）" not in text, "空问答不应写入记忆")
        rep.check(ai_memory.save_session([], kd=kd) is False, "空对话不应写入记忆")
        ctx = ai_memory.memory_context(max_chars=8, kd=kd)
        rep.check(ctx.startswith("……") and len(ctx) <= 11, "超长记忆应截取最近部分")
        rep.check(ai_memory.MEMORY_FILE in [d["name"] for d in knowledge.list_docs(kd=kd)],
                  "记忆 md 应出现在知识库文档列表中")

    # MenuBridge：空 Key 直接报错，不发起请求
    errors = []

    class FakeCtrl:
        def status_dict(self):
            return {}

        def handle_command(self, cmd):
            pass

    class FakeWin:
        pass

    bridge = menu_window.MenuBridge(FakeCtrl(), FakeWin())
    bridge.chatError.connect(errors.append)
    bridge.chat("", "", "", "[]")
    rep.check(bool(errors) and "API Key" in errors[0], f"空 API Key 应提示错误: {errors}")
    bridge.on_panel_hidden()   # 无对话时不应报错


def test_menu_bridge(rep: Report):
    rep.section("知识库与内置菜单面板")
    import json
    from PySide6.QtWidgets import QApplication
    from . import knowledge, menu_window

    app = QApplication.instance() or QApplication([])

    rep.check(knowledge.normalize_interval([30, 60]) == (30.0, 60.0), "合法间隔应通过校验")
    rep.check(knowledge.normalize_interval(["5", 3]) == (5.0, 5.0), "下限大于上限时应收敛为相等")
    rep.check(knowledge.normalize_interval([0, 9999]) == (1.0, 600.0), "间隔应夹紧到 1~600 秒")
    rep.check(knowledge.normalize_interval("abc") is None and knowledge.normalize_interval([1]) is None,
              "非法间隔应返回 None")

    with tempfile.TemporaryDirectory() as td:
        kd = Path(td) / "知识库"
        rd = Path(td) / "runtime"
        knowledge.save_settings({"STICKER_INTERVAL": [20, 40]}, rd=rd)
        rep.check(knowledge.load_settings(rd=rd).get("STICKER_INTERVAL") == [20, 40], "设置文件读写异常")

        d1 = knowledge.import_doc("Python如何定义.md", "# 标题\n内容A", kd=kd)
        d2 = knowledge.import_doc("Python如何定义.md", "# 标题\n内容B", kd=kd)
        rep.check(bool(d1) and d1["name"] == "Python如何定义.md", f"首次导入文件名异常: {d1}")
        rep.check(bool(d2) and d2["name"] == "Python如何定义_1.md", f"重名应自动加序号: {d2}")
        rep.check(knowledge.import_doc("notes.txt", "x", kd=kd) is None, "非 md 文件应拒绝导入")
        evil = knowledge.import_doc("../逃逸.md", "safe", kd=kd)
        rep.check(bool(evil) and evil["name"] == "逃逸.md" and (kd / "逃逸.md").exists()
                  and not (Path(td) / "逃逸.md").exists(), "导入名应去除路径，不能写到知识库外")
        docs = knowledge.list_docs(kd=kd)
        rep.check(len(docs) == 3 and {d["name"] for d in docs} == {"Python如何定义.md", "Python如何定义_1.md", "逃逸.md"},
                  f"知识库列表异常: {docs}")
        got = knowledge.read_doc("Python如何定义_1.md", kd=kd)
        rep.check(bool(got) and got["content"] == "# 标题\n内容B", f"读取内容异常: {got}")
        rep.check(knowledge.read_doc("../逃逸.md", kd=kd) is not None, "读取应同样按纯文件名处理")
        rep.check(knowledge.remove_doc("逃逸.md", kd=kd) and knowledge.remove_doc("逃逸.md", kd=kd) is False,
                  "删除应成功且重复删除返回 False")
        rep.check(len(knowledge.list_docs(kd=kd)) == 2, "删除后列表数量异常")

        # MenuBridge 槽函数：用假 controller / 假窗口验证桥接数据
        calls = []

        class FakeCtrl:
            def status_dict(self):
                return {"state": "IDLE", "actions": [{"id": "happy", "name": "开心"}]}

            def handle_command(self, cmd):
                calls.append(cmd)

        class FakeWin:
            def __init__(self):
                self.hidden = 0
                self.size = None

            def hide(self):
                self.hidden += 1

            def apply_size(self, w, h):
                self.size = (w, h)

            def raise_(self):
                pass

            def activateWindow(self):
                pass

        fw = FakeWin()
        bridge = menu_window.MenuBridge(FakeCtrl(), fw)
        st = json.loads(bridge.getStatus())
        rep.check(bool(st.get("ok")) and st.get("state") == "IDLE" and st["actions"][0]["name"] == "开心",
                  f"getStatus 返回异常: {st}")
        bridge.sendCmd(json.dumps({"cmd": "action", "id": "happy"}))
        bridge.sendCmd("不是 json")
        rep.check(calls == [{"cmd": "action", "id": "happy"}], f"sendCmd 转交异常: {calls}")
        bridge.resizePanel(380, 720)
        bridge.hidePanel()
        rep.check(fw.size == (380, 720) and fw.hidden == 1, "面板窗口控制槽函数异常")


def test_render_offscreen(rep: Report):
    rep.section("离屏渲染与命中检测")
    from PySide6.QtGui import QGuiApplication, QImage, QPainter
    from . import renderer
    from .character import Visual
    app = QGuiApplication.instance() or QGuiApplication([])
    store = renderer.FrameStore()
    store.preload()
    rep.check(len(store.clips) == len(bake.load_meta()["clips"]), "帧缓存片段加载不全")
    img = QImage(config.WIN_W, config.WIN_H, QImage.Format.Format_ARGB32_Premultiplied)
    img.fill(0)
    p = QPainter(img)
    p.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform, True)
    try:
        for clip in ("front/idle", "front/sleep", "front/drag", "front/happy", "front/wave", "front/curious",
                     "front/stretch", "front/doze", "front/wag", "front/dizzy", "front/turn", "side/walk",
                     "side/turn", "back/idle", "back/shy", "back/turn"):
            view = clip.split("/")[0]
            renderer.draw_visual(p, store, Visual(view=view, clip=clip, frame=0), config.ANCHOR_LOCAL)
            renderer.draw_visual(p, store, Visual(view=view, clip=clip, frame=0, mirror=True, sx=0.5, sy=0.9), config.ANCHOR_LOCAL)
        for u in (0.0, 0.1, 0.25, 0.5, 0.6, 0.9, 1.0):
            renderer.draw_visual(p, store, Visual(kind="turn", turn={
                "from_view": "front", "to_view": "side", "from_mirror": False, "to_mirror": False,
                "u": u, "behind": 1}), config.ANCHOR_LOCAL)
        rep.check(True, "")
    except Exception as exc:
        rep.check(False, f"绘制异常: {exc}")
    p.end()
    vis = Visual(view="front", clip="front/idle", frame=0)
    ax, ay = config.ANCHOR_LOCAL
    body_pt = (ax, ay - 250.0 * config.DISPLAY_SCALE)     # 1x 画布身体中部，随显示缩放换算
    hit_center = renderer.visual_hit(store, vis, body_pt, config.ANCHOR_LOCAL)
    miss_corner = renderer.visual_hit(store, vis, (3, 3), config.ANCHOR_LOCAL)
    rep.check(hit_center is True and miss_corner is False, f"命中检测异常: center={hit_center}, corner={miss_corner}")
    mask = store.alpha_mask("front/idle", 0)
    rep.check(int(mask.sum()) > 10000, "正视 idle 帧 alpha 掩码异常")
    tv = Visual(kind="turn", turn={"from_view": "front", "to_view": "side", "from_mirror": False,
                                   "to_mirror": True, "u": 0.3, "behind": -1})
    rep.check(isinstance(renderer.visual_hit(store, tv, body_pt, config.ANCHOR_LOCAL), bool), "转身命中检测返回类型异常")


def run() -> int:
    print("=" * 60)
    print("鲸鱼女仆桌宠 · 无窗口自检")
    print("=" * 60)
    rep = Report()
    t0 = time.time()
    for fn in (test_rigs, test_bake, test_actions, test_turn_curve, test_state_machine,
               test_effects, test_stickers, test_sticker_trigger, test_ai_chat, test_menu_bridge,
               test_render_offscreen):
        try:
            fn(rep)
        except Exception as exc:
            import traceback
            traceback.print_exc()
            rep.check(False, f"{fn.__name__} 异常: {exc}")
    print("-" * 60)
    if rep.fails:
        print(f"self-test: FAIL（通过 {rep.passes}，失败 {len(rep.fails)}，用时 {time.time() - t0:.1f}s）")
        for f in rep.fails:
            print("  -", f)
        return 1
    print(f"self-test: PASS（{rep.passes} 项全部通过，用时 {time.time() - t0:.1f}s）")
    return 0


if __name__ == "__main__":
    sys.exit(run())
