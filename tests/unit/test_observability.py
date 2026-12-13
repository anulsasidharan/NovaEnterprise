"""configure_langsmith(): which env vars the LangSmith SDK ends up seeing. Nothing is sent."""

from __future__ import annotations

import os

import pytest
from langsmith import utils as ls_utils
from langsmith.address import resolve_destination

from app.core import observability
from app.core.config import settings

_VARS = (
    "LANGSMITH_TRACING",
    "LANGSMITH_TRACING_V2",
    "LANGSMITH_API_KEY",
    "LANGSMITH_ENDPOINT",
    "LANGSMITH_PROJECT",
    "LANGSMITH_SESSION",
    "LANGSMITH_AGENT_ID",
    "LANGSMITH_AGENT_ENVIRONMENT",
    "LANGCHAIN_TRACING_V2",
    "LANGCHAIN_API_KEY",
    "LANGCHAIN_ENDPOINT",
    "LANGCHAIN_PROJECT",
    "LANGCHAIN_SESSION",
)


@pytest.fixture
def ls_env(monkeypatch):
    """Isolate the process env and the tracing settings; restore both afterwards."""
    for name in _VARS:
        # setenv first: delenv on an absent var is not recorded, so configure_langsmith()'s writes
        # would leak into later tests. setenv records the original (possibly unset) value.
        monkeypatch.setenv(name, "placeholder")
        monkeypatch.delenv(name)
    for field, value in {
        "langsmith_tracing": True,
        "langsmith_api_key": "lsv2_test_not_a_real_key",
        "langsmith_endpoint": "https://api.smith.langchain.com",
        "langsmith_project": "",
        "langsmith_agent_id": "nova",
        "langsmith_agent_environment": "local",
        "langchain_tracing_v2": False,
        "langchain_api_key": "",
        "langchain_project": "novaenterprise-intelligence",
    }.items():
        monkeypatch.setattr(settings, field, value)
    yield monkeypatch
    ls_utils.get_env_var.cache_clear()
    ls_utils.get_tracer_project.cache_clear()


def test_agent_address_mode_routes_to_nova_local(ls_env):
    ls_env.setenv("LANGCHAIN_PROJECT", "stale-shell-project")  # would make the SDK drop every run

    assert observability.configure_langsmith() is True
    assert os.environ["LANGSMITH_TRACING"] == "true"
    assert os.environ["LANGSMITH_ENDPOINT"] == "https://api.smith.langchain.com"
    assert os.environ["LANGSMITH_AGENT_ID"] == "nova"
    assert os.environ["LANGSMITH_AGENT_ENVIRONMENT"] == "local"
    assert "LANGCHAIN_PROJECT" not in os.environ and "LANGSMITH_PROJECT" not in os.environ
    assert ls_utils.tracing_is_enabled() is True
    project, address = resolve_destination()
    assert project is None
    assert address == {"kind": "AGENT", "id": "nova", "environment": "LOCAL"}
    assert observability.tracing_destination() == "agent nova/local"


def test_project_mode_when_no_agent_address(ls_env):
    ls_env.setattr(settings, "langsmith_agent_id", "")
    ls_env.setattr(settings, "langsmith_agent_environment", "")

    assert observability.configure_langsmith() is True
    assert os.environ["LANGSMITH_PROJECT"] == "novaenterprise-intelligence"
    assert "LANGSMITH_AGENT_ID" not in os.environ
    assert resolve_destination() == ("novaenterprise-intelligence", None)


def test_legacy_langchain_names_still_enable_tracing(ls_env):
    ls_env.setattr(settings, "langsmith_tracing", False)
    ls_env.setattr(settings, "langsmith_api_key", "")
    ls_env.setattr(settings, "langchain_tracing_v2", True)
    ls_env.setattr(settings, "langchain_api_key", "lsv2_legacy_not_a_real_key")
    ls_env.setenv("LANGCHAIN_TRACING_V2", "false")  # checked before LANGSMITH_TRACING by the SDK

    assert observability.configure_langsmith() is True
    assert os.environ["LANGSMITH_API_KEY"] == "lsv2_legacy_not_a_real_key"
    assert "LANGCHAIN_TRACING_V2" not in os.environ
    assert ls_utils.tracing_is_enabled() is True


def test_disabled_without_api_key(ls_env):
    ls_env.setattr(settings, "langsmith_api_key", "")

    assert observability.configure_langsmith() is False
    assert "LANGSMITH_TRACING" not in os.environ


def test_invalid_agent_id_disables_tracing(ls_env):
    ls_env.setattr(settings, "langsmith_agent_id", "Nova Agent")

    assert observability.configure_langsmith() is False
    assert "LANGSMITH_TRACING" not in os.environ
