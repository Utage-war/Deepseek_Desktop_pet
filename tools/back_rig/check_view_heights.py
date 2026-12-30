# -*- coding: utf-8 -*-
"""核对正视图与后视图骨架的渲染高度 / 锚点，并输出对比图。

运行：python tools/back_rig/check_view_heights.py
输出：dragonbones/back/预览_正背面高度对比.png
"""
import os
import sys
import importlib.util
import numpy as np
from PIL import Image, ImageDraw, ImageFont

ROOT = r"E:\projects\whale-pet2"
FRONT_DIR = os.path.join(ROOT, "dragonbones", "front")
BACK_RIG = os.path.join(ROOT, "dragonbones", "back", "whale_back_rig.json")
OUT = os.path.join(ROOT, "dragonbones", "back", "预览_正背面高度对比.png")

sys.path.insert(0, os.path.join(ROOT, "dragonbones", "back"))


def load_mod(name, path):
    spec = importlib.util.spec_from_file_location(name, path)
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    return m


def alpha_bbox(rgba, thr=16):
    a = np.asarray(rgba)[..., 3]
    ys, xs = np.nonzero(a > thr)
    return int(xs.min()), int(ys.min()), int(xs.max()), int(ys.max())


def font(size, bold=False):
    cands = [r"C:\Windows\Fonts\msyhbd.ttc" if bold else r"C:\Windows\Fonts\msyh.ttc",
             r"C:\Windows\Fonts\simhei.ttf", r"C:\Windows\Fonts\arial.ttf"]
    for p in cands:
        if os.path.exists(p):
            try:
                return ImageFont.truetype(p, size)
            except Exception:
                pass
    return ImageFont.load_default()


def main():
    fr_mod = load_mod("front_rig_check", os.path.join(FRONT_DIR, "rig_check.py"))
    from rig_runtime import BackRig

    front = fr_mod.WhaleFrontRig(FRONT_DIR)
    back = BackRig(BACK_RIG)

    # ---------- 量测（统一换算到原图 1x 像素） ----------
    f_np = np.clip(front.render(bg=None), 0, 255).astype(np.uint8)
    f_np = f_np[..., [2, 1, 0, 3]]                    # cv2 读入为 BGRA -> PIL 需要 RGBA
    f_img = Image.fromarray(np.ascontiguousarray(f_np), "RGBA")  # 原图像素，anchor=(257,600)
    fx0, fy0, fx1, fy1 = alpha_bbox(f_img)
    f_w, f_h = fx1 - fx0 + 1, fy1 - fy0 + 1
    f_anchor = (257.0, 600.0)
    f_top_rel = fy0 - f_anchor[1]
    f_bot_rel = fy1 - f_anchor[1]

    b_native = back.render()                            # rig 原生 2x，anchor=(479,1234)
    bx0, by0, bx1, by1 = alpha_bbox(b_native)
    b_anchor = tuple(float(v) for v in back.data["anchor"])
    b_w_rig, b_h_rig = bx1 - bx0 + 1, by1 - by0 + 1
    b_w, b_h = b_w_rig / 2.0, b_h_rig / 2.0             # 原图 1x 尺度
    b_top_rel = (by0 - b_anchor[1]) / 2.0
    b_bot_rel = (by1 - b_anchor[1]) / 2.0

    # 归一化：后视总高对齐正视 600px，再按脚底（视觉下沿）齐平
    s_norm = f_h / b_h_rig                             # rig 原生 2x -> 输出像素（=0.493421）
    scale_h = s_norm / 0.5                             # 相对原图 1x 的额外缩放（=0.986842）
    shift_y = f_bot_rel - b_bot_rel * scale_h          # 后视锚点需相对正视锚点下移的像素
    target_anchor = (f_anchor[0], f_anchor[1] + shift_y)
    dest = (target_anchor[0] - b_anchor[0] * s_norm, target_anchor[1] - b_anchor[1] * s_norm)

    # 实测归一化叠加后的 bbox（贴到正视 545x620 画布上）
    b_norm_img = back.render(scale=s_norm)             # 509 x 619
    shared = Image.new("RGBA", f_img.size, (0, 0, 0, 0))
    shared.paste(b_norm_img, (int(round(dest[0])), int(round(dest[1]))))
    nx0, ny0, nx1, ny1 = alpha_bbox(shared)
    n_h = ny1 - ny0 + 1

    print("=== 原图像素(1x)换算：正视图 vs 后视图 ===")
    print(f"正视图 rig : 1单位=原图1px | bbox x[{fx0},{fx1}] y[{fy0},{fy1}] | 高 {f_h}px 宽 {f_w}px | "
          f"锚点({f_anchor[0]:.0f},{f_anchor[1]:.0f}) → 顶 {f_top_rel:+.0f}px 底 {f_bot_rel:+.0f}px")
    print(f"后视图 rig : 1单位=原图0.5px(2x) | 原生 y[{by0},{by1}] 高 {b_h_rig}px → 原图1x 高 {b_h:.1f}px 宽 {b_w:.1f}px | "
          f"锚点 orig-eq ({955 + (b_anchor[0] - 26) / 2:.1f},{5 + (b_anchor[1] - 12) / 2:.1f}) → 顶 {b_top_rel:+.1f}px 底 {b_bot_rel:+.1f}px")
    print(f"原生同 scale=1 直接比较: 正视高 {f_h}px vs 后视高 {b_h_rig}px（后视是正视的 {b_h_rig / f_h:.3f} 倍）")
    print(f"后视 ×0.5 回到原图1x: 高 {b_h:.1f}px，比正视高 {b_h - f_h:+.1f}px（{(b_h / f_h - 1) * 100:+.2f}%）")
    print(f"后视 ×0.5 且按 root 锚点对齐: 头顶差 {b_top_rel - f_top_rel:+.1f}px（后视更高），脚底差 {b_bot_rel - f_bot_rel:+.1f}px（后视悬空）")
    print(f"归一化建议: 后视原生渲染 scale={s_norm:.6f}（=0.5×{scale_h:.5f}），锚点相对正视下移 {shift_y:.2f}px")
    print(f"  -> 后视贴到正视 545x620 画布: BackRig.render(scale={s_norm:.6f}) 后 paste 到 ({dest[0]:.2f}, {dest[1]:.2f})")
    print(f"  -> 实测叠加 bbox y[{ny0},{ny1}] 高 {n_h}px（正视为 y[{fy0},{fy1}] 高 {f_h}px）")

    # ---------- 生成对比图 ----------
    W, H = 580, 800
    AX, AY = 285, 700
    BG = (248, 249, 252)
    CARD = (255, 255, 255)

    def make_canvas():
        im = Image.new("RGBA", (W, H), CARD + (255,))
        return im

    def place_rgba(img, anchor_xy, target_xy=None):
        """把渲染图(RGBA, 像素=输出尺度)按 anchor 放到公共面板，返回 RGBA 面板。"""
        tx, ty = target_xy if target_xy is not None else (AX, AY)
        out = Image.new("RGBA", (W, H), (0, 0, 0, 0))
        dx = int(round(tx - anchor_xy[0]))
        dy = int(round(ty - anchor_xy[1]))
        sx = max(-dx, 0); sy = max(-dy, 0)
        dx0 = max(dx, 0); dy0 = max(dy, 0)
        cw = min(img.width - sx, W - dx0)
        ch = min(img.height - sy, H - dy0)
        if cw > 0 and ch > 0:
            out.alpha_composite(img.crop((sx, sy, sx + cw, sy + ch)), (dx0, dy0))
        return out

    f_panel = place_rgba(f_img, f_anchor)
    b_half = back.render(scale=0.5)
    b_half_panel = place_rgba(b_half, (b_anchor[0] * 0.5, b_anchor[1] * 0.5))
    b_norm_panel = place_rgba(b_norm_img, (b_anchor[0] * s_norm, b_anchor[1] * s_norm),
                              target_xy=(AX, AY + shift_y))

    def outline(panel, color, width=3):
        layer = Image.new("RGBA", (W, H), (0, 0, 0, 0))
        d = ImageDraw.Draw(layer)
        # 直接找外轮廓：alpha>16 的边界像素
        a = (np.asarray(panel)[..., 3] > 16)
        # 用形态学梯度求 1px 轮廓再按 width 膨胀
        up = np.zeros_like(a); up[1:] = a[:-1]
        dn = np.zeros_like(a); dn[:-1] = a[1:]
        lf = np.zeros_like(a); lf[:, 1:] = a[:, :-1]
        rt = np.zeros_like(a); rt[:, :-1] = a[:, 1:]
        edge = a & ~(up & dn & lf & rt)
        ys, xs = np.nonzero(edge)
        pix = np.array(layer)
        for dy in range(-width // 2, width // 2 + 1):
            for dx in range(-width // 2, width // 2 + 1):
                yy = np.clip(ys + dy, 0, H - 1); xx = np.clip(xs + dx, 0, W - 1)
                pix[yy, xx, :3] = color[:3]
                pix[yy, xx, 3] = 255
        return Image.fromarray(pix, "RGBA")

    RED = (230, 55, 55)
    BLUE = (30, 105, 230)
    GRAY = (150, 155, 170)

    def base_card(title, subtitle, lines=()):
        im = Image.new("RGBA", (W, H), CARD + (255,))
        d = ImageDraw.Draw(im)
        # 细网格帮助看高度
        for gy in range(0, H, 50):
            d.line([(0, gy), (W, gy)], fill=(238, 240, 246, 255), width=1)
        d.line([(0, AY), (W, AY)], fill=(120, 125, 140, 255), width=2)  # 锚点/地面参考线
        d.text((18, 12), title, font=font(27, True), fill=(26, 30, 42))
        d.text((18, 48), subtitle, font=font(18), fill=(90, 96, 112))
        y = H - 20 - 24 * len(lines)
        for ln in lines:
            d.text((18, y), ln, font=font(20, True), fill=(40, 46, 62))
            y += 24
        return im

    # 1 正视 rig
    p1 = base_card("① 正视图 rig · 1×", "1 单位 = 原图 1px",
                   [f"静高 {f_h}px ｜ 顶 {f_top_rel:+.0f}px ／ 底 {f_bot_rel:+.0f}px（相对 root）"])
    p1.alpha_composite(f_panel)
    d1 = ImageDraw.Draw(p1)
    d1.line([(0, AY + int(f_top_rel)), (W, AY + int(f_top_rel))], fill=RED + (255,), width=2)
    d1.line([(0, AY + int(f_bot_rel)), (W, AY + int(f_bot_rel))], fill=RED + (255,), width=2)

    # 2 后视 rig ×0.5
    p2 = base_card("② 后视图 rig ×0.5（原图 1×）", "原生是 2×：直接 scale=1 会高 1216px",
                   [f"静高 {b_h:.0f}px（+8px / +1.33%）｜ 顶 {b_top_rel:+.1f}px ／ 底 {b_bot_rel:+.1f}px"])
    p2.alpha_composite(b_half_panel)
    d2 = ImageDraw.Draw(p2)
    d2.line([(0, AY + int(round(b_top_rel))), (W, AY + int(round(b_top_rel)))], fill=BLUE + (255,), width=2)
    d2.line([(0, AY + int(round(b_bot_rel))), (W, AY + int(round(b_bot_rel)))], fill=BLUE + (255,), width=2)

    # 3 轮廓叠加：都按 root 锚点对齐（后视×0.5）
    p3 = base_card("③ 同尺度 · root 锚点对齐", "红=正视 ｜ 蓝=后视 ×0.5",
                   [f"头顶：后视高出 {abs(b_top_rel - f_top_rel):.1f}px ｜ 脚底：后视悬空 {abs(b_bot_rel - f_bot_rel):.1f}px"])
    p3.alpha_composite(outline(f_panel, RED, 3))
    p3.alpha_composite(outline(b_half_panel, BLUE, 3))

    # 4 归一化后：后视 scale=0.493421 + 锚点下移 11.04px（脚底齐平）
    p4 = base_card("④ 归一化后 · 脚底齐平", f"后视 scale={s_norm:.4f}，锚点下移 {shift_y:.1f}px",
                   [f"正视高 {f_h}px ｜ 后视高 {n_h}px ｜ 上下沿对齐"])
    p4.alpha_composite(outline(f_panel, RED, 3))
    p4.alpha_composite(outline(b_norm_panel, BLUE, 3))

    pad = 18
    top_h = 82
    sheet = Image.new("RGB", (W * 4 + pad * 5, H + top_h + pad * 2), (236, 239, 246))
    ds = ImageDraw.Draw(sheet)
    ds.text((pad, 14), "正视图 vs 后视图 · 高度核对（统一换算到原图像素 1×）", font=font(31, True), fill=(20, 24, 36))
    ds.text((pad, 54), "结论：不一样高。原生同 scale=1 时后视高 1216px（正视为 600px，2.03×）；后视 ×0.5 后仍高 8px，且脚底/头顶相对锚点错位；按 ④ 归一化后等高。",
            font=font(20), fill=(70, 76, 94))
    for i, p in enumerate([p1, p2, p3, p4]):
        x = pad + i * (W + pad)
        # 卡片阴影/边框
        ds.rounded_rectangle([x - 2, top_h - 2, x + W + 2, top_h + H + 2], radius=10, fill=(214, 219, 230))
        sheet.paste(p.convert("RGB"), (x, top_h))
    os.makedirs(os.path.dirname(OUT), exist_ok=True)
    # 压到 1640 宽便于查看
    target_w = 1640
    if sheet.width > target_w:
        sheet = sheet.resize((target_w, int(round(sheet.height * target_w / sheet.width))), Image.LANCZOS)
    sheet.save(OUT)
    print("wrote", OUT, sheet.size)


if __name__ == "__main__":
    main()