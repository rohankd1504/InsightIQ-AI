from pathlib import Path


REPO_ROOT = Path(__file__).resolve().parents[2]


def test_docker_compose_uses_psycopg3():
    compose_path = REPO_ROOT / "docker-compose.yml"
    content = compose_path.read_text(encoding="utf-8")

    assert "postgresql+psycopg://" in content
    assert "psycopg2" not in content


def test_supabase_schema_synced_with_alembic():
    schema_path = REPO_ROOT / "supabase" / "schema.sql"
    content = schema_path.read_text(encoding="utf-8")

    assert "alembic" in content.lower()
    assert "password_reset_tokens" in content
    assert "token_hash" in content
    assert "ALTER TABLE public.password_reset_tokens ENABLE ROW LEVEL SECURITY;" in content

    # Verify meta JSONB column exists inside the ml_runs CREATE TABLE block
    ml_runs_start = content.index("CREATE TABLE IF NOT EXISTS public.ml_runs")
    ml_runs_end = content.index(");", ml_runs_start)
    ml_runs_block = content[ml_runs_start:ml_runs_end]
    assert "meta JSONB" in ml_runs_block


def test_requirements_uses_psycopg3_and_alembic():
    req_path = REPO_ROOT / "backend" / "requirements.txt"
    content = req_path.read_text(encoding="utf-8")

    assert "psycopg[binary]" in content
    assert "alembic" in content
    assert "psycopg2" not in content
