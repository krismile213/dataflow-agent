"""验证 MySQL 连通：连接 meta/dw 库并列出表"""
import asyncio
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import asyncmy

from app.core.config import (DB_DW_NAME, DB_ENABLED, DB_HOST, DB_META_NAME,
                             DB_PASSWORD, DB_PORT, DB_USER)


async def list_tables(db: str) -> list[str]:
    conn = await asyncmy.connect(host=DB_HOST, port=DB_PORT,
                                 user=DB_USER, password=DB_PASSWORD,
                                 database=db)
    try:
        async with conn.cursor() as cur:
            await cur.execute("SHOW TABLES")
            return [r[0] for r in await cur.fetchall()]
    finally:
        conn.close()


async def main() -> None:
    if not DB_ENABLED:
        print("DB_ENABLED=False，未配置数据库密码")
        return
    print(f"连接 {DB_USER}@{DB_HOST}:{DB_PORT}")
    for db in (DB_META_NAME, DB_DW_NAME):
        try:
            tables = await list_tables(db)
            print(f"[{db}] {len(tables)} 张表: {', '.join(tables[:12])}")
        except Exception as e:  # noqa: BLE001
            print(f"[{db}] 连接失败: {type(e).__name__}: {e}")


if __name__ == "__main__":
    asyncio.run(main())
