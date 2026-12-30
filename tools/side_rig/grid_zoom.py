# -*- coding: utf-8 -*-
"""给参考图或组件画带坐标刻度的放大图，便于量取关键点。"""
import sys
sys.stdout.reconfigure(encoding="utf-8")
import cv2, numpy as np, os
from PIL import Image, ImageDraw, ImageFont

ROOT = r"E:\projects\whale-pet2"
INSP = os.path.join(ROOT, "tools", "_inspect")


def load_rgba(path):
    return np.asarray(Image.open(path).convert("RGBA"))


def on_bg(rgba, col=(205, 205, 205)):
    a = rgba[..., 3:4].astype(np.float32) / 255
    bg = np.zeros_like(rgba[..., :3], dtype=np.float32) + np.array(col, np.float32)
    return Image.fromarray((rgba[..., :3].astype(np.float32) * a + bg * (1 - a)).astype(np.uint8), "RGB")


def grid_zoom(img_rgb, box, scale, step, out_path, origin=(0, 0)):
    """box=(x0,y0,x1,y1) 为 img_rgb 像素坐标；origin 为坐标标签零点偏移（显示坐标 = 像素 + origin）。"""
    x0, y0, x1, y1 = box
    c = img_rgb.crop(box).resize(((x1 - x0) * scale, (y1 - y0) * scale), Image.LANCZOS)
    d = ImageDraw.Draw(c)
    try:
        font = ImageFont.truetype(r"C:\Windows\Fonts\arial.ttf", 13)
    except Exception:
        font = ImageFont.load_default()
    # 竖线
    gx = ((x0 + step - 1) // step) * step
    for x in range(gx, x1 + 1, step):
        px = (x - x0) * scale
        d.line([(px, 0), (px, c.height)], fill=(255, 60, 60), width=1)
        d.text((px + 2, 2), str(x + origin[0]), fill=(255, 0, 0), font=font)
    gy = ((y0 + step - 1) // step) * step
    for y in range(gy, y1 + 1, step):
        py = (y - y0) * scale
        d.line([(0, py), (c.width, py)], fill=(60, 200, 60), width=1)
        d.text((2, py + 1), str(y + origin[1]), fill=(0, 130, 0), font=font)
    c.save(out_path)


if __name__ == "__main__":
    mode = sys.argv[1]
    if mode == "ref":
        ref = Image.open(os.path.join(INSP, "ref_side_rgba.png")).convert("RGBA")
        img = on_bg(np.asarray(ref))
        # ref 像素坐标；标签显示原图坐标（+540, +5）
        jobs = {
            "g_ref_legs.png": ((90, 430, 260, 615), 4, 10),
            "g_ref_arm.png": ((80, 300, 260, 470), 4, 10),
            "g_ref_ear.png": ((180, 120, 380, 300), 4, 10),
            "g_ref_tail.png": ((200, 370, 420, 565), 3, 10),
            "g_ref_head.png": ((0, 0, 300, 300), 3, 10),
            "g_ref_body.png": ((60, 270, 400, 560), 2, 20),
        }
        for name, (box, scale, step) in jobs.items():
            grid_zoom(img, box, scale, step, os.path.join(INSP, name), origin=(540, 5))
            print("saved", name)
    else:
        # 组件模式：python grid_zoom.py comp <file> <x0> <y0> <x1> <y1> <scale> <step> <out>
        fn = sys.argv[2]
        x0, y0, x1, y1, scale, step = map(int, sys.argv[3:9])
        out = sys.argv[9]
        rgba = load_rgba(os.path.join(ROOT, "侧视图", fn))
        img = on_bg(rgba)
        grid_zoom(img, (x0, y0, x1, y1), scale, step, out)
        print("saved", out)