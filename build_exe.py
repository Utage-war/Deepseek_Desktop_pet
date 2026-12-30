# -*- coding: utf-8 -*-
"""一键打包 Windows exe：python build_exe.py

产物：项目根目录/鲸鱼女仆桌宠/鲸鱼女仆桌宠.exe（onedir 目录版，单个 exe 含桌宠 + 内置 Vue 菜单面板）
"""
import os
import shutil
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent
APP_NAME = "鲸鱼女仆桌宠"
BUILD_DIR = ROOT / "build"
DIST_DIR = ROOT
MENU_DIST = ROOT / "menu-app" / "dist"
ICON_PATH = BUILD_DIR / "whale_pet.ico"
SEP = os.pathsep


def make_icon() -> None:
    """由托盘图标生成多尺寸 exe 图标。"""
    from PIL import Image

    BUILD_DIR.mkdir(parents=True, exist_ok=True)
    src = ROOT / "app" / "assets" / "tray_icon.png"
    im = Image.open(src).convert("RGBA")
    im.save(ICON_PATH, format="ICO", sizes=[(16, 16), (24, 24), (32, 32), (48, 48), (64, 64)])
    print(f"[build] 图标: {ICON_PATH}")


def run_pyinstaller() -> None:
    assets = ROOT / "app" / "assets"
    if not (MENU_DIST / "index.html").exists():
        subprocess.run(["npm", "run", "build:web"], check=True, cwd=str(ROOT / "menu-app"), shell=(os.name == "nt"))
        print("[build] 已构建 Vue 菜单前端: menu-app/dist")
    cmd = [
        sys.executable, "-m", "PyInstaller",
        "--noconfirm", "--clean", "--windowed",
        "--name", APP_NAME,
        "--icon", str(ICON_PATH),
        "--distpath", str(DIST_DIR),
        "--workpath", str(BUILD_DIR / "work"),
        "--specpath", str(BUILD_DIR),
        "--paths", str(ROOT),
        "--add-data", f"{assets}{SEP}app/assets",
        # 帧缓存版本校验需要读取这两个源文件
        "--add-data", f"{ROOT / 'app' / 'anim.py'}{SEP}app",
        "--add-data", f"{ROOT / 'app' / 'rigs.py'}{SEP}app",
        # 内置 Vue 菜单面板前端（Qt WebEngine 加载）
        "--add-data", f"{MENU_DIST}{SEP}menu/dist",
        "--exclude-module", "PIL",
        "--exclude-module", "cv2",
        str(ROOT / "launcher.py"),
    ]
    subprocess.run(cmd, check=True, cwd=str(ROOT))


def copy_stickers() -> None:
    """把项目里的表情包复制到 exe 同级目录，用户可直接增删 GIF。"""
    src = ROOT / "表情包"
    dst = DIST_DIR / APP_NAME / "表情包"
    if src.is_dir():
        shutil.copytree(src, dst, dirs_exist_ok=True)
        print(f"[build] 表情包: {dst}")


def prepare_knowledge() -> None:
    """确保 exe 同级有 知识库/ 目录（导入的 md 会保存到这里）。"""
    dst = DIST_DIR / APP_NAME / "知识库"
    dst.mkdir(parents=True, exist_ok=True)
    print(f"[build] 知识库: {dst}")


def main() -> int:
    make_icon()
    run_pyinstaller()
    copy_stickers()
    prepare_knowledge()
    exe = DIST_DIR / APP_NAME / f"{APP_NAME}.exe"
    if not exe.exists():
        print(f"[build] 打包失败，未找到 {exe}", file=sys.stderr)
        return 1
    print(f"[build] 完成: {exe}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
