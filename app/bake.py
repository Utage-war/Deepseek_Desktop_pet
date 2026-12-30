# -*- coding: utf-8 -*-
"""离线预渲染帧缓存：把三视图运行时需要的所有姿态帧渲染成透明 PNG 序列。

用法：
    python -m app.bake            # 缓存缺失或版本不匹配时烘焙；否则跳过
    python -m app.bake --force    # 强制重新烘焙（含内置 GIF / 托盘图标）
运行时只读取 app/assets/frames/ 下的 PNG，绝不逐帧调用 rig.render()。
"""
import argparse
import hashlib
import json
import math
import shutil
import sys
import time
from pathlib import Path

from . import anim, config

FRAME_EXTS = ".png"


# ================================================================== 版本
def bake_version() -> str:
    """由姿态函数/动作帧配置/关键参数推导的缓存版本；影响帧内容的变化会自动失效。"""
    from . import actions

    h = hashlib.md5()
    h.update((Path(__file__).with_name("anim.py")).read_bytes())
    h.update((Path(__file__).with_name("rigs.py")).read_bytes())
    clip_cfg = [(a.id, a.duration, a.view, a.clip, a.fps, a.loop, a.next_id) for a in actions.ACTIONS]
    h.update(repr(clip_cfg).encode())
    # 循环/动作片段的帧数、时长也参与版本，改帧率后缓存自动失效
    h.update(repr([(s["view"], s["name"], s["frames"], s["loop"], round(s["duration"], 4)) for s in clip_specs()]).encode())
    # 只哈希会影响帧像素内容的参数（DISPLAY_SCALE / TURN_* 是运行时显示参数，不需要重新烘焙）
    h.update(repr((config.WALK_LEAN_DEG, config.BACK_SCALE, config.BACK_FOOT_DY)).encode())
    return h.hexdigest()[:12]


# ================================================================== 片段定义
def _static(t, d):
    return {}


def clip_specs():
    """返回需要烘焙的片段列表。"""
    from . import actions

    specs = []

    def add_loop(view, name, pose_fn, frames, duration):
        specs.append({"view": view, "name": name, "pose_fn": pose_fn, "frames": int(frames),
                      "fps": frames / duration, "duration": duration, "loop": True})

    def add_seq(view, name, pose_fn, fps, duration):
        n = int(round(duration * fps)) + 1
        specs.append({"view": view, "name": name, "pose_fn": pose_fn, "frames": n,
                      "fps": float(fps), "duration": duration, "loop": False})

    def add_static(view, name):
        specs.append({"view": view, "name": name, "pose_fn": _static, "frames": 1,
                      "fps": 1.0, "duration": 0.0, "loop": False})

    # 正视：循环片段（帧数 = 时长 × 目标帧率）
    add_loop("front", "idle", lambda t, d: anim.front_idle_pose(t / d), 48, 2.4)   # 20fps
    add_loop("front", "sleep", lambda t, d: anim.front_sleep_pose(t / d), 48, 4.0)  # 12fps
    add_loop("front", "drag", lambda t, d: anim.front_drag_pose(t / d), 24, 1.2)    # 20fps
    # 正视：动作片段（15fps；打瞌睡 10fps）
    for aid in ("stretch", "happy", "wave", "curious", "wag", "dizzy"):
        spec = actions.get_action(aid)
        fn = actions.ACTION_POSE_FNS[aid]
        add_seq("front", aid, (lambda t, d, fn=fn: fn(t, d)), spec.fps, spec.duration)
    doze_spec = actions.get_action("doze")
    add_seq("front", "doze", anim.front_doze_pose, doze_spec.fps, doze_spec.duration)
    add_static("front", "turn")

    # 侧视
    add_loop("side", "walk", lambda t, d: anim.side_walk_pose(t / d), 27, config.WALK_CYCLE)   # 30fps
    add_loop("side", "idle", lambda t, d: anim.side_idle_pose(t / d), 36, 2.4)                 # 15fps
    add_static("side", "turn")

    # 后视（归一化尺度）
    add_loop("back", "idle", lambda t, d: anim.back_idle_pose(t / d), 24, 2.4)                 # 10fps
    add_loop("back", "shy", lambda t, d: anim.back_shy_pose(t / d), 32, anim.SHY_BACK_END - anim.SHY_TURN_IN)
    add_static("back", "turn")

    return specs


# ================================================================== 缓存校验 / 读取
def load_meta(frames_dir: Path = None) -> dict:
    frames_dir = Path(frames_dir or config.FRAMES_DIR)
    with open(frames_dir / "meta.json", "r", encoding="utf-8") as f:
        return json.load(f)


def _frames_complete(meta: dict, frames_dir: Path) -> bool:
    for key, info in meta.get("clips", {}).items():
        view, name = key.split("/", 1)
        for i in range(info["frames"]):
            if not (frames_dir / view / name / f"{i:03d}{FRAME_EXTS}").exists():
                return False
    return True


def is_cache_valid(frames_dir: Path = None) -> bool:
    frames_dir = Path(frames_dir or config.FRAMES_DIR)
    meta_path = frames_dir / "meta.json"
    if not meta_path.exists():
        return False
    try:
        meta = load_meta(frames_dir)
    except Exception:
        return False
    return meta.get("version") == bake_version() and _frames_complete(meta, frames_dir)


# ================================================================== 烘焙主流程
def bake(force: bool = False, frames_dir: Path = None) -> dict:
    frames_dir = Path(frames_dir or config.FRAMES_DIR)
    version = bake_version()
    if not force and is_cache_valid(frames_dir):
        print(f"[bake] 帧缓存已是最新（版本 {version}），跳过烘焙。")
        _ensure_extras(force=False)
        return load_meta(frames_dir)

    from PIL import Image
    from . import rigs as rigs_mod

    t_all = time.time()
    if frames_dir.exists():
        shutil.rmtree(frames_dir)
    frames_dir.mkdir(parents=True, exist_ok=True)

    rigs = rigs_mod.Rigs()
    meta = {"version": version, "views": rigs_mod.view_meta(), "clips": {}}
    specs = clip_specs()
    total_frames = sum(s["frames"] for s in specs)
    done = 0
    print(f"[bake] 开始烘焙 {len(specs)} 个片段 / {total_frames} 帧（版本 {version}）…", flush=True)

    for spec in specs:
        view, name = spec["view"], spec["name"]
        out_dir = frames_dir / view / name
        out_dir.mkdir(parents=True, exist_ok=True)
        n = spec["frames"]
        t0 = time.time()
        for i in range(n):
            t = i / spec["fps"]
            if t > spec["duration"]:
                t = spec["duration"]
            pose = spec["pose_fn"](t, spec["duration"]) if spec["duration"] > 0 else {}
            rgba = rigs.render_view(view, pose)
            Image.fromarray(rgba, "RGBA").save(out_dir / f"{i:03d}{FRAME_EXTS}")
            done += 1
        meta["clips"][f"{view}/{name}"] = {
            "view": view, "frames": n, "fps": round(float(spec["fps"]), 4),
            "duration": round(float(spec["duration"]), 4), "loop": bool(spec["loop"]),
        }
        print(f"[bake] {view}/{name}: {n} 帧 ({time.time() - t0:.1f}s)  [{done}/{total_frames}]", flush=True)

    with open(frames_dir / "meta.json", "w", encoding="utf-8") as f:
        json.dump(meta, f, ensure_ascii=False, indent=2)

    _ensure_extras(force=True)
    print(f"[bake] 完成，共 {total_frames} 帧，用时 {time.time() - t_all:.1f}s", flush=True)
    return meta


# ================================================================== 托盘图标 / 内置 GIF
def _ensure_extras(force: bool = False) -> None:
    config.ASSETS_DIR.mkdir(parents=True, exist_ok=True)
    if force or not config.TRAY_ICON_PATH.exists():
        try:
            make_tray_icon()
            print(f"[bake] 托盘图标: {config.TRAY_ICON_PATH}")
        except Exception as exc:  # 图标失败不影响帧缓存
            print(f"[bake] 托盘图标生成失败: {exc}", file=sys.stderr)
    config.BUILTIN_GIFS_DIR.mkdir(parents=True, exist_ok=True)
    if force or not any(config.BUILTIN_GIFS_DIR.glob("*.gif")):
        try:
            make_builtin_gifs(force=force)
            print(f"[bake] 内置 GIF 表情: {config.BUILTIN_GIFS_DIR}")
        except Exception as exc:
            print(f"[bake] 内置 GIF 生成失败: {exc}", file=sys.stderr)


def make_tray_icon() -> None:
    """从正视图 idle 首帧裁剪头部生成 64x64 透明底托盘图标。"""
    from PIL import Image
    import numpy as np

    src = config.FRAMES_DIR / "front" / "idle" / "000.png"
    if not src.exists():
        return
    im = Image.open(src).convert("RGBA")
    arr = np.asarray(im)
    alpha = arr[..., 3]
    top = alpha[:380, :]
    ys, xs = np.where(top > 24)
    if len(xs) == 0:
        box = (60, 0, 460, 400)
    else:
        x0, x1, y0, y1 = xs.min(), xs.max(), ys.min(), ys.max()
        cx, cy = (x0 + x1) / 2.0, (y0 + y1) / 2.0
        half = max(x1 - x0, y1 - y0) / 2.0 * 1.08
        box = (int(cx - half), int(cy - half), int(cx + half), int(cy + half))
    x0, y0, x1, y1 = box
    crop = Image.new("RGBA", (x1 - x0, y1 - y0), (0, 0, 0, 0))
    crop.paste(im.crop((max(0, x0), max(0, y0), min(im.width, x1), min(im.height, y1))),
               (max(0, -x0), max(0, -y0)))
    icon = crop.resize((64, 64), Image.Resampling.LANCZOS)
    icon.save(config.TRAY_ICON_PATH)


def _gif_font(size):
    from PIL import ImageFont
    for name in ("C:/Windows/Fonts/msyhbd.ttc", "C:/Windows/Fonts/msyh.ttc", "C:/Windows/Fonts/simhei.ttf"):
        try:
            return ImageFont.truetype(name, size)
        except Exception:
            continue
    return ImageFont.load_default()


def _star_pts(cx, cy, r, rot=0.0, inner=0.45):
    pts = []
    for i in range(10):
        ang = -math.pi / 2 + rot + i * math.pi / 5
        rr = r if i % 2 == 0 else r * inner
        pts.append((cx + rr * math.cos(ang), cy + rr * math.sin(ang)))
    return pts


def _draw_heart(d, cx, cy, s, fill):
    r = s * 0.30
    d.ellipse([cx - s * 0.48, cy - s * 0.42, cx - s * 0.48 + 2 * r, cy - s * 0.42 + 2 * r], fill=fill)
    d.ellipse([cx + s * 0.48 - 2 * r, cy - s * 0.42, cx + s * 0.48, cy - s * 0.42 + 2 * r], fill=fill)
    d.polygon([(cx - s * 0.47, cy - s * 0.02), (cx + s * 0.47, cy - s * 0.02), (cx, cy + s * 0.52)], fill=fill)


def _text_center(d, cx, cy, text, font, fill):
    bb = d.textbbox((0, 0), text, font=font)
    d.text((cx - (bb[0] + bb[2]) / 2.0, cy - (bb[1] + bb[3]) / 2.0), text, font=font, fill=fill)


def _frame_card(bg):
    from PIL import Image, ImageDraw
    img = Image.new("RGB", (120, 120), bg)
    d = ImageDraw.Draw(img)
    d.rounded_rectangle([3, 3, 116, 116], radius=26, fill=bg, outline=(255, 255, 255), width=4)
    return img, d


def _builtin_frame(name: str, i: int, n: int):
    """生成某个内置表情包的第 i/n 帧（120x120 RGB）。"""
    from PIL import Image, ImageDraw
    w = 2.0 * math.pi * i / n
    s = math.sin(w)
    if name == "开心_爱心":
        img, d = _frame_card((255, 226, 237))
        _draw_heart(d, 60, 66 + 2 * s, 56 + 6 * s, (255, 112, 160))
        _draw_heart(d, 30, 36 - 6 * s, 18, (255, 150, 185))
        _draw_heart(d, 92, 42 + 6 * s, 15, (255, 150, 185))
        _draw_heart(d, 92, 92 - 4 * s, 12, (255, 176, 204))
    elif name == "好奇_问号":
        img, d = _frame_card((224, 240, 255))
        wob = 6.0 * math.sin(w)
        _text_center(d, 56 + wob, 60, "?", _gif_font(66), (110, 140, 245))
        _text_center(d, 20, 30 + 3 * s, "?", _gif_font(20), (160, 185, 250))
        _text_center(d, 98 - wob * 0.6, 88, "?", _gif_font(24), (150, 175, 250))
        d.ellipse([24, 92, 32, 100], fill=(170, 205, 255))
        d.ellipse([16, 78, 22, 84], fill=(195, 220, 255))
        d.polygon(_star_pts(98, 26, 8 + 2 * s), fill=(255, 214, 92))
    elif name == "开心_加油":
        img, d = _frame_card((255, 246, 212))
        bounce = abs(math.sin(w)) * 6
        _text_center(d, 60, 62 - bounce, "加油!", _gif_font(34), (255, 140, 60))
        d.polygon(_star_pts(24, 30, 10 + 2 * s), fill=(255, 200, 70))
        d.polygon(_star_pts(98, 92, 9 - 2 * s), fill=(255, 200, 70))
        _draw_heart(d, 96, 32, 16, (255, 130, 170))
    elif name == "睡觉_晚安":
        img, d = _frame_card((214, 226, 250))
        moon = Image.new("RGBA", (60, 60), (0, 0, 0, 0))
        md = ImageDraw.Draw(moon)
        md.ellipse([4, 4, 54, 54], fill=(255, 232, 140, 255))
        md.ellipse([18, 0, 62, 44], fill=(214, 226, 250, 255))
        img.paste(moon, (22, 14), moon)
        _text_center(d, 62, 90, "晚安", _gif_font(28), (80, 105, 190))
        _text_center(d, 92 + 4 * s, 26 - 6 * s, "Z", _gif_font(18), (120, 165, 240))
        _text_center(d, 102 - 3 * s, 44 - 8 * s, "z", _gif_font(13), (150, 190, 245))
    elif name == "害羞_摸摸头":
        img, d = _frame_card((243, 228, 250))
        _text_center(d, 60, 68, "摸摸头~", _gif_font(25), (170, 100, 210))
        _draw_heart(d, 60, 32 - 3 * s, 22 + 3 * s, (255, 130, 180))
        d.ellipse([20 + 3 * s, 92, 34 + 3 * s, 106], fill=(240, 160, 210))
        d.ellipse([86 - 3 * s, 92, 100 - 3 * s, 106], fill=(240, 160, 210))
    elif name == "懵逼_疑问":
        img, d = _frame_card((224, 245, 236))
        _text_center(d, 56, 66, "诶?", _gif_font(34), (70, 165, 140))
        d.polygon(_star_pts(60 + 34 * math.cos(w), 34 + 7 * math.sin(w), 8), fill=(255, 205, 80))
        d.polygon(_star_pts(60 + 34 * math.cos(w + math.pi), 34 + 7 * math.sin(w + math.pi), 8), fill=(255, 205, 80))
        drop = Image.new("RGBA", (120, 120), (0, 0, 0, 0))
        dd = ImageDraw.Draw(drop)
        y = 28 + (i % 6) * 1.5
        dd.ellipse([94, y, 104, y + 11], fill=(130, 200, 255, 255))
        dd.polygon([(99, y - 7), (95, y + 3), (103, y + 3)], fill=(130, 200, 255, 255))
        img.paste(drop, (0, 0), drop)
    elif name == "日常_摸鱼":
        img, d = _frame_card((230, 242, 250))
        _text_center(d, 60, 62, "摸鱼中…", _gif_font(24), (70, 130, 190))
        for k in range(3):
            bx = 26 + k * 26 + 5 * math.sin(w + k)
            by = 96 - 4 * ((i + k * 3) % n) / n * 2.5
            rr = 4 + k * 2
            d.ellipse([bx - rr, by - rr, bx + rr, by + rr], outline=(120, 180, 230), width=2)
    elif name == "散步_出发":
        img, d = _frame_card((232, 247, 224))
        _text_center(d, 60, 54, "散步~", _gif_font(28), (90, 165, 90))
        for k in range(4):
            px = 20 + ((k * 22 + i * 3) % 84)
            py = 90 - 2 * (k % 2) * 5
            d.ellipse([px, py, px + 8, py + 6], fill=(120, 185, 120))
            d.ellipse([px - 2, py - 5, px + 2, py - 1], fill=(120, 185, 120))
            d.ellipse([px + 6, py - 5, px + 10, py - 1], fill=(120, 185, 120))
    else:
        img, d = _frame_card((240, 240, 240))
        _text_center(d, 60, 60, "♪", _gif_font(48), (150, 130, 230))
    return img


BUILTIN_GIF_NAMES = ("开心_爱心", "好奇_问号", "开心_加油", "睡觉_晚安", "害羞_摸摸头",
                     "懵逼_疑问", "日常_摸鱼", "散步_出发")


def make_builtin_gifs(force: bool = False) -> None:
    """生成内置备用 GIF 表情包（app/assets/gifs/）。用户目录 表情包/ 非空时优先用用户的。"""
    from PIL import Image
    config.BUILTIN_GIFS_DIR.mkdir(parents=True, exist_ok=True)
    # 清理已改名/废弃的旧内置 GIF
    for old in config.BUILTIN_GIFS_DIR.glob("*.gif"):
        if old.stem not in BUILTIN_GIF_NAMES:
            try:
                old.unlink()
            except OSError:
                pass
    n = 12
    for name in BUILTIN_GIF_NAMES:
        path = config.BUILTIN_GIFS_DIR / f"{name}.gif"
        if path.exists() and not force:
            continue
        frames = [_builtin_frame(name, i, n) for i in range(n)]
        pal_frames = [f.quantize(colors=64, dither=Image.Dither.NONE) for f in frames]
        pal_frames[0].save(path, save_all=True, append_images=pal_frames[1:], duration=80, loop=0, disposal=2)


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description="鲸鱼女仆桌宠：离线预渲染帧缓存")
    parser.add_argument("--force", action="store_true", help="强制重新烘焙全部帧、托盘图标与内置 GIF")
    args = parser.parse_args(argv)
    bake(force=args.force)
    return 0


if __name__ == "__main__":
    sys.exit(main())
