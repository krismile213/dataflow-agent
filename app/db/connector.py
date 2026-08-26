"""MySQL 异步连接池（asyncmy，借鉴 shopkeeper 的 Client Manager 思路）

- 按库名维护独立连接池（meta 元数据 / dw 数仓）
- lifespan 统一初始化；**连接带超时，MySQL 不可达时降级不阻塞启动**（文件分析不受影响，仅 NL2SQL 不可用）
- fetch_df：执行 SELECT 并转 DataFrame
"""
from __future__ import annotations

import asyncio

import asyncmy
import pandas as pd
from loguru import logger

from app.core.config import (DB_DW_NAME, DB_ENABLED, DB_HOST, DB_META_NAME,
                             DB_PASSWORD, DB_PORT, DB_USER)

_pools: dict[str, object] = {}
_CONNECT_TIMEOUT = 5  # 秒


async def init_pools() -> None:
    if not DB_ENABLED:
        logger.warning("未配置数据库密码，数据库功能不可用")
        return
    for name in (DB_META_NAME, DB_DW_NAME):
        try:
            pool = await asyncio.wait_for(
                asyncmy.create_pool(
                    host=DB_HOST, port=DB_PORT, user=DB_USER, password=DB_PASSWORD,
                    database=name, autocommit=True, minsize=1, maxsize=10,
                ),
                timeout=_CONNECT_TIMEOUT,
            )
            _pools[name] = pool
        except Exception as e:  # noqa: BLE001
            logger.warning("数据库 {} 连接失败（{}），NL2SQL 将不可用，文件分析不受影响",
                           name, type(e).__name__)
    if _pools:
        logger.info("MySQL 连接池就绪：{}", list(_pools))
    else:
        logger.warning("MySQL 全部不可达，服务以文件分析模式启动")


async def close_pools() -> None:
    for pool in _pools.values():
        pool.close()
        await pool.wait_closed()
    _pools.clear()


def _pool(database: str):
    if database not in _pools:
        raise RuntimeError("数据库连接池未初始化（lifespan 未执行或 DB 未配置）")
    return _pools[database]


async def fetch_df(sql: str, database: str, limit: int = 100_000) -> pd.DataFrame:
    """执行只读查询并返回 DataFrame（截断超大结果）"""
    pool = _pool(database)
    async with pool.acquire() as conn:
        async with conn.cursor() as cur:
            await cur.execute(sql)
            columns = [d[0] for d in (cur.description or [])]
            rows = await cur.fetchall()
    if len(rows) > limit:
        rows = rows[:limit]
    return pd.DataFrame(rows, columns=columns)


async def explain(sql: str, database: str) -> None:
    """EXPLAIN 校验：语法/表/列错误会抛异常（MySQL 8 对 SELECT 有效）"""
    pool = _pool(database)
    async with pool.acquire() as conn:
        async with conn.cursor() as cur:
            await cur.execute(f"EXPLAIN {sql}")
            await cur.fetchall()
