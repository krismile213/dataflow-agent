"""端到端测试：脏数据 CSV 全流程 + SQLite 任务持久化

运行：python -m pytest tests/test_e2e.py -v
"""
from __future__ import annotations

import asyncio
import json
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from app.core import config  # noqa: E402
from app.data import task_store  # noqa: E402
from app.services import task_service  # noqa: E402
from tests.smoke_test import make_sample_csv  # noqa: E402

SID = "pytest_e2e"


def test_end_to_end_flow() -> None:
    """脏数据 CSV 全流程：报告/图表/步骤/chart_data 齐备"""
    config.ensure_dirs()

    async def run() -> None:
        with tempfile.TemporaryDirectory() as tmp:
            csv_path = Path(tmp) / "data.csv"
            make_sample_csv(csv_path)
            await task_service.run_task(SID, "pytest e2e", str(csv_path))
        from app.utils.path_utils import find_session_dir
        session_dir = find_session_dir("local", SID) or config.OUTPUT_DIR / SID
        result = json.loads((session_dir / "result.json").read_text(encoding="utf-8"))
        assert "pdf" in result["report_paths"]
        assert len(result["chart_paths"]) >= 4
        assert len(result["steps"]) == 9  # load/profile/plan/clean/analyze/model/visualize/attribution/report
        assert result["plan"].get("goal")  # 指令驱动规划已生效
        assert "attribution" in result  # 异常归因节点已执行
        assert result["chart_data"].get("correlation")
        assert (session_dir / "report.pdf").exists()
        assert (session_dir / "report.md").exists()

    asyncio.run(run())


def test_task_persisted_in_sqlite() -> None:
    """任务登记到 SQLite，可列表/详情查询（重启后可回看的基础）"""
    tasks = task_store.list_tasks()
    assert any(t["session_id"] == SID for t in tasks), "任务未登记到 SQLite"
    detail = task_store.get_task(SID)
    assert detail is not None
    assert detail["status"] == "done"
    assert "report" in json.dumps(detail["report_paths"], ensure_ascii=False)


def test_sessions_api() -> None:
    """历史会话 API：注册登录 → 列表 + 详情（FastAPI TestClient 实测路由）"""
    from fastapi.testclient import TestClient
    from main import app

    with TestClient(app) as client:
        import uuid
        username = f"apitest_{uuid.uuid4().hex[:8]}"
        reg = client.post("/api/auth/register",
                          json={"username": username, "password": "test123456"})
        assert reg.status_code == 200, reg.text
        headers = {"Authorization": f"Bearer {reg.json()['token']}"}

        r = client.get("/api/sessions", headers=headers)
        assert r.status_code == 200
        data = r.json()
        assert "sessions" in data
        if data["total"] >= 1:
            sid = data["sessions"][0]["session_id"]
            d = client.get(f"/api/sessions/{sid}", headers=headers)
            assert d.status_code == 200
            body = d.json()
            assert "result" in body

        # 未认证访问应 401
        assert client.get("/api/sessions").status_code == 401

