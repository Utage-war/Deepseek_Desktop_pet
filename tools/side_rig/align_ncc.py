# -*- coding: utf-8 -*-
"""探查4：多尺度 NCC 模板匹配（合成到白底的灰度图），给出每个组件的粗对齐 (s, x, y)。
对含两个部件的图（arm / leg）先用 alpha 连通域拆开分别匹配。
"""
import sys
sys.stdout.reconfigure(encoding="utf-8")
import cv2, numpy as np, os, json
from PIL import Image

ROOT = r"E:\projects\whale-pet2"
INSP = os.path.join(ROOT, "tools", "_inspect")
OUT = os.path.join(ROOT, "tools", "side_rig")


def load_rgba(path):
    return np.asarray(Image.open(path).convert("RGBA"))


def white_comp(rgba):
    a = rgba[..., 3:4].astype(np.float32) / 255
    rgb = rgba[..., :3].astype(np.float32) * a + 255 * (1 - a)
    return rgb.astype(np.uint8)


def split_components(rgba, min_area=2000):
    """按 alpha 连通域拆分，返回 [(x0,y0,x1,y1)]。"""
    m = (rgba[..., 3] > 24).astype(np.uint8)
    m = cv2.morphologyEx(m, cv2.MORPH_CLOSE, np.ones((5, 5), np.uint8))
    n, lab, stats, cent = cv2.connectedComponentsWithStats(m, 8)
    boxes = []
    for i in range(1, n):
        x, y, w, h, area = stats[i]
        if area >= min_area:
            boxes.append((int(x), int(y), int(x + w), int(y + h), int(area)))
    # 合并重叠或距离很近的框（同一部件被断开的情况）
    boxes.sort(key=lambda b: -b[4])
    return boxes


def ncc_scan(comp_rgb, ref_gray, scales, center_only=None):
    """返回 best list: (score, s, x, y)"""
    ch, cw = comp_rgb.shape[:2]
    H, W = ref_gray.shape
    res = []
    for s in scales:
        tw, th = max(4, int(round(cw * s))), max(4, int(round(ch * s)))
        if tw >= W or th >= H:
            continue
        t = cv2.resize(comp_rgb, (tw, th), interpolation=cv2.INTER_AREA)
        g = cv2.cvtColor(t, cv2.COLOR_RGB2GRAY).astype(np.float32)
        r = cv2.matchTemplate(ref_gray, g, cv2.TM_CCOEFF_NORMED)
        mn, mx, mnl, mxl = cv2.minMaxLoc(r)
        res.append((float(mx), float(s), int(mxl[0]), int(mxl[1])))
    res.sort(key=lambda t: -t[0])
    return res[:8]


def main():
    ref = load_rgba(os.path.join(INSP, "ref_side_rgba.png"))
    ref_gray = cv2.cvtColor(white_comp(ref), cv2.COLOR_RGB2GRAY).astype(np.float32)
    H, W = ref_gray.shape

    jobs = {
        "head": ("侧头发_主体_带脸.png", None),
        "body": ("侧视身体主体组件_透明底.png", None),
        "ear": ("侧视_鲸鳍耳_透明底.png", None),
        "tail": ("侧视尾巴组件_透明底.png", None),
        "ahoge": ("侧头发_呆毛.png", None),
        "hairback": ("侧头发_后片.png", None),
        "farstrand": ("远发丝.png", None),
    }
    out = {}
    for key, (fn, _) in jobs.items():
        rgba = load_rgba(os.path.join(ROOT, "侧视图", fn))
        a = rgba[..., 3]
        ys, xs = np.nonzero(a > 8)
        bx0, by0, bx1, by1 = xs.min(), ys.min(), xs.max() + 1, ys.max() + 1
        comp = white_comp(rgba[by0:by1, bx0:bx1])
        ch, cw = comp.shape[:2]
        s_min = max(14.0 / cw, 14.0 / ch)
        s_max = min(W / cw, H / ch) * 0.999
        scales = np.geomspace(s_min, s_max, 140)
        top = ncc_scan(comp, ref_gray, scales)
        print(f"== {key} bbox=({bx0},{by0},{bx1},{by1}) {cw}x{ch}")
        for sc, s, x, y in top[:5]:
            print(f"   ncc={sc:.4f} s={s:.4f} pos=({x},{y}) t=({x-bx0*s:.1f},{y-by0*s:.1f}) size=({cw*s:.0f}x{ch*s:.0f})")
        out[key] = {"bbox": [int(bx0), int(by0), int(bx1), int(by1)], "top": [{"ncc": sc, "s": s, "x": x, "y": y} for sc, s, x, y in top]}

    # 拆件：arm / leg
    for key, fn in (("arm", "侧视手臂组件_透明底.png"), ("leg", "侧视腿部组件.png")):
        rgba = load_rgba(os.path.join(ROOT, "侧视图", fn))
        boxes = split_components(rgba)
        print(f"== {key} boxes={boxes}")
        out[key] = []
        for (x0, y0, x1, y1, area) in boxes:
            comp = white_comp(rgba[y0:y1, x0:x1])
            ch, cw = comp.shape[:2]
            s_min = max(14.0 / cw, 14.0 / ch)
            s_max = min(W / cw, H / ch) * 0.999
            scales = np.geomspace(s_min, s_max, 140)
            top = ncc_scan(comp, ref_gray, scales)
            print(f"   piece bbox=({x0},{y0},{x1},{y1}) area={area} {cw}x{ch}")
            for sc, s, x, y in top[:5]:
                print(f"      ncc={sc:.4f} s={s:.4f} pos=({x},{y}) t=({x-x0*s:.1f},{y-y0*s:.1f}) size=({cw*s:.0f}x{ch*s:.0f})")
            out[key].append({"bbox": [x0, y0, x1, y1], "top": [{"ncc": sc, "s": s, "x": x, "y": y} for sc, s, x, y in top]})
    with open(os.path.join(OUT, "align_ncc.json"), "w", encoding="utf-8") as f:
        json.dump(out, f, ensure_ascii=False, indent=1)


if __name__ == "__main__":
    main()