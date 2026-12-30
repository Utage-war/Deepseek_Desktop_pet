# -*- coding: utf-8 -*-
"""校验后视图 rig：资源/结构、画布留白、骨骼枢轴与层级、姿态渲染。"""
import sys, os, math
sys.stdout.reconfigure(encoding="utf-8")
HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(os.path.dirname(HERE))
sys.path.insert(0, os.path.join(ROOT, "dragonbones", "back"))
import numpy as np
from PIL import Image
from rig_runtime import BackRig

RIG = os.path.join(ROOT, "dragonbones", "back", "whale_back_rig.json")


def main():
    rig = BackRig(RIG)
    print("canvas %dx%d | bones %d | slots %d" % (rig.canvas_w, rig.canvas_h, len(rig.bones), len(rig.slots)))
    # 1) 结构 & 贴图文件
    names = []
    for b in rig.bones:
        assert b["parent"] is None or b["parent"] in names, ("parent 必须排在子骨之前", b["name"])
        names.append(b["name"])
    for k, v in rig.data["textures"].items():
        p = os.path.normpath(os.path.join(rig.base_dir, v["file"]))
        assert os.path.exists(p), p
        assert list(Image.open(p).size) == v["size"], (k, Image.open(p).size, v["size"])
    for s in rig.slots:
        assert s["bone"] in names and s["texture"] in rig.data["textures"], s["name"]
    assert [s["z"] for s in rig.slots] == list(range(len(rig.slots)))
    print("[OK] schema / texture files / draw order")
    # 2) 静止姿态不出画布
    a = np.asarray(rig.render())[..., 3]
    ys, xs = np.nonzero(a > 16)
    print("rest alpha bbox: x[%d,%d] y[%d,%d] in %dx%d" % (xs.min(), xs.max(), ys.min(), ys.max(), rig.canvas_w, rig.canvas_h))
    assert xs.min() > 0 and ys.min() > 0 and xs.max() < rig.canvas_w - 1 and ys.max() < rig.canvas_h - 1
    assert (a > 128).mean() > 0.4
    print("[OK] rest pose fits canvas")
    # 3) 枢轴不动、子骨随父骨、独立骨骼不串动
    pts0 = rig.posed_points()

    def moved(pose):
        pts = rig.posed_points(pose)
        out = []
        for k in pts:
            d0 = math.hypot(pts[k][0][0] - pts0[k][0][0], pts[k][0][1] - pts0[k][0][1])
            d1 = math.hypot(pts[k][1][0] - pts0[k][1][0], pts[k][1][1] - pts0[k][1][1])
            if max(d0, d1) > 0.5:
                out.append(k)
        return out

    for b in rig.bones:
        for deg in (17, -23):
            pts = rig.posed_points({b["name"]: {"angle": deg}})
            d = math.hypot(pts[b["name"]][0][0] - pts0[b["name"]][0][0], pts[b["name"]][0][1] - pts0[b["name"]][0][1])
            assert d < 1e-6, (b["name"], d, "自转时枢轴必须不动")
    assert set(moved({"head": {"angle": 10}})) == {"head", "ahoge", "ear_L", "ear_R", "hair_front"}
    assert moved({"tail": {"angle": 10}}) == ["tail"]
    assert moved({"bow": {"angle": 10}}) == ["bow"]
    assert len(moved({"root": {"dy": -12}})) == len(pts0)
    print("[OK] pivot invariance & bone hierarchy")
    # 4) 多尺度渲染
    for sc in (1.0, 0.5, 0.33):
        im = rig.render(scale=sc)
        assert im.size == (int(round(rig.canvas_w * sc)), int(round(rig.canvas_h * sc)))
    print("[OK] multi-scale render")


if __name__ == "__main__":
    main()