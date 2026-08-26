"""异常检测：IQR 离群点 + 时间序列趋势突变

供归因节点使用——先"找到问题"，再交给 LLM/知识库"解释问题"。
"""
from __future__ import annotations

import numpy as np
import pandas as pd


def detect_anomalies(df: pd.DataFrame, stats: dict | None = None) -> dict:
    """检测数值列 IQR 离群与时间序列突变，返回可 JSON 序列化结果"""
    stats = stats or {}
    result: dict[str, dict] = {}
    numeric_cols = df.select_dtypes(include="number").columns.tolist()

    for col in numeric_cols:
        s = pd.to_numeric(df[col], errors="coerce").dropna()
        if len(s) < 8 or s.nunique() < 3:
            continue
        q1, q3 = s.quantile([0.25, 0.75])
        iqr = q3 - q1
        if iqr == 0:
            continue
        lo, hi = q1 - 1.5 * iqr, q3 + 1.5 * iqr
        outliers = s[(s < lo) | (s > hi)]
        entry: dict = {
            "outlier_count": int(len(outliers)),
            "outlier_ratio": round(float(len(outliers) / len(s)), 4),
            "range": [round(float(lo), 3), round(float(hi), 3)],
        }
        # 时间序列突变：末 3 点环比变化率
        spike = _detect_spikes(s)
        if spike is not None:
            entry["spike"] = spike
        if entry["outlier_count"] or entry.get("spike"):
            result[col] = entry
    return result


def _detect_spikes(s: pd.Series, threshold: float = 0.5) -> dict | None:
    """检测序列末段突变：最后一点相对前 3 点均值的相对变化超过阈值"""
    if len(s) < 5:
        return None
    tail = s.iloc[-1]
    baseline = s.iloc[-4:-1].mean()
    if baseline == 0:
        return None
    change = (tail - baseline) / abs(baseline)
    if abs(change) >= threshold:
        return {"point": round(float(tail), 3), "baseline": round(float(baseline), 3),
                "change_rate": round(float(change), 4)}
    return None


def summarize(anomalies: dict, top: int = 5) -> str:
    """把异常结果转成给 LLM 的文字摘要"""
    if not anomalies:
        return "未检测到明显异常。"
    lines = ["检测到以下异常："]
    for col, a in list(anomalies.items())[:top]:
        parts = [f"字段 {col}：离群值 {a['outlier_count']} 个（占比 {a['outlier_ratio']:.1%}，"
                 f"正常范围 {a['range'][0]}~{a['range'][1]}）"]
        if a.get("spike"):
            sp = a["spike"]
            parts.append(f"末值 {sp['point']} 较前均值 {sp['baseline']} 突变 {sp['change_rate']:.1%}")
        lines.append("；".join(parts))
    return "\n".join(lines)
