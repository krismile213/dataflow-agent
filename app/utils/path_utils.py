"""路径安全工具：会话目录创建与越界防护

借鉴 deep_search_pro 的经验：
- 所有会话产物只能落在 output/{session_id}/ 内
- 对外提供文件下载时，必须校验目标路径在会话目录内（拒绝路径穿越）
"""
from __future__ import annotations

import re
from datetime import datetime
from pathlib import Path

from app.core import config, context

# 需要清洗的"幻觉前缀"（LLM/上层调用可能拼出来的绝对路径）
_ILLUSION_PREFIXES = (
    "/workspace",
    "/mnt/data",
    "/home/user",
    "/root",
    "C:\\",
    "D:\\",
)


def create_session_dir(user_id: str, session_id: str) -> Path:
    """创建并返回用户会话目录 output/{user_id}/{YYYYMMDD}/{session_id}，同时写入 ContextVar"""
    date_dir = datetime.now().strftime("%Y%m%d")
    session_dir = config.OUTPUT_DIR / user_id / date_dir / session_id
    session_dir.mkdir(parents=True, exist_ok=True)
    (session_dir / "charts").mkdir(exist_ok=True)
    return session_dir


def find_session_dir(user_id: str, session_id: str) -> Path | None:
    """查找会话目录：用户日期结构 output/{user_id}/{YYYYMMDD}/{session_id}、
    用户旧结构 output/{user_id}/{session_id}、遗留任务 output/legacy/{date}/{session_id}"""
    base = config.OUTPUT_DIR / user_id
    if base.exists():
        # 日期结构
        for d in base.iterdir():
            if d.is_dir() and (d / session_id).is_dir():
                return d / session_id
        # 旧结构（无日期层）
        old = base / session_id
        if old.is_dir():
            return old
    # 遗留任务（无用户归属，整理后位于 output/legacy/{date}/{session_id}）
    legacy_base = config.OUTPUT_DIR / "legacy"
    if legacy_base.exists():
        for d in legacy_base.iterdir():
            if d.is_dir() and (d / session_id).is_dir():
                return d / session_id
    return None


def sanitize_rel_path(rel_path: str) -> Path:
    """清洗相对路径：剥掉绝对前缀 / 去重父级，只保留相对部分"""
    p = rel_path.replace("\\", "/").strip("/")
    for prefix in _ILLUSION_PREFIXES:
        if p.startswith(prefix):
            p = p[len(prefix):].strip("/")
    parts = [seg for seg in p.split("/") if seg not in ("", ".", "..")]
    return Path(*parts) if parts else Path(".")


def resolve_in_session(rel_path: str) -> Path:
    """把相对路径解析到当前会话目录内；越界路径会抛 ValueError"""
    session_dir = context.get_session_dir()
    target = (session_dir / sanitize_rel_path(rel_path)).resolve()
    if not target.is_relative_to(session_dir.resolve()):
        raise ValueError(f"路径越界：{rel_path}")
    return target


def is_within(base: Path, target: Path) -> bool:
    """校验 target 是否在 base 目录内（用于下载接口）"""
    try:
        return Path(target).resolve().is_relative_to(Path(base).resolve())
    except (OSError, ValueError):
        return False
