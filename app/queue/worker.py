"""ARQ 任务队列：Worker 配置与任务函数

- 独立进程运行：`python -m app.queue.worker`（或 arq app.queue.worker.WorkerSettings）
- 任务失败自动重试（max_tries=3），超时保护（job_timeout=600s）
- Redis 不可用时调用方走降级（enqueue_or_run 返回 False → 直接执行）
"""
from __future__ import annotations

from arq.connections import RedisSettings

from app.core.config import REDIS_HOST, REDIS_PORT


async def run_task(ctx: dict, **kwargs) -> bool:
    """从队列执行数据分析任务（参数与 task_service.run_task 对齐）"""
    from app.services import task_service
    await task_service.run_task(**kwargs)
    return True


class WorkerSettings:
    functions = [run_task]
    redis_settings = RedisSettings(host=REDIS_HOST, port=REDIS_PORT)
    max_jobs = 4            # 并发任务数
    job_timeout = 900       # 单任务超时（秒）
    retry_jobs = True       # 失败自动重试
    max_tries = 3           # 最多尝试次数
    keep_result = 7200      # 结果保留时长


if __name__ == "__main__":
    import asyncio

    from arq import create_pool

    async def main() -> None:
        redis = await create_pool(WorkerSettings.redis_settings)
        await redis.close()
        print("Redis 连接正常，Worker 配置就绪。启动方式：arq app.queue.worker.WorkerSettings")

    asyncio.run(main())
