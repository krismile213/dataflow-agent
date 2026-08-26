"""多文件合并：主文件 + 关联文件按配置 join 后进入分析流水线

join_config 结构（前端/API 传入，file_index 指向上传文件列表下标）：
{
  "main_index": 0,
  "joins": [
    {"file_index": 1, "left_key": "品类", "right_key": "品类", "how": "inner"}
  ]
}
"""
from __future__ import annotations

from pathlib import Path
from typing import Any

import pandas as pd

from app.core.config import DEFAULT_MAX_ROWS
from app.utils import file_reader


class MergeError(Exception):
    pass


def _load_single(path: Path) -> pd.DataFrame:
    df, _ = file_reader.load_dataframe(path, max_rows=DEFAULT_MAX_ROWS)
    return df


def merge_files(paths: list[Path], config: dict) -> tuple[pd.DataFrame, dict]:
    """按 join 配置合并多文件；返回 (df, 合并元信息)"""
    if len(paths) < 2:
        raise MergeError("多文件分析至少需要 2 个文件")
    main_index = int(config.get("main_index", 0))
    if not (0 <= main_index < len(paths)):
        raise MergeError(f"main_index 越界：{main_index}")
    joins = config.get("joins") or []
    if not joins:
        raise MergeError("缺少 join 配置（joins 为空）")

    df = _load_single(paths[main_index])
    merge_log: list[dict] = []
    for j in joins:
        idx = int(j["file_index"])
        if not (0 <= idx < len(paths)):
            raise MergeError(f"file_index 越界：{idx}")
        other = _load_single(paths[idx])
        left_key, right_key = j.get("left_key"), j.get("right_key")
        how = j.get("how", "inner")
        if left_key not in df.columns:
            raise MergeError(f"主文件缺少关联键：{left_key}")
        if right_key not in other.columns:
            raise MergeError(f"关联文件缺少关联键：{right_key}")
        before = len(df)
        df = df.merge(other, left_on=left_key, right_on=right_key,
                      how=how, suffixes=("", f"_{paths[idx].stem}"))
        merge_log.append({
            "file": paths[idx].name, "left_key": left_key, "right_key": right_key,
            "how": how, "rows_before": before, "rows_after": len(df),
        })

    meta: dict[str, Any] = {
        "file_name": " + ".join(p.name for p in paths),
        "rows": int(len(df)),
        "columns": int(len(df.columns)),
        "joined": True,
        "merge_log": merge_log,
        "main_file": paths[main_index].name,
    }
    return df, meta
