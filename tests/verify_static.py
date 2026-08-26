"""验证：静态资源 no-cache 中间件 + 根路径返回 index.html"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from fastapi.testclient import TestClient

from main import app


def main() -> None:
    with TestClient(app) as client:
        r = client.get("/")
        print("GET / status:", r.status_code, "type:", r.headers.get("content-type"))
        print("Cache-Control:", r.headers.get("cache-control"))
        print("含修复后JS:", "const $ = (id)" in r.text)
        r2 = client.get("/echarts.min.js")
        print("GET echarts Cache-Control:", r2.headers.get("cache-control"))
        r3 = client.get("/api/sessions")
        print("API 未认证 status:", r3.status_code)


if __name__ == "__main__":
    main()
