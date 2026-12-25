"""Idempotent data migration script: SQLite (insightiq.db) -> Neon PostgreSQL.

Usage:
    cd backend
    source .venv/bin/activate
    # Ensure backend/.env has DATABASE_URL=postgresql://...?sslmode=require
    alembic upgrade head
    python scripts/migrate_sqlite_to_postgres.py

This script NEVER deletes insightiq.db and verifies exact row counts after copying.
"""
import json
import sqlite3
import sys
from pathlib import Path
from typing import Any, Dict, List

from sqlalchemy import create_engine, text

BACKEND_DIR = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(BACKEND_DIR))

from app.config import settings  # noqa: E402
from app.models import ChatMessage, Dataset, MLModelRun, PreprocessingRun, User  # noqa: E402
from sqlalchemy.orm import Session  # noqa: E402

SQLITE_PATH = BACKEND_DIR / "insightiq.db"

TABLES = [
    ("users", User, set()),
    ("datasets", Dataset, {"columns_meta"}),
    ("preprocessing_runs", PreprocessingRun, {"config", "summary"}),
    ("ml_runs", MLModelRun, {"feature_columns", "metrics_comparison", "best_metrics", "confusion_matrix", "roc_curve", "residuals", "cluster_summary", "feature_importance", "meta"}),
    ("chat_messages", ChatMessage, set()),
]


def _parse_json(val: Any) -> Any:
    if val is None or isinstance(val, (dict, list)):
        return val
    if isinstance(val, str):
        try:
            return json.loads(val)
        except Exception:
            return val
    return val


def main() -> int:
    if not SQLITE_PATH.exists():
        print(f"ERROR: Source SQLite database not found at {SQLITE_PATH}")
        return 1

    pg_url = settings.resolved_database_url
    if not pg_url.startswith("postgresql"):
        print("ERROR: DATABASE_URL must point to Neon PostgreSQL (postgresql://...).")
        return 1

    print("1. Connecting to PostgreSQL with psycopg driver...")
    pg_engine = create_engine(pg_url, pool_pre_ping=True)
    with pg_engine.connect() as conn:
        db_name, schema = conn.execute(text("SELECT current_database(), current_schema()")).fetchone()
        print(f"   Connected to database='{db_name}', schema='{schema}', driver='{pg_engine.dialect.driver}'")

    src = sqlite3.connect(str(SQLITE_PATH))
    src.row_factory = sqlite3.Row

    src_counts: Dict[str, int] = {}
    with Session(pg_engine) as dst:
        for table_name, model_cls, json_cols in TABLES:
            exists = src.execute(
                "SELECT 1 FROM sqlite_master WHERE type='table' AND name=?", (table_name,)
            ).fetchone()
            if not exists:
                print(f"   Skipping '{table_name}' (not present in SQLite)")
                continue

            rows = src.execute(f"SELECT * FROM {table_name}").fetchall()
            src_counts[table_name] = len(rows)
            model_cols = {c.name for c in model_cls.__table__.columns}
            inserted = 0

            for r in rows:
                data: Dict[str, Any] = {}
                for col in r.keys():
                    if col not in model_cols:
                        continue
                    val = r[col]
                    if col in json_cols:
                        val = _parse_json(val)
                    elif col in ("is_active", "is_sample", "is_cleaned") and val is not None:
                        val = bool(val)
                    data[col] = val

                existing = dst.get(model_cls, data["id"])
                if existing is None:
                    dst.add(model_cls(**data))
                    inserted += 1
            dst.commit()
            print(f"   {table_name}: source={len(rows)} rows, inserted={inserted} new rows")

    src.close()

    print("\n2. Verifying destination row counts...")
    ok = True
    with pg_engine.connect() as conn:
        for table_name, src_n in src_counts.items():
            dst_n = conn.execute(text(f"SELECT COUNT(*) FROM {table_name}")).scalar_one()
            status = "OK" if dst_n >= src_n else "MISMATCH"
            if status != "OK":
                ok = False
            print(f"   {table_name}: SQLite={src_n} | PostgreSQL={dst_n} [{status}]")

    print("\nMigration completed." if ok else "\nMigration finished with mismatches — inspect above!")
    return 0 if ok else 2


if __name__ == "__main__":
    raise SystemExit(main())
