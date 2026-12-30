# -*- coding: utf-8 -*-
"""局部放大对比：ref | rig | rig 轮廓叠在 ref 上。用法：
python zoom_compare.py <x0> <y0> <x1> <y1> <zoom> <out_name>   （ref 空间坐标 420x615）
"""
import sys, os
sys.stdout.reconfigure(encoding="utf-8")
sys.path.insert(0, os.path.dirname(__file__))
import numpy as np, cv2
from PIL import Image
import side_rig_lib as L
import preview_rig as PR

BOX = (0, 0, 420, 615)
out_name = "cmp_zoom.png"


def main():
    global out_name
    if len(sys.argv) >= 6:
        x0, y0, x1, y1 = map(int, sys.argv[1:5])
        zoom = float(sys.argv[5])
        if len(sys.argv) > 6:
            out_name = sys.argv[6]
        box = (x0, y0, x1, y1)
    else:
        box = (0, 0, 420, 615); zoom = 2
    comp, _ = PR.build(scale=1.0)
    ref = L.ref_rgba()
    ref_comp = L.composite([ref], bg=(255, 255, 255))
    x0, y0, x1, y1 = box
    r = ref_comp[y0:y1, x0:x1]
    c = comp[y0:y1, x0:x1]
    # 轮廓叠加
    gray3 = cv2.cvtColor(cv2.cvtColor(r, cv2.COLOR_RGB2GRAY), cv2.COLOR_GRAY2RGB)
    e = cv2.Canny(cv2.cvtColor(c, cv2.COLOR_RGB2GRAY), 40, 120)
    ov = gray3.copy(); ov[e > 0] = (255, 0, 0)
    # 左右并排
    def z(a): return cv2.resize(a, None, fx=zoom, fy=zoom, interpolation=cv2.INTER_LANCZOS4 if zoom >= 1 else cv2.INTER_AREA)
    rz, cz, oz = z(r), z(c), z(ov)
    gap = np.zeros((rz.shape[0], 8, 3), np.uint8) + 255
    canvas = np.hstack([rz, gap, cz, gap, oz])
    # 网格刻度（原图坐标 = ref + (540,5)）
    canvas = canvas.copy()
    step = 10
    for x in range((x0 // step + 1) * step, x1, step):
        px = int((x - x0) * zoom)
        for off in (0, rz.shape[1] + 8, 2 * (rz.shape[1] + 8)):
            cv2.line(canvas, (off + px, 0), (off + px, canvas.shape[0]), (120, 220, 120), 1)
    for y in range((y0 // step + 1) * step, y1, step):
        py = int((y - y0) * zoom)
        cv2.line(canvas, (0, py), (canvas.shape[1], py), (120, 220, 120), 1)
    for x in range((x0 // 20 + 1) * 20, x1, 20):
        px = int((x - x0) * zoom)
        cv2.putText(canvas, str(x + 540), (px + 2, 12), cv2.FONT_HERSHEY_SIMPLEX, 0.35, (0, 0, 255), 1)
    for y in range((y0 // 20 + 1) * 20, y1, 20):
        py = int((y - y0) * zoom)
        cv2.putText(canvas, str(y + 5), (2, py - 2), cv2.FONT_HERSHEY_SIMPLEX, 0.35, (0, 0, 255), 1)
    out = os.path.join(L.INSP, out_name)
    Image.fromarray(canvas).save(out)
    print("saved", out, canvas.shape)


if __name__ == "__main__":
    main()