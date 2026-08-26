"""归因链路 HTTP 验证：上传含突变的数据 → attribution 节点产出异常归因"""
import json
import sys
import time
from pathlib import Path

import httpx
import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

BASE = "http://127.0.0.1:8123"


def main() -> None:
    # 构造带末段突变的数据：前 30 天平稳，最后 3 天突增 3 倍
    rng = np.random.default_rng(3)
    dates = pd.date_range("2025-01-01", periods=33, freq="D")
    values = np.r_[rng.normal(100, 15, 30), 300, 360, 420]
    df = pd.DataFrame({"日期": dates.strftime("%Y-%m-%d"), "销量": values.round(1)})
    tmp = Path(__file__).parent / "spike_data.csv"
    df.to_csv(tmp, index=False, encoding="utf-8-sig")

    with httpx.Client(timeout=60) as client:
        with open(tmp, "rb") as f:
            r = client.post(f"{BASE}/api/task",
                            files=[("files", ("spike.csv", f, "text/csv"))],
                            data={"instruction": "分析销量趋势，检测异常"})
        r.raise_for_status()
        sid = r.json()["session_id"]
        print("任务:", sid)
        for _ in range(40):
            time.sleep(2)
            rr = client.get(f"{BASE}/api/task/{sid}/result")
            if rr.status_code == 200:
                j = rr.json()
                attr = j.get("attribution", {})
                anomalies = attr.get("anomalies", {})
                print("异常字段:", list(anomalies.keys()))
                if anomalies:
                    sp = anomalies["销量"].get("spike")
                    if sp:
                        print(f"突变: 末值 {sp['point']} 较基线 {sp['baseline']} "
                              f"变化 {sp['change_rate'] * 100:.1f}%")
                    else:
                        a = anomalies["销量"]
                        print(f"离群（无突变标记）: {a['outlier_count']} 个，"
                              f"正常范围 {a['range'][0]}~{a['range'][1]}")
                print("归因:", (attr.get("insight") or "")[:120])
                print(f"报告: {list(j['report_paths'].values())} | 步骤 {len(j['steps'])}")
                tmp.unlink()
                return
            if rr.status_code != 404:
                print("异常:", rr.text)
                tmp.unlink()
                return
        print("超时")
        tmp.unlink()


if __name__ == "__main__":
    main()
