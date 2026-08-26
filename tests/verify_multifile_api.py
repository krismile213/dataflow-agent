"""多文件对比 HTTP 验证：双文件 join → 分析 → 报告"""
import json
import sys
import time
from pathlib import Path

import httpx

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

BASE = "http://127.0.0.1:8123"
TESTS = Path(__file__).parent


def main() -> None:
    join_config = {
        "main_index": 0,
        "joins": [{"file_index": 1, "left_key": "品类",
                   "right_key": "品类", "how": "inner"}],
    }
    with httpx.Client(timeout=60) as client:
        with open(TESTS / "sales_2023.csv", "rb") as f1, \
             open(TESTS / "sales_2024.csv", "rb") as f2:
            r = client.post(f"{BASE}/api/task",
                            files=[("files", ("2023.csv", f1, "text/csv")),
                                   ("files", ("2024.csv", f2, "text/csv"))],
                            data={"join_config": json.dumps(join_config, ensure_ascii=False),
                                  "instruction": "对比 2023 与 2024 年各品类销量",
                                  "needs_modeling": "true"})
        r.raise_for_status()
        sid = r.json()["session_id"]
        print("任务:", sid)

        for _ in range(30):
            time.sleep(2)
            rr = client.get(f"{BASE}/api/task/{sid}/result")
            if rr.status_code == 200:
                j = rr.json()
                meta = j["source_meta"]
                print(f"来源: {meta['file_name']} | {meta['rows']} 行 × {meta['columns']} 列")
                print("join 日志:", json.dumps(meta.get("merge_log"), ensure_ascii=False))
                print(f"报告: {list(j['report_paths'].values())}")
                print(f"图表: {len(j['chart_paths'])} 张 | 步骤: {len(j['steps'])}")
                return
            if rr.status_code != 404:
                print("异常:", rr.text)
                return
        print("超时未完成")


if __name__ == "__main__":
    main()
