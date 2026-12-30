# -*- coding: utf-8 -*-
"""SIFT 特征粗配准探针：后视图各部件 -> 原图后视区域(2x)。"""
import sys, os, json
sys.stdout.reconfigure(encoding="utf-8")
import cv2, numpy as np
from PIL import Image

ROOT = r"E:\projects\whale-pet2"
BACK = os.path.join(ROOT, "后视图")
OUT = os.path.join(ROOT, "tools", "back_rig")
INSP = os.path.join(ROOT, "tools", "_inspect")
# 原图后视区域裁切 (x0,y0,x1,y1) 与放大倍数 = rig 坐标系
REF_BOX = (955, 5, 1445, 620)
REF_SCALE = 2


def on_white_rgb(rgba):
    a = rgba[..., 3:4].astype(np.float32) / 255
    return (rgba[..., :3].astype(np.float32) * a + 255 * (1 - a)).astype(np.uint8)


def load_ref():
    im = Image.open(os.path.join(ROOT, "原图三视图.png")).convert("RGB")
    c = im.crop(REF_BOX)
    c = c.resize((c.width * REF_SCALE, c.height * REF_SCALE), Image.LANCZOS)
    return np.asarray(c)


def sift_match(ref_rgb, part_rgb, part_a, name):
    sift = cv2.SIFT_create(nfeatures=0, contrastThreshold=0.02, edgeThreshold=12)
    g_ref = cv2.cvtColor(ref_rgb, cv2.COLOR_RGB2GRAY)
    g_part = cv2.cvtColor(part_rgb, cv2.COLOR_RGB2GRAY)
    k1, d1 = sift.detectAndCompute(g_ref, None)
    k2, d2 = sift.detectAndCompute(g_part, (part_a > 32).astype(np.uint8) * 255)
    print(name, "ref kp", len(k1 or []), "part kp", len(k2 or []))
    if d1 is None or d2 is None or len(k1) < 4 or len(k2) < 4:
        return None
    bf = cv2.BFMatcher(cv2.NORM_L2)
    knn = bf.knnMatch(d2, d1, k=2)
    good = [m for m, n in knn if m.distance < 0.75 * n.distance]
    print("  good matches", len(good))
    if len(good) < 6:
        return None
    src = np.float32([k2[m.queryIdx].pt for m in good]).reshape(-1, 1, 2)
    dst = np.float32([k1[m.trainIdx].pt for m in good]).reshape(-1, 1, 2)
    M, inl = cv2.estimateAffinePartial2D(src, dst, method=cv2.RANSAC, ransacReprojThreshold=6.0, maxIters=5000, confidence=0.995)
    if M is None:
        return None
    inl = inl.ravel().astype(bool)
    print("  inliers", int(inl.sum()), "/", len(good))
    s = float(np.hypot(M[0, 0], M[1, 0]))
    rot = float(np.degrees(np.arctan2(M[1, 0], M[0, 0])))
    print("  scale(part->ref2x)=%.4f rot=%.2f tx=%.1f ty=%.1f" % (s, rot, M[0, 2], M[1, 2]))
    # 是否镜像
    det = float(np.linalg.det(M[:, :2]))
    print("  det=%.4f (负=镜像)" % det)
    return {"M": M.tolist(), "scale": s, "rot": rot, "tx": float(M[0, 2]), "ty": float(M[1, 2]), "inliers": int(inl.sum()), "good": len(good)}


def main():
    ref = load_ref()
    files = [
        ("ahoge", "后头发_呆毛_透明底.png"),
        ("hair_front", "后头发_身前片_透明底.png"),
        ("hair_back", "后头发_身后片_透明底.png"),
        ("lower", "后视_下半身_透明底.png"),
        ("bow", "后视_白色蝴蝶结_透明底.png"),
        ("ears", "后视_鲸鳍耳_透明底.png"),
        ("tail", "尾巴组件_透明底.png"),
    ]
    res = {}
    for key, fn in files:
        im = np.asarray(Image.open(os.path.join(BACK, fn)).convert("RGBA"))
        rgb = on_white_rgb(im)
        r = sift_match(ref, rgb, im[..., 3], key)
        if r:
            res[key] = r
            cv2.imwrite(os.path.join(OUT, f"probe_{key}_warp.png"), cv2.cvtColor(cv2.warpAffine(rgb, np.float32(r["M"]), (ref.shape[1], ref.shape[0])), cv2.COLOR_RGB2BGR))
    with open(os.path.join(OUT, "probe_sift.json"), "w", encoding="utf-8") as f:
        json.dump(res, f, ensure_ascii=False, indent=1)


if __name__ == "__main__":
    main()