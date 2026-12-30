# 鲸鱼女仆 Python 桌宠（whale-pet）

纯 Python + PySide6 实现的 Windows 桌面宠物，只读复用 `dragonbones/` 下已定稿的三视图绑骨（正 / 侧 / 后），运行时只加载离线烘焙好的 PNG 帧缓存，不逐帧调用骨架渲染器。

## 快速开始

```powershell
cd E:\projects\whale-pet2
pip install -r requirements.txt     # PySide6（本机已装 6.12.1）；numpy / Pillow / opencv-python 用于烘焙与自检
python -m app                       # 启动桌宠（app/assets/frames 已烘焙好，可秒开）
```

常用命令：

```powershell
python -m app --selftest    # 无窗口自检（退出码 0 即通过）
python -m app.bake          # 离线烘焙帧缓存（缓存缺失/版本变化时自动烘焙，否则跳过）
python -m app.bake --force  # 强制重新烘焙全部帧 + 托盘图标 + 内置 GIF
python -m app --rebake      # 同上（等价于强制烘焙后退出）
```

> 首次运行若 `app/assets/frames/` 不存在，`python -m app` 会自动先烘焙（约 1~2 分钟）再启动。
> 仓库里已附带烘焙好的 `app/assets/frames/`（474 帧，front/idle 20fps、front/sleep 12fps、side/walk 30fps），无需再烘焙。

## 操作说明

| 操作 | 效果 |
| --- | --- |
| 左键单击角色 | 发呆时随机播一个小动作；走路时停下转身后随机播一个动作；打瞌睡时唤醒并伸懒腰；动作播放中忽略 |
| 左键按住拖动（>4px） | 拎起角色（正视图被拎姿态），跟随鼠标移动；松手后受重力落回任务栏上沿并压缩回弹，落差 >120px 会“懵逼” |
| 左键单击透明区域 | 穿透到后面的桌面/窗口（不挡点击） |
| 右键角色 | 小菜单：`动作 ▸`（9 个动作）/ `散步` / `睡觉` / `发表情` / `打开 Vue 菜单` / `隐藏到托盘` / `退出` |
| 右键 → 打开 Vue 菜单 | 打开**内置** Vue 菜单面板（同一进程内，无第二个 exe）：动作 / 行为 / 表情间隔设置 / 知识库对话框 |
| 托盘图标双击（或单击） | 从托盘恢复显示并重启主循环 |
| 托盘右键 | `隐藏到托盘` / `显示`、`发表情`、`退出` |

### 对话气泡 · 状态随机表情包

角色会**根据当前状态**随机在头顶的对话气泡里弹出 GIF 表情包（发呆 / 走路 / 睡觉 / 各个动作 / 被拎起），气泡透明、置顶、点击穿透，跟随角色移动。

- 随机弹出间隔 `30~60` 秒（`STICKER_INTERVAL`），自动走动/发呆切换不会额外触发；
- **与桌宠互动时会立即弹一张对应状态的表情**：单击角色（触发动作）、拎起拖拽、右键菜单的动作 / 散步 / 睡觉，气泡约 0.3~0.8 秒后出现；弹出的同时重置下一次随机间隔。


把你自己下载的 GIF 表情包直接放进 **`E:\projects\whale-pet2\表情包\`** 文件夹即可（支持 `.gif / .png / .webp`，运行中每 5 秒自动扫描，新增/删除无需重启）：

- 文件名（或所在子文件夹名）包含关键词会**自动归类**到对应状态优先弹出，详见 `表情包/说明.txt`；
  例如 `开心_xxx.gif` → 开心等动作，`睡觉_晚安.gif` → 打瞌睡/睡眠，`害羞_xxx.gif` → 害羞，`晕_xxx.gif` → 懵逼，`走路_xxx.gif` → 走路……
- 不含关键词的 GIF 当作“通用表情”，任何状态都有机会被抽到。
- 没有专属关键词的状态会按近义类回退（`STICKER_TAG_ALIASES`）：打瞌睡 → 睡觉类、招手 → 开心类、伸懒腰 → 日常类；仍然优先用用户目录里命中关键词的表情。
- `表情包/` 为空时自动使用内置的 8 个备用 GIF（`app/assets/gifs/`，由烘焙生成）。
- 单个文件请小于 20MB，显示时按比例缩放到最长边 96px；坏文件会自动跳过并在控制台提示。

### 内置 Vue 菜单面板（`menu-app/`，Vue 3 + Vite，由桌宠进程内 Qt WebEngine 承载）

不再是单独的 Electron 应用，而是桌宠**同进程内**的 QWebEngineView 悬浮面板（无边框、透明圆角、失焦自动收起，按 Esc 收起），通过 QWebChannel 直接调用 Python，无 HTTP、无端口。两个页签：

- **控制**：实时状态、9 个动作、散步 / 睡觉 / 发表情 / 隐藏显示 / 退出桌宠；可调「表情包随机间隔」（1~600 秒，立即生效并记住，下次启动桌宠自动恢复）。
- **知识库**：在对话框里**手动逐条**输出 md 文档中的知识（不自动播放）。
  - 「上传 md」或把 `.md` 文件拖进对话框 → 保存到**知识库目录**（开发时为项目根 `知识库/`，打包后为 exe 同级 `知识库/`），重名自动加 `_1` 序号；
  - 按 `##` / `###` 标题拆成一条条知识（`Python如何定义.md` 共 83 条），卡片带章节标签与进度，支持 `上一条` / `下一条` / `从头`，并记住每份文档读到的位置；不需要桌宠运行也能打开；
  - 知识库目录可点 📂 直接打开。
- **AI 对话**：接入 OpenAI 兼容的对话大模型（默认 DeepSeek：`https://api.deepseek.com`，模型 `deepseek-chat`，Base URL 与模型可改），角色扮演鲸鱼女仆，多轮上下文 + 流式输出（可中途停止 / 清空）。
  - **API Key 不保存**：只放在面板内存里，面板收起后清空、需要重新输入，不写入任何文件；
  - **知识库记忆**：每次进程启动/重新打开面板后的**首次对话前**初始化 —— 读取（不存在则创建）`知识库/AI对话记忆.md` 作为参考记忆；**面板收起 / 退出桌宠前强制整理**把本轮问答按时间段落追加写回该 md（同时会出现在「知识库」页签的文档列表里）；
  - 请求由桌宠 Python 侧发起（流式 SSE），不依赖浏览器跨域；错误（401 Key 无效 / 402 余额不足 / 429 限流 / 超时 / 连接失败等）会翻译成中文提示。

```powershell
python -m app --open-menu          # 启动桌宠并直接打开菜单面板（右键「打开 Vue 菜单」效果相同）
cd E:\projects\whale-pet2\menu-app
npm install
npm run build:web                  # 修改前端后重新构建到 menu-app/dist（再重新打包 exe）
```

## 可调参数

所有参数集中在 **`app/config.py`**：

- 显示：`DISPLAY_SCALE`（默认 0.325，即原 0.65 的一半，角色约 196px 高）、`FPS`（30）、`INTERACT_FPS`（60）、特效留白 `FX_MARGIN_*`
- 转身：`TURN_DURATION`（0.24s）、`TURN_MIN_SX`（0.06）、`EXTRUDE_LAYERS`（7）、挤出层亮度 0.72→0.30、偏移系数 0.8
- 行走：`WALK_SPEED`（40 px/s，随显示缩放等比调整避免滑步）、`WALK_CYCLE`（0.90s）、`WALK_LEAN_DEG`（4°）、`WALK_DURATION`（1.2~3.5s）
- 物理：`GRAVITY`（2200）、落地压缩 `LAND_SQUASH / LAND_STRETCH / LAND_SETTLE`、`HIGH_FALL_PX`（120）
- 行为：`IDLE_DURATION`（3~8s）、`SLEEP_DURATION`（15~35s）、`EVENT_WEIGHTS`（走动 35% / 动作 30% / 瞌睡 15% / 继续发呆 20%）
- 鼠标：`DRAG_THRESHOLD`（4px）、`CLICK_MAX_MS`（350ms）
- 表情包：`STICKER_DIR`（`表情包/`）、`STICKER_INTERVAL`（30~60s）、`STICKER_DURATION`（2.6~4.2s）、`STICKER_MAX_PX`（96）、`STICKER_TAG_RULES`（关键词归类表）

动作的时长、权重、特效时间轴在 `app/actions.py`；姿态函数与转身/落地曲线在 `app/anim.py`。修改 `anim.py`、`actions.py` 的帧配置或 `rigs.py` 后缓存版本会自动失效，执行 `python -m app.bake` 重新烘焙即可。

## 项目结构（`app/`）

```
app/
  __main__.py / main.py   入口（--selftest / --rebake）
  config.py               所有可调参数
  rigs.py                 三视图加载适配（importlib 独立模块名，统一 RGBA / 锚点 / 后视归一化）
  anim.py                 程序化姿态函数 + 转身/落地纯数学曲线
  actions.py              9 个一次性动作注册表（ActionSpec / list_actions / get_action / play / random_action）
  bake.py                 离线预渲染：帧缓存 meta.json、托盘图标、内置 GIF 表情
  renderer.py             QPixmap 帧缓存、脚底锚点绘制、镜像、压暗挤出层转身、命中检测
  character.py            状态机 + 物理（发呆调度、走动、拖拽、重力、落地回弹、隐藏）
  effects.py              爱心 / 汗滴 / 音符 / 星星 / Zzz / 绕头旋转星星
  sticker.py              对话气泡窗口 + 表情库扫描 / 归类 / 按状态随机弹出
  window.py               透明无边框置顶窗口、WM_NCHITTEST 点击穿透、鼠标/右键菜单、主循环
  tray.py                 系统托盘
  menu_window.py          内置 Vue 菜单面板（QWebEngineView 透明窗口 + QWebChannel 桥接）
  ai_chat.py              AI 对话：OpenAI 兼容流式请求（后台线程 + SSE 解析 + 错误翻译）
  ai_memory.py            AI 对话知识库记忆：知识库/AI对话记忆.md 初始化读取与退出前整理写入
  knowledge.py            知识库目录（md 保存/读取/删除/唯一命名）与设置持久化
  self_test.py            无窗口自检
  assets/
    frames/               烘焙好的三视图帧序列（正/侧/后）
    gifs/                 内置备用 GIF 表情
    tray_icon.png         托盘图标（由正视图头部裁剪生成）
表情包/                    用户自己的 GIF 表情包目录（直接丢 GIF 进去即可）
知识库/                    Vue 菜单「知识库」导入的 md 文档保存目录（自动创建）
menu-app/                  Vue 菜单面板前端（Vue 3 + Vite，构建产物 dist/ 被打进桌宠 exe）
  src/                    Vue 界面：控制面板 MenuPanel、知识对话框 KnowledgeDialog、md 解析 mdParser、桥接 petApi
鲸鱼女仆桌宠/              打包产物（位于项目根目录，唯一 exe）：鲸鱼女仆桌宠.exe + _internal/ + 表情包/ + 知识库/
launcher.py               打包后 exe 的启动入口（设置 exe 同级表情包目录 + 校验内置帧缓存）
build_exe.py              一键打包脚本（PyInstaller，内置帧缓存 + Vue 面板 dist）
```

> 旧的 `dist\鲸鱼女仆桌宠\` 和原 Electron `menu-app\release\` 已不再使用，可以删除。

## 打包 exe

```powershell
pip install pyinstaller
python build_exe.py
```

- 产物：**项目根目录** `鲸鱼女仆桌宠\鲸鱼女仆桌宠.exe`（onedir 目录版，单个 exe 包含桌宠 + 内置 Vue 菜单面板，需整个 `鲸鱼女仆桌宠` 文件夹一起拷贝；内置烘焙好的帧缓存，启动秒开、无控制台黑框）
- 表情包：打包时已把 `表情包/` 复制到 exe 同级目录，直接把 GIF 丢进 `鲸鱼女仆桌宠\表情包\` 即可生效（运行中每 5 秒自动扫描）
- 知识库：exe 同级自动创建 `鲸鱼女仆桌宠\知识库\`，菜单面板里上传的 md 保存到这里
- 打包后修改了 `app/anim.py`、`app/actions.py` 或 `app/rigs.py` 时，需先 `python -m app.bake` 再重新执行 `python build_exe.py`，否则 exe 会提示帧缓存版本不匹配；修改了菜单前端（`menu-app/src`）需先 `cd menu-app && npm run build:web`

## 实现要点

- **窗口**：`FramelessWindowHint + WA_TranslucentBackground + WindowStaysOnTopHint + Tool + WindowDoesNotAcceptFocus`，Win32 侧补 `WS_EX_TOOLWINDOW | WS_EX_NOACTIVATE`（不占任务栏、不进 Alt+Tab、不抢焦点）。
- **点击穿透**：拦截 `WM_NCHITTEST`（按 DPI 把物理坐标换算为逻辑坐标），当前帧角色不透明像素处返回 `HTCLIENT`，透明区域返回 `HTTRANSPARENT`。
- **地面**：`ground_y = 主屏 availableGeometry().bottom() + 1`，所有视图脚底锚点落在该线上；后视图按 `602/1216` 归一化并做 `y + 11.03` 锚点补偿。
- **转身**：0.24s（0.12s 压扁到 sx=0.06 + 0.12s 新视图展开），背后叠 7 层从 ×0.72 到 ×0.30 逐层压暗的剪影并向身后偏移，脚底锚点不动。
- **正视图手臂层**：`app/rigs.py` 加载时仅在内存中把 `slot_arm_r / slot_arm_l` 排到 `slot_face` 之后（呆毛之下），招手/开心/伸懒腰抬臂时手臂显示在脸的上层，不改动 `dragonbones/` 文件；`招手` 使用角色左手（`arm_l`，画面右侧手臂）抬起摆动。为避免手臂压住脸，抬手角度收在脸侧：招手 `arm_l` 为 -72°±18° 且头向反侧微歪 -8°；伸懒腰 `arm_r` +50°、`arm_l` -88°（各带 ±3° 抖动），手掌停在脸颊两侧、不遮挡眼睛。
- **性能**：运行时只读 PNG 帧缓存常驻 QPixmap；30fps（拖拽/下落/落地 60fps）；隐藏到托盘时停止主循环定时器并暂停气泡动画，仅保留托盘事件循环。

## 自检覆盖（`python -m app --selftest`）

三视图加载与统一尺度换算、烘焙缓存完整性、9 个动作注册表（名称/时长/特效/权重/随机覆盖）、转身时长与缩放曲线采样、挤出层亮度与方向、状态机关键转移（出发/停下/单击/动作中忽略/拖拽/高低落差落地/睡醒与 `doze→stretch`/边界折返/隐藏暂停恢复/害羞翻面/转圈舞视角序列）、特效类型覆盖与粒子边界、表情包归类与用户目录/内置兜底/热扫描、知识库与内置菜单面板（间隔校验 / 设置持久化 / md 导入重名序号 / 路径穿越防护 / 非 md 拒绝 / 读取删除 / 桥接槽函数状态与命令转交）、离屏绘制与命中检测。
