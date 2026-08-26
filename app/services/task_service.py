"""任务编排：创建会话目录 → 设置 ContextVar → 执行 LangGraph 图 → 落盘结果 + 任务记录

- 图在事件循环内同步执行，节点内部通过 event_bus 实时推送进度
- 结束后把 JSON 安全的结果写入 output/{session_id}/result.json，并登记到 SQLite 任务表
"""
from __future__ import annotations

import json
from pathlib import Path

from loguru import logger

from app.agent import graph
from app.agent.state import DataAnalysisState
from app.core import context
from app.data import dataframe_store, task_store
from app.services import event_bus
from app.utils import path_utils


async def run_task(session_id: str, instruction: str, source_path: str | None = None,
                   multi_paths: list[str] | None = None, join_config: str | None = None,
                   db_question: str | None = None,
                   needs_modeling: bool = False, user_id: str = "local") -> None:
    session_dir = path_utils.create_session_dir(user_id, session_id)
    token = context.set_session(session_id, session_dir)
    task_store.create_task(session_id, instruction or db_question or "", user_id)
    g = await graph.init_graph()
    try:
        logger.info("任务开始：{} | 文件 {} | 多文件 {} | 库问 {}", instruction[:50],
                    Path(source_path).name if source_path else "-",
                    len(multi_paths) if multi_paths else 0,
                    db_question[:50] if db_question else "-")
        initial: DataAnalysisState = {
            "session_id": session_id,
            "instruction": instruction or db_question or "",
            "source_path": source_path or "",
            "needs_modeling": needs_modeling,
        }
        if db_question:
            # 数据库取数：NL2SQL → DataFrame 入 store，load 节点按 db 模式处理
            from app.db import nl2sql
            df, db_meta = await nl2sql.query_to_dataframe(db_question)
            dataframe_store.put(session_id, df)
            db_meta["file_name"] = f"数据库(dw)｜{db_question[:30]}"
            initial["source_kind"] = "db"
            initial["source_meta"] = db_meta
        elif multi_paths:
            # 多文件合并：主文件 + 关联文件 join 后入 store
            import json as _json
            from app.data import multifile
            paths = [Path(p) for p in multi_paths]
            cfg = _json.loads(join_config or "{}")
            df, multi_meta = multifile.merge_files(paths, cfg)
            dataframe_store.put(session_id, df)
            initial["source_kind"] = "multi"
            initial["source_meta"] = multi_meta
        result = await g.ainvoke(
            initial, config={"configurable": {"thread_id": session_id}}
        )

        payload = {
            "session_id": session_id,
            "report_paths": result.get("report_paths", {}),
            "chart_paths": result.get("chart_paths", []),
            "chart_data": result.get("chart_data", {}),
            "source_meta": result.get("source_meta", {}),
            "steps": result.get("steps", []),
            "llm_insight": result.get("llm_insight", ""),
            "attribution": result.get("attribution", {}),
            "plan": result.get("plan", {}),
            "model_results": result.get("model_results", {}),
        }
        (session_dir / "result.json").write_text(
            json.dumps(payload, ensure_ascii=False, indent=2, default=str),
            encoding="utf-8",
        )
        if payload["plan"]:
            task_store.update_plan(session_id, payload["plan"])
        task_store.finish_task(session_id, payload)
        event_bus.publish_sync(
            session_id, "done",
            **{k: v for k, v in payload.items() if k != "session_id"},
        )
        logger.info("任务完成：{}", session_id)
    except Exception as e:  # noqa: BLE001
        logger.exception("任务失败：{}", session_id)
        task_store.finish_task(session_id, error=str(e))
        event_bus.publish_sync(session_id, "error", message=str(e), type=type(e).__name__)
    finally:
        context.reset_session(token)
