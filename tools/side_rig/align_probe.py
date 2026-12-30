# -*- coding: utf-8 -*-
"""探查：用 SIFT 把侧视图各组件匹配到原图侧视参考（ref_side_rgba.png）上。"""
import sys
sys.stdout.reconfigure(encoding="utf-8")
import cv2, numpy as np, os
from PIL import Image

ROOT = r"E:\projects\whale-pet2"
INSP = os.path.join(ROOT, "tools", "_inspect")


def load_rgba(path):
    im = Image.open(path).convert("RGBA")
    arr = np.asarray(im)
    return arr  # RGBARGBA


def on_white(rgba):
    a = rgba[..., 3:4].astype(np.float32) / 255
    rgb = (rgba[..., :3].astype(np.float32) * a + 255 * (1 - a)).astype(np.uint8)
    return cv2.cvtColor(rgb, cv2.COLOR_RGB2GRAY)


ref = load_rgba(os.path.join(INSP, "ref_side_rgba.png"))
g_ref = on_white(ref)
sift = cv2.SIFT_create(nfeatures=8000)
k_ref, d_ref = sift.detectAndCompute(g_ref, None)
print("ref kps", len(k_ref))
bf = cv2.BFMatcher(cv2.NORM_L2)

parts = {
    "head": "侧头发_主体_带脸.png", "body": "侧视身体主体组件_透明底.png", "arm": "侧视手臂组件_透明底.png",
    "leg": "侧视腿部组件.png", "ear": "侧视_鲸鳍耳_透明底.png", "tail": "侧视尾巴组件_透明底.png",
    "hairback": "侧头发_后片.png", "ahoge": "侧头发_呆毛.png", "farstrand": "远发丝.png",
}
for k, fn in parts.items():
    rgba = load_rgba(os.path.join(ROOT, "侧视图", fn))
    g = on_white(rgba)
    kp, d = sift.detectAndCompute(g, None)
    if d is None or len(kp) < 4:
        print(k, "no kp"); continue
    mm = bf.knnMatch(d, d_ref, k=2)
    good = [m for m, n in mm if m.distance < 0.78 * n.distance]
    if len(good) < 4:
        print(k, "kps", len(kp), "good", len(good)); continue
    src = np.float32([kp[m.queryIdx].pt for m in good]).reshape(-1, 1, 2)
    dst = np.float32([k_ref[m.trainIdx].pt for m in good]).reshape(-1, 1, 2)
    M, inl = cv2.estimateAffinePartial2D(src, dst, method=cv2.RANSAC, ransacReprojThreshold=4.0)
    if M is None:
        print(k, "no M"); continue
    s = float(np.hypot(M[0, 0], M[1, 0])); rot = float(np.degrees(np.arctan2(M[1, 0], M[0, 0])))
    print(f"{k:10s} kp={len(kp)} good={len(good)} inl={int(inl.sum())} scale={s:.4f} rot={rot:.2f} t=({M[0,2]:.1f},{M[1,2]:.1f})")