"""Phase 5 production readiness tests for InsightIQ AI backend."""

import re
from pathlib import Path

from fastapi.testclient import TestClient

from app.config import settings

BACKEND_DIR = Path(__file__).resolve().parent.parent


def _parse_render_env_vars(text: str) -> dict[str, dict[str, str]]:
    """Minimal parser for `envVars:` entries in backend/render.yaml (no PyYAML dep)."""
    entries: dict[str, dict[str, str]] = {}
    current_key: str | None = None
    in_env_vars = False
    for raw_line in text.splitlines():
        line = raw_line.strip()
        if not line or line.startswith("#"):
            continue
        if line == "envVars:":
            in_env_vars = True
            continue
        if not in_env_vars:
            continue
        if line.startswith("- key:"):
            current_key = line.split(":", 1)[1].strip()
            entries[current_key] = {}
        elif current_key and ":" in line:
            k, v = line.split(":", 1)
            entries[current_key][k.strip()] = v.strip().strip('"').strip("'")
    return entries


class TestDockerfileHardening:
    def test_dockerfile_copies_alembic_and_app(self):
        content = (BACKEND_DIR / "Dockerfile").read_text(encoding="utf-8")
        assert re.search(r"^FROM\s+python:3\.11-slim\b", content, re.MULTILINE)
        assert re.search(r"^COPY\b.*\balembic\.ini\b", content, re.MULTILINE)
        assert re.search(r"^COPY\b.*\balembic\s+", content, re.MULTILINE)
        assert re.search(r"^COPY\b.*\bapp\s+", content, re.MULTILINE)

    def test_dockerfile_non_root_user_and_healthcheck(self):
        content = (BACKEND_DIR / "Dockerfile").read_text(encoding="utf-8")
        user_matches = re.findall(r"^USER\s+(\S+)", content, re.MULTILINE)
        assert user_matches, "Dockerfile must specify a non-root USER."
        assert user_matches[-1].lower() not in {"root", "0"}

        assert re.search(r"^HEALTHCHECK\b", content, re.MULTILINE)
        assert "/api/health" in content
        assert "--proxy-headers" in content
        assert "${PORT:-8000}" in content
        assert "--no-cache-dir" in content
        assert "/var/lib/apt/lists/*" in content


class TestRenderBlueprint:
    def test_render_yaml_has_required_settings_and_no_hardcoded_secrets(self):
        render_path = BACKEND_DIR / "render.yaml"
        assert render_path.exists(), "backend/render.yaml is missing."
        content = render_path.read_text(encoding="utf-8")

        assert "healthCheckPath: /api/health" in content

        env_vars = _parse_render_env_vars(content)
        assert env_vars.get("APP_ENV", {}).get("value") == "production"
        assert env_vars.get("ALLOW_SQLITE_FALLBACK", {}).get("value") == "false"
        assert env_vars.get("ENABLE_HSTS", {}).get("value") == "true"

        secret_keys = [
            "DATABASE_URL",
            "JWT_SECRET",
            "FRONTEND_URL",
            "SMTP_HOST",
            "SMTP_PORT",
            "SMTP_USERNAME",
            "SMTP_PASSWORD",
            "SMTP_FROM_EMAIL",
            "CLOUDFLARE_ACCOUNT_ID",
            "CLOUDFLARE_API_TOKEN",
        ]
        for key in secret_keys:
            assert key in env_vars, f"Missing {key} in render.yaml"
            assert env_vars[key].get("sync") == "false", f"{key} must use sync: false"
            assert "value" not in env_vars[key], f"{key} must not have a hardcoded value"

        # Sanity check against common secret patterns
        assert "postgresql://" not in content
        assert "postgres://" not in content
        assert "sk-" not in content


class TestTrustedProxyHSTS:
    def test_hsts_ignored_when_x_forwarded_proto_from_untrusted_host(
        self, client: TestClient, monkeypatch
    ):
        monkeypatch.setattr(settings, "ENABLE_HSTS", True)
        monkeypatch.setattr(settings, "TRUSTED_PROXY_HOSTS", "")
        resp = client.get("/api/health", headers={"x-forwarded-proto": "https"})
        assert resp.status_code == 200
        h = {k.lower(): v for k, v in resp.headers.items()}
        assert "strict-transport-security" not in h

    def test_hsts_emitted_when_x_forwarded_proto_from_trusted_proxy(
        self, client: TestClient, monkeypatch
    ):
        monkeypatch.setattr(settings, "ENABLE_HSTS", True)
        monkeypatch.setattr(settings, "TRUSTED_PROXY_HOSTS", "testclient")
        resp = client.get("/api/health", headers={"x-forwarded-proto": "https"})
        assert resp.status_code == 200
        h = {k.lower(): v for k, v in resp.headers.items()}
        assert "strict-transport-security" in h
        assert "max-age=" in h["strict-transport-security"]

    def test_hsts_emitted_when_trusted_proxy_wildcard(
        self, client: TestClient, monkeypatch
    ):
        monkeypatch.setattr(settings, "ENABLE_HSTS", True)
        monkeypatch.setattr(settings, "TRUSTED_PROXY_HOSTS", "*")
        resp = client.get("/api/health", headers={"x-forwarded-proto": "https"})
        assert resp.status_code == 200
        h = {k.lower(): v for k, v in resp.headers.items()}
        assert "strict-transport-security" in h

    def test_hsts_emitted_on_direct_https_without_trusted_proxy(
        self, client: TestClient, monkeypatch
    ):
        monkeypatch.setattr(settings, "ENABLE_HSTS", True)
        monkeypatch.setattr(settings, "TRUSTED_PROXY_HOSTS", "")
        resp = client.get("https://testserver/api/health")
        assert resp.status_code == 200
        h = {k.lower(): v for k, v in resp.headers.items()}
        assert "strict-transport-security" in h
