# -*- coding: utf-8 -*-
"""打包后 exe 的启动入口（源码模式等价于 python -m app）。"""
import ctypes
import sys
from pathlib import Path


def setup_frozen() -> None:
    """打包环境：表情包目录指向 exe 同级的 表情包/，并校验内置帧缓存。"""
    from app import config
    config.STICKER_DIR = Path(sys.executable).resolve().parent / "表情包"


def cache_error() -> str:
    """打包环境下帧缓存无效时返回错误提示；正常返回空串。"""
    if not getattr(sys, "frozen", False):
        return ""
    try:
        from app import bake
        ok = bake.is_cache_valid()
    except Exception as exc:
        return f"帧缓存校验失败：{exc}"
    if ok:
        return ""
    return "内置帧缓存缺失或版本不匹配，请重新执行 python build_exe.py 打包。"


def main() -> int:
    if getattr(sys, "frozen", False):
        setup_frozen()
        err = cache_error()
        if err:
            ctypes.windll.user32.MessageBoxW(0, err, "鲸鱼女仆桌宠", 0x10)
            return 1
    from app.main import main as pet_main
    return pet_main()


if __name__ == "__main__":
    sys.exit(main())
