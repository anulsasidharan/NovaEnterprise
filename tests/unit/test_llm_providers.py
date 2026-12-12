"""
Phase 5 (P5-1 + P5-2) — LLM provider and embedding model tests.

All tests use LLM_PROVIDER=fake and require no network access, Docker, or API key.
"""
import math
import os

import pytest

os.environ.setdefault("LLM_PROVIDER", "fake")


from backend.app.core.llm import (
    FakeEmbeddings,
    FakeLLM,
    _deterministic_vector,
    _pick_fake_response,
    get_embedding_model,
    get_llm,
)


# ---------------------------------------------------------------------------
# FakeLLM
# ---------------------------------------------------------------------------

class TestFakeLLM:
    def test_llm_type(self):
        assert FakeLLM()._llm_type == "fake"

    def test_generates_text(self):
        llm = FakeLLM()
        result = llm.invoke("What is the intent of this question?")
        assert isinstance(result, str)
        assert len(result) > 0

    def test_analyze_prompt_returns_json(self):
        llm = FakeLLM()
        result = llm.invoke("Analyze the intent and entities in this query.")
        import json
        parsed = json.loads(result)
        assert "intent" in parsed

    def test_complexity_prompt_returns_json(self):
        llm = FakeLLM()
        result = llm.invoke("Assess the complexity: simple, moderate, or complex?")
        import json
        parsed = json.loads(result)
        assert "complexity" in parsed
        assert parsed["complexity"] in ("simple", "moderate", "complex")

    def test_decompose_prompt_returns_sub_questions(self):
        llm = FakeLLM()
        result = llm.invoke("Decompose this question into sub_questions.")
        import json
        parsed = json.loads(result)
        assert "sub_questions" in parsed
        assert len(parsed["sub_questions"]) >= 1

    def test_synthesize_prompt_returns_answer_with_citations(self):
        llm = FakeLLM()
        result = llm.invoke("Synthesize an answer with citation markers.")
        assert "[" in result and "]" in result

    def test_custom_response_override(self):
        llm = FakeLLM(responses={"hello": "world"})
        result = llm.invoke("hello")
        assert result == "world"

    def test_unknown_prompt_returns_fallback(self):
        import json
        response = _pick_fake_response("some completely unrelated prompt text xyz")
        parsed = json.loads(response)
        assert "result" in parsed


# ---------------------------------------------------------------------------
# FakeEmbeddings
# ---------------------------------------------------------------------------

class TestFakeEmbeddings:
    def test_embed_query_returns_correct_dim(self):
        emb = FakeEmbeddings()
        vec = emb.embed_query("test sentence")
        assert len(vec) == 1536

    def test_embed_query_is_unit_length(self):
        emb = FakeEmbeddings()
        vec = emb.embed_query("test sentence")
        magnitude = math.sqrt(sum(v * v for v in vec))
        assert abs(magnitude - 1.0) < 1e-6

    def test_embed_query_deterministic(self):
        emb = FakeEmbeddings()
        v1 = emb.embed_query("Payments API")
        v2 = emb.embed_query("Payments API")
        assert v1 == v2

    def test_different_texts_differ(self):
        emb = FakeEmbeddings()
        v1 = emb.embed_query("Payments API")
        v2 = emb.embed_query("Identity Service")
        assert v1 != v2

    def test_embed_documents(self):
        emb = FakeEmbeddings()
        texts = ["doc one", "doc two", "doc three"]
        vecs = emb.embed_documents(texts)
        assert len(vecs) == 3
        for vec in vecs:
            assert len(vec) == 1536

    def test_deterministic_vector_custom_dim(self):
        vec = _deterministic_vector("hello", dim=128)
        assert len(vec) == 128
        magnitude = math.sqrt(sum(v * v for v in vec))
        assert abs(magnitude - 1.0) < 1e-6


# ---------------------------------------------------------------------------
# get_llm / get_embedding_model factory
# ---------------------------------------------------------------------------

class TestProviderFactory:
    def test_get_llm_fake(self, monkeypatch):
        monkeypatch.setenv("LLM_PROVIDER", "fake")
        # Reset the lru_cache so the env var is re-read
        from backend.app.core import config
        config.get_settings.cache_clear()
        llm = get_llm()
        assert isinstance(llm, FakeLLM)
        config.get_settings.cache_clear()

    def test_get_embedding_model_fake(self, monkeypatch):
        monkeypatch.setenv("LLM_PROVIDER", "fake")
        from backend.app.core import config
        config.get_settings.cache_clear()
        emb = get_embedding_model()
        assert isinstance(emb, FakeEmbeddings)
        config.get_settings.cache_clear()

    def test_unknown_provider_raises(self, monkeypatch):
        monkeypatch.setenv("LLM_PROVIDER", "not-a-provider")
        from backend.app.core import config
        config.get_settings.cache_clear()
        with pytest.raises(ValueError, match="Unknown LLM provider"):
            get_llm()
        config.get_settings.cache_clear()

    def test_unknown_provider_embed_raises(self, monkeypatch):
        monkeypatch.setenv("LLM_PROVIDER", "not-a-provider")
        from backend.app.core import config
        config.get_settings.cache_clear()
        with pytest.raises(ValueError, match="Unknown provider"):
            get_embedding_model()
        config.get_settings.cache_clear()

    def test_missing_package_raises_import_error(self, monkeypatch):
        monkeypatch.setenv("LLM_PROVIDER", "openai")
        from backend.app.core import config
        config.get_settings.cache_clear()
        import sys
        # Simulate missing package by hiding it if present
        saved = sys.modules.pop("langchain_openai", None)
        try:
            with pytest.raises((ImportError, KeyError)):
                get_llm()
        finally:
            if saved is not None:
                sys.modules["langchain_openai"] = saved
            config.get_settings.cache_clear()
