"""⑥ 报告生成：把各阶段结果汇总为 Markdown / Word 报告

- Markdown 主报告：数据概览 → 清洗日志 → 统计分析 → 建模结论 → 图表 → 步骤记录
- Word 版本：python-docx 生成基础版（标题 + 概要 + 图表 + 结论）
"""
from __future__ import annotations

from datetime import datetime
from pathlib import Path

import pandas as pd

from app.data import dataframe_store


def _fmt(v) -> str:
    if v is None:
        return "-"
    if isinstance(v, float):
        return f"{v:.4f}".rstrip("0").rstrip(".")
    return str(v)


def build_markdown(session_dir: Path, state: dict) -> str:
    summary = state.get("data_summary") or {}
    cleaning = state.get("cleaning_log") or []
    stats = state.get("statistics") or {}
    modeling = state.get("model_results") or {}
    charts = state.get("chart_paths") or []
    steps = state.get("steps") or []
    source_meta = state.get("source_meta") or {}
    instruction = state.get("instruction", "")

    lines: list[str] = []
    lines.append("# 数据分析报告\n")
    lines.append(f"- **数据文件**：{source_meta.get('file_name', '-')}")
    lines.append(f"- **数据规模**：{summary.get('rows', '-')} 行 × {summary.get('columns', '-')} 列")
    if source_meta.get("sampled"):
        lines.append(f"- **采样说明**：原始 {source_meta.get('original_rows', '-')} 行，"
                     f"随机抽样 {summary.get('rows', '-')} 行分析")
    lines.append(f"- **生成时间**：{datetime.now().strftime('%Y-%m-%d %H:%M:%S')}")
    lines.append(f"- **分析指令**：{instruction or '（未提供，按默认流程分析）'}\n")

    # 分析计划（指令驱动规划）
    plan = state.get("plan") or {}
    if plan:
        lines.append("## 分析计划\n")
        lines.append(f"- **目标**：{plan.get('goal', '')}")
        if plan.get("focus_columns"):
            lines.append(f"- **关注字段**：{', '.join(plan['focus_columns'])}")
        if plan.get("analysis_steps"):
            names = {"distribution": "分布", "correlation": "相关性",
                     "trend": "时间趋势", "category": "分类频数"}
            lines.append(f"- **分析步骤**：{'、'.join(names.get(s, s) for s in plan['analysis_steps'])}")
        lines.append(f"- **趋势建模**：{'开' if plan.get('modeling', True) else '关'}；"
                     f"**智能解读**：{'开' if plan.get('insight', True) else '关'}\n")

    # 一、数据概览
    lines.append("## 一、数据概览\n")
    lines.append("| 列名 | 类型 | 缺失数 | 缺失率 | 唯一值 |")
    lines.append("|---|---|---|---|---|")
    for col, p in (summary.get("column_profiles") or {}).items():
        lines.append(f"| {col} | {p['detected_type']} | {p['missing']} | "
                     f"{p['missing_rate']:.2%} | {p['unique']} |")
    if summary.get("duplicated_rows"):
        lines.append(f"\n> 检测到完全重复行 **{summary['duplicated_rows']}** 行，已在清洗阶段处理。\n")

    # 二、清洗日志
    lines.append("## 二、数据清洗\n")
    if cleaning:
        lines.append("| 步骤 | 字段 | 说明 |")
        lines.append("|---|---|---|")
        for item in cleaning:
            lines.append(f"| {item.get('step', '')} | {item.get('column', '-')} | {item.get('detail', '')} |")
    else:
        lines.append("数据未发现需清洗的问题。\n")

    # 三、统计分析
    lines.append("## 三、统计分析\n")
    corr = stats.get("correlation") or {}
    if corr.get("top_pairs"):
        lines.append("**强相关字段对（Spearman）：**\n")
        lines.append("| 字段 A | 字段 B | 相关系数 |")
        lines.append("|---|---|---|")
        for p in corr["top_pairs"]:
            lines.append(f"| {p['col_a']} | {p['col_b']} | {p['spearman']} |")
        lines.append("")
    if stats.get("normality"):
        lines.append("**数值字段正态性检验（D'Agostino-Pearson）：**\n")
        lines.append("| 字段 | p 值 | 是否正态 |")
        lines.append("|---|---|---|")
        for col, t in stats["normality"].items():
            lines.append(f"| {col} | {t['pvalue']} | {'是' if t['is_normal'] else '否'} |")
        lines.append("")
    for col, items in (stats.get("category_frequencies") or {}).items():
        if items:
            lines.append(f"**{col} 频数 Top{len(items)}：**\n")
            lines.append("| 取值 | 数量 | 占比 |")
            lines.append("|---|---|---|")
            for it in items:
                lines.append(f"| {it['value']} | {it['count']} | {it['rate']:.2%} |")
            lines.append("")

    # 四、建模结果
    lines.append("## 四、建模结果\n")
    if modeling.get("skipped"):
        lines.append(f"> 本次跳过建模：{modeling.get('reason', '')}\n")
    else:
        lines.append(f"方法：{modeling.get('method', '')}（趋势回归 + 未来 3 期预测）\n")
        lines.append("| 字段 | 趋势 | 斜率 | R² | 显著性 | 未来 3 期预测 |")
        lines.append("|---|---|---|---|---|---|")
        for col, r in (modeling.get("results") or {}).items():
            fc = " / ".join(_fmt(v) for v in r["forecast"])
            lines.append(f"| {col} | {r['trend']} | {r['slope']} | {r['r2']} | "
                         f"{'显著' if r['significant'] else '不显著'} | {fc} |")
        lines.append("")

        if modeling.get("clusters"):
            lines.append("**KMeans 聚类（数值列标准化，k=3）：**\n")
            lines.append("| 簇 | 样本数 | 簇中心特征 |")
            lines.append("|---|---|---|")
            for c in modeling["clusters"]:
                feats = "；".join(f"{k}:{_fmt(v)}"
                                  for k, v in list(c["centers"].items())[:4])
                lines.append(f"| 簇 {c['cluster']} | {c['size']} | {feats} |")
            if modeling.get("cluster_silhouette") is not None:
                lines.append(f"\n> 轮廓系数（Silhouette）：{modeling['cluster_silhouette']}\n")
            lines.append("")

        if modeling.get("arima"):
            a = modeling["arima"]
            lines.append(f"**ARIMA({a['order']}) 预测「{a['column']}」未来 "
                         f"{len(a['forecast'])} 期**："
                         f"{' / '.join(_fmt(v) for v in a['forecast'])}"
                         f"（AIC={a['aic']}）\n")

    # 五、图表
    if charts:
        lines.append("## 五、图表\n")
        for c in charts:
            lines.append(f"![{c}]({c})\n")

    # 六、智能解读（LLM，可选）
    if state.get("llm_insight"):
        lines.append("## 六、智能解读\n")
        lines.append(state["llm_insight"])
        lines.append("")

    # 异常归因（P2）
    attribution = state.get("attribution") or {}
    if attribution.get("anomalies"):
        lines.append("## 七、异常归因\n")
        for col, a in attribution["anomalies"].items():
            spike = f"；末值较前均值突变 {a['spike']['change_rate']:.1%}" if a.get("spike") else ""
            lines.append(f"- **{col}**：离群值 {a['outlier_count']} 个"
                         f"（占比 {a['outlier_ratio']:.1%}，正常范围 {a['range'][0]}~{a['range'][1]}）{spike}")
        if attribution.get("insight"):
            lines.append(f"\n> **归因**：{attribution['insight']}")
        lines.append("")

    # 八、结论
    lines.append("## 八、结论\n")
    conclusions = _build_conclusions(summary, stats, modeling)
    for c in conclusions:
        lines.append(f"- {c}")

    # 九、执行步骤（可追溯）
    lines.append("\n## 九、执行步骤记录\n")
    lines.append("| # | 节点 | 说明 |")
    lines.append("|---|---|---|")
    for i, s in enumerate(steps, 1):
        lines.append(f"| {i} | {s.get('node', '')} | {s.get('detail', '')} |")

    return "\n".join(lines)


def _build_conclusions(summary: dict, stats: dict, modeling: dict) -> list[str]:
    out: list[str] = []
    if not summary:
        return ["数据量过小或结构异常，无法给出有效结论。"]

    numeric = summary.get("numeric_columns") or []
    if numeric:
        top = numeric[0]
        desc = (summary.get("describe") or {}).get(top) or {}
        if desc.get("max") is not None:
            out.append(f"核心数值字段 **{top}**：均值 {_fmt(desc.get('mean'))}，"
                       f"最大值 {_fmt(desc.get('max'))}，最小值 {_fmt(desc.get('min'))}。")

    corr_pairs = (stats.get("correlation") or {}).get("top_pairs") or []
    for p in corr_pairs[:2]:
        if abs(p["spearman"]) >= 0.5:
            direction = "正相关" if p["spearman"] > 0 else "负相关"
            out.append(f"字段 **{p['col_a']}** 与 **{p['col_b']}** 存在较强的{direction}"
                       f"（Spearman={p['spearman']}），可结合业务归因。")

    for col, r in (modeling.get("results") or {}).items():
        if r.get("significant"):
            out.append(f"字段 **{col}** 呈明显{['下降', '上升'][r['trend'] == '上升']}趋势"
                       f"（斜率 {r['slope']}，R²={r['r2']}），预计未来 3 期均值为 "
                       f"{'、'.join(_fmt(v) for v in r['forecast'])}。")

    if not out:
        out.append("数据整体平稳，未发现显著趋势或强相关关系，建议补充业务标签后深入分析。")
    return out


def build_docx(session_dir: Path, state: dict) -> str:
    """生成基础版 Word 报告，返回相对路径"""
    from docx import Document
    from docx.shared import Inches

    doc = Document()
    doc.add_heading("数据分析报告", 0)
    summary = state.get("data_summary") or {}
    doc.add_paragraph(f"数据文件：{state.get('source_meta', {}).get('file_name', '-')}；"
                      f"{summary.get('rows', '-')} 行 × {summary.get('columns', '-')} 列")

    doc.add_heading("一、数据概览", level=1)
    table = doc.add_table(rows=1, cols=4)
    table.style = "Light Grid Accent 1"
    for i, h in enumerate(["列名", "类型", "缺失率", "唯一值"]):
        table.rows[0].cells[i].text = h
    for col, p in (summary.get("column_profiles") or {}).items():
        row = table.add_row()
        row.cells[0].text = str(col)
        row.cells[1].text = p["detected_type"]
        row.cells[2].text = f"{p['missing_rate']:.2%}"
        row.cells[3].text = str(p["unique"])

    doc.add_heading("二、图表", level=1)
    for rel in (state.get("chart_paths") or []):
        img = session_dir / rel
        if img.exists():
            doc.add_picture(str(img), width=Inches(5.5))

    doc.add_heading("三、结论", level=1)
    for c in _build_conclusions(summary, state.get("statistics") or {},
                                state.get("model_results") or {}):
        doc.add_paragraph(c, style="List Bullet")

    md_rel = "report.md"
    doc.save(session_dir / "report.docx")
    return "report.docx"
