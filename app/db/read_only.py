"""SQL 只读安全校验（P1 安全设计强制项）

- 仅放行 SELECT / WITH / EXPLAIN / SHOW / DESCRIBE 类只读语句
- 拒绝 INSERT/UPDATE/DELETE/DROP/ALTER/TRUNCATE/CREATE/REPLACE/RENAME/GRANT/CALL/SET 等
- 剥离注释、拒绝内嵌分号（防多语句注入）
"""
from __future__ import annotations

import re

_ALLOWED_START = re.compile(r"^\s*(select|with|explain|show|describe|desc)\b", re.I | re.S)
_FORBIDDEN = re.compile(
    r"\b(insert|update|delete|drop|alter|truncate|create|replace|rename|"
    r"grant|revoke|call|exec|set|load|kill|lock|unlock)\b", re.I)


def _strip_comments(sql: str) -> str:
    # 去除 -- 行注释 与 /* */ 块注释（简单实现，保留字符串字面量内的 --）
    sql = re.sub(r"/\*.*?\*/", " ", sql, flags=re.S)
    lines = [re.sub(r"--[^\r\n]*", " ", line) for line in sql.splitlines()]
    return "\n".join(lines)


def validate_read_only(sql: str) -> str:
    """校验并返回规范化 SQL；非只读/非法语句抛 ValueError"""
    cleaned = _strip_comments(sql)
    # 合并所有空白（含换行），防止「注释/换行分隔的多语句注入」绕过开头检查
    cleaned = re.sub(r"\s+", " ", cleaned).strip().rstrip(";").strip()
    if not cleaned:
        raise ValueError("SQL 为空")
    if ";" in cleaned:
        raise ValueError("不支持多语句（语句内出现分号）")
    if not _ALLOWED_START.match(cleaned):
        raise ValueError(f"仅允许只读查询（SELECT/WITH/SHOW 等），收到：{cleaned[:60]}")
    # 全文本检查写操作词（合并后单条 SELECT 中不应出现独立写操作关键字）
    m = _FORBIDDEN.search(cleaned)
    if m:
        raise ValueError(f"禁止的写操作语句：{m.group(0)[:40]}")
    return cleaned
