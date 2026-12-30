# -*- coding: utf-8 -*-
"""知识库（md 文档目录）与本机持久化设置：供内置 Vue 菜单面板调用。"""
import json
import os
import sys
from pathlib import Path
from typing import List, Optional, Tuple

from . import config

SETTINGS_FILE = "settings.json"
MD_EXTS = (".md", ".markdown")


def runtime_dir() -> Path:
    d = config.RUNTIME_DIR
    d.mkdir(parents=True, exist_ok=True)
    return d


def knowledge_dir() -> Path:
    """知识库目录：打包后为 exe 同级 知识库/，源码运行时为项目根 知识库/。"""
    base = Path(sys.executable).resolve().parent if getattr(sys, "frozen", False) else config.ROOT_DIR
    d = base / "知识库"
    d.mkdir(parents=True, exist_ok=True)
    return d


def normalize_interval(value) -> Optional[Tuple[float, float]]:
    """校验表情间隔 [最小, 最大]（秒，1~600），非法返回 None。"""
    try:
        lo, hi = (float(v) for v in value)
    except (TypeError, ValueError):
        return None
    lo = max(1.0, min(lo, 600.0))
    hi = max(lo, min(hi, 600.0))
    return (lo, hi)


def load_settings(rd: Optional[Path] = None) -> dict:
    try:
        data = json.loads(((rd or runtime_dir()) / SETTINGS_FILE).read_text(encoding="utf-8"))
        return data if isinstance(data, dict) else {}
    except Exception:
        return {}


def save_settings(data: dict, rd: Optional[Path] = None) -> None:
    try:
        d = rd or runtime_dir()
        d.mkdir(parents=True, exist_ok=True)
        (d / SETTINGS_FILE).write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")
    except OSError:
        pass


def _doc_name(name: str) -> Optional[str]:
    """只允许纯文件名（防止 ../ 路径穿越），且必须是 md / markdown。"""
    base = os.path.basename(str(name or ""))
    if not base.lower().endswith(MD_EXTS):
        return None
    return base


def _unique_name(d: Path, name: str) -> str:
    ext = Path(name).suffix
    stem = Path(name).stem
    candidate = name
    i = 1
    while (d / candidate).exists():
        candidate = f"{stem}_{i}{ext}"
        i += 1
    return candidate


def list_docs(kd: Optional[Path] = None) -> List[dict]:
    d = kd or knowledge_dir()
    out: List[dict] = []
    try:
        for p in sorted(d.iterdir(), key=lambda x: x.name):
            if p.is_file() and p.suffix.lower() in MD_EXTS:
                st = p.stat()
                out.append({"name": p.name, "size": st.st_size, "mtime": st.st_mtime})
    except OSError:
        pass
    return out


def import_doc(name: str, content: str, kd: Optional[Path] = None) -> Optional[dict]:
    """把 md 内容保存到知识库目录；重名自动加 _1 序号，不覆盖原文件。"""
    d = kd or knowledge_dir()
    d.mkdir(parents=True, exist_ok=True)
    base = _doc_name(name)
    if base is None:
        return None
    saved = _unique_name(d, base)
    text = str(content or "")
    try:
        (d / saved).write_text(text, encoding="utf-8")
    except OSError:
        return None
    return {"name": saved, "content": text}


def read_doc(name: str, kd: Optional[Path] = None) -> Optional[dict]:
    d = kd or knowledge_dir()
    base = _doc_name(name)
    if base is None:
        return None
    p = d / base
    if not p.is_file():
        return None
    try:
        return {"name": base, "content": p.read_text(encoding="utf-8")}
    except OSError:
        return None


def remove_doc(name: str, kd: Optional[Path] = None) -> bool:
    d = kd or knowledge_dir()
    base = _doc_name(name)
    if base is None:
        return False
    p = d / base
    try:
        if p.is_file():
            p.unlink()
            return True
    except OSError:
        pass
    return False
