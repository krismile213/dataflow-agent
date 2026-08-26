"""PDF 报告生成（reportlab，纯 Python 无外部依赖）

自动注册 Windows 中文字体（SimHei/Microsoft YaHei），
内容结构对齐 Markdown 报告：概览 → 清洗 → 统计 → 建模 → 图表 → 结论。
"""
from __future__ import annotations

from datetime import datetime
from pathlib import Path

from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle
from reportlab.lib.units import inch
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.platypus import (Image, Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle)

# 中文字体注册：找到第一个可用字体，否则退回 Helvetica（中文无法显示但可生成）
_FONT_CANDIDATES = {
    "SimHei": "C:/Windows/Fonts/simhei.ttf",
    "MicrosoftYaHei": "C:/Windows/Fonts/msyh.ttc",
    "msyh": "C:/Windows/Fonts/msyh.ttf",
}
_ZH_FONT = "Helvetica"
for _name, _path in _FONT_CANDIDATES.items():
    if Path(_path).exists():
        try:
            pdfmetrics.registerFont(TTFont(_name, _path))
            _ZH_FONT = _name
            break
        except Exception:  # noqa: BLE001
            continue


def _tbl_style() -> TableStyle:
    return TableStyle([
        ("FONTNAME", (0, 0), (-1, -1), _ZH_FONT),
        ("FONTSIZE", (0, 0), (-1, -1), 8),
        ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#e8eef7")),
        ("GRID", (0, 0), (-1, -1), 0.4, colors.HexColor("#cccccc")),
        ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
        ("LEFTPADDING", (0, 0), (-1, -1), 4),
        ("RIGHTPADDING", (0, 0), (-1, -1), 4),
    ])


def _fmt(v) -> str:
    if v is None:
        return "-"
    if isinstance(v, float):
        return f"{v:.4f}".rstrip("0").rstrip(".")
    return str(v)


def build_pdf(session_dir: Path, state: dict) -> str:
    out = session_dir / "report.pdf"
    doc = SimpleDocTemplate(str(out), pagesize=A4,
                            leftMargin=0.8 * inch, rightMargin=0.8 * inch,
                            topMargin=0.8 * inch, bottomMargin=0.8 * inch)
    st = ParagraphStyle("zh", fontName=_ZH_FONT, fontSize=9, leading=13)
    title = ParagraphStyle("t", parent=st, fontSize=16, leading=22, spaceAfter=10)
    h2 = ParagraphStyle("h", parent=st, fontSize=12, leading=16, spaceBefore=8, spaceAfter=4)
    story = []

    summary = state.get("data_summary") or {}
    cleaning = state.get("cleaning_log") or []
    stats = state.get("statistics") or {}
    modeling = state.get("model_results") or {}
    meta = state.get("source_meta") or {}

    story.append(Paragraph("数据分析报告", title))
    story.append(Paragraph(
        f"数据文件：{meta.get('file_name', '-')}；"
        f"{summary.get('rows', '-')} 行 × {summary.get('columns', '-')} 列；"
        f"生成时间：{datetime.now().strftime('%Y-%m-%d %H:%M')}", st))
    story.append(Spacer(1, 8))

    story.append(Paragraph("一、数据概览", h2))
    col_rows = [["列名", "类型", "缺失率", "唯一值"]]
    for col, p in (summary.get("column_profiles") or {}).items():
        col_rows.append([str(col), p["detected_type"],
                         f"{p['missing_rate']:.2%}", str(p["unique"])])
    t = Table(col_rows, colWidths=[110, 60, 55, 55], repeatRows=1)
    t.setStyle(_tbl_style())
    story.append(t)
    story.append(Spacer(1, 6))

    if cleaning:
        story.append(Paragraph("二、数据清洗", h2))
        rows = [["步骤", "字段", "说明"]]
        for it in cleaning:
            rows.append([it.get("step", ""), it.get("column", "-"), it.get("detail", "")])
        t = Table(rows, colWidths=[75, 45, 300], repeatRows=1)
        t.setStyle(_tbl_style())
        story.append(t)
        story.append(Spacer(1, 6))

    story.append(Paragraph("三、统计分析", h2))
    corr = stats.get("correlation") or {}
    if corr.get("top_pairs"):
        story.append(Paragraph("强相关字段对（Spearman）：", st))
        rows = [["字段 A", "字段 B", "相关系数"]]
        for p in corr["top_pairs"]:
            rows.append([p["col_a"], p["col_b"], str(p["spearman"])])
        t = Table(rows, colWidths=[100, 100, 70], repeatRows=1)
        t.setStyle(_tbl_style())
        story.append(t)
        story.append(Spacer(1, 6))

    story.append(Paragraph("四、建模结果", h2))
    if modeling.get("skipped"):
        story.append(Paragraph(f"跳过建模：{modeling.get('reason', '')}", st))
    else:
        rows = [["字段", "趋势", "斜率", "R²", "显著性", "未来 3 期"]]
        for col, r in (modeling.get("results") or {}).items():
            rows.append([str(col), r["trend"], _fmt(r["slope"]), _fmt(r["r2"]),
                         "显著" if r["significant"] else "不显著",
                         " / ".join(_fmt(v) for v in r["forecast"])])
        t = Table(rows, colWidths=[70, 40, 45, 35, 45, 100], repeatRows=1)
        t.setStyle(_tbl_style())
        story.append(t)
        story.append(Spacer(1, 6))

    # 聚类 / ARIMA 结果（建模扩展）
    if modeling.get("clusters") and not modeling.get("skipped"):
        story.append(Paragraph("KMeans 聚类（数值列标准化，k=3）：", h2))
        rows = [["簇", "样本数", "均值特征"]]
        for c in modeling["clusters"]:
            feats = "；".join(f"{k}:{_fmt(v)}" for k, v in list(c["centers"].items())[:4])
            rows.append([str(c["cluster"]), str(c["size"]), feats])
        t = Table(rows, colWidths=[40, 55, 300], repeatRows=1)
        t.setStyle(_tbl_style())
        story.append(t)
        story.append(Spacer(1, 6))
    if modeling.get("arima") and not modeling.get("skipped"):
        a = modeling["arima"]
        story.append(Paragraph(
            f"ARIMA({a.get('order', '')}) 预测「{a.get('column', '')}」未来 {len(a.get('forecast', []))} 期："
            f"{' / '.join(_fmt(v) for v in a.get('forecast', []))}（AIC={_fmt(a.get('aic'))}）", st))
        story.append(Spacer(1, 6))

    for rel in (state.get("chart_paths") or []):
        img = session_dir / rel
        if img.exists():
            try:
                story.append(Image(str(img), width=5.2 * inch, height=3.4 * inch))
                story.append(Spacer(1, 6))
            except Exception:  # noqa: BLE001
                continue

    # 异常归因（P2）
    attribution = state.get("attribution") or {}
    if attribution.get("anomalies"):
        story.append(Paragraph("异常归因", h2))
        for col, a in attribution["anomalies"].items():
            spike = (f"；末值较前均值突变 {a['spike']['change_rate']:.1%}"
                     if a.get("spike") else "")
            story.append(Paragraph(
                f"- {col}：离群值 {a['outlier_count']} 个（占比 {a['outlier_ratio']:.1%}，"
                f"正常范围 {a['range'][0]}~{a['range'][1]}）{spike}", st))
        if attribution.get("insight"):
            story.append(Paragraph(f"归因：{attribution['insight']}", st))
        story.append(Spacer(1, 6))

    story.append(Paragraph("五、结论", h2))
    from app.report.builder import _build_conclusions
    for c in _build_conclusions(summary, stats, modeling):
        story.append(Paragraph(f"- {c}", st))

    doc.build(story)
    return "report.pdf"
