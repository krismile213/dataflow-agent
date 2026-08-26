"""RAGFlow 客户端单测（mock httpx，不依赖远程服务）

运行：python -m pytest tests/test_ragflow.py -v
"""
from __future__ import annotations

import sys
from pathlib import Path

import httpx

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from app.ragflow import client as rf  # noqa: E402


class _FakeResp:
    def __init__(self, payload):
        self._payload = payload

    def raise_for_status(self):
        pass

    def json(self):
        return self._payload


def test_retrieve_disabled(monkeypatch) -> None:
    monkeypatch.setattr(rf, "RAGFLOW_ENABLED", False)
    assert rf.retrieve("问题") == []


def test_retrieve_success(monkeypatch) -> None:
    monkeypatch.setattr(rf, "RAGFLOW_ENABLED", True)
    monkeypatch.setattr(rf, "RAGFLOW_DATASET_ID", "ds1")
    resp = _FakeResp({"code": 0, "data": {"chunks": [
        {"content": "知识片段A"}, {"content": "知识片段B"}]}})
    monkeypatch.setattr(httpx, "post", lambda *a, **k: resp)
    out = rf.retrieve("华北销量下降原因")
    assert out == ["知识片段A", "知识片段B"]


def test_retrieve_error_returns_empty(monkeypatch) -> None:
    monkeypatch.setattr(rf, "RAGFLOW_ENABLED", True)
    monkeypatch.setattr(rf, "RAGFLOW_DATASET_ID", "ds1")

    def boom(*a, **k):
        raise RuntimeError("502 Bad Gateway")

    monkeypatch.setattr(httpx, "post", boom)
    assert rf.retrieve("q") == []  # 服务不可达 → 降级空结果，不抛异常


def test_retrieve_api_error_returns_empty(monkeypatch) -> None:
    monkeypatch.setattr(rf, "RAGFLOW_ENABLED", True)
    monkeypatch.setattr(rf, "RAGFLOW_DATASET_ID", "ds1")
    monkeypatch.setattr(httpx, "post",
                        lambda *a, **k: _FakeResp({"code": 102, "message": "bad"}))
    assert rf.retrieve("q") == []


def test_auto_dataset_id_when_empty(monkeypatch) -> None:
    """DATASET_ID 留空时自动取第一个知识库，并透传到检索请求"""
    monkeypatch.setattr(rf, "RAGFLOW_ENABLED", True)
    monkeypatch.setattr(rf, "RAGFLOW_DATASET_ID", "")
    monkeypatch.setattr(rf, "list_datasets",
                        lambda: [{"id": "ds_first", "name": "业务知识库"}])

    captured: dict = {}

    def fake_post(*a, **k):
        captured["json"] = k.get("json", {})
        return _FakeResp({"code": 0, "data": {"chunks": []}})

    monkeypatch.setattr(httpx, "post", fake_post)
    rf.retrieve("q")
    assert captured["json"]["dataset_ids"] == ["ds_first"]


def test_list_datasets_success(monkeypatch) -> None:
    monkeypatch.setattr(rf, "RAGFLOW_ENABLED", True)
    monkeypatch.setattr(httpx, "get", lambda *a, **k: _FakeResp(
        {"code": 0, "data": [{"id": "d1", "name": "知识库A",
                              "document_count": 3}]}))
    ds = rf.list_datasets()
    assert ds[0]["id"] == "d1" and ds[0]["document_count"] == 3
