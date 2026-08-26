"""② 数据清洗：去重、缺失插补、异常值处理、类型标准化

处理策略借鉴数模项目经验（箱线图四分位距法识别异常值），
但采用"截断（clip）而非删除"的保守策略，尽量保留数据量；
每一步写入 cleaning_log，保证过程可追溯。
"""
from __future__ import annotations

import pandas as pd


def clean(df: pd.DataFrame) -> tuple[pd.DataFrame, list[dict]]:
    log: list[dict] = []
    df = df.copy()

    # 1) 删除全空列 / 全空行
    before = df.shape
    df = df.dropna(how="all", axis=1).dropna(how="all", axis=0)
    if df.shape != before:
        log.append({"step": "删除全空行列", "detail": f"{before} -> {df.shape}"})
    if df.empty:
        raise ValueError("清洗后数据为空，无法继续分析")

    # 2) 去除完全重复行
    dup = int(df.duplicated().sum())
    if dup:
        df = df.drop_duplicates().reset_index(drop=True)
        log.append({"step": "去除重复行", "detail": f"移除 {dup} 行"})

    # 3) 字符串列去除首尾空白
    str_cols = df.select_dtypes(include=["object", "string"]).columns
    if len(str_cols):
        df[str_cols] = df[str_cols].apply(
            lambda s: s.str.strip() if pd.api.types.is_string_dtype(s) else s)

    # 4) 缺失值插补：数值列中位数，类别列众数
    for col in df.columns:
        missing = int(df[col].isna().sum())
        if not missing:
            continue
        if pd.api.types.is_numeric_dtype(df[col]):
            fill = df[col].median()
            df[col] = df[col].fillna(fill)
            log.append({"step": "缺失值插补", "column": col,
                        "detail": f"{missing} 个缺失，中位数 {round(fill, 4)} 填充"})
        else:
            fill = df[col].mode().iloc[0] if not df[col].mode().empty else "未知"
            df[col] = df[col].fillna(fill)
            log.append({"step": "缺失值插补", "column": col,
                        "detail": f"{missing} 个缺失，众数 {str(fill)[:20]} 填充"})

    # 5) 数值列异常值截断（IQR 法，1.5 倍四分位距）
    num_cols = df.select_dtypes(include="number").columns
    for col in num_cols:
        q1, q3 = df[col].quantile([0.25, 0.75])
        iqr = q3 - q1
        if iqr == 0:
            continue
        lo, hi = q1 - 1.5 * iqr, q3 + 1.5 * iqr
        out_count = int(((df[col] < lo) | (df[col] > hi)).sum())
        if out_count:
            df[col] = df[col].clip(lo, hi)
            log.append({"step": "异常值截断", "column": col,
                        "detail": f"IQR 法识别 {out_count} 个离群值，截断至 [{round(lo,3)}, {round(hi,3)}]"})

    # 6) 类型标准化：把疑似日期文本转为 datetime（pandas 3 中字符串为 str dtype）
    from app.analysis.profiling import _looks_like_datetime
    for col in df.columns:
        if pd.api.types.is_string_dtype(df[col]) and _looks_like_datetime(df[col]):
            df[col] = pd.to_datetime(df[col], errors="coerce")
            log.append({"step": "日期类型转换", "column": col, "detail": "转为 datetime"})

    log.append({"step": "清洗完成", "detail": f"最终数据 {df.shape[0]} 行 x {df.shape[1]} 列"})
    return df, log
