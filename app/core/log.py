"""日志：loguru + request_id/session_id 全链路注入

request_id 与 session_id 写入 ContextVar，loguru filter 从上下文读取并
拼进每条日志，便于按请求/会话聚合排查（借鉴 shopkeeper-agent 的日志方案）。
"""
from __future__ import annotations

import sys

from loguru import logger

from app.core import context


def _inject_request_id(record: dict) -> bool:
    record["extra"]["session_id"] = context.get_session_id() or "-"
    return True


def setup_logging() -> None:
    logger.remove()
    logger.add(
        sys.stderr,
        level="INFO",
        format=(
            "<green>{time:HH:mm:ss}</green> | <level>{level: <7}</level> | "
            "session=<cyan>{extra[session_id]}</cyan> | {message}"
        ),
        filter=_inject_request_id,
    )
