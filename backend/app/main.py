from contextlib import asynccontextmanager
from pathlib import Path
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

from app.config import settings
from app.database import SessionLocal, check_db_health, init_db
from app.middleware import SecurityHeadersMiddleware
from app.models import Dataset
from app.routers import analytics, assistant, auth, datasets, ml, preprocess
from app.services.data_loader import extract_columns_meta, load_dataframe
from app.services.sample_generator import ensure_sample_datasets


def _seed_sample_datasets():
    catalog = ensure_sample_datasets()
    db = SessionLocal()
    try:
        for item in catalog:
            exists = (
                db.query(Dataset)
                .filter(
                    Dataset.is_sample == True,  # noqa: E712
                    Dataset.original_filename == item["filename"],
                )
                .first()
            )

            if exists:
                # Repair the path only when the existing file is unavailable.
                # This preserves valid local paths and repairs paths on Render.
                if not Path(exists.file_path).is_file():
                    exists.file_path = item["path"]

            else:
                df = load_dataframe(item["path"])
                ds = Dataset(
                    owner_id=None,
                    name=item["name"],
                    original_filename=item["filename"],
                    file_path=item["path"],
                    file_format="csv",
                    row_count=int(len(df)),
                    column_count=int(len(df.columns)),
                    file_size_bytes=Path(item["path"]).stat().st_size,
                    is_sample=True,
                    is_cleaned=False,
                    columns_meta=extract_columns_meta(df),
                )
                db.add(ds)

        db.commit()
    finally:
        db.close()


@asynccontextmanager
async def lifespan(app: FastAPI):
    if (
        getattr(settings, "is_production", False)
        and not getattr(settings, "ALLOW_SQLITE_FALLBACK", False)
        and hasattr(settings, "validate_production_security")
    ):
        settings.validate_production_security()
    settings.storage_path  # ensure dirs exist
    init_db()
    _seed_sample_datasets()
    yield


app = FastAPI(
    title=settings.APP_NAME,
    version=settings.APP_VERSION,
    description="Unified AI-powered Data Analytics, Automated EDA, ML Studio, Explainable AI (SHAP), and Natural-Language AI Analyst API.",
    lifespan=lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origin_list,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)
app.add_middleware(SecurityHeadersMiddleware)

app.include_router(auth.router)
app.include_router(datasets.router)
app.include_router(analytics.router)
app.include_router(preprocess.router)
app.include_router(ml.router)
app.include_router(assistant.router)


@app.get("/api/health")
def health():
    db_health = check_db_health()
    status_code = 200 if db_health["connected"] else 503
    payload = {
        "status": "ok" if db_health["connected"] else "degraded",
        "app": settings.APP_NAME,
        "version": settings.APP_VERSION,
        "database_backend": db_health["backend"] if db_health["connected"] else "disconnected",
        "database": db_health,
        "supabase_configured": bool(settings.SUPABASE_URL),
        "default_ai_provider": "builtin",
        "preferred_hosted_provider": "cloudflare",
        "server_llm_providers": {
            "cloudflare": bool(settings.CLOUDFLARE_ACCOUNT_ID and settings.CLOUDFLARE_API_TOKEN),
            "openai": bool(settings.OPENAI_API_KEY),
            "gemini": bool(settings.GEMINI_API_KEY),
            "anthropic": bool(settings.ANTHROPIC_API_KEY),
        },
    }
    return JSONResponse(status_code=status_code, content=payload)
