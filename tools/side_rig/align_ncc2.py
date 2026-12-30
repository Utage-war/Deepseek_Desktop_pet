# -*- coding: utf-8 -*-
"""探查5：带先验尺度区间的多尺度 NCC 匹配（针对 ear / tail / leg near / leg far / arm near / arm far / leg 整图）。"""
import sys
sys.stdout.reconfigure(encoding="utf-8")
import cv2, numpy as np, os
from PIL import Image

ROOT = r"E:\projects\whale-pet2"
INSP = os.path.join(ROOT, "tools", "_inspect")


def load_rgba(path):
    return np.asarray(Image.open(path).convert("RGBA"))


def white_comp(rgba):
    a = rgba[..., 3:4].astype(np.float32) / 255
    return (rgba[..., :3].astype(np.float32) * a + 255 * (1 - a)).astype(np.uint8)


ref = load_rgba(os.path.join(INSP, "ref_side_rgba.png"))
ref_gray = cv2.cvtColor(white_comp(ref), cv2.COLOR_RGB2GRAY).astype(np.float32)
H, W = ref_gray.shape


def scan(comp, smin, smax, n=60, label=""):
    ch, cw = comp.shape[:2]
    out = []
    for s in np.linspace(smin, smax, n):
        tw, th = max(4, int(round(cw * s))), max(4, int(round(ch * s)))
        if tw >= W or th >= H:
            continue
        t = cv2.resize(comp, (tw, th), interpolation=cv2.INTER_AREA)
        g = cv2.cvtColor(t, cv2.COLOR_RGB2GRAY).astype(np.float32)
        r = cv2.matchTemplate(ref_gray, g, cv2.TM_CCOEFF_NORMED)
        mn, mx, mnl, mxl = cv2.minMaxLoc(r)
        out.append((float(mx), float(s), int(mxl[0]), int(mxl[1])))
    out.sort(key=lambda t: -t[0])
    print(f"== {label} comp={cw}x{ch} range=[{smin},{smax}]")
    for sc, s, x, y in out[:4]:
        print(f"   ncc={sc:.4f} s={s:.4f} pos=({x},{y}) size=({cw*s:.0f}x{ch*s:.0f}) span=({x}..{x+cw*s:.0f},{y}..{y+ch*s:.0f})")
    return out


rgba = load_rgba(os.path.join(ROOT, "侧视图", "侧视_鲸鳍耳_透明底.png"))
scan(white_comp(rgba[445:1091, 277:1259]), 0.11, 0.16, 60, "ear")

rgba = load_rgba(os.path.join(ROOT, "侧视图", "侧视尾巴组件_透明底.png"))
scan(white_comp(rgba[2:186, 2:246]), 0.55, 0.80, 60, "tail")

rgba = load_rgba(os.path.join(ROOT, "侧视图", "侧视腿部组件.png"))
scan(white_comp(rgba[0:1067, 579:1139]), 0.11, 0.19, 60, "leg_near(right, bright)")
scan(white_comp(rgba[16:1064, 0:501]), 0.11, 0.19, 60, "leg_far(left, dark)")

rgba = load_rgba(os.path.join(ROOT, "侧视图", "侧视手臂组件_透明底.png"))
scan(white_comp(rgba[159:1273, 921:1463]), 0.09, 0.15, 60, "arm_right(hand)")
scan(white_comp(rgba[217:1079, 184:768]), 0.09, 0.15, 60, "arm_left(nohand)")

rgba = load_rgba(os.path.join(ROOT, "侧视图", "侧视身体主体组件_透明底.png"))
scan(white_comp(rgba[207:1344, 128:1401]), 0.17, 0.24, 40, "body")

rgba = load_rgba(os.path.join(ROOT, "侧视图", "侧头发_主体_带脸.png"))
scan(white_comp(rgba[1:1133, 0:751]), 0.27, 0.36, 40, "head")

rgba = load_rgba(os.path.join(ROOT, "侧视图", "侧头发_后片.png"))
scan(white_comp(rgba[181:1671, 422:1304]), 0.25, 0.36, 40, "hairback")

rgba = load_rgba(os.path.join(ROOT, "侧视图", "远发丝.png"))
scan(white_comp(rgba), 0.20, 0.36, 50, "farstrand")