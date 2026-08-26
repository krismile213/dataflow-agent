"""FastAPI lifespan：初始化目录、日志与持久化 checkpointer（借鉴 shopkeeper 的统一资源启停）"""
from __future__ import annotations

from contextlib import asynccontextmanager

from fastapi import FastAPI
from loguru import logger

from app.agent import graph
from app.core import config
from app.core.log import setup_logging
from app.db import connector


@asynccontextmanager
async def lifespan(_: FastAPI):
    config.ensure_dirs()
    setup_logging()
    await graph.init_graph()
    await connector.init_pools()
    logger.info("dataflow-agent 启动完成（持久化 + 数据库连接池就绪）")
    yield
    await connector.close_pools()
    logger.info("dataflow-agent 关闭")
