"""SSE 事件总线：session_id -> asyncio.Queue

图在事件循环中同步执行，节点内通过 publish_sync 立即投递事件；
SSE 端点订阅队列并逐帧转发（借鉴 shopkeeper 的 SSE 进度方案）。
"""
from __future__ import annotations

import asyncio
import threading
import time
from typing import Any

_lock = threading.Lock()
_queues: dict[str, asyncio.Queue] = {}


def subscribe(session_id: str) -> asyncio.Queue:
    q: asyncio.Queue = asyncio.Queue(maxsize=1000)
    with _lock:
        _queues[session_id] = q
    return q


def unsubscribe(session_id: str) -> None:
    with _lock:
        _queues.pop(session_id, None)


def publish_sync(session_id: str, event_type: str, **payload: Any) -> None:
    """同步发布（节点/服务在同一事件循环中调用，put_nowait 安全）"""
    with _lock:
        q = _queues.get(session_id)
    if q is None:
        return
    event = {"type": event_type, "ts": time.time(), **payload}
    try:
        q.put_nowait(event)
    except asyncio.QueueFull:
        pass  # 消费方过慢时丢弃进度事件，不阻塞分析主流程
