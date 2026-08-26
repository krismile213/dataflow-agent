"""进度/结果/文件下载接口

- SSE 流：实时推送节点进度与最终结果（`?token=` 鉴权）
- 结果文件：按用户+日期目录 output/{user_id}/{YYYYMMDD}/{session_id}/，兼容旧结构
  与遗留任务；文件带路径穿越校验；浏览器原生请求（img/a 标签）无法带 Header，
  统一经 `?token=` 鉴权
"""
from __future__ import annotations

import asyncio
import json

from fastapi import APIRouter, Depends, HTTPException, Query, Request
from fastapi.responses import FileResponse, StreamingResponse

from app.api.dependencies import get_user_flexible
from app.auth import security
from app.core import config
from app.services import event_bus
from app.utils.path_utils import find_session_dir, is_within

router = APIRouter(prefix="/api/task", tags=["task"])


def _require_user(token: str = "") -> dict:
    """token 鉴权（Header 或 query），供浏览器原生请求（img/a/EventSource）使用"""
    if token:
        payload = security.decode_token(token)
        if payload:
            return {"id": payload["sub"]}
    raise HTTPException(401, "未登录")


def _locate_result(session_id: str, user_id: str) -> dict | None:
    """返回 result.json 内容；按用户（含日期/旧结构）与遗留目录查找"""
    base = find_session_dir(user_id, session_id)
    if base is None:
        return None
    result_file = base / "result.json"
    if result_file.exists():
        return json.loads(result_file.read_text(encoding="utf-8"))
    return None


@router.get("/{session_id}/stream")
async def stream_progress(session_id: str, request: Request,
                          token: str = Query("")) -> StreamingResponse:
    _require_user(token)
    # 节点按 session_id 发布事件（uuid 随机不可猜）
    queue = event_bus.subscribe(session_id)

    async def gen():
        try:
            while True:
                if await request.is_disconnected():
                    break
                try:
                    event = await asyncio.wait_for(queue.get(), timeout=15)
                    yield f"data: {json.dumps(event, ensure_ascii=False)}\n\n"
                except asyncio.TimeoutError:
                    yield ": keepalive\n\n"
        finally:
            event_bus.unsubscribe(session_id)

    return StreamingResponse(gen(), media_type="text/event-stream")


@router.get("/{session_id}/result")
async def get_result(session_id: str,
                     user: dict = Depends(get_user_flexible)) -> dict:
    result = _locate_result(session_id, user["id"])
    if result is None:
        raise HTTPException(404, "结果尚未生成（任务可能仍在执行或不存在）")
    return result


@router.get("/{session_id}/files/{rel_path:path}")
async def download_file(session_id: str, rel_path: str,
                        user: dict = Depends(get_user_flexible)) -> FileResponse:
    """图片/报告下载：Header 或 ?token= 均可（浏览器 img/a 标签无 Header）"""
    base = find_session_dir(user["id"], session_id)
    if base is not None:
        target = (base / rel_path).resolve()
        if is_within(base, target) and target.is_file():
            return FileResponse(target)
    raise HTTPException(404, "文件不存在或路径越界")
