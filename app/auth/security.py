"""JWT 令牌：签发与校验（PyJWT）"""
from __future__ import annotations

import time
from typing import Any

import jwt

from app.core.config import ROOT_DIR

# 密钥：优先 .env，未配置用本地生成（生产环境应配置固定 SECRET_KEY）
_SECRET = None
_SECRET_FILE = ROOT_DIR / ".secret_key"


def _get_secret() -> str:
    global _SECRET
    if _SECRET:
        return _SECRET
    if _SECRET_FILE.exists():
        _SECRET = _SECRET_FILE.read_text(encoding="utf-8").strip()
        return _SECRET
    import secrets
    _SECRET = secrets.token_hex(32)
    _SECRET_FILE.write_text(_SECRET, encoding="utf-8")
    return _SECRET


def create_token(user_id: str, username: str, expires_hours: int = 24) -> str:
    payload = {
        "sub": user_id,
        "username": username,
        "exp": int(time.time()) + expires_hours * 3600,
    }
    return jwt.encode(payload, _get_secret(), algorithm="HS256")


def decode_token(token: str) -> dict[str, Any] | None:
    try:
        return jwt.decode(token, _get_secret(), algorithms=["HS256"])
    except jwt.PyJWTError:
        return None
