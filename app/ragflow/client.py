"""RAGFlow 知识库客户端（P2.1 企业知识库归因）

- datasets 列表：GET /api/v1/datasets（未配置 DATASET_ID 时自动取第一个）
- retrieval 检索：POST /api/v1/retrieval → chunks
- 所有调用带超时与异常吞掉：服务不可达/未配置时返回空，不阻塞主流程
"""
from __future__ import annotations

from app.core.config import (RAGFLOW_API_KEY, RAGFLOW_DATASET_ID,
                             RAGFLOW_ENABLED, RAGFLOW_HOST)

_TIMEOUT = 15


def is_enabled() -> bool:
    return RAGFLOW_ENABLED


def list_datasets() -> list[dict]:
    """获取知识库列表（用于校验 Key / 展示可选知识库）"""
    if not RAGFLOW_ENABLED:
        raise RuntimeError("RAGFlow 未配置（需要 RAGFLOW_HOST/API_KEY）")
    import httpx
    resp = httpx.get(
        f"{RAGFLOW_HOST}/api/v1/datasets",
        headers={"Authorization": f"Bearer {RAGFLOW_API_KEY}"},
        timeout=_TIMEOUT,
    )
    resp.raise_for_status()
    body = resp.json()
    if body.get("code") != 0:
        raise RuntimeError(f"RAGFlow 返回错误：{body.get('message', body.get('code'))}")
    return [
        {"id": d["id"], "name": d["name"], "document_count": d.get("document_count", 0)}
        for d in body.get("data", [])
    ]


def _resolve_dataset_id() -> str:
    """DATASET_ID 未配置时自动取第一个知识库"""
    if RAGFLOW_DATASET_ID:
        return RAGFLOW_DATASET_ID
    datasets = list_datasets()
    if not datasets:
        raise RuntimeError("RAGFlow 没有可用的知识库")
    return datasets[0]["id"]


def retrieve(query: str, limit: int = 3) -> list[str]:
    """检索知识库，返回命中的文本片段列表；失败返回空列表"""
    if not RAGFLOW_ENABLED:
        return []
    try:
        import httpx
        dataset_id = _resolve_dataset_id()
        resp = httpx.post(
            f"{RAGFLOW_HOST}/api/v1/retrieval",
            headers={"Authorization": f"Bearer {RAGFLOW_API_KEY}"},
            json={"question": query, "dataset_ids": [dataset_id],
                  "limit": limit, "similarity_threshold": 0.2},
            timeout=_TIMEOUT,
        )
        resp.raise_for_status()
        body = resp.json()
        if body.get("code") != 0:
            return []
        return [c.get("content", "")[:300] for c in body.get("data", {}).get("chunks", [])]
    except Exception:  # noqa: BLE001
        return []
