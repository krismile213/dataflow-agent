"""⑤ 可视化出图（matplotlib）

对标数模项目里的 MATLAB 画图能力：箱线图/Q-Q 图/热力图/折线图/条形图。
这里用 Python matplotlib 全自动产出 PNG，嵌入报告。
"""
from __future__ import annotations

import logging
from pathlib import Path

import matplotlib

matplotlib.use("Agg")

import matplotlib.pyplot as plt  # noqa: E402
import numpy as np  # noqa: E402
import pandas as pd  # noqa: E402

logger = logging.getLogger(__name__)

# 中文字体：Windows 优先 Microsoft YaHei / SimHei，macOS 用 Arial Unicode MS
for _f in ("Microsoft YaHei", "SimHei", "Arial Unicode MS", "PingFang SC"):
    try:
        plt.rcParams["font.sans-serif"] = [_f]
        plt.rcParams["axes.unicode_minus"] = False
        break
    except Exception:  # noqa: BLE001
        continue


def _save(fig, out_dir: Path, name: str) -> str:
    fig.tight_layout()
    path = out_dir / f"{name}.png"
    fig.savefig(path, dpi=120, bbox_inches="tight")
    plt.close(fig)
    return f"charts/{name}.png"  # 相对会话目录的路径，报告内引用


def chart_distributions(df: pd.DataFrame, numeric_cols: list[str],
                        out_dir: Path) -> list[str]:
    """数值列分布直方图（子图网格，最多 6 个）"""
    cols = numeric_cols[:6]
    if not cols:
        return []
    n = len(cols)
    ncols = 2 if n > 1 else 1
    nrows = int(np.ceil(n / ncols))
    fig, axes = plt.subplots(nrows, ncols, figsize=(6 * ncols, 3.5 * nrows))
    axes = np.atleast_1d(axes).ravel()
    for ax, col in zip(axes, cols):
        ax.hist(df[col].dropna(), bins=30, color="#4C72B0", alpha=0.8)
        ax.set_title(f"{col} 分布")
        ax.set_ylabel("频数")
    for ax in axes[n:]:
        ax.axis("off")
    return [_save(fig, out_dir, "distribution")]


def chart_correlation(matrix: dict, out_dir: Path) -> list[str]:
    """相关性热力图"""
    if not matrix:
        return []
    corr = pd.DataFrame(matrix)
    fig, ax = plt.subplots(figsize=(max(6, corr.shape[1] * 0.9), max(5, corr.shape[0] * 0.8)))
    im = ax.imshow(corr.values, cmap="RdBu_r", vmin=-1, vmax=1)
    ax.set_xticks(range(len(corr.columns)), corr.columns, rotation=45, ha="right")
    ax.set_yticks(range(len(corr.index)), corr.index)
    for i in range(len(corr.index)):
        for j in range(len(corr.columns)):
            ax.text(j, i, f"{corr.iloc[i, j]:.2f}", ha="center", va="center", fontsize=8)
    fig.colorbar(im, ax=ax, shrink=0.8)
    ax.set_title("Spearman 相关系数热力图")
    return [_save(fig, out_dir, "correlation")]


def chart_trend(points: list[dict], value_cols: list[str],
                out_dir: Path) -> list[str]:
    """时间趋势折线图"""
    if not points:
        return []
    df = pd.DataFrame(points)
    fig, ax = plt.subplots(figsize=(9, 4.5))
    for col in value_cols:
        if col in df.columns:
            ax.plot(df[df.columns[0]], df[col], marker="o", markersize=3, label=col)
    ax.set_xlabel("时间")
    ax.set_ylabel("均值")
    ax.set_title("时间趋势")
    ax.legend()
    plt.xticks(rotation=45, ha="right")
    return [_save(fig, out_dir, "trend")]


def chart_categories(freq: dict, out_dir: Path) -> list[str]:
    """分类列 TopN 条形图（最多 3 个分类列）"""
    paths = []
    for i, (col, items) in enumerate(list(freq.items())[:3]):
        if not items:
            continue
        vals = [x["value"] for x in items][::-1]
        counts = [x["count"] for x in items][::-1]
        fig, ax = plt.subplots(figsize=(7, max(3, 0.4 * len(vals))))
        ax.barh(vals, counts, color="#55A868")
        ax.set_title(f"{col} 频数 Top{len(vals)}")
        ax.set_xlabel("数量")
        paths.append(_save(fig, out_dir, f"category_{i + 1}"))
    return paths


def chart_forecast(model_results: dict, out_dir: Path) -> list[str]:
    """建模预测图：历史末值 + 未来 3 期预测（取第一个有结果的列）"""
    for col, res in (model_results.get("results") or {}).items():
        if "forecast" not in res:
            continue
        hist = np.array([res["last_value"]])  # 以末值为锚，展示预测走向
        x_hist = np.arange(len(hist))
        x_fc = np.arange(len(hist), len(hist) + len(res["forecast"]))
        fig, ax = plt.subplots(figsize=(6, 3.5))
        ax.plot(x_hist, hist, "o-", color="#4C72B0", label="实际（末值）")
        ax.plot(x_fc, res["forecast"], "s--", color="#C44E52", label="预测")
        ax.set_title(f"{col} 趋势预测（OLS）")
        ax.set_xticks(list(x_hist) + list(x_fc),
                      ["末值"] + [f"+{k} 期" for k in range(1, len(res["forecast"]) + 1)])
        ax.legend()
        ax.grid(alpha=0.3)
        return [_save(fig, out_dir, "forecast")]
    return []
