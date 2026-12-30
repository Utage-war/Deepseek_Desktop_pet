# -*- coding: utf-8 -*-
"""按 params.py 把各部件变换到 ref 空间合成，输出对比图（原图侧视 vs 绑骨合成）。"""
import sys, os
sys.stdout.reconfigure(encoding="utf-8")
sys.path.insert(0, os.path.dirname(__file__))
import numpy as np, cv2
from PIL import Image
import side_rig_lib as L
import params as P


def get_part_rgba(name):
    p = P.PARAMS[name]
    rgba = L.load_part(p["file"])
    crop = p.get("crop")
    if crop:
        # 裁切后仍以源文件坐标表达变换：先把裁切块放回原画布
        if not hasattr(get_part_rgba, "_cache"):
            get_part_rgba._cache = {}
        key = p["file"]
        if key not in get_part_rgba._cache:
            get_part_rgba._cache[key] = L.load_part(p["file"])
        rgba = get_part_rgba._cache[key]
    return rgba


def warp_part(name, scale=1.0):
    """返回 ref 空间(scale 倍) 的 RGBA 图层。crop 之外的像素清零（保持源文件坐标表达变换）。"""
    p = P.PARAMS[name]
    rgba = L.load_part(p["file"]).copy()
    crop = p.get("crop")
    if crop:
        x0, y0, x1, y1 = crop
        mask = np.zeros(rgba.shape[:2], bool)
        mask[y0:y1, x0:x1] = True
        rgba[~mask] = 0
    s, tx, ty = p["s"] * scale, p["tx"] * scale, p["ty"] * scale
    sy = p.get("sy", p["s"]) * scale          # 可选非等比：纵向缩放单独给（默认 = s）
    rot = p.get("rot", 0.0)                   # 可选整体旋转角（度，正值=底部向左摆）
    rc = p.get("rot_c")
    rc = None if rc is None else (rc[0] * scale, rc[1] * scale)
    W, H = int(L.REF_W * scale), int(L.REF_H * scale)
    return L.warp_to_ref(rgba, (s, sy), tx, ty, size=(W, H), rot=rot, rot_c=rc)


def build(scale=2.0, order=None, parts=None):
    order = order or P.Z_ORDER
    layers = [warp_part(n, scale) for n in order]
    comp = L.composite(layers, bg=(255, 255, 255))
    return comp, layers


def label(img, text, scale=1):
    from PIL import ImageDraw, ImageFont
    im = Image.fromarray(img).convert("RGB")
    d = ImageDraw.Draw(im)
    try:
        f = ImageFont.truetype(r"C:\Windows\Fonts\arial.ttf", 22 * scale)
    except Exception:
        f = ImageFont.load_default()
    d.rectangle([0, 0, 20 * len(text) + 10, 30 * scale], fill=(255, 255, 255))
    d.text((6, 4), text, fill=(200, 0, 0), font=f)
    return np.asarray(im)


def main():
    sc = 2.0
    comp, layers = build(sc)
    ref = L.ref_rgba()
    ref_comp = L.composite([ref], bg=(255, 255, 255))
    ref_big = cv2.resize(ref_comp, (comp.shape[1], comp.shape[0]), interpolation=cv2.INTER_CUBIC)
    gap = 12
    H, W = comp.shape[:2]
    canvas = np.zeros((H, W * 3 + gap * 2, 3), np.uint8) + 255
    canvas[:, :W] = label(ref_big, "ref")
    canvas[:, W + gap:2 * W + gap] = label(comp, "rig")
    # 叠加：ref 灰度 + rig 轮廓
    gray = cv2.cvtColor(ref_big, cv2.COLOR_RGB2GRAY)
    gray3 = cv2.cvtColor(gray, cv2.COLOR_GRAY2RGB)
    # rig 的轮廓用红
    comp_gray = cv2.cvtColor(comp, cv2.COLOR_RGB2GRAY)
    e = cv2.Canny(comp_gray, 40, 120)
    ov = gray3.copy()
    ov[e > 0] = (255, 0, 0)
    canvas[:, 2 * (W + gap):] = label(ov, "rig edges on ref")
    out = os.path.join(L.INSP, "rig_v1_sbs.png")
    Image.fromarray(canvas).save(out)
    print("saved", out, canvas.shape)


if __name__ == "__main__":
    main()