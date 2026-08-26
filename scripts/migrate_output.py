"""output 目录整理 v2：以 tasks.db 为准迁移到 output/{账号}/{YYYYMMDD}/{session_id}

- 用户旧结构 output/{user}/{sid} → output/{user}/{日期}/{sid}
- 遗留任务（user_id 为空）output/{sid} → output/legacy/{日期}/{sid}
- 已在日期结构 / 无 tasks.db 记录的目录一律跳过
"""
import shutil
import sqlite3
import sys
from datetime import datetime
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

OUTPUT = Path(__file__).resolve().parent.parent / "output"
DB = OUTPUT / "tasks.db"


def main() -> None:
    conn = sqlite3.connect(str(DB))
    rows = conn.execute(
        "SELECT session_id, user_id, created_at FROM tasks").fetchall()
    conn.close()

    moved = 0
    for sid, uid, ts in rows:
        uid = uid or ""
        date = datetime.fromtimestamp(ts).strftime("%Y%m%d") if ts else "19700101"

        if uid:
            # 用户任务：旧结构 output/{user}/{sid} → output/{user}/{date}/{sid}
            src = OUTPUT / uid / sid
            dst = OUTPUT / uid / date / sid
        else:
            # 遗留任务：output/{sid} → output/legacy/{date}/{sid}
            src = OUTPUT / sid
            dst = OUTPUT / "legacy" / date / sid

        if not src.is_dir():
            continue  # 已在目标位置或不存在
        if dst.exists():
            shutil.rmtree(dst, ignore_errors=True)
        dst.parent.mkdir(parents=True, exist_ok=True)
        shutil.move(str(src), str(dst))
        print(f"{src.relative_to(OUTPUT)} → {dst.relative_to(OUTPUT)}")
        moved += 1

    print(f"迁移完成：移动 {moved} 个任务目录")


if __name__ == "__main__":
    main()
