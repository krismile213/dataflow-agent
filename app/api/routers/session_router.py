"""历史会话接口：任务列表 + 详情（按当前用户隔离）

数据来自 SQLite 任务表（tasks.db）+ output/{user_id}/{session_id}/result.json，
重启服务后历史仍可回看/复现；用户只能看到自己的任务。
"""
from __future__ import annotations

import json

from fastapi import APIRouter, Depends, HTTPException

from app.api.dependencies import get_current_user
from app.core.config import OUTPUT_DIR
from app.data import task_store
from app.utils.path_utils import find_session_dir

router = APIRouter(prefix="/api/sessions", tags=["sessions"])


@router.get("")
async def list_sessions(limit: int = 50,
                        user: dict = Depends(get_current_user)) -> dict:
    tasks = task_store.list_tasks(limit, user_id=user["id"])
    # 兼容多用户改造前的遗留任务（user_id 为空），追加到列表
    legacy = [t for t in task_store.list_tasks(limit, user_id="")
              if t["session_id"] not in {x["session_id"] for x in tasks}]
    tasks = sorted(tasks + legacy, key=lambda t: t.get("created_at") or 0, reverse=True)[:limit]
    for t in tasks:
        base = find_session_dir(user["id"], t["session_id"])
        t["result_exists"] = bool(base and (base / "result.json").exists())
    return {"sessions": tasks, "total": len(tasks)}


@router.get("/{session_id}")
async def get_session(session_id: str,
                      user: dict = Depends(get_current_user)) -> dict:
    task = task_store.get_task(session_id, user_id=user["id"])
    if not task:
        # 兼容遗留任务（user_id 为空）：允许任何登录用户回看开发期任务
        legacy = task_store.get_task(session_id)
        if not legacy or legacy.get("user_id"):
            raise HTTPException(404, "会话不存在")
        task = legacy
    result: dict = {}
    base = find_session_dir(user["id"], session_id)
    if base is not None:
        result_file = base / "result.json"
        if result_file.exists():
            result = json.loads(result_file.read_text(encoding="utf-8"))
    return {"task": task, "result": result}
