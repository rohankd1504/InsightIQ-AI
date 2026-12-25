from pathlib import Path
from typing import List
from pydantic_settings import BaseSettings, SettingsConfigDict


BASE_DIR = Path(__file__).resolve().parent.parent
DEFAULT_DEV_JWT_SECRET = "insightiq-dev-secret-change-in-production-9f8e7d6c5b4a"


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=str(BASE_DIR / ".env"),
        env_file_encoding="utf-8",
        extra="ignore",
    )

    APP_NAME: str = "InsightIQ AI"
    APP_VERSION: str = "1.0.0"
    # Secure by default: set APP_ENV=development explicitly for local dev features.
    APP_ENV: str = "production"
    # Deployed frontend origin used to build password reset links (no trailing slash).
    FRONTEND_URL: str = "http://localhost:3000"
    # Dev-only fallback: must BOTH have APP_ENV=development AND this explicitly set to true.
    ALLOW_DEV_RESET_TOKEN_DISPLAY: bool = False

    # SMTP email delivery for password reset links
    SMTP_HOST: str = ""
    SMTP_PORT: int = 587
    SMTP_USERNAME: str = ""
    SMTP_PASSWORD: str = ""
    SMTP_FROM_EMAIL: str = ""
    SMTP_FROM_NAME: str = "InsightIQ AI"
    SMTP_USE_TLS: bool = True
    SMTP_USE_SSL: bool = False

    # Rate limiting for password reset requests
    RESET_RATE_LIMIT_PER_EMAIL: int = 3
    RESET_RATE_LIMIT_PER_IP: int = 5
    RESET_RATE_LIMIT_WINDOW_SECONDS: int = 900  # 15 minutes
    RESET_TOKEN_EXPIRE_MINUTES: int = 15

    # Rate limiting for authentication endpoints (login / register)
    LOGIN_RATE_LIMIT_PER_IP: int = 10
    LOGIN_RATE_LIMIT_PER_EMAIL: int = 5
    REGISTER_RATE_LIMIT_PER_IP: int = 5
    AUTH_RATE_LIMIT_WINDOW_SECONDS: int = 900  # 15 minutes

    # Security / upload / proxy guardrails
    MAX_UPLOAD_MB: int = 25
    MAX_DATASET_ROWS: int = 200_000
    MAX_DATASET_COLS: int = 500
    TRUSTED_PROXY_HOSTS: str = ""
    ENABLE_HSTS: bool = False

    # Primary Neon PostgreSQL connection string:
    # e.g. postgresql://USER:PASSWORD@ep-xxxx.us-east-2.aws.neon.tech/neondb?sslmode=require
    # Automatically normalized to the psycopg v3 SQLAlchemy dialect: postgresql+psycopg://...
    DATABASE_URL: str = ""

    # Explicit opt-in for offline SQLite testing ONLY when DATABASE_URL is unset.
    # Never falls back to SQLite if DATABASE_URL is set to PostgreSQL and fails to connect.
    ALLOW_SQLITE_FALLBACK: bool = False

    # Optional Supabase settings
    SUPABASE_URL: str = ""
    SUPABASE_ANON_KEY: str = ""
    SUPABASE_SERVICE_ROLE_KEY: str = ""

    JWT_SECRET: str = DEFAULT_DEV_JWT_SECRET
    JWT_EXPIRE_HOURS: int = 72

    STORAGE_DIR: str = str(BASE_DIR / "uploads")
    CORS_ORIGINS: str = "http://localhost:3000,http://127.0.0.1:3000"

    CLOUDFLARE_ACCOUNT_ID: str = ""
    CLOUDFLARE_API_TOKEN: str = ""
    CLOUDFLARE_AI_MODEL: str = "@cf/meta/llama-3.1-8b-instruct"
    OPENAI_API_KEY: str = ""
    GEMINI_API_KEY: str = ""
    ANTHROPIC_API_KEY: str = ""

    @property
    def is_postgres_configured(self) -> bool:
        url = (self.DATABASE_URL or "").strip().lower()
        return url.startswith(("postgres://", "postgresql://", "postgresql+psycopg://", "postgresql+psycopg2://"))

    @property
    def resolved_database_url(self) -> str:
        url = (self.DATABASE_URL or "").strip()
        if not url:
            if not self.ALLOW_SQLITE_FALLBACK:
                raise RuntimeError(
                    "DATABASE_URL is not set. Configure your Neon PostgreSQL connection string in backend/.env "
                    "(or set ALLOW_SQLITE_FALLBACK=true strictly for offline testing)."
                )
            sqlite_path = BASE_DIR / "insightiq.db"
            return f"sqlite:///{sqlite_path}"

        # Normalize all PostgreSQL URI schemes to psycopg v3 driver
        if url.startswith("postgres://"):
            return url.replace("postgres://", "postgresql+psycopg://", 1)
        if url.startswith("postgresql+psycopg2://"):
            return url.replace("postgresql+psycopg2://", "postgresql+psycopg://", 1)
        if url.startswith("postgresql://"):
            return url.replace("postgresql://", "postgresql+psycopg://", 1)
        return url

    @property
    def db_backend(self) -> str:
        url = self.resolved_database_url
        return "postgresql" if url.startswith("postgresql") else "sqlite"

    @property
    def is_production(self) -> bool:
        return (self.APP_ENV or "production").strip().lower() != "development"

    def validate_production_security(self) -> None:
        if not self.is_production:
            return
        secret = (self.JWT_SECRET or "").strip()
        if not secret or secret == DEFAULT_DEV_JWT_SECRET or len(secret) < 32:
            raise RuntimeError(
                "Insecure JWT_SECRET in production mode. Set a strong, random JWT_SECRET "
                "(at least 32 characters) in the environment before starting the server."
            )

    @property
    def is_smtp_configured(self) -> bool:
        return bool((self.SMTP_HOST or "").strip() and (self.SMTP_FROM_EMAIL or "").strip())

    @property
    def is_dev_reset_fallback_enabled(self) -> bool:
        return (not self.is_production) and bool(self.ALLOW_DEV_RESET_TOKEN_DISPLAY)

    @property
    def resolved_frontend_url(self) -> str:
        return (self.FRONTEND_URL or "http://localhost:3000").strip().rstrip("/")

    @property
    def cors_origin_list(self) -> List[str]:
        return [o.strip() for o in self.CORS_ORIGINS.split(",") if o.strip()]

    @property
    def storage_path(self) -> Path:
        p = Path(self.STORAGE_DIR)
        if not p.is_absolute():
            p = BASE_DIR / p
        p.mkdir(parents=True, exist_ok=True)
        (p / "datasets").mkdir(parents=True, exist_ok=True)
        (p / "models").mkdir(parents=True, exist_ok=True)
        return p


settings = Settings()
