"""用户存储（SQLite）+ 密码哈希（PBKDF2，标准库实现，无 bcrypt 编译依赖）

- users 表：id / username / password_hash / created_at
- 密码哈希：pbkdf2_hmac(sha256) + 随机盐，格式 `pbkdf2$iterations$salt$hash`
"""
from __future__ import annotations

import hashlib
import hmac
import secrets
import sqlite3
import threading
import time
from pathlib import Path

from app.core.config import OUTPUT_DIR

DB_PATH = OUTPUT_DIR / "tasks.db"  # 复用同一 SQLite 文件，分表
_lock = threading.Lock()

_ITERATIONS = 100_000

_SCHEMA = """
CREATE TABLE IF NOT EXISTS users (
    id            TEXT PRIMARY KEY,
    username      TEXT UNIQUE NOT NULL,
    password_hash TEXT NOT NULL,
    created_at    REAL
)
"""


def _connect() -> sqlite3.Connection:
    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(str(DB_PATH))
    conn.row_factory = sqlite3.Row
    conn.execute(_SCHEMA)
    conn.commit()
    return conn


def _hash_password(password: str) -> str:
    salt = secrets.token_hex(16)
    digest = hashlib.pbkdf2_hmac("sha256", password.encode(), salt.encode(), _ITERATIONS)
    return f"pbkdf2${_ITERATIONS}${salt}${digest.hex()}"


def _verify_password(password: str, stored: str) -> bool:
    try:
        _, iters, salt, digest_hex = stored.split("$")
        digest = hashlib.pbkdf2_hmac("sha256", password.encode(),
                                     salt.encode(), int(iters))
        return hmac.compare_digest(digest.hex(), digest_hex)
    except (ValueError, TypeError):
        return False


def create_user(username: str, password: str) -> dict:
    """创建用户；用户名重复返回 None"""
    if not username or not password:
        raise ValueError("用户名与密码不能为空")
    if len(password) < 6:
        raise ValueError("密码至少 6 位")
    with _lock:
        conn = _connect()
        try:
            uid = f"u_{secrets.token_hex(8)}"
            conn.execute(
                "INSERT INTO users (id, username, password_hash, created_at) VALUES (?,?,?,?)",
                (uid, username, _hash_password(password), time.time()))
            conn.commit()
        except sqlite3.IntegrityError:
            return None
        finally:
            conn.close()
    return {"id": uid, "username": username}


def authenticate(username: str, password: str) -> dict | None:
    """校验用户名密码，成功返回用户信息"""
    conn = _connect()
    try:
        row = conn.execute(
            "SELECT id, username, password_hash FROM users WHERE username=?",
            (username,)).fetchone()
    finally:
        conn.close()
    if row and _verify_password(password, row["password_hash"]):
        return {"id": row["id"], "username": row["username"]}
    return None


def get_user(user_id: str) -> dict | None:
    conn = _connect()
    try:
        row = conn.execute(
            "SELECT id, username FROM users WHERE id=?", (user_id,)).fetchone()
    finally:
        conn.close()
    return dict(row) if row else None
