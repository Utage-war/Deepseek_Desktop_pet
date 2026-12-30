# -*- coding: utf-8 -*-
"""Minimal standalone loader/renderer for whale_front_ske.json + whale_front_tex.json.

用途：验证绑骨数据（不依赖 DragonBones runtime 或 pixi），也可作为 Python 桌宠的参考加载实现。
运行：python rig_check.py
输出：verify_rest.png（静止姿势）、verify_posed.png（摆姿势示例），并刷新 rig_preview.png（原图|静止|骨骼|摆姿）
"""
import os, json, math
import numpy as np
import cv2

OUT_DIR = os.path.dirname(os.path.abspath(__file__))
# dragonbones/front/rig_check.py -> 项目根 = 上溯 3 级（front -> dragonbones -> whale-pet2）
PROJ_DIR = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
ANCHOR = (257.0, 600.0)          # armature 原点（root 骨骼）在原图正视图中的像素坐标
ROI_W, ROI_H = 545, 620          # 正视图 ROI 尺寸（原图左上 545x620 区域）


def imread_u(path):
    return cv2.imdecode(np.fromfile(path, np.uint8), cv2.IMREAD_UNCHANGED)


def load_rgba(path):
    im = imread_u(path)
    if im.ndim == 2:
        im = cv2.cvtColor(im, cv2.COLOR_GRAY2BGRA)
    if im.shape[2] == 3:
        im = cv2.cvtColor(im, cv2.COLOR_BGR2BGRA)
    return im


def mat_translate(tx, ty):
    return np.array([[1, 0, tx], [0, 1, ty], [0, 0, 1]], np.float64)


def mat_local(t):
    """DragonBones Transform -> 2D 仿射矩阵。支持 x/y/rotation/skX/skY/scX/scY。"""
    x = t.get('x', 0.0); y = t.get('y', 0.0)
    rot = t.get('rotation', 0.0)
    skx = t.get('skX', rot); sky = t.get('skY', rot)
    scx = t.get('scX', 1.0); scy = t.get('scY', 1.0)
    ax, ay = math.radians(skx), math.radians(sky)
    return np.array([[math.cos(ay) * scx, -math.sin(ax) * scy, x],
                     [math.sin(ay) * scx, math.cos(ax) * scy, y],
                     [0, 0, 1]], np.float64)


class WhaleFrontRig:
    def __init__(self, folder=OUT_DIR):
        self.ske = json.load(open(os.path.join(folder, 'whale_front_ske.json'), encoding='utf-8'))
        self.tex = json.load(open(os.path.join(folder, 'whale_front_tex.json'), encoding='utf-8'))
        self.atlas = load_rgba(os.path.join(folder, self.tex['imagePath']))
        self.arm = self.ske['armature'][0]
        self.bones = {b['name']: b for b in self.arm['bone']}
        self.slots = self.arm['slot']
        self.skin = {s['name']: s['display'] for s in self.arm['skin'][0]['slot']}
        self.sub = {s['name']: s for s in self.tex['SubTexture']}

    def bone_transforms(self, pose=None):
        """返回每个骨骼的 armature 空间世界矩阵。pose: {bone: 额外旋转角度(度)}"""
        pose = pose or {}
        world = {}

        def get(name):
            if name in world:
                return world[name]
            b = self.bones[name]
            t = dict(b.get('transform', {}))
            if name in pose:
                t['rotation'] = t.get('rotation', t.get('skX', 0.0)) + pose[name]
            m = mat_local(t)
            par = b.get('parent')
            if par:
                m = get(par) @ m
            world[name] = m
            return m

        for n in self.bones:
            get(n)
        return world

    def render(self, pose=None, roi_w=ROI_W, roi_h=ROI_H, bg=(255, 255, 255)):
        """按当前 slot displayIndex 渲染。pose 可含 'slot_xxx@display': n 切换手臂变体。"""
        pose = pose or {}
        world = self.bone_transforms(pose)
        canvas = np.zeros((roi_h, roi_w, 4), np.float32)
        for slot in self.slots:
            di = int(pose.get(slot['name'] + '@display', slot.get('displayIndex', 0)))
            displays = self.skin[slot['name']]
            if not displays:
                continue
            di = max(0, min(di, len(displays) - 1))
            disp = displays[di]
            st = self.sub[disp['name']]
            pw, ph = st.get('frameWidth', st['width']), st.get('frameHeight', st['height'])
            piv = disp.get('pivot', {'x': 0.5, 'y': 0.5})
            dm = mat_local(disp.get('transform', {}))
            ox = -piv.get('x', 0.5) * pw
            oy = -piv.get('y', 0.5) * ph
            M = mat_translate(ANCHOR[0], ANCHOR[1]) @ world[slot['parent']] @ dm @ mat_translate(ox, oy)
            sub_img = self.atlas[st['y']:st['y'] + st['height'], st['x']:st['x'] + st['width']]
            wimg = cv2.warpAffine(sub_img, M[:2].astype(np.float32), (roi_w, roi_h),
                                  flags=cv2.INTER_LINEAR, borderMode=cv2.BORDER_CONSTANT,
                                  borderValue=(0, 0, 0, 0)).astype(np.float32)
            a = wimg[..., 3:4] / 255.0
            da = canvas[..., 3:4] / 255.0
            oa = a + da * (1 - a)
            canvas[..., :3] = (wimg[..., :3] * a + canvas[..., :3] * da * (1 - a)) / np.maximum(oa, 1e-6)
            canvas[..., 3:4] = oa * 255
        if bg is not None:
            a = canvas[..., 3:4] / 255.0
            b = np.array(bg, np.float32).reshape(1, 1, 3)
            return (canvas[..., :3] * a + b * (1 - a)).astype(np.uint8)
        return canvas

    def draw_bones(self, img_bgr, pose=None):
        world = self.bone_transforms(pose)
        out = img_bgr.copy()
        for b in self.arm['bone']:
            m = world[b['name']]
            x, y = m[0, 2] + ANCHOR[0], m[1, 2] + ANCHOR[1]
            cv2.circle(out, (int(round(x)), int(round(y))), 4, (0, 0, 230), -1)
            cv2.circle(out, (int(round(x)), int(round(y))), 5, (255, 255, 255), 1)
            cv2.putText(out, b['name'], (int(x) + 5, int(y) - 3), cv2.FONT_HERSHEY_SIMPLEX, 0.36, (20, 20, 20), 5, cv2.LINE_AA)
            cv2.putText(out, b['name'], (int(x) + 5, int(y) - 3), cv2.FONT_HERSHEY_SIMPLEX, 0.36, (0, 220, 255), 1, cv2.LINE_AA)
            par = b.get('parent')
            if par:
                pm = world[par]
                px, py = pm[0, 2] + ANCHOR[0], pm[1, 2] + ANCHOR[1]
                cv2.line(out, (int(round(px)), int(round(py))), (int(round(x)), int(round(y))), (0, 180, 255), 1, cv2.LINE_AA)
        return out


if __name__ == '__main__':
    rig = WhaleFrontRig()
    rest = rig.render()
    cv2.imencode('.png', rest)[1].tofile(os.path.join(OUT_DIR, 'verify_rest.png'))

    # 摆姿示例：头歪 8°、呆毛 -18°、右手臂抬 22°、左手臂 -8°、尾巴 10°、发丝 12°
    pose = {
        'head': 8, 'ahoge': -18, 'arm_r': 22, 'arm_l': -8,
        'tail': 10, 'leg_r': -4, 'hair_strand_l': 12, 'ear_l': 10,
    }
    posed = rig.render(pose=pose)
    cv2.imencode('.png', posed)[1].tofile(os.path.join(OUT_DIR, 'verify_posed.png'))

    orig_path = os.path.join(PROJ_DIR, '原图三视图.png')
    if os.path.exists(orig_path):
        orig = imread_u(orig_path)[:ROI_H, :ROI_W, :3].copy()
        panels = [orig, rest, rig.draw_bones(rest, None), rig.draw_bones(posed, pose)]
        gap = np.full((ROI_H, 4, 3), 255, np.uint8)
        row = []
        for i, p in enumerate(panels):
            if i:
                row.append(gap)
            row.append(p)
        cv2.imencode('.png', np.concatenate(row, axis=1))[1].tofile(os.path.join(OUT_DIR, 'rig_preview.png'))
    print('ok: rest/posed render done, bones =', len(rig.bones), 'slots =', len(rig.slots))