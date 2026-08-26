"""NL2SQL 集成验证：真实 MySQL + 真实 LLM

运行：python tests/verify_nl2sql.py
（需要 .env 的 LLM 配置 + Docker MySQL 运行中）
"""
import asyncio
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from app.db import connector, nl2sql


async def main() -> None:
    await connector.init_pools()
    try:
        metadata = await nl2sql.load_metadata()
        print("=== 元数据预览（前 3 行）===")
        for line in metadata.splitlines()[:3]:
            print(line)

        question = "统计华北地区的销售总额"
        df, meta = await nl2sql.query_to_dataframe(question)
        print(f"\n=== 问题：{question} ===")
        print("SQL:", meta["sql"])
        print(f"结果 {meta['rows']} 行 × {meta['columns']}")
        print(df.head(3).to_string())
    finally:
        await connector.close_pools()


if __name__ == "__main__":
    asyncio.run(main())
