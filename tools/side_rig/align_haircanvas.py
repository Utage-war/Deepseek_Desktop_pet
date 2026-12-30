# -*- coding: utf-8 -*-
"""对 hair canvas（后片+呆毛+远发丝）做带截断的倒角点搜索，求统一 (s, tx, ty)。"""
import sys
sys.stdout.reconfigure(encoding="utf-8")
sys.path.insert(0, r"E:\projects\whale-pet2\tools\side_rig")
import numpy as np, cv2, os
import side_rig_lib as L

dt, ra = L.dt_of_ref()

back = L.load_part("侧头发_后片.png")
ahoge = L.load_part("侧头发_呆毛.png")
far = L.load_part("远发丝.png")
H, W = 1717, 1373

# 合并 alpha & 边缘（canvas 坐标）
alpha = np.zeros((H, W), np.uint8)
for rgba, ox, oy in ((back, 0, 0), (ahoge, 0, 0), (far, 215, 953)):
    h, w = rgba.shape[:2]
    alpha[oy:oy + h, ox:ox + w] = np.maximum(alpha[oy:oy + h, ox:ox + w], (rgba[..., 3] > 128).astype(np.uint8) * 255)

ys, xs = np.nonzero(alpha > 0)
bx0, by0, bx1, by1 = xs.min(), ys.min(), xs.max() + 1, ys.max() + 1
print("canvas bbox", bx0, by0, bx1, by1)

# 边缘点：用 alpha 轮廓 + 每片自身 Canny（分别提边再映射到 canvas）
pts = []
for rgba, ox, oy, st in ((back, 0, 0, 5), (ahoge, 0, 0, 2), (far, 215, 953, 2)):
    px, py = L.comp_edges_points(rgba, step=1)
    px = px[::st]; py = py[::st]
    pts.append((px + ox, py + oy))
px = np.concatenate([p[0] for p in pts]); py = np.concatenate([p[1] for p in pts])
print("edge points", len(px))

# 前景 mask 采样用：ref 前景
fa = ra  # 0/1 float
T = 4.0
results = []
for s in np.linspace(0.285, 0.33, 16):
    for tx in np.arange(-35, 16, 1.0):
        for ty in np.arange(-15, 21, 1.0):
            X = px * s + tx; Y = py * s + ty
            inb = (X >= 0) & (X <= L.REF_W - 1) & (Y >= 0) & (Y <= L.REF_H - 1)
            if inb.mean() < 0.98:
                continue
            d = L.sample_dt(dt, X, Y)
            sc = np.minimum(d, T).mean()
            # 落在背景上的点惩罚
            xi = np.clip(np.round(X).astype(int), 0, L.REF_W - 1); yi = np.clip(np.round(Y).astype(int), 0, L.REF_H - 1)
            outfrac = 1.0 - fa[yi, xi].mean()
            results.append((sc + 40 * outfrac, s, tx, ty, sc, outfrac))
results.sort()
for r in results[:8]:
    print(f"  tot={r[0]:.3f} s={r[1]:.4f} t=({r[2]:.1f},{r[3]:.1f}) trunc_chamfer={r[4]:.3f} out={r[5]:.3f}")