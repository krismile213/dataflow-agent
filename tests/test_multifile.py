"""多文件合并单测

运行：python -m pytest tests/test_multifile.py -v
"""
from __future__ import annotations

import sys
import tempfile
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from app.data import multifile  # noqa: E402

CSV_A = "品类,销量2023\n花菜类,100\n花叶类,200\n辣椒类,150\n"
CSV_B = "品类,销量2024\n花菜类,130\n花叶类,180\n茄类,90\n"


def _write(path: Path, content: str) -> None:
    path.write_text(content, encoding="utf-8-sig")


def test_merge_inner_join() -> None:
    with tempfile.TemporaryDirectory() as tmp:
        a = Path(tmp) / "2023.csv"
        b = Path(tmp) / "2024.csv"
        _write(a, CSV_A)
        _write(b, CSV_B)
        cfg = {"main_index": 0, "joins": [
            {"file_index": 1, "left_key": "品类", "right_key": "品类", "how": "inner"}]}
        df, meta = multifile.merge_files([a, b], cfg)
        assert meta["joined"] is True
        assert len(df) == 2  # 花菜类、花叶类 交集
        assert set(df["品类"]) == {"花菜类", "花叶类"}
        assert "销量2023" in df.columns and "销量2024" in df.columns
        # 对比分析基础：两列可相减
        assert df["销量2023"].sum() == 300


def test_merge_left_join_keeps_main() -> None:
    with tempfile.TemporaryDirectory() as tmp:
        a = Path(tmp) / "2023.csv"
        b = Path(tmp) / "2024.csv"
        _write(a, CSV_A)
        _write(b, CSV_B)
        cfg = {"main_index": 0, "joins": [
            {"file_index": 1, "left_key": "品类", "right_key": "品类", "how": "left"}]}
        df, _ = multifile.merge_files([a, b], cfg)
        assert len(df) == 3  # 保留主文件全部


def test_missing_join_key_raises() -> None:
    with tempfile.TemporaryDirectory() as tmp:
        a = Path(tmp) / "a.csv"
        b = Path(tmp) / "b.csv"
        _write(a, CSV_A)
        _write(b, CSV_B)
        cfg = {"main_index": 0, "joins": [
            {"file_index": 1, "left_key": "不存在的列", "right_key": "品类", "how": "inner"}]}
        with pytest.raises(multifile.MergeError, match="关联键"):
            multifile.merge_files([a, b], cfg)


def test_single_file_raises() -> None:
    with tempfile.TemporaryDirectory() as tmp:
        a = Path(tmp) / "a.csv"
        _write(a, CSV_A)
        with pytest.raises(multifile.MergeError, match="至少需要"):
            multifile.merge_files([a], {"main_index": 0, "joins": []})
