"""请求/会话级上下文（ContextVar 协程级隔离）

借鉴 deep_search_pro 的经验：asyncio 单线程事件循环下，
多个请求/后台任务并发执行时，全局变量会互相串台。
用 ContextVar 保存 session_id / session_dir，深层工具函数零传参即可
感知"当前服务哪个会话"，并在 finally 中 reset token 防止污染下一个请求。
"""
from __future__ import annotations

from contextvars import ContextVar, Token
from pathlib import Path

_session_id_ctx: ContextVar[str] = ContextVar("session_id", default="")
_session_dir_ctx: ContextVar[Path] = ContextVar("session_dir", default=Path("."))


def set_session(session_id: str, session_dir: Path) -> Token:
    token = _session_id_ctx.set(session_id)
    _session_dir_ctx.set(session_dir)
    return token


def reset_session(token: Token) -> None:
    _session_id_ctx.reset(token)


def get_session_id() -> str:
    return _session_id_ctx.get()


def get_session_dir() -> Path:
    return _session_dir_ctx.get()
