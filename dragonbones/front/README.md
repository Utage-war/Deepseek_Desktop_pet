# whale-pet 正视图 DragonBones 绑骨（DragonBones 5.5）

> 目录：`dragonbones/front/`（与 `dragonbones/side/`、`dragonbones/back/` 同级；2026-12-30 从 `dragonbones/` 根目录整理移入，`rig_check.py` 的 `PROJ_DIR` 已同步为项目根）。

按 `原图三视图.png` 左侧正视图对齐后生成的绑骨结果，供 Python 桌宠直接加载。

## 文件

| 文件 | 说明 |
| --- | --- |
| `whale_front_ske.json` | DragonBones 5.5 骨架数据（armature `whale_front`，15 根骨骼 / 14 个槽位，手臂各 1 个显示） |
| `whale_front_tex.json` | 纹理图集描述（14 个 SubTexture，已裁掉各部件透明留白） |
| `whale_front_tex.png` | 纹理图集（4096×4096 RGBA） |
| `rig_manifest.json` | 源文件 → 贴图 → 槽位/骨骼映射、原图裁切框对齐参数 |
| `rig_check.py` | 零依赖（Pillow 不需要，仅 numpy + opencv-python）参考加载/渲染脚本，也用来验证数据 |
| `rig_preview.png` | 四联预览：原图正视图｜按 ske/tex 渲染的静止姿势｜骨骼关节位置｜摆姿示例（歪头/抬手/甩尾） |

## 坐标系与锚点

- 骨架坐标 = 正视图原图像素 − `ANCHOR (257, 600)`，原点在脚底中心，y 向下，单位像素。
- root 骨骼位于 (0, 0)（即原图 (257, 600)）。桌宠放到屏幕地面时把 armature 原点对准脚底即可。
- 静止姿势下各骨骼旋转为 0、缩放为 1，整身 aabb 约 x −244..280, y −585..15（原图 x 13..537, y 15..615）。

## 骨骼层级（15 根）

```
root (脚底中心 257,600)
├─ body (腰 257,385)                    局部 (0,-215)
│  ├─ head (颈 257,305)                 局部 (0,-80)
│  │  ├─ ahoge (195,62)                 呆毛
│  │  ├─ ear_r (138,204)                角色右耳 = 画面左鳍
│  │  ├─ ear_l (382,197)                角色左耳 = 画面右鳍
│  │  ├─ hair_back_r (205,115)          后发右片 = 画面左后发
│  │  ├─ hair_back_l (297,115)          后发左片 = 画面右后发
│  │  ├─ hair_strand_r (165,309)        右胸侧发丝 = 画面左发绺
│  │  └─ hair_strand_l (343,296)        左胸侧发丝 = 画面右发绺
│  ├─ arm_r (195,363)                   角色右臂 = 画面左臂（源：右臂.png，1:1 对齐）
│  └─ arm_l (317,363)                   角色左臂 = 画面右臂（源：左臂.png，1:1 对齐）
├─ leg_r (200,492)                      角色右腿 = 画面左腿
├─ leg_l (312,492)                      角色左腿 = 画面右腿
└─ tail (322,530)                       尾巴根部
```

命名规则：`_r / _l` 一律按**角色自身解剖左右**（角色面朝屏幕外，所以 `_r` 在画面左侧）；括号内为原图像素坐标，也是关节枢轴位置。

## 槽位绘制顺序（从后到前，14 个）

| # | 槽位 | 骨骼 | 贴图（display） |
| --- | --- | --- | --- |
| 0 | slot_hair_back_r | hair_back_r | `hair_back_r`（源：正头发_左后片） |
| 1 | slot_hair_back_l | hair_back_l | `hair_back_l`（源：正头发_右后片） |
| 2 | slot_tail | tail | `tail` |
| 3 | slot_leg_r | leg_r | `leg_r`（源：腿部组件左半） |
| 4 | slot_leg_l | leg_l | `leg_l`（源：腿部组件右半） |
| 5 | slot_body | body | `body` |
| 6 | slot_arm_r | arm_r | `arm_r`（源：右臂.png，原画 1:1 对齐） |
| 7 | slot_arm_l | arm_l | `arm_l`（源：左臂.png，原画 1:1 对齐） |
| 8 | slot_ear_r | ear_r | `ear_r`（源：头饰-鲸鳍右耳） |
| 9 | slot_ear_l | ear_l | `ear_l`（源：头饰_鲸鳍左耳） |
| 10 | slot_hair_strand_r | hair_strand_r | `hair_strand_r`（源：正头发_左发丝） |
| 11 | slot_hair_strand_l | hair_strand_l | `hair_strand_l`（源：正头发_右发丝） |
| 12 | slot_face | head | `face_front`（源：正头发_前片3，含脸+刘海+发带+蝴蝶结） |
| 13 | slot_ahoge | ahoge | `ahoge`（源：正头发_呆毛 (2)） |

注意：后发（含画面右后发 `slot_hair_back_l`）是最底层，排在尾巴之前；尾巴压在后发之上，与原画尾鳍遮挡右侧头发的层次一致。

## 处理说明

- 当前共 14 个源 PNG 参与绑骨（`test/` 内 2 个已排除）；`正头发_透明底.png` 是 5 个头发分片的并集参考层，本身不绘图，未收入图集，避免与分片重复叠加。
- 手臂已换成原画 `右臂.png`（角色右臂 = 画面左臂，贴图 `arm_r`）和 `左臂.png`（角色左臂 = 画面右臂，贴图 `arm_l`）：经 SIFT + 模板匹配校验，两张图与原图正视图为 1:1 像素尺度，对齐偏移分别为 (28,297)、(273,291)，无缩放无旋转；骨骼枢轴在肩部 (195,363) / (317,363)。旧的 `手臂(自然放置).png`、`手臂(招手).png` 已不再收入图集。身体主体目前仍是旧件，待更新身体主体后肩口即可接上。
- `腿部组件_透明底.png` 含左右两腿：已按中间透明间隙拆成左右独立 SubTexture（像素原样裁切，未重绘），分别绑到 `leg_r/leg_l`。
- 呆毛组件 `正头发_呆毛 (2).png` 原素材朝向与原图正视图相反，图集里做了水平镜像后再对齐（变换参数按镜像后的画布计算），朝向已与原图一致。
- 所有 SubTexture 只做最小外接矩形裁切（含 2px 透明边），显示变换已换算到裁切后坐标，未使用 frameX/frameY 偏移，兼容各类简易解析器。
- 静止姿势叠图已与原图正视图核对（`rig_preview.png` 第 1、2 格）；`rig_check.py` 用独立解析 ske/tex 的方式重新渲染，验证 JSON 中的骨骼/槽位/显示变换自洽，并给出歪头、转手臂、甩尾的摆姿示例。