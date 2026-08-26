"""上传文件解析：支持 .xlsx / .xls / .csv

- 小文件：pandas 全量读取
- 大文件（xlsx > 15MB / csv 行数超限）：流式/采样读取，标注 sampled
- CSV 自动探测编码（utf-8 / gbk / utf-8-sig）
- 返回 DataFrame 与解析元信息（行数、列数、耗时、是否采样）
"""
from __future__ import annotations

import time
from pathlib import Path

import numpy as np
import pandas as pd

from app.core.config import DEFAULT_MAX_ROWS

# xlsx 文件超过该大小（MB）时用 openpyxl 流式读取（read_only），避免整表载入内存
_XLSX_STREAM_MB = 15.0


class FileReadError(Exception):
    pass


def load_dataframe(path: Path, max_rows: int = DEFAULT_MAX_ROWS) -> tuple[pd.DataFrame, dict]:
    suffix = path.suffix.lower()
    t0 = time.time()
    size_mb = path.stat().st_size / 1024 / 1024
    sampled = False
    try:
        if suffix == ".xlsx" and size_mb > _XLSX_STREAM_MB:
            # 大 xlsx：openpyxl read_only 流式读取前 max_rows 行（无法随机跳读）
            df, total_rows = _read_xlsx_stream(path, max_rows)
            sampled = total_rows > max_rows
            original_rows = total_rows
        elif suffix == ".xlsx":
            df = pd.read_excel(path, engine="openpyxl")
            original_rows = len(df)
        elif suffix == ".xls":
            df = pd.read_excel(path, engine="xlrd")
            original_rows = len(df)
        elif suffix == ".csv":
            df, original_rows = _read_csv(path, max_rows)
            sampled = original_rows > max_rows
        else:
            raise FileReadError(f"不支持的文件类型：{suffix}（支持 .xlsx/.xls/.csv）")
    except FileReadError:
        raise
    except Exception as e:  # noqa: BLE001
        raise FileReadError(f"文件解析失败：{e}") from e

    if df.empty:
        raise FileReadError("文件中没有可用的数据行")

    if sampled and len(df) > max_rows:
        df = df.head(max_rows)

    df.columns = [str(c).strip() for c in df.columns]
    return df, {
        "file_name": path.name,
        "rows": int(len(df)),
        "columns": int(len(df.columns)),
        "parse_seconds": round(time.time() - t0, 2),
        "sampled": sampled,
        "original_rows": int(original_rows),
    }


def _read_xlsx_stream(path: Path, max_rows: int) -> tuple[pd.DataFrame, int]:
    """openpyxl read_only 流式读取（内存友好），返回 (df, 总行数)"""
    from openpyxl import load_workbook
    wb = load_workbook(path, read_only=True, data_only=True)
    try:
        ws = wb.active
        rows_iter = ws.iter_rows(values_only=True)
        try:
            header = next(rows_iter)
        except StopIteration:
            return pd.DataFrame(), 0
        sampled_rows: list = []
        total = 0
        for row in rows_iter:
            total += 1
            if len(sampled_rows) < max_rows:
                sampled_rows.append(row)
        return pd.DataFrame(sampled_rows, columns=header), total
    finally:
        wb.close()


def _read_csv(path: Path, max_rows: int) -> tuple[pd.DataFrame, int]:
    """CSV：小文件全量；超限先数行再随机采样行号读取"""
    raw = path.read_bytes()
    enc = None
    for e in ("utf-8-sig", "utf-8", "gbk"):
        try:
            raw.decode(e)
            enc = e
            break
        except UnicodeDecodeError:
            continue
    if enc is None:
        raise FileReadError("CSV 编码无法识别（尝试了 utf-8 / gbk）")

    total = _count_csv_lines(path, enc)
    if total - 1 <= max_rows:
        return pd.read_csv(path, encoding=enc), total - 1
    # 随机采样：保留表头，随机抽取 max_rows 个数据行
    n_data = total - 1
    rng = np.random.default_rng(42)
    sample_idx = np.sort(rng.choice(n_data, size=min(max_rows, n_data), replace=False)) + 1
    skip = np.setdiff1d(np.arange(1, total), sample_idx)
    df = pd.read_csv(path, encoding=enc, skiprows=skip.tolist())
    return df, n_data


def _count_csv_lines(path: Path, enc: str) -> int:
    """按块计数 CSV 行数（避免整文件加载）"""
    count = 0
    with open(path, "r", encoding=enc, errors="ignore") as f:
        for _ in f:
            count += 1
    return count
