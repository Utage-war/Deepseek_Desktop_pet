# -*- coding: utf-8 -*-
"""用倒角距离（chamfer）多尺度模板匹配，把各组件对齐到原图侧视参考 ref_side_rgba.png (420x615)。
输出每个组件的 (scale, tx, ty)，含义：ref_x = comp_x * s + tx, ref_y = comp_y * s + ty（comp 为原图像素坐标）。
"""
import sys
sys.stdout.reconfigure(encoding="utf-8")
import cv2, numpy as np, os
from PIL import Image

ROOT = r"E:\projects\whale-pet2"
INSP = os.path.join(ROOT, "tools", "_inspect")
OUT = os.path.join(ROOT, "tools", "side_rig")


def load_rgba(path):
    return np.asarray(Image.open(path).convert("RGBA"))


def preview_rgba(rgba, bgcol=(210, 210, 210)):
    a = rgba[..., 3:4].astype(np.float32) / 255
    bg = np.zeros_like(rgba[..., :3], dtype=np.float32) + np.array(bgcol, np.float32)
    return (rgba[..., :3].astype(np.float32) * a + bg * (1 - a)).astype(np.uint8)


def edge_of(rgba):
    """组件/参考图的前景边缘：Canny(在合成到白底的灰度上) + alpha 轮廓。"""
    g = cv2.cvtColor(preview_rgba(rgba, (255, 255, 255)), cv2.COLOR_RGB2GRAY)
    e = cv2.Canny(g, 40, 110)
    a = (rgba[..., 3] > 128).astype(np.uint8) * 255
    ca, _ = cv2.findContours(a, cv2.RETR_LIST, cv2.CHAIN_APPROX_NONE)
    c = np.zeros_like(a)
    cv2.drawContours(c, ca, -1, 255, 1)
    return ((e > 0) | (c > 0)).astype(np.float32)


def main():
    ref = load_rgba(os.path.join(INSP, "ref_side_rgba.png"))
    H, W = ref.shape[:2]
    ref_edge = edge_of(ref)
    dt = cv2.distanceTransform((1 - ref_edge).astype(np.uint8), cv2.DIST_L2, 3).astype(np.float32)
    # 限制搜索区域：只允许模板完全落在参考画布内
    parts = {
        "head": "侧头发_主体_带脸.png", "body": "侧视身体主体组件_透明底.png", "arm": "侧视手臂组件_透明底.png",
        "leg": "侧视腿部组件.png", "ear": "侧视_鲸鳍耳_透明底.png", "tail": "侧视尾巴组件_透明底.png",
        "hairback": "侧头发_后片.png", "ahoge": "侧头发_呆毛.png", "farstrand": "远发丝.png",
        "hairfull": "test/侧头发.png", "hairmain": "test/侧头发_主体.png",
    }
    results = {}
    for key, fn in parts.items():
        rgba = load_rgba(os.path.join(ROOT, "侧视图", fn))
        a = rgba[..., 3]
        ys, xs = np.nonzero(a > 8)
        bx0, by0, bx1, by1 = xs.min(), ys.min(), xs.max() + 1, ys.max() + 1
        comp = rgba[by0:by1, bx0:bx1]
        ch, cw = comp.shape[:2]
        # 尺度范围：缩放后宽/高不超过参考画布，且至少 12px
        s_min = max(12.0 / cw, 12.0 / ch)
        s_max = min(W / cw, H / ch)
        scales = np.geomspace(s_min, s_max, 90)
        best = []
        for s in scales:
            tw, th = max(2, int(round(cw * s))), max(2, int(round(ch * s)))
            if tw >= W or th >= H:
                continue
            im = cv2.resize(preview_rgba(comp, (255, 255, 255)), (tw, th), interpolation=cv2.INTER_AREA)
            a2 = cv2.resize(a[by0:by1, bx0:bx1], (tw, th), interpolation=cv2.INTER_AREA)
            e = cv2.Canny(cv2.cvtColor(im, cv2.COLOR_RGB2GRAY), 40, 110)
            # alpha 轮廓
            m = (a2 > 128).astype(np.uint8) * 255
            ca, _ = cv2.findContours(m, cv2.RETR_LIST, cv2.CHAIN_APPROX_NONE)
            cc = np.zeros_like(m); cv2.drawContours(cc, ca, -1, 255, 1)
            mask = ((e > 0) | (cc > 0)).astype(np.float32)
            cnt = mask.sum()
            if cnt < 10:
                continue
            res = cv2.matchTemplate(dt, mask, cv2.TM_CCORR)
            res = res / cnt
            mn, mx, mnl, mxl = cv2.minMaxLoc(res)
            best.append((mn, s, mxl[0], mxl[1]))
        best.sort(key=lambda t: t[0])
        top = best[:6]
        print(f"== {key}: bbox=({bx0},{by0},{bx1},{by1}) size={cw}x{ch}")
        for mn, s, x, y in top:
            # 平移：ref = comp*s + t, 其中 comp 坐标以 bbox 左上为原点再加 (bx0,by0)
            tx = x - bx0 * s
            ty = y - by0 * s
            print(f"   score={mn:.2f} s={s:.4f} pos=({x},{y}) -> t=({tx:.1f},{ty:.1f})")
        results[key] = {"bbox": [int(bx0), int(by0), int(bx1), int(by1)], "cand": [{"score": float(mn), "s": float(s), "x": int(x), "y": int(y), "tx": float(x - bx0 * s), "ty": float(y - by0 * s)} for mn, s, x, y in top]}
    import json
    with open(os.path.join(OUT, "align_chamfer.json"), "w", encoding="utf-8") as f:
        json.dump(results, f, ensure_ascii=False, indent=1)


if __name__ == "__main__":
    main()