"""端到端冒烟测试：构造一份零售流水 CSV，跑通 LangGraph 全流程并检查报告产物"""
from __future__ import annotations

import json
import sys
import tempfile
import time
from pathlib import Path

import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

# Windows GBK 控制台下也能打印 emoji
sys.stdout.reconfigure(encoding="utf-8", errors="replace")
sys.stderr.reconfigure(encoding="utf-8", errors="replace")

from app.core import config  # noqa: E402
from app.services import task_service  # noqa: E402


def make_sample_csv(path: Path, n: int = 800) -> None:
    rng = np.random.default_rng(42)
    dates = pd.date_range("2024-01-01", periods=n, freq="D")
    df = pd.DataFrame({
        "日期": dates.strftime("%Y-%m-%d"),
        "品类": rng.choice(["花菜类", "花叶类", "辣椒类", "茄类", "食用菌"], n, p=[0.2, 0.3, 0.2, 0.15, 0.15]),
        "销量": np.round(np.abs(rng.normal(300, 90, n)) + np.linspace(0, 150, n), 1),
        "销售额": np.round(np.abs(rng.normal(1200, 400, n)), 1),
        "损耗率": np.round(rng.uniform(0.02, 0.15, n), 4),
        "备注": rng.choice(["", "临期", "促销", "缺货"], n),
    })
    # 注入脏数据：缺失值、重复行、异常值、空字符串列名
    df.loc[10, "销量"] = np.nan
    df.loc[50, "损耗率"] = np.nan
    df.loc[30, "品类"] = " 花菜类 "
    df.loc[100, "销量"] = 99999  # 异常值
    df = pd.concat([df, df.iloc[[0]], df.iloc[[1]]], ignore_index=True)  # 重复行
    df.to_csv(path, index=False, encoding="utf-8-sig")
    print(f"已生成样例数据：{path}（{len(df)} 行）")


async def main() -> None:
    config.ensure_dirs()
    with tempfile.TemporaryDirectory() as tmp:
        csv_path = Path(tmp) / "蔬菜销售流水.csv"
        make_sample_csv(csv_path)
        session_id = "smoke_test_001"
        t0 = time.time()
        await task_service.run_task(
            session_id=session_id,
            instruction="分析各品类销量规律与损耗情况，并预测未来趋势",
            source_path=str(csv_path),
        )
        elapsed = time.time() - t0
        print(f"全流程耗时：{elapsed:.1f}s")

    session_dir = config.OUTPUT_DIR / session_id
    result_file = session_dir / "result.json"
    if not result_file.exists():
        print("❌ result.json 未生成")
        sys.exit(1)
    result = json.loads(result_file.read_text(encoding="utf-8"))
    print(f"✅ result.json：报告 {result['report_paths']}，图表 {len(result['chart_paths'])} 张")

    md = (session_dir / "report.md")
    assert md.exists(), "report.md 缺失"
    content = md.read_text(encoding="utf-8")
    for section in ("数据概览", "数据清洗", "统计分析", "建模结果", "图表", "结论", "执行步骤记录"):
        assert section in content, f"报告缺少章节：{section}"
    print(f"✅ report.md 完整（{len(content)} 字符），章节齐全")

    charts = [session_dir / c for c in result["chart_paths"]]
    missing = [str(c) for c in charts if not c.exists()]
    assert not missing, f"图表缺失：{missing}"
    print(f"✅ 图表文件齐全：{[c.name for c in charts]}")

    docx = session_dir / result["report_paths"]["docx"]
    assert docx.exists() and docx.stat().st_size > 1000
    print(f"✅ report.docx 生成（{docx.stat().st_size // 1024} KB）")

    pdf = session_dir / result["report_paths"]["pdf"]
    assert pdf.exists() and pdf.stat().st_size > 5000
    print(f"✅ report.pdf 生成（{pdf.stat().st_size // 1024} KB）")

    cd = result.get("chart_data", {})
    assert cd.get("distribution") or cd.get("correlation") or cd.get("trend"), "chart_data 为空"
    print(f"✅ chart_data 交互图表数据：分布 {len(cd.get('distribution', []))} 列、"
          f"相关性 {'有' if cd.get('correlation') else '无'}、趋势 {'有' if cd.get('trend') else '无'}、"
          f"分类 {len(cd.get('categories', []))} 列")

    mr = result.get("model_results", {})
    extras = []
    if mr.get("clusters"):
        extras.append(f"KMeans 聚类 {mr['clusters'][0]['cluster'] + 1} 簇")
    if mr.get("arima"):
        extras.append(f"ARIMA 预测 {len(mr['arima']['forecast'])} 期")
    print(f"✅ 建模扩展：{'、'.join(extras) if extras else '（无）'}")

    steps = result.get("steps", [])
    print(f"✅ 执行步骤 {len(steps)} 条：{[s['node'] for s in steps]}")
    print("\n🎉 端到端冒烟测试通过")


if __name__ == "__main__":
    import asyncio

    asyncio.run(main())
