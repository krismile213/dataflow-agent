"""验证：model 节点性能（ARIMA/KMeans 加固后不卡死）"""
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import numpy as np
import pandas as pd

from app.analysis import modeling


def main() -> None:
    # 构造 2000 行带日期的时间序列（比用户常见数据更严苛）
    rng = np.random.default_rng(5)
    n = 2000
    df = pd.DataFrame({
        "日期": pd.date_range("2025-01-01", periods=n).strftime("%Y-%m-%d"),
        "销量": np.round(np.abs(rng.normal(100, 20, n)) + np.linspace(0, 50, n), 1),
        "销售额": np.round(np.abs(rng.normal(500, 100, n)), 1),
        "损耗率": np.round(rng.uniform(0.02, 0.15, n), 4),
    })
    t0 = time.time()
    res = modeling.run_modeling(df, ["销量", "销售额", "损耗率"], "日期")
    el = time.time() - t0
    print(f"run_modeling 耗时: {el:.2f}s")
    print("OLS 字段:", list(res["results"].keys()))
    print("KMeans:", "有" if res.get("clusters") else "无", "| ARIMA:", "有" if res.get("arima") else "无")
    assert el < 30, f"建模超过 30s，仍可能卡死：{el:.1f}s"
    print("✅ 建模性能验证通过（<30s）")


if __name__ == "__main__":
    main()
