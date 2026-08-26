"""规划器单测：JSON 提取 / schema 校验 / LLM 路径 / 降级

运行：python -m pytest tests/test_planner.py -v
"""
from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from app.agent import planner  # noqa: E402

SUMMARY = {
    "column_names": ["日期", "品类", "销量", "销售额"],
    "column_types": {"日期": "datetime", "品类": "categorical",
                     "销量": "numeric", "销售额": "numeric"},
    "numeric_columns": ["销量", "销售额"],
}


def test_extract_json_markdown() -> None:
    text = '```json\n{"goal": "x", "modeling": true}\n```'
    assert planner.extract_json(text) == {"goal": "x", "modeling": True}


def test_extract_json_noisy() -> None:
    text = '好的，计划如下：{"goal": "g", "focus_columns": ["销量"]} 完毕'
    assert planner.extract_json(text)["goal"] == "g"


def test_extract_json_invalid() -> None:
    assert planner.extract_json("这不是 JSON") is None


def test_validate_plan_filters_bad() -> None:
    plan = {"goal": "g",
            "focus_columns": ["销量", "不存在的列"],
            "analysis_steps": ["correlation", "bad_step"],
            "modeling": False}
    v = planner.validate_plan(plan, SUMMARY)
    assert v["focus_columns"] == ["销量"]
    assert v["analysis_steps"] == ["correlation"]
    assert v["modeling"] is False


def test_default_plan_full_steps() -> None:
    p = planner.default_plan("分析销量", SUMMARY)
    assert p["analysis_steps"] == ["distribution", "correlation", "trend", "category"]
    assert p["focus_columns"] == ["销量", "销售额"]


def test_plan_from_llm_no_key(monkeypatch) -> None:
    monkeypatch.setattr(planner, "LLM_ENABLED", False)
    p = planner.plan_from_llm("分析", SUMMARY)
    assert p["modeling"] is True  # 默认全流程


def test_plan_from_llm_parsed(monkeypatch) -> None:
    """LLM 返回合法计划：解析并应用（modeling=False 应生效）"""

    class FakeReply:
        content = ('{"goal": "只做相关性", "focus_columns": ["销量"], '
                   '"analysis_steps": ["correlation"], "modeling": false, "insight": false}')

    class FakeLLM:
        def invoke(self, prompt):
            return FakeReply()

    monkeypatch.setattr(planner, "LLM_ENABLED", True)
    monkeypatch.setattr("langchain_openai.ChatOpenAI", lambda **kw: FakeLLM())
    p = planner.plan_from_llm("只分析销量相关性", SUMMARY)
    assert p["goal"] == "只做相关性"
    assert p["focus_columns"] == ["销量"]
    assert p["analysis_steps"] == ["correlation"]
    assert p["modeling"] is False
    assert p["insight"] is False


def test_plan_from_llm_parse_failure_falls_back(monkeypatch) -> None:
    """LLM 输出乱码：降级为默认计划"""

    class FakeLLM:
        def invoke(self, prompt):
            return type("R", (), {"content": "抱歉我无法完成"})

    monkeypatch.setattr(planner, "LLM_ENABLED", True)
    monkeypatch.setattr("langchain_openai.ChatOpenAI", lambda **kw: FakeLLM())
    p = planner.plan_from_llm("分析", SUMMARY)
    assert p["modeling"] is True
    assert len(p["analysis_steps"]) == 4
