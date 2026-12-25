-- InsightIQ AI — PostgreSQL / Supabase Database Schema
-- NOTE: Alembic migrations (backend/alembic/versions/) are the authoritative
-- schema source of truth for Neon PostgreSQL. This file is kept in sync with
-- revisions 0001_initial and 0002_password_reset_tokens for local bootstrap
-- and SQL editor convenience.

CREATE EXTENSION IF NOT EXISTS "pgcrypto";

-- Users table
CREATE TABLE IF NOT EXISTS public.users (
    id VARCHAR(36) PRIMARY KEY,
    email VARCHAR(255) UNIQUE NOT NULL,
    full_name VARCHAR(255) NOT NULL DEFAULT '',
    password_hash VARCHAR(512) NOT NULL,
    is_active BOOLEAN NOT NULL DEFAULT TRUE,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE INDEX IF NOT EXISTS idx_users_email ON public.users(email);

-- Datasets table
CREATE TABLE IF NOT EXISTS public.datasets (
    id VARCHAR(36) PRIMARY KEY,
    owner_id VARCHAR(36) REFERENCES public.users(id) ON DELETE CASCADE,
    name VARCHAR(255) NOT NULL,
    original_filename VARCHAR(255) NOT NULL,
    file_path TEXT NOT NULL,
    file_format VARCHAR(20) NOT NULL DEFAULT 'csv',
    row_count INTEGER NOT NULL DEFAULT 0,
    column_count INTEGER NOT NULL DEFAULT 0,
    file_size_bytes INTEGER NOT NULL DEFAULT 0,
    is_sample BOOLEAN NOT NULL DEFAULT FALSE,
    is_cleaned BOOLEAN NOT NULL DEFAULT FALSE,
    parent_dataset_id VARCHAR(36),
    columns_meta JSONB NOT NULL DEFAULT '[]'::jsonb,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE INDEX IF NOT EXISTS idx_datasets_owner ON public.datasets(owner_id);
CREATE INDEX IF NOT EXISTS idx_datasets_created ON public.datasets(created_at DESC);

-- Preprocessing runs table
CREATE TABLE IF NOT EXISTS public.preprocessing_runs (
    id VARCHAR(36) PRIMARY KEY,
    dataset_id VARCHAR(36) NOT NULL REFERENCES public.datasets(id) ON DELETE CASCADE,
    output_dataset_id VARCHAR(36),
    config JSONB NOT NULL DEFAULT '{}'::jsonb,
    summary JSONB NOT NULL DEFAULT '{}'::jsonb,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE INDEX IF NOT EXISTS idx_preprocess_dataset ON public.preprocessing_runs(dataset_id);

-- Machine learning model runs table
CREATE TABLE IF NOT EXISTS public.ml_runs (
    id VARCHAR(36) PRIMARY KEY,
    dataset_id VARCHAR(36) NOT NULL REFERENCES public.datasets(id) ON DELETE CASCADE,
    task_type VARCHAR(32) NOT NULL,
    target_column VARCHAR(255),
    feature_columns JSONB NOT NULL DEFAULT '[]'::jsonb,
    best_model_name VARCHAR(128) NOT NULL,
    model_path TEXT,
    metrics_comparison JSONB NOT NULL DEFAULT '[]'::jsonb,
    best_metrics JSONB NOT NULL DEFAULT '{}'::jsonb,
    confusion_matrix JSONB,
    roc_curve JSONB,
    residuals JSONB,
    cluster_summary JSONB,
    feature_importance JSONB NOT NULL DEFAULT '[]'::jsonb,
    meta JSONB NOT NULL DEFAULT '{}'::jsonb,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE INDEX IF NOT EXISTS idx_ml_runs_dataset ON public.ml_runs(dataset_id);

-- Natural-Language AI Analyst chat history
CREATE TABLE IF NOT EXISTS public.chat_messages (
    id VARCHAR(36) PRIMARY KEY,
    dataset_id VARCHAR(36) NOT NULL REFERENCES public.datasets(id) ON DELETE CASCADE,
    role VARCHAR(20) NOT NULL,
    content TEXT NOT NULL,
    provider_used VARCHAR(64) NOT NULL DEFAULT 'built-in',
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE INDEX IF NOT EXISTS idx_chat_dataset ON public.chat_messages(dataset_id);

-- Single-use hashed password reset tokens
CREATE TABLE IF NOT EXISTS public.password_reset_tokens (
    id VARCHAR(36) PRIMARY KEY,
    user_id VARCHAR(36) NOT NULL REFERENCES public.users(id) ON DELETE CASCADE,
    token_hash VARCHAR(128) UNIQUE NOT NULL,
    expires_at TIMESTAMPTZ NOT NULL,
    used_at TIMESTAMPTZ,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE INDEX IF NOT EXISTS idx_password_reset_tokens_user_id ON public.password_reset_tokens(user_id);
CREATE UNIQUE INDEX IF NOT EXISTS idx_password_reset_tokens_token_hash ON public.password_reset_tokens(token_hash);

-- Optional: enable Row-Level Security (RLS) when accessing directly from Supabase client keys.
-- Backend service connections using the Postgres connection string bypass RLS safely.
ALTER TABLE public.users ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.datasets ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.preprocessing_runs ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.ml_runs ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.chat_messages ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.password_reset_tokens ENABLE ROW LEVEL SECURITY;
