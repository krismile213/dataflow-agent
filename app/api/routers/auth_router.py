"""认证接口：注册 / 登录 / 当前用户"""
from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel

from app.auth import security, user_store
from app.api.dependencies import get_current_user

router = APIRouter(prefix="/api/auth", tags=["auth"])


class AuthPayload(BaseModel):
    username: str
    password: str


def _issue(user: dict) -> dict:
    token = security.create_token(user["id"], user["username"])
    return {"token": token, "user": user, "token_type": "bearer"}


@router.post("/register")
async def register(payload: AuthPayload) -> dict:
    try:
        user = user_store.create_user(payload.username.strip(), payload.password)
    except ValueError as e:
        raise HTTPException(400, str(e))
    if user is None:
        raise HTTPException(409, "用户名已存在")
    return _issue(user)


@router.post("/login")
async def login(payload: AuthPayload) -> dict:
    user = user_store.authenticate(payload.username.strip(), payload.password)
    if not user:
        raise HTTPException(401, "用户名或密码错误")
    return _issue(user)


@router.get("/me")
async def me(user: dict = Depends(get_current_user)) -> dict:
    return {"user": user}
