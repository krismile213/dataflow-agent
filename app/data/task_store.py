"""SQLite 任务持久化：任务元数据表（历史可回看/复现）

- 每个任务一行：instruction / plan / status / 产物路径 / 耗时
- result.json 仍落盘 output/{session_id}/，这里存的是可检索的索引与状态
- 连接按操作新建 + 线程锁，避免并发读写冲突
"""
from __future__ import annotations

import json
import sqlite3
import threading
import time
from pathlib import Path
from typing import Any

from app.core.config import OUTPUT_DIR

DB_PATH = OUTPUT_DIR / "tasks.db"
_lock = threading.Lock()

_SCHEMA = """
CREATE TABLE IF NOT EXISTS tasks (
    session_id   TEXT PRIMARY KEY,
    user_id      TEXT DEFAULT '',
    instruction  TEXT DEFAULT '',
    plan         TEXT DEFAULT '',
    status       TEXT DEFAULT 'running',
    source_meta  TEXT DEFAULT '{}',
    report_paths TEXT DEFAULT '{}',
    chart_paths  TEXT DEFAULT '[]',
    model_results TEXT DEFAULT '{}',
    error        TEXT DEFAULT '',
    created_at   REAL,
    finished_at  REAL
)
"""


def _connect() -> sqlite3.Connection:
    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(str(DB_PATH))
    conn.row_factory = sqlite3.Row
    conn.execute(_SCHEMA)
    # 迁移：旧表补充 user_id 列
    cols = [r[1] for r in conn.execute("PRAGMA table_info(tasks)")]
    if "user_id" not in cols:
        conn.execute("ALTER TABLE tasks ADD COLUMN user_id TEXT DEFAULT ''")
    conn.commit()
    return conn


def create_task(session_id: str, instruction: str, user_id: str = "") -> None:
    with _lock:
        conn = _connect()
        try:
            conn.execute(
                "INSERT OR REPLACE INTO tasks (session_id, user_id, instruction, status, created_at) "
                "VALUES (?, ?, ?, 'running', ?)",
                (session_id, user_id, instruction, time.time()),
            )
            conn.commit()
        finally:
            conn.close()


def finish_task(session_id: str, result: dict | None = None, error: str = "") -> None:
    status = "failed" if error else "done"
    with _lock:
        conn = _connect()
        try:
            conn.execute(
                "UPDATE tasks SET status=?, report_paths=?, chart_paths=?, model_results=?, "
                "error=?, finished_at=? WHERE session_id=?",
                (
                    status,
                    json.dumps((result or {}).get("report_paths", {}), ensure_ascii=False),
                    json.dumps((result or {}).get("chart_paths", []), ensure_ascii=False),
                    json.dumps((result or {}).get("model_results", {}), ensure_ascii=False),
                    error,
                    time.time(),
                    session_id,
                ),
            )
            conn.commit()
        finally:
            conn.close()


def update_plan(session_id: str, plan: dict) -> None:
    with _lock:
        conn = _connect()
        try:
            conn.execute("UPDATE tasks SET plan=? WHERE session_id=?",
                         (json.dumps(plan, ensure_ascii=False), session_id))
            conn.commit()
        finally:
            conn.close()


def list_tasks(limit: int = 50, user_id: str | None = None) -> list[dict[str, Any]]:
    """user_id=None 返回全部；user_id='' 仅返回遗留任务；否则按用户过滤"""
    conn = _connect()
    try:
        if user_id is not None:
            rows = conn.execute(
                "SELECT session_id, user_id, instruction, status, created_at, finished_at, "
                "report_paths, chart_paths, error FROM tasks WHERE user_id=? "
                "ORDER BY created_at DESC LIMIT ?", (user_id, limit)).fetchall()
        else:
            rows = conn.execute(
                "SELECT session_id, user_id, instruction, status, created_at, finished_at, "
                "report_paths, chart_paths, error FROM tasks "
                "ORDER BY created_at DESC LIMIT ?", (limit,)).fetchall()
        return [_row_to_dict(r) for r in rows]
    finally:
        conn.close()


def get_task(session_id: str, user_id: str | None = None) -> dict[str, Any] | None:
    """user_id=None 不校验归属；user_id 指定时按归属过滤（含空串=仅遗留任务）"""
    conn = _connect()
    try:
        if user_id is not None:
            row = conn.execute(
                "SELECT * FROM tasks WHERE session_id=? AND user_id=?",
                (session_id, user_id)).fetchone()
        else:
            row = conn.execute(
                "SELECT * FROM tasks WHERE session_id=?", (session_id,)).fetchone()
        return _row_to_dict(row) if row else None
    finally:
        conn.close()


def _row_to_dict(row: sqlite3.Row) -> dict[str, Any]:
    d = dict(row)
    for key in ("report_paths", "chart_paths", "model_results", "source_meta"):
        if key in d and d[key]:
            try:
                d[key] = json.loads(d[key])
            except (json.JSONDecodeError, TypeError):
                d[key] = {}
    return d
