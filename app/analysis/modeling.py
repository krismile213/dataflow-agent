"""④ 建模：轻量时间趋势回归 + 短期预测

对数值列做 OLS 线性趋势拟合（statsmodels），输出斜率、R²、显著性，
并预测未来 3 期均值——把"数据在涨还是跌、能涨多少"变成可量化结论。
"""
from __future__ import annotations

import numpy as np
import pandas as pd
import statsmodels.api as sm

FORECAST_STEPS = 3


def kmeans_cluster(df: pd.DataFrame, numeric_cols: list[str], k: int = 3) -> dict | None:
    """KMeans 聚类：数值列标准化后聚类，输出每簇样本数 + 原始空间簇中心 + 轮廓系数"""
    from sklearn.cluster import KMeans
    from sklearn.metrics import silhouette_score
    from sklearn.preprocessing import StandardScaler

    data = df[numeric_cols].dropna()
    if len(numeric_cols) < 2 or len(data) < k + 4:
        return None
    k = min(k, len(data) - 1)
    scaler = StandardScaler()
    X = scaler.fit_transform(data)
    km = KMeans(n_clusters=k, n_init=3, max_iter=100, random_state=42).fit(X)
    centers_raw = scaler.inverse_transform(km.cluster_centers_)
    clusters = [
        {"cluster": int(i),
         "size": int((km.labels_ == i).sum()),
         "centers": {c: round(float(v), 3) for c, v in zip(numeric_cols, centers_raw[i])}}
        for i in range(km.n_clusters)
    ]
    sil = None
    if k >= 2:
        # silhouette_score 为 O(n²)，大数据必须采样，否则 30 万行会卡死
        if len(X) > 20_000:
            sil = round(float(silhouette_score(X, km.labels_, sample_size=5000)), 4)
        else:
            sil = round(float(silhouette_score(X, km.labels_)), 4)
    return {"k": k, "silhouette": sil, "clusters": clusters}


def arima_forecast(df: pd.DataFrame, date_col: str, value_col: str,
                   steps: int = FORECAST_STEPS, max_points: int = 120,
                   maxiter: int = 25) -> dict | None:
    """ARIMA(1,1,1) 短期预测（限制数据量与迭代次数，避免拟合卡死）"""
    from statsmodels.tsa.arima.model import ARIMA

    if date_col not in df.columns or value_col not in df.columns:
        return None
    tmp = df[[date_col, value_col]].dropna().sort_values(date_col)
    y = pd.to_numeric(tmp[value_col], errors="coerce").dropna().head(max_points)
    if len(y) < 30:
        return None
    try:
        model = ARIMA(y, order=(1, 1, 1)).fit(maxiter=maxiter, disp=False)
        fc = model.forecast(steps)
        return {"column": value_col, "order": "1,1,1",
                "aic": round(float(model.aic), 2),
                "forecast": [round(float(v), 4) for v in fc]}
    except Exception:  # noqa: BLE001
        return None


def fit_trend_for_column(y: np.ndarray) -> dict:
    n = len(y)
    x = np.arange(n, dtype=float)
    X = sm.add_constant(x)
    model = sm.OLS(y, X).fit()
    slope = float(model.params[1])
    r2 = float(model.rsquared)
    pvalue = float(model.pvalues[1])
    forecast = model.predict(sm.add_constant(np.arange(n, n + FORECAST_STEPS)))
    trend = "上升" if slope > 0 else "下降"
    return {
        "slope": round(slope, 4),
        "r2": round(r2, 4),
        "pvalue": round(pvalue, 4),
        "significant": bool(pvalue < 0.05),
        "trend": trend,
        "last_value": round(float(y[-1]), 4),
        "forecast": [round(float(v), 4) for v in forecast],
    }


def run_modeling(df: pd.DataFrame, numeric_cols: list[str],
                 date_col: str | None = None, max_cols: int = 8) -> dict:
    if not numeric_cols:
        return {"skipped": True, "reason": "没有数值列可建模"}
    if len(df) < 10:
        return {"skipped": True, "reason": "样本行数不足"}

    cols = numeric_cols[:max_cols]
    # 若存在日期列则按日期排序，让"时间轴"有意义
    ordered = df.sort_values(date_col) if date_col else df
    results: dict[str, dict] = {}
    for col in cols:
        y = pd.to_numeric(ordered[col], errors="coerce").dropna().to_numpy(dtype=float)
        if len(y) < 10:
            continue
        results[col] = fit_trend_for_column(y)

    result: dict = {"skipped": False, "method": "OLS 线性趋势 + 3 期预测",
                    "date_col": date_col, "results": results}

    # KMeans 聚类：数值列 ≥2 且样本充足时执行
    if len(cols) >= 2 and len(df) >= 20:
        kl = kmeans_cluster(ordered, cols)
        if kl:
            result["clusters"] = kl["clusters"]
            result["cluster_silhouette"] = kl["silhouette"]

    # ARIMA：有时间列 + 数值列时对第一个数值列做短期预测
    if date_col and cols:
        ar = arima_forecast(ordered, date_col, cols[0])
        if ar:
            result["arima"] = ar

    return result
