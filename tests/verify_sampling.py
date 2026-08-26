"""验证大文件采样逻辑：构造 2000 行数据，max_rows=500 时随机采样并标记"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import numpy as np
import pandas as pd

from app.utils import file_reader


def main() -> None:
    rng = np.random.default_rng(1)
    df = pd.DataFrame({"id": range(2000), "值": rng.normal(100, 20, 2000)})
    p = Path(__file__).parent / "tmp_big.csv"
    df.to_csv(p, index=False, encoding="utf-8-sig")

    loaded, meta = file_reader.load_dataframe(p, max_rows=500)
    assert meta["sampled"] is True, "应标记为采样"
    assert meta["original_rows"] == 2000, f"原始行数错误: {meta['original_rows']}"
    assert len(loaded) == 500, f"采样后行数错误: {len(loaded)}"
    # 随机采样应保留分布（均值接近）
    assert abs(loaded["值"].mean() - 100) < 6, f"采样分布偏差过大: {loaded['值'].mean()}"

    loaded2, meta2 = file_reader.load_dataframe(p, max_rows=2000)
    assert meta2["sampled"] is False, "未超限不应采样"
    assert meta2["original_rows"] == 2000

    p.unlink()
    print(f"采样验证通过：2000 行 → 采样 500 行（均值 {loaded['值'].mean():.2f}），未超限不采样")


if __name__ == "__main__":
    main()
