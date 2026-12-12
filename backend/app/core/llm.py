"""
LLM and embedding provider abstraction — Phase 5 (P5-1 + P5-2).

get_llm()             → a LangChain BaseLLM / BaseChatModel
get_embedding_model() → a LangChain Embeddings

Provider is read from Settings.llm_provider.  Supported values:
  fake        (offline, deterministic — always works with no API key)
  openai      (requires langchain-openai + OPENAI_API_KEY)
  anthropic   (requires langchain-anthropic + ANTHROPIC_API_KEY)
  azure       (requires langchain-openai + AZURE_* env vars)
  bedrock     (requires langchain-aws + AWS credentials)
  vertex      (requires langchain-google-vertexai + GCP credentials)
  cohere      (requires langchain-cohere + COHERE_API_KEY)
  huggingface (requires langchain-huggingface + HF_TOKEN)

Real providers are imported lazily so the app boots (and tests run) without
the extra packages installed.
"""
from __future__ import annotations

import hashlib
import json
import math
import os
import re
from typing import Any, Iterator, List, Optional

from langchain_core.embeddings import Embeddings
from langchain_core.language_models import BaseLLM
from langchain_core.outputs import Generation, LLMResult

from .config import get_settings


# ---------------------------------------------------------------------------
# Fake LLM (P5-2)
# ---------------------------------------------------------------------------

_FAKE_RESPONSES: dict[str, str] = {
    # analyze_query
    "intent": json.dumps({
        "intent": "incident_investigation",
        "entities": ["Payments API"],
        "time_range": "last quarter",
        "needs_relationships": True,
        "needs_aggregation": False,
    }),
    # assess_complexity
    "complexity": json.dumps({"complexity": "complex"}),
    # decompose
    "decompose": json.dumps({
        "sub_questions": [
            {"id": "sq1", "text": "Which customers were impacted by the Payments API?", "strategy": "graph"},
            {"id": "sq2", "text": "What incidents occurred on the Payments API last quarter?", "strategy": "sql"},
            {"id": "sq3", "text": "Which teams own the Payments API service?", "strategy": "graph"},
            {"id": "sq4", "text": "What decisions were taken to prevent recurrence?", "strategy": "hybrid"},
        ]
    }),
    # route_retrieval
    "route": json.dumps({"strategy": "hybrid"}),
    # synthesize_answer
    "synthesize": (
        "Based on the evidence gathered, the Payments API experienced three significant incidents "
        "last quarter [1]. The affected customers included Acme Corp and TechCorp [2]. "
        "The Payments Team owns this service [3]. The post-incident review led to ADR-007 "
        "mandating circuit breakers on all external API calls [4]."
    ),
    # verify
    "verify": json.dumps({"verified": True, "issues": []}),
}


def _pick_fake_response(prompt: str) -> str:
    """Return a scripted fake response based on keywords in the prompt."""
    pl = prompt.lower()
    if "intent" in pl or "entities" in pl or "analyze" in pl:
        return _FAKE_RESPONSES["intent"]
    if "complexity" in pl or "simple" in pl or "moderate" in pl or "complex" in pl:
        return _FAKE_RESPONSES["complexity"]
    if "decompose" in pl or "sub_question" in pl or "sub-question" in pl:
        return _FAKE_RESPONSES["decompose"]
    if "route" in pl or "strategy" in pl or "retriev" in pl:
        return _FAKE_RESPONSES["route"]
    if "synthesize" in pl or "answer" in pl or "citation" in pl:
        return _FAKE_RESPONSES["synthesize"]
    if "verif" in pl or "claim" in pl or "evidence" in pl:
        return _FAKE_RESPONSES["verify"]
    # generic fallback
    return json.dumps({"result": "ok", "detail": "fake response"})


class FakeLLM(BaseLLM):
    """Deterministic offline LLM — no network, no API key required."""

    # Pydantic field — allows overriding responses in tests
    responses: dict = {}

    @property
    def _llm_type(self) -> str:
        return "fake"

    def _generate(
        self,
        prompts: List[str],
        stop: Optional[List[str]] = None,
        run_manager: Any = None,
        **kwargs: Any,
    ) -> LLMResult:
        generations = []
        for prompt in prompts:
            text = self.responses.get(prompt, _pick_fake_response(prompt))
            generations.append([Generation(text=text)])
        return LLMResult(generations=generations)

    def _stream(
        self,
        prompt: str,
        stop: Optional[List[str]] = None,
        run_manager: Any = None,
        **kwargs: Any,
    ) -> Iterator[str]:
        yield _pick_fake_response(prompt)


# ---------------------------------------------------------------------------
# Fake Embeddings (P5-2)
# ---------------------------------------------------------------------------

_EMBED_DIM = 1536  # match OpenAI ada-002 dimensions for drop-in compatibility


def _deterministic_vector(text: str, dim: int = _EMBED_DIM) -> list[float]:
    """
    Produce a consistent unit-length vector from the text.
    Uses SHA-256 to seed a reproducible sequence of floats.
    """
    seed = hashlib.sha256(text.encode()).digest()
    vals: list[float] = []
    i = 0
    while len(vals) < dim:
        block = hashlib.sha256(seed + i.to_bytes(4, "big")).digest()
        # each byte gives a float in [-1, 1]
        for b in block:
            vals.append((b - 128) / 128.0)
        i += 1
    vals = vals[:dim]
    # normalise to unit length
    magnitude = math.sqrt(sum(v * v for v in vals)) or 1.0
    return [v / magnitude for v in vals]


class FakeEmbeddings(Embeddings):
    """Deterministic offline embeddings — consistent across calls, no API key."""

    dim: int = _EMBED_DIM

    def embed_documents(self, texts: list[str]) -> list[list[float]]:
        return [_deterministic_vector(t, self.dim) for t in texts]

    def embed_query(self, text: str) -> list[float]:
        return _deterministic_vector(text, self.dim)


# ---------------------------------------------------------------------------
# Provider registry (P5-1)
# ---------------------------------------------------------------------------

def get_llm() -> BaseLLM:
    """
    Return the configured LLM.  Uses Settings.llm_provider.
    Real providers are imported lazily; a missing package raises ImportError
    with an install hint rather than a cryptic AttributeError.
    """
    provider = get_settings().llm_provider.lower()

    if provider == "fake":
        return FakeLLM()

    if provider == "openai":
        try:
            from langchain_openai import ChatOpenAI  # type: ignore[import]
        except ImportError:
            raise ImportError("Install langchain-openai: pip install langchain-openai") from None
        return ChatOpenAI(
            model=os.getenv("OPENAI_MODEL", "gpt-4o-mini"),
            api_key=os.environ["OPENAI_API_KEY"],
        )

    if provider == "anthropic":
        try:
            from langchain_anthropic import ChatAnthropic  # type: ignore[import]
        except ImportError:
            raise ImportError("Install langchain-anthropic: pip install langchain-anthropic") from None
        return ChatAnthropic(
            model=os.getenv("ANTHROPIC_MODEL", "claude-3-haiku-20240307"),
            api_key=os.environ["ANTHROPIC_API_KEY"],
        )

    if provider == "azure":
        try:
            from langchain_openai import AzureChatOpenAI  # type: ignore[import]
        except ImportError:
            raise ImportError("Install langchain-openai: pip install langchain-openai") from None
        return AzureChatOpenAI(
            azure_deployment=os.environ["AZURE_OPENAI_DEPLOYMENT"],
            azure_endpoint=os.environ["AZURE_OPENAI_ENDPOINT"],
            api_key=os.environ["AZURE_OPENAI_API_KEY"],
            api_version=os.getenv("AZURE_OPENAI_API_VERSION", "2024-02-01"),
        )

    if provider == "bedrock":
        try:
            from langchain_aws import ChatBedrock  # type: ignore[import]
        except ImportError:
            raise ImportError("Install langchain-aws: pip install langchain-aws") from None
        return ChatBedrock(
            model_id=os.getenv("BEDROCK_MODEL_ID", "anthropic.claude-3-haiku-20240307-v1:0"),
            region_name=os.getenv("AWS_DEFAULT_REGION", "us-east-1"),
        )

    if provider == "vertex":
        try:
            from langchain_google_vertexai import ChatVertexAI  # type: ignore[import]
        except ImportError:
            raise ImportError(
                "Install langchain-google-vertexai: pip install langchain-google-vertexai"
            ) from None
        return ChatVertexAI(
            model_name=os.getenv("VERTEX_MODEL", "gemini-1.5-flash"),
            project=os.environ["GCP_PROJECT_ID"],
        )

    if provider == "cohere":
        try:
            from langchain_cohere import ChatCohere  # type: ignore[import]
        except ImportError:
            raise ImportError("Install langchain-cohere: pip install langchain-cohere") from None
        return ChatCohere(
            model=os.getenv("COHERE_MODEL", "command-r"),
            cohere_api_key=os.environ["COHERE_API_KEY"],
        )

    if provider == "huggingface":
        try:
            from langchain_huggingface import HuggingFaceEndpoint  # type: ignore[import]
        except ImportError:
            raise ImportError(
                "Install langchain-huggingface: pip install langchain-huggingface"
            ) from None
        return HuggingFaceEndpoint(
            repo_id=os.getenv("HF_REPO_ID", "mistralai/Mistral-7B-Instruct-v0.2"),
            huggingfacehub_api_token=os.environ["HF_TOKEN"],
        )

    raise ValueError(
        f"Unknown LLM provider: '{provider}'. "
        "Supported: fake, openai, anthropic, azure, bedrock, vertex, cohere, huggingface"
    )


def get_embedding_model() -> Embeddings:
    """
    Return the configured embedding model.  Uses Settings.llm_provider as the
    provider key (embeddings always come from the same ecosystem as the LLM).
    """
    provider = get_settings().llm_provider.lower()

    if provider == "fake":
        return FakeEmbeddings()

    if provider in ("openai", "azure"):
        try:
            from langchain_openai import OpenAIEmbeddings  # type: ignore[import]
        except ImportError:
            raise ImportError("Install langchain-openai: pip install langchain-openai") from None
        if provider == "azure":
            return OpenAIEmbeddings(
                model=os.getenv("AZURE_EMBED_DEPLOYMENT", "text-embedding-ada-002"),
                azure_endpoint=os.environ["AZURE_OPENAI_ENDPOINT"],
                api_key=os.environ["AZURE_OPENAI_API_KEY"],
                api_version=os.getenv("AZURE_OPENAI_API_VERSION", "2024-02-01"),
            )
        return OpenAIEmbeddings(
            model=os.getenv("OPENAI_EMBED_MODEL", "text-embedding-3-small"),
            api_key=os.environ["OPENAI_API_KEY"],
        )

    if provider == "anthropic":
        # Anthropic does not offer a standalone embedding API; fall back to fake
        return FakeEmbeddings()

    if provider == "bedrock":
        try:
            from langchain_aws import BedrockEmbeddings  # type: ignore[import]
        except ImportError:
            raise ImportError("Install langchain-aws: pip install langchain-aws") from None
        return BedrockEmbeddings(
            model_id=os.getenv("BEDROCK_EMBED_MODEL", "amazon.titan-embed-text-v1"),
            region_name=os.getenv("AWS_DEFAULT_REGION", "us-east-1"),
        )

    if provider == "vertex":
        try:
            from langchain_google_vertexai import VertexAIEmbeddings  # type: ignore[import]
        except ImportError:
            raise ImportError(
                "Install langchain-google-vertexai: pip install langchain-google-vertexai"
            ) from None
        return VertexAIEmbeddings(
            model_name=os.getenv("VERTEX_EMBED_MODEL", "text-embedding-004"),
            project=os.environ["GCP_PROJECT_ID"],
        )

    if provider == "cohere":
        try:
            from langchain_cohere import CohereEmbeddings  # type: ignore[import]
        except ImportError:
            raise ImportError("Install langchain-cohere: pip install langchain-cohere") from None
        return CohereEmbeddings(
            model=os.getenv("COHERE_EMBED_MODEL", "embed-english-v3.0"),
            cohere_api_key=os.environ["COHERE_API_KEY"],
        )

    if provider == "huggingface":
        try:
            from langchain_huggingface import HuggingFaceEmbeddings  # type: ignore[import]
        except ImportError:
            raise ImportError(
                "Install langchain-huggingface: pip install langchain-huggingface"
            ) from None
        return HuggingFaceEmbeddings(
            model_name=os.getenv("HF_EMBED_MODEL", "sentence-transformers/all-MiniLM-L6-v2"),
        )

    raise ValueError(
        f"Unknown provider for embeddings: '{provider}'. "
        "Supported: fake, openai, anthropic, azure, bedrock, vertex, cohere, huggingface"
    )
