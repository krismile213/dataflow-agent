"""RAGFlow 企业知识库构建 CLI

用途：把本地业务文档（.md/.txt/.pdf）上传到 RAGFlow 建知识库，
供异常归因节点检索（RAGFLOW_* 配置在 .env）。

用法：
  python scripts/ragflow_kb.py list                          # 查看现有知识库
  python scripts/ragflow_kb.py create 我的业务知识库          # 新建知识库
  python scripts/ragflow_kb.py upload <dataset_id> <file1> [file2...]   # 上传文档并触发解析
"""
from __future__ import annotations

import argparse
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import httpx

from app.core.config import RAGFLOW_API_KEY, RAGFLOW_ENABLED, RAGFLOW_HOST


def _headers() -> dict:
    return {"Authorization": f"Bearer {RAGFLOW_API_KEY}"}


def _check() -> None:
    if not RAGFLOW_ENABLED:
        print("错误：未配置 RAGFLOW_HOST / RAGFLOW_API_KEY（.env）")
        sys.exit(1)


def list_datasets() -> None:
    _check()
    resp = httpx.get(f"{RAGFLOW_HOST}/api/v1/datasets", headers=_headers(), timeout=20)
    resp.raise_for_status()
    body = resp.json()
    if body.get("code") != 0:
        print("错误：", body.get("message"))
        sys.exit(1)
    for d in body.get("data", []):
        print(f"{d['id']}  {d['name']}  （文档 {d.get('document_count', 0)}）")


def create_dataset(name: str) -> None:
    _check()
    resp = httpx.post(f"{RAGFLOW_HOST}/api/v1/datasets",
                      headers=_headers(), json={"name": name}, timeout=20)
    resp.raise_for_status()
    body = resp.json()
    if body.get("code") != 0:
        print("错误：", body.get("message"))
        sys.exit(1)
    d = body["data"]
    print(f"已创建知识库：{d['name']} id={d['id']}")


def upload_documents(dataset_id: str, files: list[str]) -> None:
    _check()
    ok = 0
    for f in files:
        path = Path(f)
        if not path.exists():
            print(f"跳过（不存在）：{f}")
            continue
        with open(path, "rb") as fp:
            resp = httpx.post(
                f"{RAGFLOW_HOST}/api/v1/datasets/{dataset_id}/documents",
                headers=_headers(),
                files={"file": (path.name, fp)},
                timeout=120,
            )
        resp.raise_for_status()
        body = resp.json()
        if body.get("code") == 0:
            doc = body["data"][0]
            print(f"上传成功：{doc.get('name')} id={doc.get('id')}")
            # 触发解析
            try:
                r2 = httpx.post(
                    f"{RAGFLOW_HOST}/api/v1/datasets/{dataset_id}/chunks",
                    headers=_headers(),
                    json={"document_ids": [doc["id"]]}, timeout=120)
                r2.raise_for_status()
                print(f"  已触发解析：{doc.get('name')}")
            except Exception as e:  # noqa: BLE001
                print(f"  解析触发失败：{e}")
            ok += 1
        else:
            print(f"上传失败：{body.get('message')}")
    print(f"完成：{ok}/{len(files)} 个文档")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="RAGFlow 知识库构建")
    sub = parser.add_subparsers(dest="cmd", required=True)
    sub.add_parser("list", help="查看知识库列表")
    p_create = sub.add_parser("create", help="新建知识库")
    p_create.add_argument("name")
    p_upload = sub.add_parser("upload", help="上传文档")
    p_upload.add_argument("dataset_id")
    p_upload.add_argument("files", nargs="+")
    args = parser.parse_args()

    if args.cmd == "list":
        list_datasets()
    elif args.cmd == "create":
        create_dataset(args.name)
    elif args.cmd == "upload":
        upload_documents(args.dataset_id, args.files)
