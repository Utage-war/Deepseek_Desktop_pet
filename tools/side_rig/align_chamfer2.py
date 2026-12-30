# -*- coding: utf-8 -*-
"""受约束的倒角（chamfer）对齐：对每个部件在给定尺度区间内搜索 (s, tx, ty)，
score = 模板边缘点到参考图最近边缘点的平均距离（只在模板 alpha 内的边缘点），
并对落在参考图前景之外的模板像素加惩罚，避免模板跑出角色轮廓。"""
import sys
sys.stdout.reconfigure(encoding="utf-8")
import cv2, numpy as np, os, json
from PIL import Image

ROOT = r"E:\projects\whale-pet2"
INSP = os.path.join(ROOT, "tools", "_inspect")
OUT = os.path.join(ROOT, "tools", "side_rig")


def load_rgba(path):
    return np.asarray(Image.open(path).convert("RGBA"))


def on_white(rgba):
    a = rgba[..., 3:4].astype(np.float32) / 255
    return (rgba[..., :3].astype(np.float32) * a + 255 * (1 - a)).astype(np.uint8)


def on_gray(rgba, col=(110, 120, 140)):
    a = rgba[..., 3:4].astype(np.float32) / 255
    bg = np.zeros(rgba[..., :3].shape, np.float32) + np.array(col, np.float32)
    return (rgba[..., :3].astype(np.float32) * a + bg * (1 - a)).astype(np.uint8)


def edges_and_mask(rgba, thr=128):
    """返回 (edge 0/1 float, alpha 0/1 float)。在灰底上做 Canny，边界用 alpha 轮廓。"""
    g = cv2.cvtColor(on_gray(rgba, (128, 128, 128)), cv2.COLOR_RGB2GRAY)
    e = cv2.Canny(g, 30, 90)
    a = (rgba[..., 3] > thr).astype(np.uint8)
    # 轻微收缩 alpha 的边界，避免把抗锯齿过渡计入
    cont, _ = cv2.findContours(a * 255, cv2.RETR_LIST, cv2.CHAIN_APPROX_NONE)
    cc = np.zeros_like(a)
    cv2.drawContours(cc, cont, -1, 1, 1)
    return ((e > 0) | (cc > 0)).astype(np.float32), a.astype(np.float32)


def prepare_ref():
    ref = load_rgba(os.path.join(INSP, "ref_side_rgba.png"))
    H, W = ref.shape[:2]
    re_, ra = edges_and_mask(ref, 64)
    dt = cv2.distanceTransform((1 - re_).astype(np.uint8), cv2.DIST_L2, 3).astype(np.float32)
    return ref, dt, ra


def chamfer_score_at(dt, ra, edge, alpha, x, y):
    """把 edge/alpha 放到 (x,y)（左上角），返回 (score, 越界比例)。调用方保证不越界。"""
    h, w = edge.shape
    sub = dt[y:y + h, x:x + w]
    e = edge
    cnt = e.sum()
    d = float((sub * e).sum() / max(cnt, 1))
    a = alpha
    out = float((a * (1 - ra[y:y + h, x:x + w])).sum() / max(a.sum(), 1))
    return d, out


def search(ref_dt, ref_alpha, comp_rgba, scales, penalty=60.0, label=""):
    H, W = ref_dt.shape
    a0 = comp_rgba[..., 3]
    ys, xs = np.nonzero(a0 > 8)
    bx0, by0, bx1, by1 = xs.min(), ys.min(), xs.max() + 1, ys.max() + 1
    comp = comp_rgba[by0:by1, bx0:bx1]
    ch, cw = comp.shape[:2]
    best_list = []
    for s in scales:
        tw, th = max(3, int(round(cw * s))), max(3, int(round(ch * s)))
        if tw >= W or th >= H:
            continue
        c = cv2.resize(on_white(comp), (tw, th), interpolation=cv2.INTER_AREA)
        a = cv2.resize((comp[..., 3] > 128).astype(np.uint8) * 255, (tw, th), interpolation=cv2.INTER_AREA)
        g = cv2.cvtColor(c, cv2.COLOR_RGB2GRAY)
        e = (cv2.Canny(g, 30, 90) > 0).astype(np.float32)
        cs, _ = cv2.findContours(a, cv2.RETR_LIST, cv2.CHAIN_APPROX_NONE)
        cc = np.zeros_like(a); cv2.drawContours(cc, cs, -1, 255, 1)
        edge = np.clip(e + (cc > 0).astype(np.float32), 0, 1).astype(np.float32)
        alpha = (a > 128).astype(np.float32)
        if edge.sum() < 20:
            continue
        # 打分图：对 edge 卷积（edge 与 dt 的相关）
        sc = cv2.matchTemplate(ref_dt, edge, cv2.TM_CCORR) / edge.sum()
        # 越界惩罚：模板 alpha 与 (1-ref_alpha) 的相关
        out = cv2.matchTemplate((1 - ref_alpha).astype(np.float32), alpha, cv2.TM_CCORR) / max(alpha.sum(), 1)
        total = sc + penalty * out
        mn, mx, mnl, mxl = cv2.minMaxLoc(total)
        x, y = mnl
        best_list.append((float(mn), float(s), int(x), int(y), float(sc[y, x]), float(out[y, x])))
    best_list.sort(key=lambda t: t[0])
    return best_list, (int(bx0), int(by0), int(bx1), int(by1))


def refine(ref_dt, ref_alpha, comp_rgba, s0, x0, y0, bbox, label="", penalty=60.0):
    """局部细化：在 s0,x0,y0 附近网格搜索。bbox 为 comp 在原始画布中的 bbox(alpha>8)。"""
    H, W = ref_dt.shape
    bx0, by0, bx1, by1 = bbox
    comp = comp_rgba[by0:by1, bx0:bx1]
    best = None
    for s in s0 * (1 + np.linspace(-0.04, 0.04, 17)):
        tw, th = max(3, int(round((bx1 - bx0) * s))), max(3, int(round((by1 - by0) * s)))
        if tw >= W or th >= H:
            continue
        c = cv2.resize(on_white(comp), (tw, th), interpolation=cv2.INTER_AREA)
        a = cv2.resize((comp[..., 3] > 128).astype(np.uint8) * 255, (tw, th), interpolation=cv2.INTER_AREA)
        g = cv2.cvtColor(c, cv2.COLOR_RGB2GRAY)
        e = (cv2.Canny(g, 30, 90) > 0).astype(np.float32)
        cs, _ = cv2.findContours(a, cv2.RETR_LIST, cv2.CHAIN_APPROX_NONE)
        cc = np.zeros_like(a); cv2.drawContours(cc, cs, -1, 255, 1)
        edge = np.clip(e + (cc > 0).astype(np.float32), 0, 1).astype(np.float32)
        alpha = (a > 128).astype(np.float32)
        # 搜索窗口
        rx = int(round(x0 * (s / s0))) + np.arange(-6, 7)
        ry = int(round(y0 * (s / s0))) + np.arange(-6, 7)
        for y in ry:
            for x in rx:
                if x < 0 or y < 0 or x + tw > W or y + th > H:
                    continue
                d, out = chamfer_score_at(ref_dt, ref_alpha, edge, alpha, x, y)
                tot = d + penalty * out
                if best is None or tot < best[0]:
                    best = (tot, float(s), int(x), int(y), d, out)
    return best


def main():
    ref, dt, ra = prepare_ref()
    jobs = json.loads(sys.argv[1]) if len(sys.argv) > 1 else None
    # 默认任务表： name, file, (scale_min, scale_max), n
    tasks = [
        ("head", "侧头发_主体_带脸.png", 0.29, 0.33, 30),
        ("body", "侧视身体主体组件_透明底.png", 0.19, 0.22, 30),
        ("ear", "侧视_鲸鳍耳_透明底.png", 0.10, 0.16, 40),
        ("tail", "侧视尾巴组件_透明底.png", 0.55, 1.05, 50),
        ("arm_near", "侧视手臂组件_透明底.png", 0.11, 0.145, 35),
        ("leg_near", "侧视腿部组件.png", 0.12, 0.16, 40),
        ("ahoge", "侧头发_呆毛.png", 0.28, 0.32, 25),
        ("hairback", "侧头发_后片.png", 0.27, 0.33, 25),
        ("farstrand", "远发丝.png", 0.22, 0.32, 25),
    ]
    results = {}
    for name, fn, smin, smax, n in tasks:
        rgba = load_rgba(os.path.join(ROOT, "侧视图", fn))
        if name == "arm_near":
            rgba = rgba[159:1273, 921:1463]
        if name == "leg_near":
            rgba = rgba[0:1067, 579:1139]
        scales = np.linspace(smin, smax, n)
        bl, bbox = search(dt, ra, rgba, scales, label=name)
        print(f"== {name} bbox={bbox}")
        for sc, s, x, y, raw, outr in bl[:4]:
            print(f"   tot={sc:.3f} s={s:.4f} pos=({x},{y}) raw_chamfer={raw:.2f} out={outr:.2f}")
        results[name] = {"bbox": bbox, "top": [{"tot": sc, "s": s, "x": x, "y": y, "raw": raw, "out": outr} for sc, s, x, y, raw, outr in bl[:4]]}
    with open(os.path.join(OUT, "align_chamfer2.json"), "w", encoding="utf-8") as f:
        json.dump(results, f, ensure_ascii=False, indent=1)


if __name__ == "__main__":
    main()