# 鲸鱼女仆 · 后视图骨架（Python 桌宠用）

> 目录：`dragonbones/back/`（2026-12-30 从 `后视图/rig/` 整理移入；JSON 里源素材相对路径已改为 `../../后视图/…`，下面示例命令里的路径已同步更新；`tools/back_rig/` 脚本也已同步改路径）。

用 `后视图/` 下除 `test/` 外的 7 张透明底 PNG，按根目录 `原图三视图.png` 右侧后视角色配准后绑定的 2D 切件骨架。
全部为纯 Python（numpy + Pillow）实现，未使用任何本地技能。

## 文件清单

| 文件 | 说明 |
|---|---|
| `whale_back_rig.json` | 骨架数据：坐标系统、贴图表、11 根骨骼、8 个插槽（含矩阵、裁剪区、绘制顺序） |
| `hair_back_short.png` | **后发压缩版贴图**（由 `../../后视图/后头发_身后片_透明底.png` 程序生成，原文件未改）：接缝以上不变，下半段平滑纵向压缩到 72%，发尾上移露出裙摆 |
| `rig_runtime.py` | 纯 Python 加载/渲染器（`BackRig` 类），只依赖 `numpy` + `Pillow` |
| `预览_静止姿态_透明底.png` | 静止姿态合成（RGBA 透明底，1032×1254） |
| `预览_原图对照.png` | 左：原图三视图后视区 2x；右：骨架静止姿态 |
| `预览_骨骼叠加.png` | 静止姿态 + 11 根骨骼（枢轴圆点 / 骨杆 / 骨尖 / 标签） |
| `预览_姿态测试.png` | 6 组姿态实测：歪头、扇耳、摆尾、蝴蝶结、起跳、组合 |

生成/校验脚本（保留在 `tools/back_rig/`）：
`align_refine.py`（配准精修）→ `build_rig.py`（写 JSON + 出预览）→ `validate_rig.py`（断言校验）。

## 坐标系

- **rig 画布**：1032 × 1254 px，原点左上，x 向右、y 向下，角度**顺时针为正**（屏幕坐标系）。
- **来源**：`原图三视图.png` 后视区 `(955,5)-(1445,620)` 放大 2 倍（980×1230）后整体平移 `(+26,+12)` 留出边距，避免后发左侧被裁。
- **地面锚点 `anchor`** = `[479, 1234]`（两鞋底中点），桌面宠物摆窗口时把这点放到任务栏上沿即可。

## 骨骼（11 根，父骨在前）

| 骨骼 | 父骨 | 枢轴 pivot | 骨尖 tip | 绑定部件 | 用途 / 建议幅度 |
|---|---|---|---|---|---|
| `root` | — | (479,1234) | (479,1190) | — | 地面锚点；`dx/dy` 平移整只桌宠（走路位移、起跳） |
| `hip` | `root` | (476,817) | (476,764) | 下半身（裙+腿+鞋） | 身体重心；±3°~5° 摇摆/走路扭动 |
| `spine` | `hip` | (476,802) | (478,717) | （蝴蝶结挂其下） | 腰部前倾后仰 ±4° |
| `neck` | `spine` | (478,717) | (479,686) | — | 脖颈缓冲 ±3° |
| `head` | `neck` | (479,686) | (484,192) | 后头发身后片（含发带+蓝蝴蝶结整张） | 绕颈根歪头 ±8°；带动呆毛/双耳/身前片/整头长发 |
| `ahoge` | `head` | (564,122) | (561,27) | 呆毛 | 绕发根弹跳 ±15° |
| `ear_L` | `head` | (216,444) | (68,491) | 左鲸鳍耳（裁剪区 x97..714） | 绕耳根扇动 ±15° |
| `ear_R` | `head` | (732,444) | (914,488) | 右鲸鳍耳（裁剪区 x824..1440） | 绕耳根扇动 ±15° |
| `hair_front` | `head` | (482,702) | (485,1057) | 身前片（浅蓝波浪发尾层） | 绕顶部发根摆 ±5°~8° |
| `bow` | `spine` | (473,842) | (466,997) | 腰后白色大蝴蝶结 | 绕结心摆动 ±8° |
| `tail` | `hip` | (481,900) | (829,965) | 鲸尾 | 绕尾根摆尾 ±12°~15° |

## 插槽与层序（z 从小到大 = 从后到前绘制）

| z | 插槽 | 骨骼 | 贴图文件 | 裁剪区 `src_rect` | 说明 |
|---|---|---|---|---|---|
| 0 | `ear_L` | `ear_L` | `后视_鲸鳍耳_透明底.png` | [97,506,618,518] | 左耳在头发后面，只露外缘 |
| 1 | `ear_R` | `ear_R` | `后视_鲸鳍耳_透明底.png` | [824,506,617,518] | 右耳（与左耳同一张图，分开绑骨） |
| 2 | `hair_front` | `hair_front` | `后头发_身前片_透明底.png` | — | 身前片浅蓝发尾层，最后层；被下半身挡住 |
| 3 | `lower` | `hip` | `后视_下半身_透明底.png` | — | 裙+腿+鞋整张；挡住身前片，被后发挡住 |
| 4 | `hair_back` | `head` | `hair_back_short.png`（源：`后头发_身后片_透明底.png`） | — | 后发主体（自带发带和蓝蝴蝶结）；挡住下半身；下半段已压缩使裙摆露出 |
| 5 | `ahoge` | `ahoge` | `后头发_呆毛_透明底.png` | — | 压在发带前方 |
| 6 | `tail` | `tail` | `尾巴组件_透明底.png` | — | 鲸尾；压在裙/后发前方，被蝴蝶结挡住 |
| 7 | `bow` | `bow` | `后视_白色蝴蝶结_透明底.png` | — | 腰后白色蝴蝶结；最前层，挡住尾巴 |

> **遮挡关系（按用户指定）**：
> - 蝴蝶结 → 挡住 → 尾巴（`bow` 在 `tail` 之上）
> - 后头发身后片 → 挡住 → 下半身（`hair_back` 在 `lower` 之上）
> - 下半身 → 挡住 → 头发身前片（`lower` 在 `hair_front` 之上）
>
> 另外保留：双耳在头发后面；呆毛压在发带前方；尾巴压在裙/后发前方。

## JSON 字段约定

- `textures[key] = {file, size}`：`file` 相对 JSON 所在目录。
- `slots[i].matrix = [a,b,c,d,tx,ty]`：**该部件局部像素 → rig 静止坐标** 的仿射矩阵（若带 `src_rect`，局部坐标 = 裁剪后图像坐标）：
  `x' = a*u + b*v + tx`，`y' = c*u + d*v + ty`。
- `bones[i] = {name, parent, pivot, tip, rest_rotation:0, length, description}`。
- 运行时姿态公式（与 `rig_runtime.py` 一致）：
  - 每根骨 `b` 的局部矩阵 `L_b = T(pivot+[dx,dy]) · R(angle) · S(sx,sy) · T(-pivot)`；
  - 世界增量 `W_b = W_parent · L_b`（root 无父骨，`W_root = L_root`）；
  - 插槽最终绘制矩阵 = `W_bone · matrix`。
- 姿态字典示例：`{"head": {"angle": 8}, "root": {"dy": -16}, "tail": {"angle": 12}}`；每个骨可给 `angle`（度）、`dx`、`dy`（rig px）、`sx`、`sy`。

## Python 用法

```python
import sys
sys.path.insert(0, r"E:\projects\whale-pet2\dragonbones\back")
from rig_runtime import BackRig

rig = BackRig(r"E:\projects\whale-pet2\dragonbones\back\whale_back_rig.json")

rest = rig.render()                      # 透明底 RGBA，1032×1254
half = rig.render(scale=0.5)             # 516×627
pose = {"head": {"angle": 6}, "ahoge": {"angle": -12},
        "ear_L": {"angle": 10}, "ear_R": {"angle": -10},
        "tail": {"angle": 10}, "bow": {"angle": -4},
        "hair_front": {"angle": 3}, "root": {"dy": -6}}
img = rig.render(pose, scale=0.5, background=(244, 246, 250))  # RGB 预览
rig.posed_points(pose)                   # 每根骨摆姿态后的 pivot/tip 坐标（命中检测/调试图）
```

接入 PyQt / pygame / tkinter 时：`render()` 返回的 RGBA 图可直接转成 `QImage` / `pygame.image.fromstring` / `ImageTk.PhotoImage`；把 `anchor`（posed：`rig.posed_points()["root"][0]`）对准窗口里的脚底位置即可。

## 配准参数（各 PNG → 原图后视 2x 坐标，未加 +26/+12 平移）

| 部件 | 缩放 s | 旋转° | tx | ty | 配准方式 |
|---|---|---|---|---|---|
| 后头发_身后片 | 0.91610 | 0.000 | -17.50 | 18.30 | SIFT 214 内点（发带/蓝结/头顶发） |
| 后头发_身前片 | 0.63074 | 0.429 | 33.00 | 3.24 | 同画布整张 `test/后头发.png` SIFT 配准后套用 |
| 后头发_呆毛 | 0.78700 | -0.500 | 47.00 | 17.00 | 颜色+倒角模式搜索（弧顶/两端贴合） |
| 后视_鲸鳍耳(左) | 0.42000 | 7.050 | 43.00 | 86.62 | 可见外缘窗 IoU 0.92 |
| 后视_鲸鳍耳(右) | 0.41500 | -8.000 | 242.75 | 175.25 | 可见外缘窗 IoU 0.98 |
| 后视_白色蝴蝶结 | 0.23100 | -0.800 | 275.60 | 704.00 | 颜色+倒角模式搜索（结心/双环/飘带贴合） |
| 后视_下半身 | 0.36690 | -1.280 | 116.85 | 751.95 | SIFT + 鞋/裙摆轮廓核对 |
| 尾巴组件 | 2.00010 | -0.020 | 342.70 | 752.80 | SIFT + 颜色/边缘零误差（贴合最好） |

## 后发压缩（露出裙摆）

- 目的：原来 `hair_back` 发尾落到原图 y≈555，几乎盖住整条裙子；压缩后发尾上移到原图 y≈490（上移约 65 原图 px / 131 rig px），白色蝴蝶结下方能露出裙摆的藏青裙面、金色十字刺绣和白色蕾丝花边。
- 做法：**不改原素材**，由 `tools/back_rig/build_rig.py` 生成派生贴图 `hair_back_short.png`（画布仍 1063×1184）。`seam_rig_y=600`、`band_rig_y=90`：接缝以上（头顶、发带、蓝蝴蝶结、耳朵根部）逐像素保持不变，接缝带内平滑过渡，接缝以下纵向按 `k=0.72` 压缩（预乘 alpha 双线性采样，避免透明边发黑）；`slot.matrix` 与骨骼不变。
- 调参：改 `build_rig.py` 顶部 `HAIR_BACK_EDIT = dict(k=0.72, seam_rig_y=600.0, band_rig_y=90.0)`，`k` 越大头发越长（0.78 约到原图 y 503，0.68 约 y 480），改完重跑 `build_rig.py` 和 `validate_rig.py` 即可。参数也记录在 `whale_back_rig.json` 的 `edits.hair_back` 中。

## 与正视图的高度对齐（2026-12-30 核对）

- 以下数值以 `tools/back_rig/check_view_heights.py` 实时量测为准（正视图 rig 之后若再改部件/参数，脚本会输出新值）。
- 正视图 rig（`dragonbones/front/`）是 **1× 原图像素尺度**：静止 bbox 高 **602px**（画布 y 13..614），锚点 (257,600) 到脚底下沿 +14px、到头顶 −587px。
- 后视图本 rig 是 **2× 原图像素尺度**：原生静止高 **1216px**（换算回原图 1× = **608px**，比正视高 6px / +1.0%）；锚点 (479,1234) 到脚底 +3px、到头顶 −604.5px（按 2× 换算：原生 −1209 / +6）。
- 直接同 `scale=1` 渲染会差 2.02 倍；后视 ×0.5 回到原图尺度后仍高 6px，且按 root 对齐时头顶高 17.5px、脚底悬空 11px。
- 归一化到正视图（等高 + 脚底齐平）：后视 `scale = 602/1216 ≈ 0.495066`（= 0.5 × 602/608），锚点相对正视 root 下移 **11.03px**。贴到正视图 545×620 画布时：

```python
from rig_runtime import BackRig
from PIL import Image
back = BackRig(r"E:\projects\whale-pet2\dragonbones\back\whale_back_rig.json")
bk = back.render(scale=602 / 1216)               # 511×621
canvas = Image.new("RGBA", (545, 620), (0, 0, 0, 0))  # 正视图画布
canvas.alpha_composite(bk, (20, 1))              # 实测 bbox y[13,614]，与正视图同高 602px
```

核对脚本与对比图：`python tools/back_rig/check_view_heights.py` → `预览_正背面高度对比.png`。

## 已知边界

- 7 张 PNG 都是**整张生成件**，没有分片网格/权重：`tail`（尾巴）、`hair_back`（后发）、`lower`（裙+腿）目前是**刚性单片**，只能整片绕骨根旋转；能独立多段摆动的是 `ahoge`、`ear_L/R`、`hair_front`、`bow`。
- 后发/裙摆/蝴蝶结是不同批次生成图，比例与原图有少量差异（后发整体更宽、稍长；已把 `hair_back` 下半段纵向压缩到 72% 露出裙摆，见上文“后发压缩”）；当前层序以观感最接近原图为准。
- 没有做蒙皮权重与动作帧；如果之后要让尾巴分节弯曲或发丝波动，可以给 `tail`/`hair_back` 增加多骨链 + 网格权重（或把这两张再拆片），在当前 JSON 上加字段即可，坐标系与枢轴不用重算。

## 复现

```powershell
python E:\projects\whale-pet2\tools\back_rig\build_rig.py     # 重新生成 JSON 与 4 张预览
python E:\projects\whale-pet2\tools\back_rig\validate_rig.py  # 断言校验（结构/留白/枢轴/层级/多尺度）
```