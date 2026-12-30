# -*- coding: utf-8 -*-
"""侧视图绑骨公用库：参数、变换、渲染、边缘点倒角评分。
坐标系约定（ref space）：原图三视图侧视区域裁剪 (540,5)-(960,620)，尺寸 420x615，像素 y 向下。
每个部件参数 p = {"file": ..., "s": 缩放, "tx": ..., "ty": ...}，表示 ref = comp * s + t（comp 为该文件原始像素坐标）。
"""
import os, json
import numpy as np, cv2
from PIL import Image

ROOT = r"E:\projects\whale-pet2"
SV = os.path.join(ROOT, "侧视图")
INSP = os.path.join(ROOT, "tools", "_inspect")
LIBDIR = os.path.dirname(__file__)
REF_W, REF_H = 420, 615
REF_OFF = (540, 5)  # ref 坐标 -> 原图坐标 偏移

# 头发家族共用的 hair-canvas(1373x1717) 变换
HAIR_CANVAS = (1373, 1717)
CROP_FACE = (92, 127)     # 侧头发_主体_带脸.png 在 hair canvas 中的左上角
CROP_FARSTRAND = (215, 953)  # 远发丝.png 在 hair canvas 中的左上角


def load_rgba(path):
    return np.asarray(Image.open(path).convert("RGBA"))


def load_part(rel):
    return load_rgba(os.path.join(SV, rel))


def ref_rgba():
    return load_rgba(os.path.join(INSP, "ref_side_rgba.png"))


def warp_to_ref(rgba, s, tx, ty, size=(REF_W, REF_H), rot=0.0, rot_c=None):
    """把组件按 ref = comp * (sx, sy) + t 变换到 ref 画布 (H,W)。s 可为标量或 (sx, sy)。
    rot：可选整体旋转角（度，y 向下坐标系 → 正角度=画面上顺时针，部件底部向左摆）；rot_c：旋转中心 (ref x, ref y)。"""
    sx, sy = s if isinstance(s, (tuple, list)) else (s, s)
    W, H = size
    M = np.array([[sx, 0, tx], [0, sy, ty], [0, 0, 1]], np.float64)
    if rot:
        a = np.deg2rad(rot)
        R = np.array([[np.cos(a), -np.sin(a), 0], [np.sin(a), np.cos(a), 0], [0, 0, 1]], np.float64)
        c = rot_c if rot_c is not None else (W / 2.0, H / 2.0)
        T1 = np.array([[1, 0, c[0]], [0, 1, c[1]], [0, 0, 1]], np.float64)
        T0 = np.array([[1, 0, -c[0]], [0, 1, -c[1]], [0, 0, 1]], np.float64)
        M = T1 @ R @ T0 @ M
    M = M[:2].astype(np.float32)
    # 预乘 alpha 以避免透明区颜色渗入
    a = rgba[..., 3:4].astype(np.float32) / 255.0
    prem = np.dstack([rgba[..., :3].astype(np.float32) * a, rgba[..., 3:4].astype(np.float32)])
    w = cv2.warpAffine(prem, M, (W, H), flags=cv2.INTER_LINEAR, borderMode=cv2.BORDER_CONSTANT, borderValue=0)
    wa = w[..., 3:4]
    rgb = np.where(wa > 1e-3, w[..., :3] / np.maximum(wa / 255.0, 1e-3), 0)
    out = np.dstack([np.clip(rgb, 0, 255), wa]).astype(np.uint8)
    return out


def composite(bottom_to_top_rgbas, bg=(255, 255, 255)):
    """bottom_to_top_rgbas: list of (RGBA uint8) 同尺寸。返回 RGB uint8（合成在纯色背景上）。"""
    H, W = bottom_to_top_rgbas[0].shape[:2]
    canvas = np.zeros((H, W, 3), np.float32) + np.array(bg, np.float32)
    for im in bottom_to_top_rgbas:
        a = im[..., 3:4].astype(np.float32) / 255.0
        canvas = im[..., :3].astype(np.float32) * a + canvas * (1 - a)
    return np.clip(canvas, 0, 255).astype(np.uint8)


def comp_edges_points(rgba, thr=128, step=1):
    """返回组件边缘点 (xs, ys)（comp 像素坐标），用 Canny + alpha 轮廓。"""
    a = rgba[..., 3]
    a8 = (a > thr).astype(np.uint8)
    w = np.dstack([rgba[..., :3].astype(np.float32) * (a[..., None] / 255.0) + 128 * (1 - a[..., None] / 255.0)]).astype(np.uint8)
    g = cv2.cvtColor(w, cv2.COLOR_RGB2GRAY)
    e = cv2.Canny(g, 30, 90)
    cs, _ = cv2.findContours(a8 * 255, cv2.RETR_LIST, cv2.CHAIN_APPROX_NONE)
    cc = np.zeros_like(a8); cv2.drawContours(cc, cs, -1, 1, 1)
    m = (e > 0) | (cc > 0)
    ys, xs = np.nonzero(m)
    if step > 1:
        xs, ys = xs[::step], ys[::step]
    return xs.astype(np.float32), ys.astype(np.float32)


def dt_of_ref():
    ref = ref_rgba()
    re_, ra = edges_and_mask_ref(ref)
    dt = cv2.distanceTransform((1 - re_).astype(np.uint8), cv2.DIST_L2, 5).astype(np.float32)
    return dt, ra


def edges_and_mask_ref(ref, thr=64):
    a = ref[..., 3]
    a8 = (a > thr).astype(np.uint8)
    w = np.dstack([ref[..., :3].astype(np.float32) * (a[..., None] / 255.0) + 128 * (1 - a[..., None] / 255.0)]).astype(np.uint8)
    g = cv2.cvtColor(w, cv2.COLOR_RGB2GRAY)
    e = cv2.Canny(g, 30, 90)
    cs, _ = cv2.findContours(a8 * 255, cv2.RETR_LIST, cv2.CHAIN_APPROX_NONE)
    cc = np.zeros_like(a8); cv2.drawContours(cc, cs, -1, 1, 1)
    return ((e > 0) | (cc > 0)).astype(np.float32), a8.astype(np.float32)


def sample_dt(dt, xs, ys):
    """双线性采样 dt；越界返回一个大值。"""
    H, W = dt.shape
    ok = (xs >= 0) & (xs <= W - 1.001) & (ys >= 0) & (ys <= H - 1.001)
    out = np.full(xs.shape, 50.0, np.float32)
    x = xs[ok]; y = ys[ok]
    x0 = np.floor(x).astype(int); y0 = np.floor(y).astype(int)
    fx = x - x0; fy = y - y0
    x1 = np.minimum(x0 + 1, W - 1); y1 = np.minimum(y0 + 1, H - 1)
    v = (dt[y0, x0] * (1 - fx) * (1 - fy) + dt[y0, x1] * fx * (1 - fy) +
         dt[y1, x0] * (1 - fx) * fy + dt[y1, x1] * fx * fy)
    out[ok] = v
    return out


def chamfer_points(dt, px, py, s, tx, ty):
    return sample_dt(dt, px * s + tx, py * s + ty)


def refine_params(rgba, s, tx, ty, dt, steps=(0.004, 2.0), iters=6, step=3):
    """以边缘点平均倒角距离为目标，坐标下降微调 (s, tx, ty)。"""
    px, py = comp_edges_points(rgba, step=step)
    best = (float(np.mean(chamfer_points(dt, px, py, s, tx, ty))), s, tx, ty)
    ds, dt_ = steps
    for it in range(iters):
        improved = True
        while improved:
            improved = False
            cands = []
            for sg in (-ds, ds):
                cands.append((best[1] * (1 + sg), best[2], best[3]))
            for d in (-dt_, dt_):
                cands.append((best[1], best[2] + d, best[3]))
                cands.append((best[1], best[2], best[3] + d))
            # 缩放与平移耦合方向
            cands.append((best[1] * (1 + ds), best[2] - ds * 600, best[3] - ds * 400))
            for c in cands:
                sc, cx, cy = c
                v = float(np.mean(chamfer_points(dt, px, py, sc, cx, cy)))
                if v < best[0] - 1e-4:
                    best = (v, sc, cx, cy)
                    improved = True
        ds *= 0.5; dt_ *= 0.5
    return best[1], best[2], best[3], best[0]