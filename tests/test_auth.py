"""认证与多用户隔离单测（P2.3）

运行：python -m pytest tests/test_auth.py -v
"""
from __future__ import annotations

import sys
import uuid
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from app.auth import security, user_store  # noqa: E402
from app.data import task_store  # noqa: E402

U = lambda: f"u_{uuid.uuid4().hex[:8]}"  # noqa: E731 唯一用户名


def test_create_and_authenticate() -> None:
    name = U()
    user = user_store.create_user(name, "secret123")
    assert user is not None
    assert user_store.authenticate(name, "secret123")["id"] == user["id"]
    assert user_store.authenticate(name, "wrong") is None


def test_duplicate_username_rejected() -> None:
    name = U()
    user_store.create_user(name, "secret123")
    assert user_store.create_user(name, "other456") is None


def test_weak_password_rejected() -> None:
    try:
        user_store.create_user("weakuser", "123")
        assert False, "弱密码应被拒绝"
    except ValueError:
        pass


def test_jwt_roundtrip() -> None:
    token = security.create_token("u_1", "alice")
    payload = security.decode_token(token)
    assert payload["sub"] == "u_1"
    assert security.decode_token("invalid.token.here") is None
    assert security.decode_token("") is None


def test_task_user_isolation() -> None:
    """A 的任务 B 不可见（列表过滤 + 详情 404）"""
    task_store.create_task("sess_a_1", "A 的任务", user_id="user_a")
    task_store.create_task("sess_b_1", "B 的任务", user_id="user_b")

    a_tasks = task_store.list_tasks(user_id="user_a")
    assert all(t["session_id"] == "sess_a_1" for t in a_tasks)

    assert task_store.get_task("sess_b_1", user_id="user_a") is None
    assert task_store.get_task("sess_b_1", user_id="user_b") is not None
