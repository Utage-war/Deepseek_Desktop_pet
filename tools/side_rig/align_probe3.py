# -*- coding: utf-8 -*-
"""探查3：SIFT 直接对 侧头发.png / 侧头发_主体.png / 主体_带脸 等，验证尺度关系。"""
import sys
sys.stdout.reconfigure(encoding="utf-8")
import cv2, numpy as np, os
from PIL import Image

ROOT = r"E:\projects\whale-pet2"
INSP = os.path.join(ROOT, "tools", "_inspect")
UP = 4


def load_rgba(path):
    return np.asarray(Image.open(path).convert("RGBA"))


def gray_white(rgba):
    a = rgba[..., 3:4].astype(np.float32) / 255
    rgb = (rgba[..., :3].astype(np.float32) * a + 255 * (1 - a)).astype(np.uint8)
    return cv2.cvtColor(rgb, cv2.COLOR_RGB2GRAY)


ref = load_rgba(os.path.join(INSP, "ref_side_rgba.png"))
g_ref = cv2.resize(gray_white(ref), None, fx=UP, fy=UP, interpolation=cv2.INTER_CUBIC)
sift = cv2.SIFT_create(nfeatures=30000, contrastThreshold=0.015)
k_ref, d_ref = sift.detectAndCompute(g_ref, None)
print("ref kps", len(k_ref))
bf = cv2.BFMatcher(cv2.NORM_L2)

parts = {
    "hairfull": "test/侧头发.png", "hairmain": "test/侧头发_主体.png",
    "head": "侧头发_主体_带脸.png", "hairback": "侧头发_后片.png", "ahoge": "侧头发_呆毛.png",
    "body": "侧视身体主体组件_透明底.png",
}
for k, fn in parts.items():
    rgba = load_rgba(os.path.join(ROOT, "侧视图", fn))
    g = gray_white(rgba)
    mask = (rgba[..., 3] > 16).astype(np.uint8) * 255
    # 组件太大时按 0.5 缩放提特征再换算
    f = 0.5
    g2 = cv2.resize(g, None, fx=f, fy=f, interpolation=cv2.INTER_AREA)
    m2 = cv2.resize(mask, None, fx=f, fy=f, interpolation=cv2.INTER_NEAREST)
    kp, d = sift.detectAndCompute(g2, m2)
    if d is None or len(kp) < 4:
        print(k, "no kp"); continue
    mm = bf.knnMatch(d, d_ref, k=2)
    for ratio in (0.7, 0.8):
        good = [m for m, n in mm if m.distance < ratio * n.distance]
        if len(good) < 4:
            print(k, ratio, "few good", len(good)); continue
        src = np.float32([kp[m.queryIdx].pt for m in good]).reshape(-1, 1, 2) / f  # -> 原组件坐标
        dst = np.float32([k_ref[m.trainIdx].pt for m in good]).reshape(-1, 1, 2) / UP  # -> ref 1x
        M, inl = cv2.estimateAffinePartial2D(src, dst, method=cv2.RANSAC, ransacReprojThreshold=2.0)
        if M is None or inl is None:
            print(k, ratio, "M None"); continue
        s = float(np.hypot(M[0, 0], M[1, 0])); rot = float(np.degrees(np.arctan2(M[1, 0], M[0, 0])))
        print(f"{k:9s} r={ratio} kp={len(kp)} good={len(good)} inl={int(inl.sum())} s={s:.4f} rot={rot:.2f} t=({M[0,2]:.2f},{M[1,2]:.2f})")