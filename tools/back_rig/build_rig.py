# -*- coding: utf-8 -*-
"""生成后视图桌宠骨架 rig JSON + 预览/校验图。
输入：tools/back_rig/refine.json、M_full.npy（配准结果）
输出：dragonbones/back/whale_back_rig.json 及预览图
"""
import sys, os, json, math
sys.stdout.reconfigure(encoding="utf-8")
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))), "dragonbones", "back"))
import numpy as np
from PIL import Image, ImageDraw, ImageFont

ROOT = r"E:\projects\whale-pet2"
BACK = os.path.join(ROOT, "后视图")
TOOL = os.path.join(ROOT, "tools", "back_rig")
INSP = os.path.join(ROOT, "tools", "_inspect")
RIG_DIR = os.path.join(ROOT, "dragonbones", "back")   # 绑骨产物目录（原 后视图/rig，已整理到 dragonbones/back）
SRC_REL = "../../后视图"               # 源素材目录相对 RIG_DIR 的路径
REF_W, REF_H = 980, 1230            # 原图后视区域(955,5)-(1445,620) ×2 的尺寸
OFFSET_X, OFFSET_Y = 26, 12         # 避免后发左侧被裁，给 rig 画布加的统一平移
W, H = REF_W + 52, REF_H + 24       # rig 画布 1032 × 1254
REF_BOX = (955, 5, 1445, 620)  # 原图后视区域
REF_SCALE = 2

# 后头发身后片压缩：接缝以上（发带/蓝蝴蝶结/头顶）保持像素不变，接缝以下平滑纵向压缩到 k，让裙摆露出来
HAIR_BACK_EDIT = dict(k=0.72, seam_rig_y=600.0, band_rig_y=90.0, out_name="hair_back_short.png")

TEX = {
    "hair_back": (SRC_REL + "/后头发_身后片_透明底.png", [1063, 1184]),
    "hair_front": (SRC_REL + "/后头发_身前片_透明底.png", [1373, 1717]),
    "ahoge": (SRC_REL + "/后头发_呆毛_透明底.png", [1063, 1184]),
    "ears": (SRC_REL + "/后视_鲸鳍耳_透明底.png", [1536, 1536]),
    "bow": (SRC_REL + "/后视_白色蝴蝶结_透明底.png", [1536, 1536]),
    "lower": (SRC_REL + "/后视_下半身_透明底.png", [1773, 1330]),
    "tail": (SRC_REL + "/尾巴组件_透明底.png", [322, 196]),
}

# 骨骼：parent-first；pivot/tip 为 rig 静止坐标
BONES = [
    dict(name="root", parent=None, pivot=[453, 1222], tip=[453, 1178],
         desc="地面锚点：两鞋底中点；平移=整只桌宠移动/起跳"),
    dict(name="hip", parent="root", pivot=[450, 805], tip=[450, 752],
         desc="骨盆/裙腰中心；承载下半身、躯干与尾巴"),
    dict(name="spine", parent="hip", pivot=[450, 790], tip=[452, 705],
         desc="腰→胸主干；腰部蝴蝶结挂在其上"),
    dict(name="neck", parent="spine", pivot=[452, 705], tip=[453, 674],
         desc="脖颈短骨；头部经它挂在躯干上"),
    dict(name="head", parent="neck", pivot=[453, 674], tip=[458, 180],
         desc="头部（后发+发带+蓝蝴蝶结整张身后片）；绕颈根旋转=歪头"),
    dict(name="ahoge", parent="head", pivot=[538, 110], tip=[535, 15],
         desc="呆毛；绕发根旋转=弹跳晃动"),
    dict(name="ear_L", parent="head", pivot=[190, 432], tip=[42, 479],
         desc="左鲸鳍耳；绕耳根旋转=扇动"),
    dict(name="ear_R", parent="head", pivot=[706, 432], tip=[888, 476],
         desc="右鲸鳍耳；绕耳根旋转=扇动"),
    dict(name="hair_front", parent="head", pivot=[456, 690], tip=[459, 1045],
         desc="身前片（浅蓝波浪发尾层）；绕顶部发根旋转=发尾摆动"),
    dict(name="bow", parent="spine", pivot=[447, 830], tip=[440, 985],
         desc="腰后白色大蝴蝶结；绕结心旋转=飘带摆动"),
    dict(name="tail", parent="hip", pivot=[455, 888], tip=[803, 953],
         desc="鲸尾（整张刚性片）；绕尾根旋转=摆尾"),
]

# 绘制顺序：从后到前
# 遮挡关系（用户指定）：蝴蝶结挡住尾巴；后头发身后片挡住下半身；下半身挡住头发身前片。
# 另：双耳在头发后面；呆毛压在发带前；尾巴压在裙/后发前；蝴蝶结在最前。
SLOTS = [
    dict(name="ear_L", bone="ear_L", texture="ears", src_rect=[97, 506, 618, 518],
         desc="左耳：在头发后面，仅外侧可见"),
    dict(name="ear_R", bone="ear_R", texture="ears", src_rect=[824, 506, 617, 518],
         desc="右耳：在头发后面，仅外侧可见"),
    dict(name="hair_front", bone="hair_front", texture="hair_front", desc="身前片浅蓝发尾层：在最后层，被下半身挡住"),
    dict(name="lower", bone="hip", texture="lower", desc="下半身：裙+腿+鞋（单张）；挡住身前片，被后发挡住"),
    dict(name="hair_back", bone="head", texture="hair_back", desc="后头发身后片：含发带与蓝蝴蝶结；挡住下半身（下半段纵向压缩 k=0.72，露出裙摆）"),
    dict(name="ahoge", bone="ahoge", texture="ahoge", desc="呆毛：压在发带前方"),
    dict(name="tail", bone="tail", texture="tail", desc="鲸尾：压在裙/后发前方，被蝴蝶结挡住"),
    dict(name="bow", bone="bow", texture="bow", desc="腰后白色蝴蝶结：最前层，挡住尾巴"),
]


def sim_matrix(s, rot_deg, tx, ty):
    th = math.radians(rot_deg)
    c, sn = math.cos(th), math.sin(th)
    return np.array([[s * c, -s * sn, tx], [s * sn, s * c, ty], [0, 0, 1.0]], np.float64)


def to_slot_matrix(M, src_rect=None):
    """把 full-image -> rig 的 3x3 矩阵转成局部裁剪坐标 -> rig 的 6 元组 [a,b,c,d,tx,ty]"""
    M = M.copy()
    if src_rect is not None:
        rx, ry = src_rect[0], src_rect[1]
        M = M @ np.array([[1, 0, rx], [0, 1, ry], [0, 0, 1.0]], np.float64)
    return [round(float(M[0, 0]), 6), round(float(M[0, 1]), 6),
            round(float(M[1, 0]), 6), round(float(M[1, 1]), 6),
            round(float(M[0, 2]), 3), round(float(M[1, 2]), 3)]


def make_hair_back_short(src_path, out_path, matrix, seam_rig_y, band_rig_y, k):
    """按 slot 的矩阵把纹理局部 y 映射到 rig y，仅对接缝 y 以下做平滑纵向压缩。

    保持顶部（发带、蓝蝴蝶结、头顶）原像素不变；输出画布/尺寸不变，
    压缩后的发尾上移，原画布底部多出的行透明。
    """
    src = Image.open(src_path).convert("RGBA")
    arr = np.asarray(src)
    H, W = arr.shape[:2]
    # 当前 matrix 无旋转、等比：rig_y = s * src_y + ty
    s = math.hypot(float(matrix[0]), float(matrix[2]))
    ty = float(matrix[5])
    assert abs(float(matrix[1])) < 1e-6 and abs(float(matrix[2])) < 1e-6, "仅支持无旋转 matrix"
    a = (seam_rig_y - ty) / s
    wb = band_rig_y / s
    v = np.arange(H, dtype=np.float64)
    u = np.clip((v - a) / wb, 0.0, 1.0)
    smooth = u * u * (3.0 - 2.0 * u)          # 接缝带内平滑过渡 1 -> k
    f = 1.0 - (1.0 - k) * smooth             # 每个源行的纵向输出步长
    yout = np.cumsum(f) - f[0]
    maxy = yout[-1]
    ys = np.arange(int(np.ceil(maxy)) + 1)
    valid = ys <= maxy + 1e-6
    src_y = np.interp(ys, yout, v)
    arr_f = arr.astype(np.float32) / 255.0
    al = arr_f[..., 3:4]
    pm = np.concatenate([arr_f[..., :3] * al, al], axis=2)  # 预乘 alpha 双线性采样，避免透明边发黑
    y0 = np.floor(src_y).astype(int)
    fr = (src_y - y0).astype(np.float32)[:, None, None]
    rows = pm[np.clip(y0, 0, H - 1)] * (1 - fr) + pm[np.clip(y0 + 1, 0, H - 1)] * fr
    rows[~valid] = 0
    oa = rows[..., 3:4]
    rgb = np.where(oa > 1e-4, rows[..., :3] / np.maximum(oa, 1e-4), 0.0)
    out = np.zeros_like(arr)
    n = len(ys)
    out[:n, ..., :3] = np.clip(rgb * 255.0 + 0.5, 0, 255).astype(np.uint8)
    out[:n, ..., 3] = np.clip(oa[..., 0] * 255.0 + 0.5, 0, 255).astype(np.uint8)
    Image.fromarray(out, "RGBA").save(out_path)
    return [W, H]


def build():
    res = json.load(open(os.path.join(TOOL, "refine.json"), encoding="utf-8"))
    Mf = np.load(os.path.join(TOOL, "M_full.npy"))
    mats_full = {
        "hair_back": sim_matrix(res["hair_back"]["s"], res["hair_back"]["rot"], res["hair_back"]["tx"], res["hair_back"]["ty"]),
        "hair_front": np.vstack([Mf, [0, 0, 1.0]]),
        "ahoge": sim_matrix(res["ahoge"]["s"], res["ahoge"]["rot"], res["ahoge"]["tx"], res["ahoge"]["ty"]),
        "ear_L": sim_matrix(res["ear_left_win"]["s"], res["ear_left_win"]["rot"], res["ear_left_win"]["tx"], res["ear_left_win"]["ty"]),
        "ear_R": sim_matrix(res["ear_right_win"]["s"], res["ear_right_win"]["rot"], res["ear_right_win"]["tx"], res["ear_right_win"]["ty"]),
        "bow": sim_matrix(res["bow"]["s"], res["bow"]["rot"], res["bow"]["tx"], res["bow"]["ty"]),
        "lower": sim_matrix(res["lower_iou"]["s"], res["lower_iou"]["rot"], res["lower_iou"]["tx"], res["lower_iou"]["ty"]),
        "tail": sim_matrix(res["tail"]["s"], res["tail"]["rot"], res["tail"]["tx"], res["tail"]["ty"]),
    }
    bones_out = []
    for b in BONES:
        pv = [b["pivot"][0] + OFFSET_X, b["pivot"][1] + OFFSET_Y]
        tp = [b["tip"][0] + OFFSET_X, b["tip"][1] + OFFSET_Y]
        length = round(math.hypot(tp[0] - pv[0], tp[1] - pv[1]), 2)
        bones_out.append({
            "name": b["name"], "parent": b["parent"],
            "pivot": [int(pv[0]), int(pv[1])], "tip": [int(tp[0]), int(tp[1])],
            "rest_rotation": 0.0, "length": length, "description": b["desc"],
        })
    slots_out = []
    for z, s in enumerate(SLOTS):
        key = s["name"]
        M = mats_full[key].copy()
        M[0, 2] += OFFSET_X
        M[1, 2] += OFFSET_Y
        item = {
            "z": z, "name": key, "bone": s["bone"], "texture": s["texture"],
            "matrix": to_slot_matrix(M, s.get("src_rect")),
            "description": s["desc"],
        }
        if s.get("src_rect") is not None:
            item["src_rect"] = s["src_rect"]
        slots_out.append(item)
    os.makedirs(RIG_DIR, exist_ok=True)
    # 后发压缩版贴图：以原图 后头发_身后片_透明底.png 为源生成派生贴图，不改原文件
    hb_slot = next(s for s in slots_out if s["name"] == "hair_back")
    hb_out = os.path.join(RIG_DIR, HAIR_BACK_EDIT["out_name"])
    hb_size = make_hair_back_short(
        os.path.join(BACK, "后头发_身后片_透明底.png"), hb_out, hb_slot["matrix"],
        HAIR_BACK_EDIT["seam_rig_y"], HAIR_BACK_EDIT["band_rig_y"], HAIR_BACK_EDIT["k"])
    textures_out = {k: {"file": v[0], "size": v[1]} for k, v in TEX.items()}
    textures_out["hair_back"] = {"file": HAIR_BACK_EDIT["out_name"], "size": hb_size}
    rig = {
        "format": "whale-pet-rig",
        "version": 1,
        "name": "鲸鱼女仆_后视图",
        "description": "由 后视图/ 下 7 张透明底 PNG 配准并绑定的 2D 刚性切件骨架；rig 坐标=原图三视图后视区(955,5)-(1445,620) 放大 2 倍后整体平移 (+26,+12)，画布 1032×1254。hair_back 下半段纵向压缩到 72% 以露出裙摆。",
        "coordinate_system": {
            "units": "px", "origin": "top-left", "x": "right", "y": "down",
            "positive_rotation": "clockwise",
            "rig_space_source_box_in_original": list(REF_BOX),
            "rig_space_upscale": REF_SCALE,
            "rig_space_offset": [OFFSET_X, OFFSET_Y],
        },
        "canvas": {"width": W, "height": H},
        "root": "root",
        "anchor": [453 + OFFSET_X, 1222 + OFFSET_Y],
        "textures": textures_out,
        "edits": {
            "hair_back": {
                "source": SRC_REL + "/后头发_身后片_透明底.png",
                "output": HAIR_BACK_EDIT["out_name"],
                "method": "smooth_vertical_compress_below_seam",
                "k": HAIR_BACK_EDIT["k"],
                "seam_rig_y": HAIR_BACK_EDIT["seam_rig_y"],
                "band_rig_y": HAIR_BACK_EDIT["band_rig_y"],
                "note": "接缝以上（发带/蓝蝴蝶结/头顶）像素不变；接缝以下平滑纵向压缩到 k，发尾上移露出裙摆",
            }
        },
        "bones": bones_out,
        "slots": slots_out,
    }
    out_json = os.path.join(RIG_DIR, "whale_back_rig.json")
    with open(out_json, "w", encoding="utf-8") as f:
        json.dump(rig, f, ensure_ascii=False, indent=2)
    print("wrote", out_json)
    return rig, out_json


def font(size, bold=False):
    cands = [r"C:\Windows\Fonts\msyhbd.ttc" if bold else r"C:\Windows\Fonts\msyh.ttc",
             r"C:\Windows\Fonts\simhei.ttf", r"C:\Windows\Fonts\arial.ttf"]
    for p in cands:
        if os.path.exists(p):
            try:
                return ImageFont.truetype(p, size)
            except Exception:
                pass
    return ImageFont.load_default()


def get_originals():
    im = Image.open(os.path.join(ROOT, "原图三视图.png")).convert("RGB")
    c = im.crop(REF_BOX)
    return c.resize((c.width * REF_SCALE, c.height * REF_SCALE), Image.LANCZOS)


BONE_COLORS = {
    "root": (255, 196, 0), "hip": (255, 120, 40), "spine": (255, 90, 60), "neck": (255, 70, 90),
    "head": (240, 50, 110), "ahoge": (255, 210, 0), "ear_L": (170, 90, 255), "ear_R": (170, 90, 255),
    "hair_front": (0, 190, 190), "bow": (255, 90, 200), "tail": (40, 190, 90),
}


def draw_bones_overlay(rig, out_path):
    base = rig.render(background=(242, 244, 249)).convert("RGB")
    d = ImageDraw.Draw(base, "RGBA")
    f = font(17, True)
    pts = rig.posed_points()
    for b in rig.bones:
        name = b["name"]
        (px, py), (tx, ty) = pts[name]
        col = BONE_COLORS.get(name, (255, 60, 60))
        # 骨骼杆：带白边
        d.line([(px, py), (tx, ty)], fill=(255, 255, 255, 230), width=7)
        d.line([(px, py), (tx, ty)], fill=col + (255,), width=4)
        # 末端三角(骨尖)
        vx, vy = tx - px, ty - py
        L = math.hypot(vx, vy) or 1.0
        ux, uy = vx / L, vy / L
        nx, ny = -uy, ux
        if L > 8:
            tip = [(tx, ty), (tx - ux * 12 + nx * 6, ty - uy * 12 + ny * 6), (tx - ux * 12 - nx * 6, ty - uy * 12 - ny * 6)]
            d.polygon(tip, fill=col + (255,))
        # 关节
        r = 8
        d.ellipse([px - r - 2, py - r - 2, px + r + 2, py + r + 2], fill=(255, 255, 255, 255))
        d.ellipse([px - r, py - r, px + r, py + r], fill=col + (255,))
        d.ellipse([px - 3, py - 3, px + 3, py + 3], fill=(255, 255, 255, 255))
        # 标签（逐骨手工偏移，避免躯干中线处互相压住）
        label = name
        tb = d.textbbox((0, 0), label, font=f)
        tw, th = tb[2] - tb[0], tb[3] - tb[1]
        OFF = {"root": (12, -4), "hip": (-72, -6), "spine": (14, -10), "neck": (-70, -10),
               "head": (-68, -22), "hair_front": (16, 8), "bow": (14, 4), "tail": (14, 2),
               "ahoge": (12, 0), "ear_L": (12, -10), "ear_R": (12, -10)}
        ox, oy = OFF.get(name, (12, -10))
        lx = int(min(max(px + ox, 4), W - tw - 12))
        ly = int(min(max(py + oy, 4), H - th - 8))
        d.rounded_rectangle([lx - 5, ly - 3, lx + tw + 5, ly + th + 4], radius=5, fill=(20, 24, 36, 200))
        d.text((lx, ly - 1), label, font=f, fill=(255, 255, 255, 255))
    base.save(out_path)
    print("wrote", out_path)


def make_previews(rig):
    # 1) 透明底静止姿态
    rest_rgba = rig.render()
    rest_rgba.save(os.path.join(RIG_DIR, "预览_静止姿态_透明底.png"))
    # 2) 原图对照
    orig_pad = Image.new("RGB", (W, H), (246, 246, 249))
    orig_pad.paste(get_originals(), (OFFSET_X, OFFSET_Y))
    right = rig.render(background=(245, 246, 250)).convert("RGB")
    top = 46
    sbs = Image.new("RGB", (W * 2 + 24, H + top), (255, 255, 255))
    sbs.paste(orig_pad, (0, top)); sbs.paste(right, (W + 24, top))
    d = ImageDraw.Draw(sbs)
    f = font(24, True)
    d.text((16, 8), "原图三视图 · 后视区（2x）", font=f, fill=(30, 34, 48))
    d.text((W + 40, 8), "Python 骨架静止姿态（rig 画布 1032×1254，2x + 留白）", font=f, fill=(30, 34, 48))
    d.line([(W + 11, 0), (W + 11, H + top)], fill=(220, 224, 232), width=2)
    sbs.save(os.path.join(RIG_DIR, "预览_原图对照.png"))
    print("wrote 预览_原图对照.png")
    # 3) 骨骼叠加
    draw_bones_overlay(rig, os.path.join(RIG_DIR, "预览_骨骼叠加.png"))
    # 4) 姿态测试
    poses = [
        ("① 静止姿态 rest", {}),
        ("② 歪头+8°｜呆毛-14°｜耳朵+10°/-10°",
         {"head": {"angle": 8}, "ahoge": {"angle": -14}, "ear_L": {"angle": 10}, "ear_R": {"angle": -10}, "hair_front": {"angle": 2}}),
        ("③ 耳朵扇动+14°/-14°｜头部-3°",
         {"head": {"angle": -3}, "ear_L": {"angle": 14}, "ear_R": {"angle": -14}, "ahoge": {"angle": 8}}),
        ("④ 摆尾+10°｜蝴蝶结-6°｜身体-2°",
         {"hip": {"angle": -2}, "tail": {"angle": 10}, "bow": {"angle": -6}, "hair_front": {"angle": -3}}),
        ("⑤ 起跳dy-16｜前倾4°｜呆毛+16°｜尾-12°",
         {"root": {"dy": -16}, "hip": {"angle": 2}, "spine": {"angle": 4}, "head": {"angle": -5}, "ahoge": {"angle": 16}, "hair_front": {"angle": 3}, "tail": {"angle": -12}, "bow": {"angle": 5}}),
        ("⑥ 组合：歪头6°｜耳±12°｜呆毛-12°｜尾12°｜结4°",
         {"root": {"dy": -8}, "hip": {"angle": -3}, "spine": {"angle": 3}, "neck": {"angle": 2}, "head": {"angle": 6}, "ahoge": {"angle": -12}, "ear_L": {"angle": 12}, "ear_R": {"angle": -12}, "hair_front": {"angle": -4}, "bow": {"angle": 4}, "tail": {"angle": 12}}),
    ]
    sc = 0.52
    cw, ch = int(round(W * sc)), int(round(H * sc))
    pad, label_h = 16, 40
    cols, rows = 3, 2
    sheet = Image.new("RGB", (cols * cw + (cols + 1) * pad, rows * (ch + label_h) + (rows + 1) * pad), (250, 251, 253))
    d = ImageDraw.Draw(sheet)
    f = font(19, True)
    for i, (label, pose) in enumerate(poses):
        r, c = divmod(i, cols)
        x = pad + c * (cw + pad); y = pad + r * (ch + label_h + pad)
        cell = rig.render(pose, scale=sc, background=(240, 243, 249))
        sheet.paste(cell, (x, y + label_h))
        d.rectangle([x, y + label_h, x + cw - 1, y + label_h + ch - 1], outline=(214, 220, 230), width=1)
        d.text((x + 2, y + 8), label, font=f, fill=(32, 38, 54))
    sheet.save(os.path.join(RIG_DIR, "预览_姿态测试.png"))
    print("wrote 预览_姿态测试.png")


if __name__ == "__main__":
    rig_data, out_json = build()
    from rig_runtime import BackRig
    rig = BackRig(out_json)
    make_previews(rig)
