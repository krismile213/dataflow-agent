"""API 依赖注入：当前用户（JWT 解析 + 用户校验）"""
from __future__ import annotations

from fastapi import Header, HTTPException, Query

from app.auth import security, user_store


def _resolve(authorization: str | None, token: str) -> dict | None:
    if authorization and authorization.startswith("Bearer "):
        payload = security.decode_token(authorization.removeprefix("Bearer ").strip())
    elif token:
        payload = security.decode_token(token)
    else:
        return None
    if not payload:
        return None
    return user_store.get_user(payload["sub"])


def get_current_user(authorization: str | None = Header(None)) -> dict:
    """从 Authorization: Bearer <token> 解析当前用户；未认证抛 401"""
    user = _resolve(authorization, "")
    if not user:
        raise HTTPException(401, "未登录", headers={"WWW-Authenticate": "Bearer"})
    return user


def get_user_flexible(authorization: str | None = Header(None),
                      token: str = Query("")) -> dict:
    """Header 或 query token 二选一认证：
    供图片/下载等浏览器原生请求（img/a 标签无 Header）与 API 请求共用"""
    user = _resolve(authorization, token)
    if not user:
        raise HTTPException(401, "未登录")
    return user
