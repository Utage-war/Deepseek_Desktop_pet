# -*- coding: utf-8 -*-
"""对各部件的 (s, tx, ty) 做截断倒角坐标下降细化（以 ref 边缘距离为目标 + 背景惩罚）。
输出建议参数，不直接改 params.py。"""
import sys, os
sys.stdout.reconfigure(encoding="utf-8")
sys.path.insert(0, os.path.dirname(__file__))
import numpy as np, cv2
import side_rig_lib as L
import params as P

dt, ra = L.dt_of_ref()
T = 4.0


def points_for(entry):
    """返回 (px, py) 在文件坐标系下的边缘点（crop 生效时只取 crop 内点）。"""
    rgba = L.load_part(entry["file"])
    px, py = L.comp_edges_points(rgba, step=1)
    crop = entry.get("crop")
    if crop:
        x0, y0, x1, y1 = crop
        m = (px >= x0) & (px < x1) & (py >= y0) & (py < y1)
        px, py = px[m], py[m]
    # 抽稀
    st = max(1, len(px) // 6000)
    return px[::st].astype(np.float32), py[::st].astype(np.float32)


def score(px, py, s, tx, ty):
    X = px * s + tx; Y = py * s + ty
    d = L.sample_dt(dt, X, Y)
    sc = np.minimum(d, T).mean()
    xi = np.clip(np.round(X).astype(int), 0, L.REF_W - 1); yi = np.clip(np.round(Y).astype(int), 0, L.REF_H - 1)
    outfrac = 1.0 - ra[yi, xi].mean()
    return float(sc + 40 * outfrac), float(sc), float(outfrac)


def refine(px, py, s, tx, ty, ds=0.01, dt_=1.5):
    best = (score(px, py, s, tx, ty)[0], s, tx, ty)
    steps_s, steps_t = ds, dt_
    for it in range(8):
        improved = True
        while improved:
            improved = False
            for cs in (best[1] * (1 - steps_s), best[1] * (1 + steps_s)):
                # 围绕点云质心缩放，减少与平移的耦合
                cx, cy = px.mean(), py.mean()
                ntx = best[2] + (best[1] - cs) * cx
                nty = best[3] + (best[1] - cs) * cy
                v = score(px, py, cs, ntx, nty)[0]
                if v < best[0] - 1e-4:
                    best = (v, cs, ntx, nty); improved = True
            for d in (-steps_t, steps_t):
                for cand in ((best[1], best[2] + d, best[3]), (best[1], best[2], best[3] + d)):
                    v = score(px, py, *cand)[0]
                    if v < best[0] - 1e-4:
                        best = (v, *cand); improved = True
        steps_s *= 0.5; steps_t *= 0.5
    return best


def main():
    print("=== 头部 带脸")
    e = P.PARAMS["head"]
    px, py = points_for(e)
    print(" old", e["s"], e["tx"], e["ty"], score(px, py, e["s"], e["tx"], e["ty"]))
    b = refine(px, py, e["s"], e["tx"], e["ty"])
    print(" new s=%.5f tx=%.2f ty=%.2f  score=%.3f" % (b[1], b[2], b[3], b[0]))

    print("=== 身体")
    e = P.PARAMS["body"]
    px, py = points_for(e)
    print(" old", score(px, py, e["s"], e["tx"], e["ty"]))
    b = refine(px, py, e["s"], e["tx"], e["ty"])
    print(" new s=%.5f tx=%.2f ty=%.2f  score=%.3f" % (b[1], b[2], b[3], b[0]))

    print("=== 耳朵")
    e = P.PARAMS["ear"]
    px, py = points_for(e)
    print(" old", score(px, py, e["s"], e["tx"], e["ty"]))
    b = refine(px, py, e["s"], e["tx"], e["ty"])
    print(" new s=%.5f tx=%.2f ty=%.2f  score=%.3f" % (b[1], b[2], b[3], b[0]))

    print("=== 尾巴")
    e = P.PARAMS["tail"]
    px, py = points_for(e)
    print(" old", score(px, py, e["s"], e["tx"], e["ty"]))
    b = refine(px, py, e["s"], e["tx"], e["ty"], ds=0.02)
    print(" new s=%.5f tx=%.2f ty=%.2f  score=%.3f" % (b[1], b[2], b[3], b[0]))

    print("=== 近臂")
    e = P.PARAMS["arm_near"]
    px, py = points_for(e)
    print(" old", score(px, py, e["s"], e["tx"], e["ty"]))
    b = refine(px, py, e["s"], e["tx"], e["ty"])
    print(" new s=%.5f tx=%.2f ty=%.2f  score=%.3f" % (b[1], b[2], b[3], b[0]))

    print("=== 近腿")
    e = P.PARAMS["leg_near"]
    px, py = points_for(e)
    print(" old", score(px, py, e["s"], e["tx"], e["ty"]))
    b = refine(px, py, e["s"], e["tx"], e["ty"], ds=0.015)
    print(" new s=%.5f tx=%.2f ty=%.2f  score=%.3f" % (b[1], b[2], b[3], b[0]))

    print("=== 头发画布（后片+呆毛+远发丝，canvas 坐标）")
    H, W = L.HAIR_CANVAS
    pts = []
    for fn, ox, oy in (("侧头发_后片.png", 0, 0), ("侧头发_呆毛.png", 0, 0), ("远发丝.png", 215, 953)):
        rgba = L.load_part(fn)
        px, py = L.comp_edges_points(rgba, step=1)
        pts.append((px[::3] + ox, py[::3] + oy))
        if fn != "侧头发_后片.png":
            pts.append((px[::1] + ox, py[::1] + oy))
    px = np.concatenate([p[0] for p in pts]).astype(np.float32)
    py = np.concatenate([p[1] for p in pts]).astype(np.float32)
    s0, tx0, ty0 = P.HAIR["s"], P.HAIR["tx"], P.HAIR["ty"]
    print(" old", s0, tx0, ty0, score(px, py, s0, tx0, ty0))
    b = refine(px, py, s0, tx0, ty0, ds=0.008, dt_=1.5)
    print(" new s=%.5f tx=%.2f ty=%.2f  score=%.3f" % (b[1], b[2], b[3], b[0]))


if __name__ == "__main__":
    main()