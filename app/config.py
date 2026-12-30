# -*- coding: utf-8 -*-
"""鲸鱼女仆桌宠：所有可调参数集中在此。"""
import os
import tempfile
from pathlib import Path

# ------------------------------------------------------------------ 路径
APP_DIR = Path(__file__).resolve().parent
ROOT_DIR = APP_DIR.parent
DRAGON_DIR = ROOT_DIR / "dragonbones"
FRONT_DIR = DRAGON_DIR / "front"
SIDE_DIR = DRAGON_DIR / "side"
BACK_DIR = DRAGON_DIR / "back"
BACK_RIG_JSON = BACK_DIR / "whale_back_rig.json"

ASSETS_DIR = APP_DIR / "assets"
FRAMES_DIR = ASSETS_DIR / "frames"
TRAY_ICON_PATH = ASSETS_DIR / "tray_icon.png"
BUILTIN_GIFS_DIR = ASSETS_DIR / "gifs"
# 用户自己的 GIF 表情包目录（直接往里丢 .gif 即可，运行时自动扫描）
STICKER_DIR = ROOT_DIR / "表情包"

# ------------------------------------------------------------------ 角色与显示
# 角色整体显示缩放（相对 1x 原图像素）：原 0.65 的一半，角色约 196px 高
DISPLAY_SCALE = 0.325
FPS = 30                      # 主循环帧率
INTERACT_FPS = 60             # 拖拽/下落/落地时的帧率
STAGE_W, STAGE_H = 545, 620   # 正视图 ROI 画布（1x）
FRONT_ANCHOR = (257.0, 600.0)
SIDE_ANCHOR = (149.0, 605.0)
BACK_SCALE = 602.0 / 1216.0   # 后视图归一化到正视图等高
BACK_FOOT_DY = 11.03          # 后视锚点相对正视锚点下移（1x 像素）

# 窗口特效留白（屏幕像素）
FX_MARGIN_LEFT = 70
FX_MARGIN_RIGHT = 70
FX_MARGIN_TOP = 120
FX_MARGIN_BOTTOM = 40

# 窗口布局（逻辑像素）：窗口左上角 -> 脚底锚点的局部偏移
ANCHOR_LOCAL_X = FX_MARGIN_LEFT + FRONT_ANCHOR[0] * DISPLAY_SCALE
ANCHOR_LOCAL_Y = FX_MARGIN_TOP + FRONT_ANCHOR[1] * DISPLAY_SCALE
WIN_W = int(round(FX_MARGIN_LEFT + (STAGE_W - FRONT_ANCHOR[0] + FRONT_ANCHOR[0]) * DISPLAY_SCALE + FX_MARGIN_RIGHT))
WIN_H = int(round(FX_MARGIN_TOP + STAGE_H * DISPLAY_SCALE + FX_MARGIN_BOTTOM))
ANCHOR_LOCAL = (ANCHOR_LOCAL_X, ANCHOR_LOCAL_Y)

# 角色头顶（1x 坐标，相对脚底锚点），特效发射参考点
HEAD_TOP_1X = -585.0

# ------------------------------------------------------------------ 行为参数
TURN_DURATION = 0.24          # 转身总时长（两段各 0.12s）
TURN_MIN_SX = 0.06            # 压扁到的最小横向缩放
EXTRUDE_LAYERS = 7            # 转身压暗挤出层数
EXTRUDE_BRIGHT_NEAR = 0.72    # 最亮层亮度系数
EXTRUDE_BRIGHT_FAR = 0.30     # 最暗层亮度系数
EXTRUDE_OFFSET_K = 0.8        # 最大偏移 = (1-sx) * 半宽 * K

WALK_SPEED = 40.0             # 屏幕像素/秒（随 DISPLAY_SCALE 等比缩放，避免脚底滑步；0.65 时为 80）
WALK_CYCLE = 0.90             # 侧视 walk 一个完整周期（2 步）
WALK_LEAN_DEG = 4.0           # 行走时朝行进方向额外前倾角
WALK_DURATION = (1.2, 3.5)    # 随机散步时长（秒）
EDGE_MARGIN_X = 90            # 脚底中心距屏幕左右边缘的最小距离

GRAVITY = 2200.0              # 松手下落重力 px/s^2
LAND_SQUASH = (0.07, 1.12, 0.82)   # (时长s, sx, sy)
LAND_STRETCH = (0.08, 0.97, 1.05)
LAND_SETTLE = 0.12
HIGH_FALL_PX = 120.0          # 落差超过该值落地后触发“懵逼”
DROP_VY_LIMIT = 900.0         # 松手初速度限幅
DRAG_TOP_LIMIT = 60.0         # 拖拽时脚底最高可到的 y（屏幕逻辑像素）

IDLE_DURATION = (3.0, 8.0)    # 每段发呆时长
SLEEP_DURATION = (15.0, 35.0) # 自动打瞌睡时长
ZZZ_INTERVAL = 0.65           # 睡觉时 Zzz 发射间隔

DRAG_THRESHOLD = 4.0          # 判定拖拽的位移阈值 px
CLICK_MAX_MS = 350            # 单击判定最大按压时长 ms

# 发呆结束后的调度权重
EVENT_WEIGHTS = {"walk": 0.35, "action": 0.30, "sleep": 0.15, "idle": 0.20}

# ------------------------------------------------------------------ 表情包（对话气泡）
STICKER_INTERVAL = (30.0, 60.0)  # 随机发表情包间隔（秒）
STICKER_DURATION = (2.6, 4.2)    # 气泡停留时长（秒）
STICKER_MAX_PX = 96              # GIF 表情显示的最大边长（随小体型角色等比缩小）
STICKER_MAX_MB = 20              # 单个表情文件大小上限
STICKER_SCAN_SECONDS = 5.0       # 表情目录重新扫描间隔
STICKER_STATE_DELAY = {          # 进入某状态后多少秒后允许弹表情
    "idle": 0.8,
    "walk": 0.5,
    "sleep": 0.8,
    "action": 0.35,
    "drag": 0.4,
}
STICKER_EXTENSIONS = (".gif", ".png", ".webp")
# (状态标签, 关键词)：按顺序匹配文件名/目录名，命中的第一个即归类；都不命中归为 "any"
STICKER_TAG_RULES = (
    ("shy", ("害羞", "脸红", "摸摸头", "shy")),
    ("sleep", ("睡", "晚安", "困", "梦", "sleep", "zzz")),
    ("doze", ("打瞌睡", "doze", "点头")),
    ("dizzy", ("晕", "懵", "dizzy")),
    ("walk", ("走", "散步", "出发", "跑", "walk")),
    ("happy", ("开心", "高兴", "快乐", "加油", "庆祝", "撒花", "爱心", "happy", "耶")),
    ("wave", ("招手", "嗨", "你好", "拜拜", "wave", "hi", "hello", "bye")),
    ("curious", ("好奇", "问号", "疑问", "curious", "?", "？", "诶", "星星")),
    ("stretch", ("懒腰", "起床", "哈欠", "stretch")),
    ("wag", ("摇尾", "尾巴", "wag")),
    ("dance", ("转圈", "跳舞", "舞", "dance")),
    ("drag", ("拎", "拖", "抓", "飞", "drag")),
    ("idle", ("日常", "发呆", "摸鱼", "无聊", "idle")),
)
# 某状态没有专属关键词表情时，按这些近义标签回退（优先于随机“通用”表情）
STICKER_TAG_ALIASES = {
    "doze": ("sleep",),      # 打瞌睡 → 睡觉类
    "wave": ("happy",),      # 招手 → 开心类
    "stretch": ("idle",),    # 伸懒腰 → 日常类
}

LOG_PREFIX = "[whale-pet]"

# ------------------------------------------------------------------ 运行时（Vue 菜单应用 IPC）
RUNTIME_DIR = Path(os.environ.get("LOCALAPPDATA") or tempfile.gettempdir()) / "whale-pet"
