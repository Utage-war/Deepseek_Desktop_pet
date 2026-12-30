# -*- coding: utf-8 -*-
"""头发家族联合对齐：
- 验证 带脸(754x1142) == hair canvas(1373x1717) 的 (92,127) 裁切；
- 把 带脸 / 呆毛 / (后片) / 远发丝 的边缘合并到同一张 1373x1717 画布上，做一次 chamfer 搜索得到统一 (s, tx, ty)。
"""
import sys
sys.stdout.reconfigure(encoding="utf-8")
import cv2, numpy as np, os, json
from PIL import Image
sys.path.insert(0, os.path.dirname(__file__))
import align_chamfer2 as A

ROOT = r"E:\projects\whale-pet2"
SV = os.path.join(ROOT, "侧视图")
OUT = os.path.dirname(__file__)


def load(fn):
    return np.asarray(Image.open(os.path.join(SV, fn)).convert("RGBA"))


canvas = load("test/侧头发.png")
head = load("侧头发_主体_带脸.png")
ahoge = load("侧头发_呆毛.png")
back = load("侧头发_后片.png")
far = load("远发丝.png")

# 1) 验证 带脸 是 (92,127) 裁切
crop = canvas[127:127 + 1142, 92:92 + 754]
m = (head[..., 3] > 8) & (crop[..., 3] > 8)
diff = np.abs(head[..., :3].astype(int) - crop[..., :3].astype(int))[m]
print("带脸 vs canvas(92,127) crop: 像素数", m.sum(), "平均差", diff.mean() if m.sum() else None, ">8 的比例", (diff.max(axis=1) > 8).mean() if m.sum() else None)

# 2) 合并边缘到 1373x1717 画布（带脸 + 呆毛，均完全可见）
H, W = 1717, 1373
merged_edge = np.zeros((H, W), np.float32)
merged_alpha = np.zeros((H, W), np.float32)


def add_piece(rgba, ox, oy, edge_w=1.0):
    e, a = A.edges_and_mask(rgba, 128)
    h, w = e.shape
    merged_edge[oy:oy + h, ox:ox + w] = np.maximum(merged_edge[oy:oy + h, ox:ox + w], e * edge_w)
    merged_alpha[oy:oy + h, ox:ox + w] = np.maximum(merged_alpha[oy:oy + h, ox:ox + w], a)


add_piece(head, 92, 127)
add_piece(ahoge, 0, 0)
# 后片 + 远发丝：部分被遮挡，作为弱约束先单独统计
back_edge = np.zeros((H, W), np.float32)
e, a = A.edges_and_mask(back, 128)
back_edge[:] = e

# 3) chamfer 搜索（复用 align_chamfer2 的 search，但输入是合并画布）
ref, dt, ra = A.prepare_ref()
rgba_merged = np.dstack([np.full((H, W, 3), 128, np.uint8), (merged_alpha * 255).astype(np.uint8)])
# 用自定义 edge 的 search：
def search_with_edge(edge, alpha, scales, penalty=60.0, ref_dt=None, ref_alpha=None):
    ref_dt = ref_dt if ref_dt is not None else dt
    ref_alpha = ref_alpha if ref_alpha is not None else ra
    Hr, Wr = ref_dt.shape
    ys, xs = np.nonzero(alpha > 0)
    bx0, by0, bx1, by1 = xs.min(), ys.min(), xs.max() + 1, ys.max() + 1
    e0 = edge[by0:by1, bx0:bx1]; a0 = alpha[by0:by1, bx0:bx1]
    ch, cw = e0.shape
    best = []
    for s in scales:
        tw, th = int(round(cw * s)), int(round(ch * s))
        if tw >= Wr or th >= Hr:
            continue
        e = cv2.resize(e0, (tw, th), interpolation=cv2.INTER_AREA)
        e = (e > 0.25).astype(np.float32)
        a = (cv2.resize(a0, (tw, th), interpolation=cv2.INTER_AREA) > 0.5).astype(np.float32)
        sc = cv2.matchTemplate(ref_dt, e, cv2.TM_CCORR) / max(e.sum(), 1)
        out = cv2.matchTemplate((1 - ref_alpha).astype(np.float32), a, cv2.TM_CCORR) / max(a.sum(), 1)
        total = sc + penalty * out
        mn, mx, mnl, mxl = cv2.minMaxLoc(total)
        x, y = mnl
        best.append((float(mn), float(s), int(x), int(y), float(sc[y, x]), float(out[y, x])))
    best.sort(key=lambda t: t[0])
    return best, (int(bx0), int(by0), int(bx1), int(by1))


scales = np.linspace(0.28, 0.33, 26)
bl, bbox = search_with_edge(merged_edge, merged_alpha, scales)
print("merged bbox", bbox)
for sc, s, x, y, raw, out in bl[:6]:
    tx, ty = x - bbox[0] * s, y - bbox[1] * s
    print(f"  tot={sc:.3f} s={s:.4f} pos=({x},{y}) raw={raw:.2f} out={out:.2f} -> t=({tx:.1f},{ty:.1f})")