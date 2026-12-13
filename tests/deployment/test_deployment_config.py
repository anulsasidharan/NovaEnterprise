"""Deployment configuration tests: compose file, Dockerfile hygiene, env example completeness."""

from __future__ import annotations

import re
from pathlib import Path

import yaml

from app.core.config import Settings

ROOT = Path(__file__).resolve().parents[2]


def test_docker_compose_parses_and_has_services():
    compose = yaml.safe_load((ROOT / "docker-compose.yml").read_text(encoding="utf-8"))
    services = compose["services"]
    assert {"frontend", "backend", "redis", "qdrant", "neo4j"} <= set(services)
    assert services["backend"]["build"]["dockerfile"] == "backend/Dockerfile"
    assert services["backend"]["environment"]["GRAPH_STORE"] == "neo4j"
    for name in ("backend", "redis", "qdrant", "neo4j"):
        assert "healthcheck" in services[name], name
        assert services[name].get("restart") == "unless-stopped", name


def test_backend_dockerfile_hygiene():
    text = (ROOT / "backend" / "Dockerfile").read_text(encoding="utf-8")
    assert text.count("FROM ") >= 2, "multi-stage build expected"
    assert "HEALTHCHECK" in text
    assert re.search(r"^USER\s+\w+", text, re.M), "non-root user expected"
    assert "PYTHONPATH=/app:/app/backend" in text
    assert ".env" in (ROOT / ".dockerignore").read_text(encoding="utf-8")


def test_env_example_covers_every_setting():
    example = (ROOT / ".env.example").read_text(encoding="utf-8")
    keys = {line.split("=", 1)[0].strip().lstrip("#").strip() for line in example.splitlines() if "=" in line}
    missing = [name.upper() for name in Settings.model_fields if name.upper() not in keys]
    assert not missing, f".env.example is missing: {missing}"
    assert not re.search(r"(sk-[A-Za-z0-9]{20,}|AKIA[0-9A-Z]{16})", example), "real-looking secret in .env.example"


def test_no_env_file_committed():
    if not (ROOT / ".env").exists():
        return
    # Standalone repo: <project>/.gitignore. Inside the course monorepo: the parent's .gitignore.
    ignore_files = [p for p in (ROOT / ".gitignore", ROOT.parent / ".gitignore") if p.exists()]
    assert any(
        ".env" in p.read_text(encoding="utf-8").splitlines() for p in ignore_files
    ), ".env exists but no .gitignore excludes it"


def test_database_sql_files_exist():
    for name in ("schema.sql", "seed.sql", "rls_policies.sql"):
        assert (ROOT / "database" / name).exists(), name
    assert "enable row level security" in (ROOT / "database" / "rls_policies.sql").read_text(encoding="utf-8")
