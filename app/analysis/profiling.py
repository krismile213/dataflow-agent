"""① 数据探查：摸清数据口径，为后续清洗/分析提供依据"""
from __future__ import annotations

import pandas as pd

NUMERIC = "numeric"
CATEGORICAL = "categorical"
DATETIME = "datetime"


def detect_column_types(df: pd.DataFrame) -> dict[str, str]:
    types: dict[str, str] = {}
    for col in df.columns:
        series = df[col]
        if pd.api.types.is_datetime64_any_dtype(series):
            types[col] = DATETIME
        elif pd.api.types.is_numeric_dtype(series):
            types[col] = NUMERIC
        else:
            # 尝试解析日期（如 "2023-07-01" 文本）
            if _looks_like_datetime(series):
                types[col] = DATETIME
            else:
                types[col] = CATEGORICAL
    return types


def _looks_like_datetime(series: pd.Series, sample: int = 50) -> bool:
    s = series.dropna().astype(str).head(sample)
    if s.empty:
        return False
    try:
        parsed = pd.to_datetime(s, errors="raise")
        return parsed.notna().mean() >= 0.8
    except (ValueError, TypeError):
        return False


def profile(df: pd.DataFrame) -> dict:
    """返回可 JSON 序列化的数据概览"""
    types = detect_column_types(df)
    numeric_cols = [c for c, t in types.items() if t == NUMERIC]
    categorical_cols = [c for c, t in types.items() if t == CATEGORICAL]
    datetime_cols = [c for c, t in types.items() if t == DATETIME]

    col_profiles: dict[str, dict] = {}
    for col in df.columns:
        series = df[col]
        col_profiles[col] = {
            "dtype": str(series.dtype),
            "detected_type": types[col],
            "missing": int(series.isna().sum()),
            "missing_rate": round(float(series.isna().mean()), 4),
            "unique": int(series.nunique()),
        }

    describe: dict[str, dict] = {}
    if numeric_cols:
        desc = df[numeric_cols].describe(percentiles=[0.25, 0.5, 0.75]).round(3)
        # desc.to_dict("index") -> {统计量: {列: 值}}，转置为列视角
        describe = {c: {k: (None if pd.isna(row.get(c)) else float(row.get(c)))
                        for k, row in desc.to_dict("index").items()}
                    for c in numeric_cols}

    return {
        "rows": int(len(df)),
        "columns": int(df.shape[1]),
        "column_names": list(df.columns),
        "column_types": types,
        "numeric_count": len(numeric_cols),
        "categorical_count": len(categorical_cols),
        "datetime_count": len(datetime_cols),
        "numeric_columns": numeric_cols,
        "categorical_columns": categorical_cols,
        "datetime_columns": datetime_cols,
        "column_profiles": col_profiles,
        "describe": describe,
        "duplicated_rows": int(df.duplicated().sum()),
    }
