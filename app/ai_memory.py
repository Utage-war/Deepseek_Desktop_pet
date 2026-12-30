# -*- coding: utf-8 -*-
"""AI 对话知识库记忆：进程结束前把本轮对话整理成一个 md 文档保存到 知识库/，首次对话前读取初始化。"""
from datetime import datetime
from pathlib import Path
from typing import List, Optional, Sequence, Tuple

from . import knowledge

MEMORY_FILE = "AI对话记忆.md"
HEADER = (
    "# AI 对话记忆\n\n"
    "> 由桌宠「AI 对话」自动整理：每次进程结束前把对话保存到这里，每次首次对话前读取本文件作为参考记忆。\n"
)


def memory_path(kd: Optional[Path] = None) -> Path:
    d = kd or knowledge.knowledge_dir()
    d.mkdir(parents=True, exist_ok=True)
    return d / MEMORY_FILE


def ensure_memory(kd: Optional[Path] = None) -> Path:
    """初始化知识库记忆文档：不存在则创建带标题头的 md。"""
    p = memory_path(kd)
    if not p.exists():
        p.write_text(HEADER, encoding="utf-8")
    return p


def read_memory(kd: Optional[Path] = None) -> str:
    p = ensure_memory(kd)
    try:
        return p.read_text(encoding="utf-8")
    except OSError:
        return HEADER


def format_section(pairs: Sequence[Tuple[str, str]], stamp: Optional[datetime] = None) -> str:
    """把一组 (用户问, 女仆答) 整理成 Markdown 段落。"""
    stamp = stamp or datetime.now()
    lines: List[str] = [f"## {stamp.strftime('%Y-%m-%d %H:%M')} 对话", ""]
    for q, a in pairs:
        q = str(q or "").strip()
        a = str(a or "").strip()
        lines.append("**用户：**")
        lines.append("")
        lines.append(q or "（空）")
        lines.append("")
        lines.append("**鲸鱼女仆：**")
        lines.append("")
        lines.append(a or "（空）")
        lines.append("")
    return "\n".join(lines).rstrip() + "\n"


def save_session(pairs: Sequence[Tuple[str, str]], kd: Optional[Path] = None,
                 stamp: Optional[datetime] = None) -> bool:
    """进程结束前强制整理：把本轮对话追加写入知识库记忆 md；没有内容返回 False。"""
    cleaned = [(str(q or "").strip(), str(a or "").strip()) for q, a in (pairs or [])]
    cleaned = [(q, a) for q, a in cleaned if q or a]
    if not cleaned:
        return False
    p = ensure_memory(kd)
    try:
        old = p.read_text(encoding="utf-8").rstrip()
        p.write_text(old + "\n\n" + format_section(cleaned, stamp), encoding="utf-8")
        return True
    except OSError:
        return False


def memory_context(max_chars: int = 6000, kd: Optional[Path] = None) -> str:
    """首次对话前初始化：读取记忆 md；超长时只取最近的部分，控制上下文大小。"""
    text = read_memory(kd).strip()
    if len(text) <= max_chars:
        return text
    return "……\n" + text[-max_chars:]
