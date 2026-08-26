"""DataFlow Agent 服务入口

自动数据分析 Agent：上传 Excel/CSV + 自然语言指令，
LangGraph 工作流自动完成 探查→清洗→统计分析→建模→可视化→报告，
SSE 实时推送每个节点的执行进度。
"""
from __future__ import annotations

from pathlib import Path

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles

from app.api.lifespan import lifespan
from app.api.routers import (auth_router, session_router, stream_router,
                             task_router)

app = FastAPI(
    title="DataFlow Agent",
    description="数据处理全流程 Agent：上传数据 → 自动清洗/分析/建模/出图 → 报告",
    version="0.1.0",
    lifespan=lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.middleware("http")
async def no_cache_static(request, call_next):
    """开发期静态资源不缓存，避免浏览器拿到旧版前端 JS"""
    response = await call_next(request)
    if request.url.path == "/" or request.url.path.endswith((".js", ".html", ".css")):
        response.headers["Cache-Control"] = "no-cache"
    return response

app.include_router(auth_router.router)
app.include_router(task_router.router)
app.include_router(stream_router.router)
app.include_router(session_router.router)

# 前端页面（零构建单页，挂在根路径；API 路由注册在前，优先匹配）
app.mount("/", StaticFiles(directory=Path(__file__).parent / "frontend", html=True), name="frontend")


@app.get("/")
async def health() -> dict:
    return {"status": "ok", "service": "dataflow-agent"}


if __name__ == "__main__":
    # python main.py 直接启动（绑定 127.0.0.1 回环地址，不走局域网代理）
    import uvicorn

    uvicorn.run(app, host="127.0.0.1", port=8123)
