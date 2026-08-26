"""NL2SQL：表结构元数据 → LLM 生成 SQL → 只读校验 → EXPLAIN 校验 → 执行 → DataFrame

流程（复用 shopkeeper 的「元数据驱动 + 校验闭环」经验，并补上它缺失的只读限制）：
1. 从 meta 库读取表/字段/指标元数据
2. LLM 依据元数据生成单条 SELECT（强约束 prompt）
3. validate_read_only 白名单校验 → EXPLAIN 真实解析校验
4. 校验失败带错误信息重试一次，仍失败则抛错
5. 在 dw 库执行并返回 DataFrame
"""
from __future__ import annotations

import re

import pandas as pd

from app.core.config import LLM_ENABLED
from app.db import connector
from app.db.read_only import validate_read_only

_GENERATE_PROMPT = """你是资深数据库专家。根据【表结构元数据】，把用户的【自然语言问题】转换为一条 MySQL SELECT 查询。

【表结构元数据】
{metadata}

【约束】
1. 只能使用元数据中真实存在的表名与字段名，禁止编造或猜测
2. 只能输出 SELECT 查询（只读），禁止 INSERT/UPDATE/DELETE/DROP 等任何写操作
3. 只能输出一条完整 SQL，不要输出解释，不要使用 ``` 代码块
4. 聚合列必须用 AS 命名（如 SUM(amount) AS total_amount）
5. 多表关联必须使用元数据中的关联字段

【用户问题】
{question}

【输出】
"""

_RETRY_PROMPT = """你生成的 SQL 校验失败，错误信息如下：
{error}

请根据错误修正 SQL，仍然只输出一条合法的 MySQL SELECT 语句：
"""

_SQL_RE = re.compile(r"(SELECT\b.*)", re.I | re.S)


def extract_sql(text: str) -> str:
    """从模型输出中提取 SQL（容忍代码块/前后杂质）"""
    if not text:
        return ""
    text = text.strip()
    m = re.search(r"```(?:sql)?\s*(.*?)```", text, re.DOTALL)
    if m:
        text = m.group(1).strip()
    m = _SQL_RE.search(text)
    return m.group(1).strip().rstrip(";").strip() if m else text.strip().rstrip(";").strip()


async def load_metadata() -> str:
    """读取 meta 库元数据，组装为 prompt 用的文本"""
    tables = await connector.fetch_df(
        "SELECT name, role, description FROM table_info", "meta")
    columns = await connector.fetch_df(
        "SELECT table_id, name, type, role, description FROM column_info", "meta")
    metrics = await connector.fetch_df(
        "SELECT name, description FROM metric_info", "meta")

    col_map: dict[str, list[str]] = {}
    for _, row in columns.iterrows():
        col_map.setdefault(str(row["table_id"]), []).append(
            f"{row['name']}({row['type']},{row['role']})"
            + (f"-{row['description']}" if row.get("description") else ""))

    lines = ["【表】"]
    for _, t in tables.iterrows():
        cols = "，".join(col_map.get(str(t["name"]), []))
        lines.append(f"- {t['name']}（{t['role']}）：{cols}"
                     + (f"；说明：{t['description']}" if t.get("description") else ""))
    if not metrics.empty:
        lines.append("【指标口径】")
        for _, m in metrics.iterrows():
            lines.append(f"- {m['name']}：{m.get('description', '')}")
    return "\n".join(lines)


async def generate_sql(question: str, metadata: str) -> str:
    """LLM 生成 SQL + 只读/EXPLAIN 校验；失败重试一次"""
    if not LLM_ENABLED:
        raise RuntimeError("未配置 LLM_API_KEY，NL2SQL 不可用")
    from langchain_openai import ChatOpenAI
    from app.core.config import LLM_API_KEY, LLM_BASE_URL, LLM_MODEL

    llm = ChatOpenAI(model=LLM_MODEL, api_key=LLM_API_KEY,
                     base_url=LLM_BASE_URL or None, temperature=0)

    prompt = _GENERATE_PROMPT.format(metadata=metadata, question=question)
    sql = extract_sql((await llm.ainvoke(prompt)).content)
    error = await _validate(sql)
    if error:
        # 带错误信息重试一次
        retry = _RETRY_PROMPT.format(error=error) + "\n" + prompt
        sql = extract_sql((await llm.ainvoke(retry)).content)
        error = await _validate(sql)
    if error:
        raise ValueError(f"SQL 校验未通过：{error}")
    return sql


async def _validate(sql: str) -> str:
    """只读白名单 + EXPLAIN 真实解析；返回错误信息，通过返回空串"""
    try:
        cleaned = validate_read_only(sql)
        await connector.explain(cleaned, "dw")
        return ""
    except Exception as e:  # noqa: BLE001
        return str(e)


async def query_to_dataframe(question: str) -> tuple[pd.DataFrame, dict]:
    """NL2SQL 全流程：问题 → SQL → DataFrame + 元信息"""
    metadata = await load_metadata()
    sql = await generate_sql(question, metadata)
    df = await connector.fetch_df(sql, "dw")
    return df, {
        "sql": sql,
        "rows": int(len(df)),
        "columns": [str(c) for c in df.columns],
        "database": "dw",
    }
