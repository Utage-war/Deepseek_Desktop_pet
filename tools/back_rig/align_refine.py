# -*- coding: utf-8 -*-
"""后视图部件 -> 原图后视区域(rig 2x 坐标系) 相似变换精配准。
纯 numpy/cv2/PIL。评分 = 颜色稳健均值 + 边缘倒角 + 出界惩罚，模式搜索优化 (s, rot, tx, ty)。
"""
import sys, os, json, math
sys.stdout.reconfigure(encoding="utf-8")
import cv2, numpy as np
from PIL import Image

ROOT = r"E:\projects\whale-pet2"
BACK = os.path.join(ROOT, "后视图")
OUT = os.path.join(ROOT, "tools", "back_rig")
INSP = os.path.join(ROOT, "tools", "_inspect")
REF_BOX = (955, 5, 1445, 620)
REF_SCALE = 2
W, H = 980, 1230


def load_ref():
    im = Image.open(os.path.join(ROOT, "原图三视图.png")).convert("RGB")
    c = im.crop(REF_BOX).resize(((REF_BOX[2] - REF_BOX[0]) * REF_SCALE, (REF_BOX[3] - REF_BOX[1]) * REF_SCALE), Image.LANCZOS)
    rgb = np.asarray(c).astype(np.float32)
    gray = cv2.cvtColor(rgb.astype(np.uint8), cv2.COLOR_RGB2GRAY)
    edges = cv2.Canny(gray, 40, 110)
    # 去掉外阴影干扰？保留即可
    dt = cv2.distanceTransform((edges == 0).astype(np.uint8), cv2.DIST_L2, 3).astype(np.float32)
    fg = (np.abs(rgb - 255).max(axis=2) > 16).astype(np.uint8)
    dt_fg = cv2.distanceTransform(1 - fg, cv2.DIST_L2, 3).astype(np.float32)  # 到前景的距离(前景内=0)
    return rgb, dt, dt_fg


class Part:
    def __init__(self, path, roi=None, max_pts=45000, seed=0):
        rgba = np.asarray(Image.open(path).convert("RGBA"))
        if roi is not None:
            x0, y0, x1, y1 = roi
            m = np.zeros(rgba.shape[:2], bool); m[y0:y1, x0:x1] = True
            rgba = rgba.copy(); rgba[~m, 3] = 0
        self.rgba = rgba
        a = rgba[..., 3]
        self.alpha = a.astype(np.float32) / 255.0
        rgb = rgba[..., :3].astype(np.float32)
        # 前景合成到中灰 (避免透明白边)
        comp = rgb * self.alpha[..., None] + np.array([128, 128, 128], np.float32) * (1 - self.alpha[..., None])
        self.rgb = comp
        bgr = cv2.cvtColor(comp.astype(np.uint8), cv2.COLOR_RGB2BGR)
        g = cv2.cvtColor(bgr, cv2.COLOR_BGR2GRAY)
        self.edge_mask = cv2.Canny(g, 35, 95) > 0
        # 轮廓点
        cnt, _ = cv2.findContours((a > 128).astype(np.uint8), cv2.RETR_LIST, cv2.CHAIN_APPROX_NONE)
        cm = np.zeros(a.shape, np.uint8)
        cv2.drawContours(cm, cnt, -1, 1, 1)
        self.contour_mask = cm > 0
        ys, xs = np.nonzero(a > 230)
        rng = np.random.default_rng(seed)
        if len(xs) > max_pts:
            idx = rng.choice(len(xs), max_pts, replace=False)
            xs, ys = xs[idx], ys[idx]
        self.fx = xs.astype(np.float32); self.fy = ys.astype(np.float32)
        self.fc = self.rgb[ys, xs]
        ys, xs = np.nonzero(self.edge_mask & (a > 128))
        if len(xs) > 30000:
            idx = rng.choice(len(xs), 30000, replace=False)
            xs, ys = xs[idx], ys[idx]
        self.ex = xs.astype(np.float32); self.ey = ys.astype(np.float32)
        ys, xs = np.nonzero(self.contour_mask)
        if len(xs) > 15000:
            idx = rng.choice(len(xs), 15000, replace=False)
            xs, ys = xs[idx], ys[idx]
        self.cx = xs.astype(np.float32); self.cy = ys.astype(np.float32)

    def warp_points(self, p):
        s, rot_deg, tx, ty = p
        th = math.radians(rot_deg); c, sn = math.cos(th), math.sin(th)
        a, b = s * c, -s * sn
        c2, d = s * sn, s * c
        return a, b, c2, d, tx, ty


def sample(img, x, y):
    xi = np.rint(x).astype(np.int32); yi = np.rint(y).astype(np.int32)
    ok = (xi >= 0) & (xi < img.shape[1]) & (yi >= 0) & (yi < img.shape[0])
    out = np.zeros((len(x),) + img.shape[2:], np.float32)
    out[ok] = img[yi[ok], xi[ok]]
    return out, ok


def score_part(part, p, ref, dt, dt_fg, color_trim=0.55, chamfer_trim=0.6):
    a, b, c, d, tx, ty = part.warp_points(p)
    # 颜色项
    X = a * part.fx + b * part.fy + tx
    Y = c * part.fx + d * part.fy + ty
    col, ok = sample(ref, X, Y)
    cd = np.sqrt(((col - part.fc) ** 2).sum(axis=1)) / 2.0
    cd[~ok] = 60.0
    cd.sort()
    kc = max(1, int(len(cd) * color_trim))
    s_color = float(cd[:kc].mean())
    # 边缘倒角项
    Xe = a * part.ex + b * part.ey + tx
    Ye = c * part.ex + d * part.ey + ty
    Xi = np.rint(Xe).astype(np.int32); Yi = np.rint(Ye).astype(np.int32)
    ok = (Xi >= 0) & (Xi < W) & (Yi >= 0) & (Yi < H)
    de = np.full(len(Xe), 25.0, np.float32)
    de[ok] = np.minimum(dt[Yi[ok], Xi[ok]], 25.0)
    de.sort()
    ke = max(1, int(len(de) * chamfer_trim))
    s_edge = float(de[:ke].mean())
    # 轮廓点落出前景惩罚
    Xc = a * part.cx + b * part.cy + tx
    Yc = c * part.cx + d * part.cy + ty
    dc, okc = sample(dt_fg[..., None], Xc, Yc)
    dc = dc[:, 0]; dc[~okc] = 15.0
    dc.sort()
    kcc = max(1, int(len(dc) * 0.85))
    s_out = float(dc[:kcc].mean())
    return s_color, s_edge, s_out


def total(part, p, ref, dt, dt_fg):
    sc, se, so = score_part(part, p, ref, dt, dt_fg)
    return sc + 1.5 * se + 1.2 * so, (sc, se, so)


def pattern_search(part, p0, ref, dt, dt_fg, label="", steps=(0.02, 2.0, 8.0, 8.0), min_steps=(0.002, 0.15, 0.4, 0.4), max_iter=60, verbose=True):
    p = list(p0)
    st = list(steps)
    best, parts = total(part, p, ref, dt, dt_fg)
    if verbose:
        print(f"[{label}] init p={['%.4f' % v for v in p]} score={best:.3f} {parts}")
    for it in range(max_iter):
        improved = False
        for k in range(4):
            for sign in (1, -1):
                q = list(p); q[k] += sign * st[k]
                if k == 0 and q[k] <= 0.02: continue
                val, pp = total(part, q, ref, dt, dt_fg)
                if val < best - 1e-5:
                    best, parts, p = val, pp, q; improved = True
        if not improved:
            if all(st[i] <= min_steps[i] for i in range(4)):
                break
            st = [max(min_steps[i], st[i] * 0.5) for i in range(4)]
    if verbose:
        print(f"[{label}] final p={['%.4f' % v for v in p]} score={best:.3f} {parts}")
    return p, best, parts


def warp_preview(part_img_rgba, p, out_path, ref_rgb=None, alpha=0.6):
    s, rot, tx, ty = p
    th = math.radians(rot); c, sn = math.cos(th), math.sin(th)
    M = np.float32([[s * c, -s * sn, tx], [s * sn, s * c, ty]])
    rgba = part_img_rgba
    wrgb = cv2.warpAffine(rgba[..., :3], M, (W, H), flags=cv2.INTER_LINEAR, borderValue=(255, 255, 255))
    wa = cv2.warpAffine(rgba[..., 3], M, (W, H), flags=cv2.INTER_LINEAR, borderValue=0)
    if ref_rgb is None:
        base = np.full((H, W, 3), 235, np.float32)
    else:
        base = ref_rgb
    al = (wa.astype(np.float32) / 255 * alpha)[..., None]
    comp = (wrgb.astype(np.float32) * al + base * (1 - al)).astype(np.uint8)
    cv2.imwrite(out_path, comp[:, :, ::-1])


if __name__ == "__main__":
    ref, dt, dt_fg = load_ref()
    print("ref loaded; fg frac=%.3f" % ((dt_fg == 0).mean()))
    which = sys.argv[1] if len(sys.argv) > 1 else "all"
    inits = {
        "hair_back": (0.9161, 0.0, -17.5, 18.3),
        "lower": (0.3669, -1.33, 116.6, 751.7),
        "tail": (1.9976, -0.02, 342.7, 752.8),
        "ahoge": (0.795, 0.0, 49.0, 15.0),
        "bow": (0.231, 0.7, 273.6, 712.0),
        "ear_left": (0.42, 8.0, 56.0, 86.0),
        "ear_right": (0.42, -8.0, 235.0, 175.0),
    }
    files = {
        "hair_back": ("后头发_身后片_透明底.png", None),
        "lower": ("后视_下半身_透明底.png", None),
        "tail": ("尾巴组件_透明底.png", None),
        "ahoge": ("后头发_呆毛_透明底.png", None),
        "bow": ("后视_白色蝴蝶结_透明底.png", None),
        "ear_left": ("后视_鲸鳍耳_透明底.png", (0, 0, 768, 1536)),
        "ear_right": ("后视_鲸鳍耳_透明底.png", (768, 0, 1536, 1536)),
    }
    keys = list(files) if which == "all" else which.split(",")
    resf = os.path.join(OUT, "refine.json")
    res = json.load(open(resf, encoding="utf-8")) if os.path.exists(resf) else {}
    for key in keys:
        fn, roi = files[key]
        part = Part(os.path.join(BACK, fn), roi=roi)
        p, best, parts = pattern_search(part, inits[key], ref, dt, dt_fg, label=key)
        res[key] = {"s": p[0], "rot": p[1], "tx": p[2], "ty": p[3], "score": best, "parts": parts,
                    "file": fn, "roi": roi}
        rgba = np.asarray(Image.open(os.path.join(BACK, fn)).convert("RGBA"))
        if roi:
            x0, y0, x1, y1 = roi
            r2 = rgba.copy(); r2[:, :x0, 3] = 0; r2[:, x1:, 3] = 0; rgba = r2
        warp_preview(rgba, p, os.path.join(INSP, f"ref_{key}.png"), ref_rgb=ref)
        json.dump(res, open(resf, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
