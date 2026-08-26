"""任务入队：QUEUE_ENABLED=true 时写 Redis 队列（ARQ worker 消费）；
未启用/Redis 不可用时返回 False，调用方降级为进程内直接执行"""
from __future__ import annotations

from typing import Any

from app.core.config import QUEUE_ENABLED, REDIS_HOST, REDIS_PORT


async def enqueue_or_run(task_kwargs: dict[str, Any]) -> bool:
    """把任务写入 Redis 队列；未启用或 Redis 不可用返回 False（降级直跑）"""
    if not QUEUE_ENABLED:
        return False
    try:
        from arq import create_pool
        from arq.connections import RedisSettings
        redis = await create_pool(RedisSettings(host=REDIS_HOST, port=REDIS_PORT))
        try:
            await redis.enqueue_job("run_task", **task_kwargs)
            return True
        finally:
            await redis.close()
    except Exception:  # noqa: BLE001
        return False
