from __future__ import annotations

import json
from pathlib import Path

from database import (
    DB_PATH,
    create_tables,
    get_db_connection,
    load_seed_data,
    seed_database,
)

BASE_DIR = Path(__file__).resolve().parent
SEED_JSON_PATH = BASE_DIR / "seed_data.json"


def import_seed_data(
    json_path: Path = SEED_JSON_PATH,
    db_path: Path = DB_PATH,
) -> dict[str, int]:
    """从 JSON 文件自动导入种子数据到 SQLite（幂等执行，已存在唯一键则跳过）。"""
    payload = load_seed_data(json_path)
    with get_db_connection(db_path) as conn:
        create_tables(conn)
        return seed_database(conn, payload)


if __name__ == "__main__":
    summary = import_seed_data()
    print(
        "Seed import completed (newly inserted rows):",
        json.dumps(summary, ensure_ascii=False),
    )
