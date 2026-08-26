"""LangGraph 工作流 State 定义

约定：State 只存"元数据"（摘要、统计结果、路径、步骤记录），
DataFrame 本体存于 dataframe_store，避免大对象进入图状态。
"""
from __future__ import annotations

from typing import Any, TypedDict


class DataAnalysisState(TypedDict, total=False):
    session_id: str
    instruction: str
    source_path: str
    source_kind: str  # file / db
    source_meta: dict[str, Any]
    data_summary: dict[str, Any]
    cleaning_log: list[dict[str, Any]]
    statistics: dict[str, Any]
    model_results: dict[str, Any]
    chart_paths: list[str]
    chart_data: dict[str, Any]
    report_paths: dict[str, str]
    steps: list[dict[str, str]]
    plan: dict[str, Any]
    needs_modeling: bool
    llm_insight: str
    attribution: dict[str, Any]
    error: str
