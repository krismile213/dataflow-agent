"""任务接口：上传数据文件 + 创建分析任务（需登录）

任务优先写入 Redis 队列（ARQ worker 执行），Redis 不可用时降级为进程内直接执行。
"""
from __future__ import annotations

import asyncio
import uuid
from pathlib import Path

from fastapi import APIRouter, Depends, File, Form, HTTPException, UploadFile

from app.api.dependencies import get_current_user
from app.core import config
from app.queue import enqueue
from app.services import task_service

router = APIRouter(prefix="/api/task", tags=["task"])

_ALLOWED_SUFFIX = {".xlsx", ".xls", ".csv"}


@router.post("")
async def create_task(
    files: list[UploadFile] | None = File(None),
    instruction: str = Form(""),
    needs_modeling: bool = Form(False),
    db_question: str = Form(""),
    join_config: str = Form(""),
    user: dict = Depends(get_current_user),
) -> dict:
    files = files or []
    if not files and not db_question.strip():
        raise HTTPException(400, "请上传数据文件，或填写数据库查询问题（NL2SQL）")
    if len(files) > 1 and not join_config.strip():
        raise HTTPException(400, "多文件分析需要 join 配置（join_config JSON）")

    user_id = user["id"]
    session_id = uuid.uuid4().hex[:12]
    saved: list[str] = []

    for f in files:
        filename = Path(f.filename or "data.csv").name
        suffix = Path(filename).suffix.lower()
        if suffix not in _ALLOWED_SUFFIX:
            raise HTTPException(400, f"仅支持 {sorted(_ALLOWED_SUFFIX)} 文件，收到 {suffix or '无后缀'}")
        upload_dir = config.UPLOAD_DIR / user_id / session_id
        upload_dir.mkdir(parents=True, exist_ok=True)
        dest = upload_dir / filename
        content = await f.read()
        if not content:
            raise HTTPException(400, f"文件 {filename} 为空")
        dest.write_bytes(content)
        saved.append(str(dest))

    task_kwargs = {
        "session_id": session_id,
        "instruction": instruction,
        "source_path": saved[0] if len(saved) == 1 else None,
        "multi_paths": saved if len(saved) > 1 else None,
        "join_config": join_config.strip() or None,
        "db_question": db_question.strip() or None,
        "needs_modeling": needs_modeling,
        "user_id": user_id,
    }
    queued = await enqueue.enqueue_or_run(task_kwargs)
    if not queued:
        # Redis 不可用：降级为进程内直接执行
        asyncio.create_task(task_service.run_task(**task_kwargs))

    return {
        "session_id": session_id,
        "queued": queued,
        "message": ("任务已入队（Redis 队列）" if queued
                    else "任务已创建（Redis 不可用，进程内执行）"),
        "result_endpoint": f"/api/task/{session_id}/result",
    }


@router.post("/db/test")
async def test_db(user: dict = Depends(get_current_user)) -> dict:
    """数据库连通性测试（P1）：返回 meta/dw 库表数量"""
    from app.db import connector
    from app.core.config import DB_DW_NAME, DB_ENABLED, DB_META_NAME
    if not DB_ENABLED:
        raise HTTPException(400, "未配置数据库密码（.env 的 DB_PASSWORD）")
    try:
        meta_tables = await connector.fetch_df("SHOW TABLES", DB_META_NAME)
        dw_tables = await connector.fetch_df("SHOW TABLES", DB_DW_NAME)
        return {
            "ok": True,
            "meta_tables": meta_tables.iloc[:, 0].tolist(),
            "dw_tables": dw_tables.iloc[:, 0].tolist(),
        }
    except Exception as e:  # noqa: BLE001
        raise HTTPException(500, f"数据库连接失败：{type(e).__name__}: {e}")
