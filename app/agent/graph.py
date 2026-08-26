"""LangGraph 工作流图

load → profile → clean → analyze →(条件)model → visualize →(LLM 解读)→ report → END

持久化说明：任务级持久化由 SQLite tasks.db + output/{session_id}/result.json 承担
（见 app/data/task_store.py），LangGraph checkpointer 暂不挂载——
AsyncSqliteSaver 在 Windows + aiosqlite 下 aput 死锁（已实测），
且当前一次性全流程执行用不到断点续跑；如需该能力后续换 Postgres checkpointer。
"""
from __future__ import annotations

from langgraph.graph import END, START, StateGraph

from app.agent import nodes
from app.agent.state import DataAnalysisState

_compiled = None


def build_graph():
    g = StateGraph(DataAnalysisState)
    g.add_node("load", nodes.load_data)
    g.add_node("profile", nodes.profile_data)
    g.add_node("plan", nodes.plan_data)
    g.add_node("clean", nodes.clean_data)
    g.add_node("analyze", nodes.analyze_data)
    g.add_node("model", nodes.model_data)
    g.add_node("visualize", nodes.visualize_data)
    g.add_node("attribution", nodes.attribution_data)
    g.add_node("insight", nodes.enrich_conclusions)
    g.add_node("report", nodes.build_report)

    g.add_edge(START, "load")
    g.add_edge("load", "profile")
    g.add_edge("profile", "plan")
    g.add_edge("plan", "clean")
    g.add_edge("clean", "analyze")
    g.add_conditional_edges(
        "analyze",
        nodes.should_model,
        {"model": "model", "skip_model": "visualize"},
    )
    g.add_edge("model", "visualize")
    g.add_edge("visualize", "attribution")
    g.add_edge("attribution", "insight")
    g.add_edge("insight", "report")
    g.add_edge("report", END)
    return g


async def init_graph():
    """幂等初始化编译图（保留异步签名以兼容 lifespan 调用约定）"""
    global _compiled
    if _compiled is None:
        _compiled = build_graph().compile()
    return _compiled


def get_graph():
    if _compiled is None:
        return build_graph().compile()
    return _compiled
