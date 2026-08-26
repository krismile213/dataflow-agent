"""DataFrame 会话存储

LangGraph State 只存元数据（摘要、统计结果、路径），不存 DataFrame 本体——
DataFrame 体积大且不易序列化，放进 State 会让图的状态合并/调试变得很重。
这里用 session_id 为 key 的全局存储（借鉴 shopkeeper 把外部对象排除在 State 外的思路），
访问时通过 ContextVar 拿到当前 session_id，避免并发串台。
"""
from __future__ import annotations

import threading

import pandas as pd

_lock = threading.Lock()
_frames: dict[str, pd.DataFrame] = {}
_raw_frames: dict[str, pd.DataFrame] = {}


def put(session_id: str, df: pd.DataFrame) -> None:
    with _lock:
        _frames[session_id] = df


def put_raw(session_id: str, df: pd.DataFrame) -> None:
    """保存原始（清洗前）数据，供异常归因检测真实异常"""
    with _lock:
        _raw_frames[session_id] = df.copy()


def get_raw(session_id: str) -> pd.DataFrame:
    with _lock:
        if session_id in _raw_frames:
            return _raw_frames[session_id]
        if session_id in _frames:
            return _frames[session_id]
        raise KeyError(f"会话 {session_id} 没有数据（可能已过期）")


def get(session_id: str) -> pd.DataFrame:
    with _lock:
        if session_id not in _frames:
            raise KeyError(f"会话 {session_id} 没有数据（可能已过期）")
        return _frames[session_id]


def update(session_id: str, df: pd.DataFrame) -> None:
    with _lock:
        _frames[session_id] = df


def drop(session_id: str) -> None:
    with _lock:
        _frames.pop(session_id, None)
