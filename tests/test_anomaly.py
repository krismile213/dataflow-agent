"""异常检测单测（P2 归因前置）

运行：python -m pytest tests/test_anomaly.py -v
"""
from __future__ import annotations

import sys
from pathlib import Path

import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from app.analysis import anomaly  # noqa: E402


def test_detect_outliers() -> None:
    rng = np.random.default_rng(7)
    s = pd.Series(np.r_[rng.normal(100, 10, 90), 500.0, -300.0])
    df = pd.DataFrame({"value": s, "other": rng.normal(0, 1, 92)})
    res = anomaly.detect_anomalies(df)
    assert "value" in res
    # 500 与 -300 必然被 IQR 标记（正态本底可能有少量尾部误报，断言下限）
    assert res["value"]["outlier_count"] >= 2
    assert res["value"]["outlier_ratio"] > 0.01


def test_no_anomaly_when_clean() -> None:
    # 等差数列 IQR=0，不触发离群检测
    df = pd.DataFrame({"value": np.linspace(0, 100, 100), "x": np.arange(100)})
    res = anomaly.detect_anomalies(df)
    assert "value" not in res


def test_spike_detection() -> None:
    rng = np.random.default_rng(2)
    base = rng.normal(100, 5, 30)
    spike = np.r_[base, 100, 100, 250.0]  # 末值突变
    df = pd.DataFrame({"value": spike, "x": np.arange(33)})
    res = anomaly.detect_anomalies(df)
    entry = res.get("value", {})
    assert entry.get("spike") is not None
    assert abs(entry["spike"]["change_rate"]) > 0.5


def test_summarize() -> None:
    res = {"a": {"outlier_count": 3, "outlier_ratio": 0.05,
                 "range": [1.0, 2.0]}}
    text = anomaly.summarize(res)
    assert "a" in text and "3" in text
    assert anomaly.summarize({}) == "未检测到明显异常。"
