# -*- coding: utf-8 -*-
"""检查部件之间的“同画布/裁切”关系：
1) 远发丝 是否来自 侧头发.png(1373x1717) / 后片 / 主体 的裁切（1:1 附近模板匹配）；
2) 侧头发_主体_带脸(754x1142) 与 侧头发_主体.png(1373x1717) 的相对关系（SIFT）。
"""
import sys
sys.stdout.reconfigure(encoding="utf-8")
import cv2, numpy as np, os
from PIL import Image

ROOT = r"E:\projects\whale-pet2"
SV = os.path.join(ROOT, "侧视图")


def load(fn):
    return np.asarray(Image.open(os.path.join(SV, fn)).convert("RGBA"))


def white(rgba):
    a = rgba[..., 3:4].astype(np.float32) / 255
    return (rgba[..., :3].astype(np.float32) * a + 255 * (1 - a)).astype(np.uint8)


def gray(rgba):
    return cv2.cvtColor(white(rgba), cv2.COLOR_RGB2GRAY).astype(np.float32)


def tm_scan(tmpl_rgba, img_rgba, scales, label):
    ch, cw = tmpl_rgba.shape[:2]
    H, W = img_rgba.shape[:2]
    best = []
    for s in scales:
        tw, th = int(round(cw * s)), int(round(ch * s))
        if tw >= W or th >= H:
            continue
        t = cv2.resize(gray(tmpl_rgba), (tw, th), interpolation=cv2.INTER_AREA)
        r = cv2.matchTemplate(gray(img_rgba), t, cv2.TM_CCOEFF_NORMED)
        mn, mx, mnl, mxl = cv2.minMaxLoc(r)
        best.append((float(mx), float(s), int(mxl[0]), int(mxl[1])))
    best.sort(key=lambda z: -z[0])
    print(f"== {label}")
    for sc, s, x, y in best[:4]:
        print(f"   ncc={sc:.4f} s={s:.4f} pos=({x},{y})")


far = load("远发丝.png")
ha = load("test/侧头发.png")
hb = load("侧头发_后片.png")
hm = load("test/侧头发_主体.png")
head = load("侧头发_主体_带脸.png")

tm_scan(far, ha, np.linspace(0.85, 1.25, 41), "远发丝 in 侧头发.png")
tm_scan(far, hb, np.linspace(0.85, 1.25, 41), "远发丝 in 后片")
tm_scan(far, hm, np.linspace(0.85, 1.25, 41), "远发丝 in 主体")
tm_scan(far, head, np.linspace(0.85, 1.25, 41), "远发丝 in 带脸")

# SIFT: 带脸 vs 主体 / 侧头发全图
def gray_white(rgba):
    return cv2.cvtColor(white(rgba), cv2.COLOR_RGB2GRAY)

sift = cv2.SIFT_create(nfeatures=20000)
for label, a, b in (("带脸 vs 主体", head, hm), ("带脸 vs 侧头发全图", head, ha)):
    ka, da = sift.detectAndCompute(gray_white(a), (a[..., 3] > 16).astype(np.uint8) * 255)
    kb, db = sift.detectAndCompute(gray_white(b), (b[..., 3] > 16).astype(np.uint8) * 255)
    bf = cv2.BFMatcher(cv2.NORM_L2)
    mm = bf.knnMatch(da, db, k=2)
    good = [m for m, n in mm if m.distance < 0.8 * n.distance]
    src = np.float32([ka[m.queryIdx].pt for m in good]).reshape(-1, 1, 2)
    dst = np.float32([kb[m.trainIdx].pt for m in good]).reshape(-1, 1, 2)
    M, inl = cv2.estimateAffinePartial2D(src, dst, method=cv2.RANSAC, ransacReprojThreshold=3.0) if len(good) >= 4 else (None, None)
    if M is None:
        print(label, "good", len(good), "no M"); continue
    s = float(np.hypot(M[0, 0], M[1, 0])); rot = float(np.degrees(np.arctan2(M[1, 0], M[0, 0])))
    print(f"== {label}: kp={len(ka)},{len(kb)} good={len(good)} inl={int(inl.sum())} s={s:.4f} rot={rot:.2f} t=({M[0,2]:.2f},{M[1,2]:.2f})")
