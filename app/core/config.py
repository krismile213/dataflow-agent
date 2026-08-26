"""全局配置：目录结构 + 可选 LLM 配置

- 会话输出目录 / 上传目录统一在这里收敛
- LLM 为可选项：未配置 API Key 时全流程降级为确定性分析，报告使用模板文案
"""
from __future__ import annotations

import os
from pathlib import Path

from dotenv import find_dotenv, load_dotenv

load_dotenv(find_dotenv())

# 项目根目录（app/core/config.py -> 上一级 -> 项目根）
ROOT_DIR = Path(__file__).resolve().parent.parent.parent
OUTPUT_DIR = ROOT_DIR / "output"   # 每个会话一个子目录：output/{session_id}/
UPLOAD_DIR = ROOT_DIR / "upload"   # 上传文件暂存目录

# 可选 LLM（OpenAI 兼容协议），用于对统计结果生成解读文案
LLM_MODEL = os.getenv("LLM_MODEL", "qwen-max")
LLM_BASE_URL = os.getenv("LLM_BASE_URL", "")  # 为空时用 langchain-openai 的默认值
LLM_API_KEY = os.getenv("LLM_API_KEY", "")
LLM_ENABLED = bool(LLM_API_KEY)

# 企业知识库（P2 异常归因检索，可选；未配置时归因降级为纯 LLM 推理）
RAGFLOW_HOST = os.getenv("RAGFLOW_HOST", "").rstrip("/")
RAGFLOW_API_KEY = os.getenv("RAGFLOW_API_KEY", "")
RAGFLOW_DATASET_ID = os.getenv("RAGFLOW_DATASET_ID", "")
RAGFLOW_ENABLED = bool(RAGFLOW_HOST and RAGFLOW_API_KEY and RAGFLOW_DATASET_ID)

# 任务队列（P2.3，可选）：默认关闭=任务进程内直接执行（即时、SSE 实时）；
# 设置 QUEUE_ENABLED=true 后任务入 Redis 队列，需另行启动 Worker（start.bat 自动）
REDIS_HOST = os.getenv("REDIS_HOST", "127.0.0.1")
REDIS_PORT = int(os.getenv("REDIS_PORT", "6379"))
QUEUE_ENABLED = os.getenv("QUEUE_ENABLED", "false").lower() in ("1", "true", "yes")

# 数据库配置（P1 数据库直连 + NL2SQL）
DB_HOST = os.getenv("DB_HOST", "127.0.0.1")
DB_PORT = int(os.getenv("DB_PORT", "3306"))
DB_USER = os.getenv("DB_USER", "root")
DB_PASSWORD = os.getenv("DB_PASSWORD", "")
DB_META_NAME = os.getenv("DB_META_NAME", "meta")
DB_DW_NAME = os.getenv("DB_DW_NAME", "dw")
DB_ENABLED = bool(DB_PASSWORD)

# 数据分析默认参数
DEFAULT_MAX_ROWS = 300_000   # 单文件最大分析行数（超限自动采样，标注原始行数）
ANALYSIS_TOP_CATEGORIES = 10   # 分类统计展示 TopN
MODEL_MIN_ROWS = 10            # 少于该行数跳过建模


def ensure_dirs() -> None:
    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)
    UPLOAD_DIR.mkdir(parents=True, exist_ok=True)
