"""LangGraph 工作流节点：load → profile → clean → analyze → model → visualize → report

每个节点：读 State/DataFrame → 执行确定性分析 → 写回增量结果 + 步骤记录 + SSE 进度。
LLM 为可选增强（对结论写解读文案），未配置 API Key 时全流程降级可用。
"""
from __future__ import annotations

import time
from pathlib import Path

from app.agent import planner
from app.agent.state import DataAnalysisState
from app.analysis import anomaly, cleaning as cleaning_mod
from app.analysis import modeling as modeling_mod
from app.analysis import profiling, statistics
from app.core import context
from app.data import dataframe_store
from app.report import builder, pdf_builder
from app.services import event_bus
from app.utils import file_reader, path_utils
from app.viz import charting


def _emit(state: DataAnalysisState, event_type: str, **payload) -> None:
    event_bus.publish_sync(state.get("session_id", ""), event_type, **payload)


def _record_step(state: DataAnalysisState, node: str, detail: str) -> list[dict[str, str]]:
    """追加步骤记录并返回新列表（必须放进节点返回值，LangGraph 才会合并）"""
    steps = list(state.get("steps") or [])
    steps.append({"node": node, "detail": detail})
    return steps


# ---------------------------------------------------------------- ① 加载
def load_data(state: DataAnalysisState) -> dict:
    t0 = time.time()
    _emit(state, "node_start", node="load")
    if state.get("source_kind") in ("db", "multi"):
        # 数据库取数 / 多文件合并：DataFrame 已由 task_service 写入 store
        df = dataframe_store.get(state["session_id"])
        meta = dict(state.get("source_meta") or {})
        meta.setdefault("file_name", "数据库")
        dataframe_store.put_raw(state["session_id"], df)
        detail = (f"{'数据库取数' if state.get('source_kind') == 'db' else '多文件合并'}："
                  f"{meta.get('file_name', '')[:60]}（{meta.get('rows', len(df))} 行 × {len(df.columns)} 列）")
    else:
        path = Path(state["source_path"])
        df, meta = file_reader.load_dataframe(path)
        dataframe_store.put(state["session_id"], df)
        dataframe_store.put_raw(state["session_id"], df)
        detail = f"读取 {meta['file_name']}：{meta['rows']} 行 × {meta['columns']} 列"
    steps = _record_step(state, "load", detail)
    _emit(state, "step", detail=detail)
    _emit(state, "node_end", node="load", seconds=round(time.time() - t0, 2))
    return {"source_meta": meta, "steps": steps}


# ---------------------------------------------------------------- ② 探查
def profile_data(state: DataAnalysisState) -> dict:
    t0 = time.time()
    _emit(state, "node_start", node="profile")
    df = dataframe_store.get(state["session_id"])
    summary = profiling.profile(df)
    detail = (f"完成数据探查：数值列 {summary['numeric_count']} 个、"
              f"分类列 {summary['categorical_count']} 个、日期列 {summary['datetime_count']} 个；"
              f"缺失 {sum(p['missing'] for p in summary['column_profiles'].values())} 个值")
    steps = _record_step(state, "profile", detail)
    _emit(state, "step", detail=detail)
    _emit(state, "node_end", node="profile", seconds=round(time.time() - t0, 2))
    return {"data_summary": summary, "steps": steps}


# ---------------------------------------------------------------- ③ 规划（指令驱动）
def plan_data(state: DataAnalysisState) -> dict:
    t0 = time.time()
    _emit(state, "node_start", node="plan")
    summary = state.get("data_summary") or {}
    plan = planner.plan_from_llm(state.get("instruction", ""), summary)
    detail = (f"分析计划：{plan['goal']}｜步骤 {len(plan['analysis_steps'])} 项"
              f"（{', '.join(plan['analysis_steps'])}）｜"
              f"建模={'开' if plan['modeling'] else '关'}｜解读={'开' if plan['insight'] else '关'}")
    steps = _record_step(state, "plan", detail)
    _emit(state, "step", detail=detail, plan=plan)
    _emit(state, "node_end", node="plan", seconds=round(time.time() - t0, 2))
    return {"plan": plan, "steps": steps}


# ---------------------------------------------------------------- ④ 清洗
def clean_data(state: DataAnalysisState) -> dict:
    t0 = time.time()
    _emit(state, "node_start", node="clean")
    df = dataframe_store.get(state["session_id"])
    cleaned, log = cleaning_mod.clean(df)
    dataframe_store.update(state["session_id"], cleaned)
    detail = f"完成清洗：{len(log) - 1} 项处理（{log[-1]['detail']}）"
    steps = _record_step(state, "clean", detail)
    _emit(state, "step", detail=detail)
    for item in log:
        _emit(state, "clean_item", **item)
    _emit(state, "node_end", node="clean", seconds=round(time.time() - t0, 2))
    return {"cleaning_log": log, "steps": steps}


# ---------------------------------------------------------------- ④ 统计分析
def analyze_data(state: DataAnalysisState) -> dict:
    t0 = time.time()
    _emit(state, "node_start", node="analyze")
    df = dataframe_store.get(state["session_id"])
    plan = state.get("plan") or {}
    focus = plan.get("focus_columns") or None
    result = statistics.run_statistics(df, columns=focus)
    n_pairs = len(result.get("correlation", {}).get("top_pairs", []))
    detail = (f"完成统计分析：{len(result['numeric_columns'])} 个数值列，"
              f"识别 {n_pairs} 组强相关字段对，"
              f"{len(result['normality'])} 个字段完成正态性检验")
    steps = _record_step(state, "analyze", detail)
    _emit(state, "step", detail=detail)
    _emit(state, "node_end", node="analyze", seconds=round(time.time() - t0, 2))
    return {"statistics": result, "steps": steps}


# ---------------------------------------------------------------- ⑤ 建模（按需）
def model_data(state: DataAnalysisState) -> dict:
    t0 = time.time()
    _emit(state, "node_start", node="model")
    df = dataframe_store.get(state["session_id"])
    summary = state.get("data_summary") or {}
    plan = state.get("plan") or {}
    # 建模对象 = 计划关注的数值列（降级时用全部数值列）
    cols = plan.get("focus_columns") or summary.get("numeric_columns") or []
    date_col = (summary.get("datetime_columns") or [None])[0]
    result = modeling_mod.run_modeling(df, cols, date_col)
    if result.get("skipped"):
        detail = f"跳过建模：{result.get('reason', '')}"
    else:
        detail = (f"完成建模：{len(result['results'])} 个字段完成趋势回归"
                  f"（{result['method']}）")
    steps = _record_step(state, "model", detail)
    _emit(state, "step", detail=detail)
    _emit(state, "node_end", node="model", seconds=round(time.time() - t0, 2))
    return {"model_results": result, "steps": steps}


def should_model(state: DataAnalysisState) -> str:
    """条件边：分析计划决定是否执行建模（默认开启）"""
    plan = state.get("plan") or {}
    if plan.get("modeling", state.get("needs_modeling", True)):
        return "model"
    return "skip_model"


# ---------------------------------------------------------------- ⑥ 可视化
_ECHART_COLORS = ["#2563eb", "#dc2626", "#16a34a", "#d97706", "#7c3aed"]


def _build_chart_data(df, summary: dict, stats: dict) -> dict:
    """把分析结果转为前端 ECharts 可直接消费的 JSON（不依赖后端出图）"""
    import numpy as np

    num_cols = summary.get("numeric_columns") or []
    data: dict = {}

    # 1) 数值分布直方图
    dist = []
    for col in num_cols[:6]:
        s = df[col].dropna()
        if s.empty:
            continue
        counts, edges = np.histogram(s, bins=30)
        dist.append({"column": col,
                     "bins": [round(float(e), 3) for e in edges],
                     "counts": [int(c) for c in counts]})
    data["distribution"] = dist

    # 2) 相关性矩阵
    corr = stats.get("correlation") or {}
    if corr.get("matrix"):
        m = corr["matrix"]
        cols = list(m.keys())
        data["correlation"] = {
            "columns": cols,
            "matrix": [[m[a].get(b) for b in cols] for a in cols],
        }

    # 3) 时间趋势
    trend = stats.get("trend") or {}
    if trend.get("points"):
        pts = trend["points"]
        x = [p["period"] for p in pts]
        series = []
        for i, c in enumerate(num_cols[:3]):
            if c in pts[0]:
                series.append({"name": c, "data": [p.get(c) for p in pts],
                               "color": _ECHART_COLORS[i % len(_ECHART_COLORS)]})
        data["trend"] = {"x": x, "series": series}

    # 4) 分类频数
    cats = []
    for col, items in (stats.get("category_frequencies") or {}).items():
        cats.append({"column": col, "items": items})
    data["categories"] = cats
    return data


def visualize_data(state: DataAnalysisState) -> dict:
    t0 = time.time()
    _emit(state, "node_start", node="visualize")
    df = dataframe_store.get(state["session_id"])
    summary = state.get("data_summary") or {}
    stats = state.get("statistics") or {}
    session_dir = context.get_session_dir()
    charts_dir = session_dir / "charts"

    paths: list[str] = []
    paths += charting.chart_distributions(df, summary.get("numeric_columns") or [], charts_dir)
    corr_matrix = (stats.get("correlation") or {}).get("matrix") or {}
    paths += charting.chart_correlation(corr_matrix, charts_dir)
    trend = (stats.get("trend") or {})
    if trend.get("points"):
        value_cols = [c for c in (summary.get("numeric_columns") or [])[:3]]
        paths += charting.chart_trend(trend["points"], value_cols, charts_dir)
    paths += charting.chart_categories(stats.get("category_frequencies") or {}, charts_dir)
    paths += charting.chart_forecast(state.get("model_results") or {}, charts_dir)

    detail = f"完成可视化：产出 {len(paths)} 张图表"
    steps = _record_step(state, "visualize", detail)
    chart_data = _build_chart_data(df, summary, stats)
    _emit(state, "step", detail=detail)
    _emit(state, "node_end", node="visualize", seconds=round(time.time() - t0, 2))
    return {"chart_paths": paths, "chart_data": chart_data, "steps": steps}


# ---------------------------------------------------------------- 异常归因（P2）
def _retrieve_kb(query: str) -> str:
    """企业知识库检索（RAGFlow，可选）：未配置/不可达/无命中时返回空串，不阻塞主流程"""
    from app.ragflow import client as ragflow_client
    if not ragflow_client.is_enabled():
        return ""
    try:
        chunks = ragflow_client.retrieve(query)
        return "\n".join(chunks) if chunks else ""
    except Exception:  # noqa: BLE001
        return ""


def _llm_attribution(summary: str, kb_context: str) -> str:
    """LLM 基于异常事实（+可选知识库上下文）给出业务归因；无 Key/失败降级模板"""
    from app.core.config import LLM_ENABLED
    if not LLM_ENABLED:
        return "（未配置 LLM，归因分析跳过。可配置 LLM_API_KEY 启用智能归因。）"
    try:
        from langchain_openai import ChatOpenAI
        from app.core.config import LLM_API_KEY, LLM_BASE_URL, LLM_MODEL
        llm = ChatOpenAI(model=LLM_MODEL, api_key=LLM_API_KEY,
                         base_url=LLM_BASE_URL or None, temperature=0)
        kb = f"\n【企业知识库检索结果（供参考）】\n{kb_context}" if kb_context else ""
        prompt = (
            "你是资深数据分析师。基于以下数据异常检测结果，用中文写一段不超过 4 句的业务归因分析："
            "说明可能的成因与建议的排查方向，面向业务人员，不要复述数字。\n"
            f"【异常检测结果】\n{summary}{kb}"
        )
        return llm.invoke(prompt).content.strip()[:500]
    except Exception:  # noqa: BLE001
        return "（LLM 归因调用失败，已降级。）"


def attribution_data(state: DataAnalysisState) -> dict:
    t0 = time.time()
    _emit(state, "node_start", node="attribution")
    # 用原始（清洗前）数据检测真实异常——清洗会截断离群值，导致事后检测不到
    df = dataframe_store.get_raw(state["session_id"])
    stats = state.get("statistics") or {}
    anomalies = anomaly.detect_anomalies(df, stats)
    attribution: dict = {"anomalies": anomalies}

    if anomalies:
        summary = anomaly.summarize(anomalies)
        kb_context = _retrieve_kb(summary)
        insight_text = _llm_attribution(summary, kb_context)
        attribution["insight"] = insight_text
        attribution["kb_context"] = kb_context
        detail = (f"异常归因：{len(anomalies)} 个字段存在异常，"
                  f"归因结论：{insight_text[:50]}…")
    else:
        detail = "异常检测：未发现明显异常，跳过归因"
    steps = _record_step(state, "attribution", detail)
    _emit(state, "step", detail=detail)
    _emit(state, "node_end", node="attribution", seconds=round(time.time() - t0, 2))
    return {"attribution": attribution, "steps": steps}


# ---------------------------------------------------------------- ⑦ 报告
def build_report(state: DataAnalysisState) -> dict:
    t0 = time.time()
    _emit(state, "node_start", node="report")
    session_dir = context.get_session_dir()
    md = builder.build_markdown(session_dir, dict(state))
    (session_dir / "report.md").write_text(md, encoding="utf-8")
    docx_rel = builder.build_docx(session_dir, dict(state))
    pdf_rel = pdf_builder.build_pdf(session_dir, dict(state))
    paths = {"md": "report.md", "docx": docx_rel, "pdf": pdf_rel}
    detail = f"报告生成完成：report.md + {docx_rel} + report.pdf"
    steps = _record_step(state, "report", detail)
    _emit(state, "step", detail=detail)
    _emit(state, "node_end", node="report", seconds=round(time.time() - t0, 2))
    return {"report_paths": paths, "steps": steps}


# ---------------------------------------------------------------- 可选的 LLM 结论解读
def enrich_conclusions(state: DataAnalysisState) -> dict:
    """用 LLM 对统计结果写解读文案；未配置 key 或调用失败时静默降级"""
    from app.core.config import LLM_ENABLED
    if not LLM_ENABLED:
        return {}
    try:
        from langchain_openai import ChatOpenAI
        from app.core.config import LLM_API_KEY, LLM_BASE_URL, LLM_MODEL
        llm = ChatOpenAI(model=LLM_MODEL, api_key=LLM_API_KEY,
                         base_url=LLM_BASE_URL or None, temperature=0)
        summary = state.get("data_summary") or {}
        stats = state.get("statistics") or {}
        modeling = state.get("model_results") or {}
        prompt = (
            "你是资深数据分析师。基于以下结构化分析结果，用中文写 3 句话以内的业务解读，"
            "面向不懂统计的业务人员，直接给结论和行动建议，不要复述数字表格。\n"
            f"数据规模：{summary.get('rows')} 行 × {summary.get('columns')} 列\n"
            f"强相关对：{(stats.get('correlation') or {}).get('top_pairs', [])[:3]}\n"
            f"建模结果：{modeling.get('results', {})}\n"
        )
        reply = llm.invoke(prompt).content.strip()
        _emit(state, "step", detail=f"LLM 解读：{reply[:80]}...")
        return {"llm_insight": reply}
    except Exception as e:  # noqa: BLE001
        _emit(state, "step", detail=f"LLM 解读失败，已降级：{type(e).__name__}")
        return {}
