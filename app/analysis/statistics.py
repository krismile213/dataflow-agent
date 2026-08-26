"""③ 统计分析：分布检验、相关性、分类频数、时间趋势聚合"""
from __future__ import annotations

import numpy as np
import pandas as pd
from scipy import stats


def normality_test(series: pd.Series) -> dict | None:
    """D'Agostino-Pearson 正态性检验（样本超 5000 时抽样）"""
    s = series.dropna()
    if len(s) < 8 or s.nunique() < 2:
        return None
    sample = s.sample(min(len(s), 5000), random_state=42)
    stat, p = stats.normaltest(sample)
    return {"statistic": round(float(stat), 4),
            "pvalue": round(float(p), 4),
            "is_normal": bool(p > 0.05)}


def correlation(df: pd.DataFrame, max_pairs: int = 10) -> dict:
    """数值列相关性（默认 Spearman，适用于非正态数据——数模经验）"""
    num = df.select_dtypes(include="number")
    if num.shape[1] < 2:
        return {}
    try:
        corr = num.corr(method="spearman")
    except (ValueError, TypeError):
        return {}

    pairs = []
    cols = list(corr.columns)
    for i in range(len(cols)):
        for j in range(i + 1, len(cols)):
            v = corr.iloc[i, j]
            if not np.isnan(v):
                pairs.append({"col_a": cols[i], "col_b": cols[j],
                              "spearman": round(float(v), 3)})
    pairs.sort(key=lambda x: abs(x["spearman"]), reverse=True)
    return {
        "method": "spearman",
        "matrix": corr.round(3).to_dict(),
        "top_pairs": pairs[:max_pairs],
    }


def category_frequencies(df: pd.DataFrame, top: int = 10) -> dict:
    """分类列 TopN 频数"""
    result: dict[str, list] = {}
    for col in df.select_dtypes(include=["object", "string"]).columns:
        counts = df[col].value_counts().head(top)
        result[col] = [
            {"value": str(k), "count": int(v), "rate": round(float(v / len(df)), 4)}
            for k, v in counts.items()
        ]
    return result


def time_series_aggregate(df: pd.DataFrame, date_col: str, value_cols: list[str],
                          freq: str = "D") -> dict | None:
    """按日期列聚合数值列（均值），供趋势图与建模使用"""
    try:
        dates = pd.to_datetime(df[date_col], errors="coerce")
    except (ValueError, TypeError):
        return None
    tmp = df.assign(__date=dates).dropna(subset=["__date"])
    if tmp.empty or value_cols == []:
        return None
    g = tmp.groupby(tmp["__date"].dt.to_period(freq))[value_cols].mean()
    g.index = g.index.astype(str)
    return {
        "date_col": date_col,
        "freq": freq,
        "points": [{"period": str(k), **{c: (None if pd.isna(v) else round(float(v), 4))
                                         for c, v in row.items()}}
                   for k, row in g.iterrows()],
    }


def run_statistics(df: pd.DataFrame, top: int = 10, columns: list[str] | None = None) -> dict:
    # columns 为计划关注的数值列子集；为 None 时用全部数值列
    all_numeric = df.select_dtypes(include="number").columns.tolist()
    numeric_cols = [c for c in all_numeric if columns is None or c in columns]
    date_cols = df.select_dtypes(include="datetime64").columns.tolist()

    normality: dict[str, dict] = {}
    for col in numeric_cols:
        t = normality_test(df[col])
        if t:
            normality[col] = t

    corr = correlation(df)

    # 时间趋势：取第一个日期列 + 前 3 个数值列
    trend: dict | None = None
    if date_cols and numeric_cols:
        trend = time_series_aggregate(df, date_cols[0], numeric_cols[:3])

    return {
        "numeric_columns": numeric_cols,
        "date_columns": date_cols,
        "normality": normality,
        "correlation": corr,
        "category_frequencies": category_frequencies(df, top),
        "trend": trend,
    }
