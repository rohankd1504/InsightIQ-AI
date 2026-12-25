import logging
from typing import Any, Dict
from sqlalchemy import create_engine, inspect, text
from sqlalchemy.orm import sessionmaker, declarative_base

from app.config import settings

logger = logging.getLogger(__name__)

db_url = settings.resolved_database_url
is_sqlite = db_url.startswith("sqlite")

engine_kwargs: Dict[str, Any] = {
    "pool_pre_ping": True,
}
if is_sqlite:
    engine_kwargs["connect_args"] = {"check_same_thread": False}
else:
    # Neon serverless PostgreSQL friendly pooling defaults
    engine_kwargs.update({
        "pool_size": 5,
        "max_overflow": 10,
        "pool_recycle": 300,
    })

engine = create_engine(db_url, **engine_kwargs)
SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)
Base = declarative_base()


def get_db():
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()


def check_db_health() -> Dict[str, Any]:
    """Execute a live query against the configured database and report true connection status."""
    backend = "sqlite" if is_sqlite else "postgresql"
    try:
        with engine.connect() as conn:
            conn.execute(text("SELECT 1"))
            info: Dict[str, Any] = {
                "connected": True,
                "backend": backend,
                "driver": engine.dialect.driver,
                "error": None,
            }
            if backend == "postgresql":
                row = conn.execute(text("SELECT current_database(), current_schema()")).fetchone()
                if row:
                    info["database"] = row[0]
                    info["schema"] = row[1]
            return info
    except Exception as exc:
        logger.error("Database health check failed for %s: %s", backend, exc)
        return {
            "connected": False,
            "backend": backend,
            "driver": engine.dialect.driver,
            "error": str(exc).split("\n")[0],
        }


def init_db():
    """Verify connectivity strictly (never silently fall back to SQLite) and ensure schema exists."""
    health = check_db_health()
    if not health["connected"]:
        raise RuntimeError(
            f"Failed to connect to configured {health['backend']} database ({health['driver']}): {health['error']}"
        )

    from app import models  # noqa: F401
    Base.metadata.create_all(bind=engine)

    # Lightweight idempotent column guard for pre-Alembic local DBs
    try:
        insp = inspect(engine)
        if insp.has_table("ml_runs"):
            cols = {c["name"] for c in insp.get_columns("ml_runs")}
            if "meta" not in cols:
                with engine.begin() as conn:
                    col_type = "JSONB" if not is_sqlite else "JSON"
                    conn.execute(text(f"ALTER TABLE ml_runs ADD COLUMN meta {col_type}"))
    except Exception as exc:
        logger.warning("Schema compatibility check skipped: %s", exc)
