# -*- coding: utf-8 -*-
r"""侧视图绑骨数据生成器：把 侧视图/*.png 对齐后的组件输出为 DragonBones 5.5 数据。

输出目录 E:\projects\whale-pet2\dragonbones\side\ :
  whale_side_ske.json / whale_side_tex.json / whale_side_tex.png
  parts/00_leg_far.png ...（原生分辨率裁切贴图）
  rig_manifest.json、侧视图_骨架.json

坐标系：
  ref  = 原图三视图侧视区域的裁切 (540,5)-(960,620)，420x615，y 向下
  骨架坐标 = ref - ANCHOR_REF（原点在脚底中心，root 骨骼在 (0,0)）
  原图像素 = ref + (540, 5)
"""
import sys, os, json, shutil
sys.stdout.reconfigure(encoding="utf-8")
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import numpy as np
from PIL import Image
import side_rig_lib as L
import params as P

OUT_DIR = os.path.join(L.ROOT, "dragonbones", "side")
PARTS_DIR = os.path.join(OUT_DIR, "parts")
REF_OFF = L.REF_OFF                     # (540, 5)
ANCHOR_REF = (149.0, 605.0)             # root 枢轴 / 脚底中心（ref 空间）

# ---------------------------------------------------------------- 骨骼定义
# (name, parent, pivot_ref, 中文说明)
BONES = [
    ("root",       None,         (149.0, 605.0), "脚底中心，armature 原点"),
    ("body",       "root",       (124.0, 420.0), "腰（躯干/裙摆画在身体主体里）"),
    ("head",       "body",       (127.0, 301.0), "颈（主体带脸：刘海+脸+发带+蝴蝶结+侧发）"),
    ("ahoge",      "head",       (144.0,  53.0), "呆毛根部（藏在发带荷叶边后）"),
    ("hair_back",  "head",       (199.0, 108.0), "后发根（后脑勺上方，整片后发；当前不单独做摆动动画）"),
    ("ear",        "head",       (198.0, 202.0), "鲸鳍耳根（蝴蝶结下方）"),
    ("far_strand", "head",       (112.0, 299.0), "胸前垂发缕根部（下颌旁）"),
    # v3.4：肩关节枢轴改到身体袖窿中心（原画肩口露肤质心 ≈(157.6,339.4)、白色袖窿椭圆中心 ≈(158,345)）
    ("arm_near",   "body",       (158.0, 345.0), "近侧手臂肩关节=袖窿中心（带手的那只；袖口上口中心已平移到此处）"),
    ("arm_far",    "body",       (154.0, 351.0), "远侧手臂肩关节（比近臂偏 (-4,+6)，被身体完全挡住）"),
    ("tail",       "body",       (182.0, 502.0), "尾巴根（裙后腰臀处）"),
    ("leg_near",   "root",       (139.0, 474.0), "近侧腿髋关节（亮色腿，挡住尾巴）"),
    ("leg_far",    "root",       (157.0, 472.0), "远侧腿髋关节（深色腿，最底层）"),
]

# 从下到上的插槽顺序（与 params.Z_ORDER 一致）。已在原图上按像素核对：
#   head > arm_near（胸前发缕压住肩口荷叶边）; head > ahoge（呆毛根部藏在发带荷叶边后）
Z_ORDER = list(P.Z_ORDER)

# 相对骨骼的贴图（display）名 / 槽位名
SLOT_OF = {
    "leg_far": "slot_leg_far", "leg_near": "slot_leg_near", "hair_back": "slot_hair_back",
    "tail": "slot_tail", "arm_far": "slot_arm_far", "body": "slot_body", "ear": "slot_ear",
    "far_strand": "slot_far_strand", "arm_near": "slot_arm_near", "ahoge": "slot_ahoge",
    "head": "slot_head",
}
BONE_OF = {
    "leg_far": "leg_far", "leg_near": "leg_near", "hair_back": "hair_back", "tail": "tail",
    "arm_far": "arm_far", "body": "body", "ear": "ear", "far_strand": "far_strand",
    "arm_near": "arm_near", "ahoge": "ahoge", "head": "head",
}
SRC_LABEL = {
    "leg_far": "侧视腿部组件.png 左块（深色=远腿）", "leg_near": "侧视腿部组件.png 右块（亮色=近腿）",
    "hair_back": "侧头发_后片.png", "tail": "侧视尾巴组件_透明底.png", "arm_far": "侧视手臂组件_透明底.png 左块（无手=远臂）",
    "body": "侧视身体主体组件_透明底.png", "ear": "侧视_鲸鳍耳_透明底.png", "far_strand": "远发丝.png",
    "arm_near": "侧视手臂组件_透明底.png 右块（带手=近臂）", "ahoge": "侧头发_呆毛.png",
    "head": "侧头发_主体_带脸.png",
}


def trim_texture(name):
    """读源文件 → 按 crop 限定所属部件 → 裁掉透明留白(留 2px)。返回 RGBA uint8 与源像素裁切框。"""
    p = P.PARAMS[name]
    src = L.load_part(p["file"])
    H, W = src.shape[:2]
    crop = p.get("crop")
    if crop:
        cx0, cy0, cx1, cy1 = crop
        cx0, cy0, cx1, cy1 = max(0, cx0), max(0, cy0), min(W, cx1), min(H, cy1)
    else:
        cx0, cy0, cx1, cy1 = 0, 0, W, H
    sub = src[cy0:cy1, cx0:cx1]
    a = sub[..., 3]
    ys, xs = np.nonzero(a > 8)
    pad = 2
    x0 = max(0, xs.min() - pad); y0 = max(0, ys.min() - pad)
    x1 = min(sub.shape[1], xs.max() + 1 + pad); y1 = min(sub.shape[0], ys.max() + 1 + pad)
    tex = np.ascontiguousarray(sub[y0:y1, x0:x1])
    return tex, (cx0 + x0, cy0 + y0, cx0 + x1, cy0 + y1)


def shelf_pack(items, atlas_w=4096, gap=2):
    """items: [(name, w, h)] -> {name: (x, y)} 及图集高度。按高度降序货架装箱。"""
    order = sorted(items, key=lambda it: (-it[2], -it[1]))
    pos = {}
    x = gap; y = gap; shelf_h = 0
    for name, w, h in order:
        if x + w + gap > atlas_w:
            x = gap; y += shelf_h + gap; shelf_h = 0
        pos[name] = (x, y)
        x += w + gap
        shelf_h = max(shelf_h, h)
    used_h = y + shelf_h + gap
    atlas_h = (used_h + 255) // 256 * 256
    return pos, atlas_w, atlas_h


def main():
    if os.path.isdir(PARTS_DIR):
        shutil.rmtree(PARTS_DIR)
    os.makedirs(PARTS_DIR, exist_ok=True)

    bone_parent = {b[0]: b[1] for b in BONES}
    bone_pivot = {b[0]: b[2] for b in BONES}
    anchor = np.array(ANCHOR_REF)

    # ---------------- 骨骼 FK（支持静止旋转 BONE_ROT 与"保持世界不变"补偿 KEEP_WORLD） ----------------
    def mat3(x=0.0, y=0.0, rot=0.0):
        a = np.deg2rad(rot); c_, s_ = float(np.cos(a)), float(np.sin(a))
        return np.array([[c_, -s_, x], [s_, c_, y], [0.0, 0.0, 1.0]])

    bone_rot_cfg = dict(getattr(P, "BONE_ROT", {}) or {})
    keep_world = set(getattr(P, "KEEP_WORLD", set()) or set())
    bone_world = {}    # 2D 仿射矩阵（armature 坐标，y 向下）
    bone_local = {}    # DragonBones 骨骼局部 transform（相对父骨）
    for name, parent, piv, _ in BONES:
        if parent is None:
            bone_world[name] = np.eye(3); bone_local[name] = {"x": 0.0, "y": 0.0}
            continue
        pp = bone_pivot[parent]
        rot = float(bone_rot_cfg.get(name, 0.0))
        Lm = mat3(piv[0] - pp[0], piv[1] - pp[1], rot)
        if name in keep_world:
            # 反向补偿：世界位置 = 原枢轴、世界朝向 = 0（不随父骨旋转/位移）
            target = np.array([[1.0, 0.0, piv[0] - anchor[0]], [0.0, 1.0, piv[1] - anchor[1]], [0.0, 0.0, 1.0]])
            Lm = np.linalg.inv(bone_world[parent]) @ target
        ang = float(np.rad2deg(np.arctan2(Lm[1, 0], Lm[0, 0])))
        rx = round(float(Lm[0, 2]), 6); ry = round(float(Lm[1, 2]), 6); ra = round(ang, 6)
        # 用舍入后的局部 transform 重建 FK，保证骨架文件与 manifest 的关节位置逐位一致
        Lm = mat3(rx, ry, ra)
        bone_world[name] = bone_world[parent] @ Lm
        t = {"x": rx, "y": ry}
        if abs(ra) > 1e-9:
            t["rotation"] = ra
        bone_local[name] = t

    def bone_theta(name):
        W = bone_world[name]
        return float(np.rad2deg(np.arctan2(W[1, 0], W[0, 0])))

    def bone_joint_ref(name):
        W = bone_world[name]
        return (float(W[0, 2] + anchor[0]), float(W[1, 2] + anchor[1]))

    entries = []
    for z, name in enumerate(Z_ORDER):
        p = P.PARAMS[name]
        tex, (sx0, sy0, sx1, sy1) = trim_texture(name)
        h, w = tex.shape[:2]
        s = p["s"]
        sy = p.get("sy", s)          # 可选纵向缩放（v3 起近/远腿横向加粗用 s≠sy）
        rot = float(p.get("rot", 0.0))   # 可选整体旋转角（度，y 向下 → 正值为画面上顺时针，部件底部向左摆）
        rc = p.get("rot_c")              # 旋转中心（ref 坐标）
        # 源像素 (x0,y0) 左上角的 ref 坐标（旋转前）
        ref_x0 = s * sx0 + p["tx"]
        ref_y0 = sy * sy0 + p["ty"]
        # 贴图中心在 ref / armature 坐标（旋转前）
        cx_ref = ref_x0 + s * w / 2.0
        cy_ref = ref_y0 + sy * h / 2.0
        # 旋转后：纹理中心绕 rc 旋转，贴图矩形取旋转后的外接框
        if rot:
            a = np.deg2rad(rot); ca, sa = float(np.cos(a)), float(np.sin(a))
            R = np.array([[ca, -sa], [sa, ca]])
            c = np.array([rc[0], rc[1]], float)
            ctr = R @ (np.array([cx_ref, cy_ref]) - c) + c
            corners = np.array([[ref_x0, ref_y0], [ref_x0 + s * w, ref_y0],
                                [ref_x0, ref_y0 + sy * h], [ref_x0 + s * w, ref_y0 + sy * h]]) - c
            rc4 = corners @ R.T + c
            bx0, by0 = rc4.min(0); bx1, by1 = rc4.max(0)
            ref_rect = (float(bx0), float(by0), float(bx1 - bx0), float(by1 - by0))
            cx_rot, cy_rot = float(ctr[0]), float(ctr[1])
        else:
            ref_rect = (ref_x0, ref_y0, s * w, sy * h)
            cx_rot, cy_rot = cx_ref, cy_ref
        entries.append(dict(name=name, z=z, tex=tex, w=w, h=h, s=s, sy=sy, rot=rot, rot_c=rc,
                            src_crop=(sx0, sy0, sx1, sy1),
                            ref_rect=ref_rect, bbox_rect=(ref_x0, ref_y0, s * w, sy * h),
                            center_ref=(cx_rot, cy_rot), center_ref_unrot=(cx_ref, cy_ref)))
        fname = "%02d_%s.png" % (z, name)
        Image.fromarray(tex).save(os.path.join(PARTS_DIR, fname))
        entries[-1]["part_file"] = "parts/" + fname

    # ---------------- 图集 ----------------
    pos, aw, ah = shelf_pack([(e["name"], e["w"], e["h"]) for e in entries])
    atlas = np.zeros((ah, aw, 4), np.uint8)
    sub_textures = []
    for e in entries:
        x, y = pos[e["name"]]
        atlas[y:y + e["h"], x:x + e["w"]] = e["tex"]
        sub_textures.append(dict(name=e["name"], x=int(x), y=int(y), width=int(e["w"]), height=int(e["h"]),
                                 frameX=0, frameY=0, frameWidth=int(e["w"]), frameHeight=int(e["h"])))
    Image.fromarray(atlas).save(os.path.join(OUT_DIR, "whale_side_tex.png"))

    # ---------------- tex.json ----------------
    tex_json = {"name": "whale_side_tex", "imagePath": "whale_side_tex.png", "width": aw, "height": ah,
                "SubTexture": sub_textures}
    json.dump(tex_json, open(os.path.join(OUT_DIR, "whale_side_tex.json"), "w", encoding="utf-8"),
              ensure_ascii=False, indent=1)

    # ---------------- ske.json ----------------
    bones_json = []
    for name, parent, piv, _ in BONES:
        b = {"name": name}
        if parent:
            b["parent"] = parent
        b["length"] = 0
        b["transform"] = bone_local[name]
        bones_json.append(b)

    slots_json = []
    for name in Z_ORDER:
        slots_json.append({"name": SLOT_OF[name], "parent": BONE_OF[name], "displayIndex": 0})

    skin_slots = []
    displays_manifest = {}
    for e in entries:
        name = e["name"]; bone = BONE_OF[name]
        # 显示变换在骨骼局部空间：贴图在 ref 空间的未旋转放置已知（center_ref），骨骼静止姿态在 ref 空间也是轴对齐的，
        # 所以局部偏移 = center_ref - 骨骼静止枢轴(pivot_ref)。骨世界旋转 theta 由 DragonBones FK 自动叠加到贴图上，
        # 即整只手臂/身体绕关节刚性旋转（v3.4 修正：此前用 R(-theta) 换回局部导致旋转被抵消、贴图只绕自身中心转）。
        theta = bone_theta(bone)
        pr = bone_pivot[bone]
        vx, vy = e["center_ref"][0] - pr[0], e["center_ref"][1] - pr[1]
        dx, dy = vx, vy
        s = round(e["s"], 6)
        sy = round(e["sy"], 6)
        # 显示局部旋转 = 贴图自身在骨局部空间里的旋转（e["rot"]，一般为 0）；骨世界旋转 theta 会自动叠加到贴图上
        rot = round(float(e["rot"]), 6)
        # 显示变换：线性部分 = R(rot_local) @ diag(scX, scY)
        skin_slots.append({
            "name": SLOT_OF[name],
            "display": [{
                "name": name,
                "pivot": {"x": 0.5, "y": 0.5},
                "transform": {"x": round(dx, 4), "y": round(dy, 4),
                              "skX": rot, "skY": rot, "scX": s, "scY": sy},
            }],
        })
        # 清单里记录：原图像素 = s*src + t（等价于 ref = s*src + t_ref，再加 (540,5)）
        t_ref = (P.PARAMS[name]["tx"], P.PARAMS[name]["ty"])
        displays_manifest[name] = {
            "slot": SLOT_OF[name],
            "bone": bone,
            "z": e["z"],
            "source": P.PARAMS[name]["file"],
            "source_note": SRC_LABEL[name],
            "source_crop_xyxy": list(map(int, e["src_crop"])),
            "texture_wh": [e["w"], e["h"]],
            "part_file": e["part_file"],
            "ref_rect_xywh": [round(v, 3) for v in e["ref_rect"]],
            "src_to_ref_sx_sy_tx_ty": [s, sy, round(t_ref[0], 4), round(t_ref[1], 4)],
            "src_to_orig_sx_sy_tx_ty": [s, sy, round(t_ref[0] + REF_OFF[0], 4), round(t_ref[1] + REF_OFF[1], 4)],
            "rot_deg": rot,
            "bone_world_rot_deg": round(theta, 4),
            "rot_center_ref": list(P.PARAMS[name].get("rot_c") or []),
            "center_ref": [round(e["center_ref"][0], 3), round(e["center_ref"][1], 3)],
            "formula": "p_world = bone_joint_world + R(bone_world_rot) * (src*(sx,sy) + t - bone_pivot_ref)   # 贴图随骨骼绕枢轴刚性旋转" if theta else "p_ref = src*(sx,sy)+t",
            "ref_rect_is": "bbox of rotated rect (旋转后的外接框)" if rot else "texture rect",
        }

    # aabb：静止姿势合成后的 alpha 包围盒（armature 坐标）——按各贴图在世界空间的旋转后角点取外接框
    xs0, ys0, xs1, ys1 = 1e9, 1e9, -1e9, -1e9
    for e in entries:
        a_ = np.deg2rad(float(e["rot"])); ca_, sa_ = float(np.cos(a_)), float(np.sin(a_))
        hw, hh = e["s"] * e["w"] / 2.0, e["sy"] * e["h"] / 2.0
        for sx_ in (-hw, hw):
            for sy_ in (-hh, hh):
                px_ = e["center_ref"][0] + ca_ * sx_ - sa_ * sy_
                py_ = e["center_ref"][1] + sa_ * sx_ + ca_ * sy_
                xs0 = min(xs0, px_); ys0 = min(ys0, py_); xs1 = max(xs1, px_); ys1 = max(ys1, py_)
    aabb = {"x": round(xs0 - anchor[0], 1), "y": round(ys0 - anchor[1], 1),
            "width": round(xs1 - xs0, 1), "height": round(ys1 - ys0, 1)}

    ske = {
        "name": "whale_maid_side",
        "version": "5.5",
        "compatibleVersion": "5.5",
        "frameRate": 24,
        "armature": [{
            "type": "Armature",
            "frameRate": 24,
            "name": "whale_side",
            "aabb": aabb,
            "bone": bones_json,
            "slot": slots_json,
            "skin": [{"name": "", "slot": skin_slots}],
            "animation": [],
        }],
    }
    json.dump(ske, open(os.path.join(OUT_DIR, "whale_side_ske.json"), "w", encoding="utf-8"),
              ensure_ascii=False, indent=1)

    # ---------------- manifest ----------------
    manifest = {
        "view": "side",
        "reference": "原图三视图.png 侧视图区域（连通域 bbox 551,13-951,612）",
        "canvas_ref_xywh": [0, 0, L.REF_W, L.REF_H],
        "ref_crop_in_original_px": [REF_OFF[0], REF_OFF[1], REF_OFF[0] + L.REF_W, REF_OFF[1] + L.REF_H],
        "anchor_ref_px": list(ANCHOR_REF),
        "anchor_in_original_px": [ANCHOR_REF[0] + REF_OFF[0], ANCHOR_REF[1] + REF_OFF[1]],
        "atlas": {"file": "whale_side_tex.png", "width": aw, "height": ah, "n_textures": len(sub_textures)},
        "coordinate_rule": "orig_px = src_px * (sx,sy) + t ; ref_px = orig_px - (540,5) ; armature = ref - anchor_ref ; 骨骼静止旋转见 BONE_ROT/KEEP_WORLD",
        "bone_rest_rotation_deg": bone_rot_cfg,
        "keep_world_bones": sorted(keep_world),
        "bones": [{"name": n, "parent": p,
                   "pivot_ref_px": [bone_joint_ref(n)[0], bone_joint_ref(n)[1]],
                   "pivot_orig_px": [bone_joint_ref(n)[0] + REF_OFF[0], bone_joint_ref(n)[1] + REF_OFF[1]],
                   "world_rot_deg": round(bone_theta(n), 4),
                   "local_transform": bone_local[n],
                   "note": note}
                  for n, p, piv, note in BONES],
        "slots_back_to_front": [SLOT_OF[n] for n in Z_ORDER],
        "displays": displays_manifest,
        "z_order_note": "层次：leg_far<hair_back<tail<leg_near<arm_far<body<ear<far_strand<arm_near<ahoge<head（v2：近腿挡尾巴；v3：body 绕腰放大 1.10 上移 8、双腿横向加粗 1.15；v3.3：body 骨绕腰静止旋转 -5° 胸口向左前倾，头骨反向补偿保持不动；v3.4：arm_near/arm_far 枢轴改到身体袖窿中心 (158,345)/(154,351)，袖子整体平移 (+13,-2) 把袖口荷叶边套回肩口，手臂骨局部旋转 +17.25°（世界 12.25°）→ 肘部轴线落回肩正下方、手自然下垂略偏左（约 -8°）；显示局部偏移改为 center_ref - pivot_ref，贴图随骨骼绕枢轴刚性旋转；v3.5：整只手臂往右下平移 (+4,+3)；v3.6：再往右下平移 (+4,+3)（累计 (+8,+6)）让肩口肌肤露出；v3.7：纵向不动、只再右移 +5px（累计右移 +13px），枢轴/旋转角不变）",
    }
    json.dump(manifest, open(os.path.join(OUT_DIR, "rig_manifest.json"), "w", encoding="utf-8"),
              ensure_ascii=False, indent=1)

    # ---------------- 简化骨架 JSON（给纯 python 渲染用） ----------------
    simple = {
        "view": "side",
        "source": "原图三视图.png",
        "canvas": [L.REF_W, L.REF_H],
        "canvas_origin_in_original_px": list(REF_OFF),
        "anchor": list(ANCHOR_REF),
        "anchor_in_original_px": [ANCHOR_REF[0] + REF_OFF[0], ANCHOR_REF[1] + REF_OFF[1]],
        "bones": {n: {"parent": p, "pivot": [round(bone_joint_ref(n)[0], 3), round(bone_joint_ref(n)[1], 3)],
                      **({"rotation": round(bone_theta(n), 4)} if abs(bone_theta(n)) > 1e-9 else {})}
                  for n, p, piv, _ in BONES},
        "parts": [
            {"name": e["name"], "z": e["z"], "bone": BONE_OF[e["name"]],
             "file": e["part_file"], "texture_wh": [e["w"], e["h"]],
             "x": round(e["ref_rect"][0], 3), "y": round(e["ref_rect"][1], 3),
             "w": round(e["ref_rect"][2], 3), "h": round(e["ref_rect"][3], 3),
             "scale": round(e["s"], 6), "scale_x": round(e["s"], 6), "scale_y": round(e["sy"], 6),
             **({"rotation": float(e["rot"]), "rot_center": list(P.PARAMS[e["name"]]["rot_c"]),
                 "center": [round(e["center_ref"][0], 3), round(e["center_ref"][1], 3)]} if e["rot"] else {})}
            for e in entries
        ],
    }
    json.dump(simple, open(os.path.join(OUT_DIR, "侧视图_骨架.json"), "w", encoding="utf-8"),
              ensure_ascii=False, indent=1)

    print("atlas", aw, "x", ah, " textures:", len(sub_textures))
    for e in entries:
        print("%-11s tex %4dx%-4d  s=%.5f  ref_rect=(%.1f, %.1f, %.1f, %.1f)" %
              (e["name"], e["w"], e["h"], e["s"], *e["ref_rect"]))
    print("aabb", aabb)
    print("saved ->", OUT_DIR)


if __name__ == "__main__":
    main()