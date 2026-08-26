"""只读 SQL 校验单测（P1 安全设计强制项）

运行：python -m pytest tests/test_read_only.py -v
"""
from __future__ import annotations

import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from app.db.read_only import validate_read_only  # noqa: E402


def test_select_allowed() -> None:
    assert validate_read_only("SELECT * FROM fact_order") == "SELECT * FROM fact_order"


def test_select_with_semicolon_tail() -> None:
    assert validate_read_only("SELECT 1;") == "SELECT 1"


def test_with_cte_allowed() -> None:
    sql = validate_read_only("WITH t AS (SELECT 1) SELECT * FROM t")
    assert sql.startswith("WITH")


def test_insert_rejected() -> None:
    with pytest.raises(ValueError, match="只读"):
        validate_read_only("INSERT INTO fact_order VALUES (1)")


def test_update_rejected() -> None:
    with pytest.raises(ValueError, match="只读"):
        validate_read_only("UPDATE fact_order SET amount=0")


def test_delete_rejected() -> None:
    with pytest.raises(ValueError, match="只读"):
        validate_read_only("DELETE FROM fact_order WHERE 1=1")


def test_drop_rejected() -> None:
    with pytest.raises(ValueError, match="只读"):
        validate_read_only("DROP TABLE fact_order")


def test_multiple_statements_rejected() -> None:
    with pytest.raises(ValueError, match="多语句"):
        validate_read_only("SELECT 1; DROP TABLE fact_order")


def test_comment_obfuscation_rejected() -> None:
    """注释后跟写操作：剥离注释后应被拒绝"""
    with pytest.raises(ValueError, match="写操作"):
        validate_read_only("SELECT 1 -- comment\nDROP TABLE fact_order")


def test_block_comment_obfuscation_rejected() -> None:
    with pytest.raises(ValueError, match="只读"):
        validate_read_only("/* x */ DELETE FROM fact_order")


def test_empty_rejected() -> None:
    with pytest.raises(ValueError, match="为空"):
        validate_read_only("   ;  ")
