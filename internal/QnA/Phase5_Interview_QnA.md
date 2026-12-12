# Phase 5 — Interview Q&A

> All possible interview questions arising from Phase 5 (LLM and Schema Foundation), with model
> answers. Questions are grouped by topic and difficulty. Use these to prepare for technical, design,
> and behavioural rounds.

---

## Section 1 · LLM Provider Abstraction

---

**Q1. Why did you create `get_llm()` and `get_embedding_model()` functions instead of importing
LangChain's OpenAI class directly where you need it?**

**A.** Direct imports scatter the provider choice across the codebase. If you later decide to
switch from OpenAI to Anthropic, you have to find and change every import.

By centralising provider selection in `get_llm()`, the rest of the system is **provider-agnostic**:
it asks for a language model, not an OpenAI model. The concrete provider is determined once, in one
place, by reading `Settings.llm_provider`. Switching providers is a single config change.

This is an application of the **Dependency Inversion Principle** (the D in SOLID): high-level
modules (workflow nodes) should depend on abstractions (BaseLLM), not concrete implementations
(ChatOpenAI).

---

**Q2. What design pattern is `get_llm()` using?**

**A.** It is a **Factory Function** combined with the **Strategy Pattern**.

- **Factory function:** `get_llm()` creates and returns an object whose concrete type the caller
  does not need to know.
- **Strategy pattern:** the behaviour (which provider to use) is selected at runtime via
  configuration rather than compile-time code.

Together they mean: "tell me *what* you want (an LLM), not *which one*, and I will give you the
right one for the current environment."

---

**Q3. You support 8 LLM providers. How do you avoid making the app require all 8 provider
packages to be installed?**

**A.** Through **lazy imports**. The packages for real providers (`langchain-openai`,
`langchain-anthropic`, etc.) are only imported inside the relevant `if provider == "..."` branch.

```python
if provider == "openai":
    try:
        from langchain_openai import ChatOpenAI
    except ImportError:
        raise ImportError("Install langchain-openai: pip install langchain-openai") from None
```

If only `fake` is configured (the default), none of the provider packages are ever imported.
The application starts with just the base `langchain-core` package. This keeps the default
installation lightweight and means tests run with no extra dependencies.

---

**Q4. If the `anthropic` provider is configured but `langchain-anthropic` is not installed,
what happens?**

**A.** `get_llm()` raises an `ImportError` with an actionable message:

```
ImportError: Install langchain-anthropic: pip install langchain-anthropic
```

This is intentional. A silent fallback to the fake provider would hide a misconfiguration. An
explicit error tells the developer or operator exactly what to do, without exposing a confusing
traceback from inside LangChain.

---

**Q5. How does `get_embedding_model()` handle providers that do not offer an embedding API —
like Anthropic?**

**A.** Anthropic does not publish a standalone embedding endpoint, so for `llm_provider=anthropic`,
`get_embedding_model()` returns `FakeEmbeddings()`. This is a documented, deliberate graceful
degradation: the system works, but vector search quality depends on deterministic hash-based
vectors rather than semantic vectors. The right fix in production is to pair Anthropic (for the
LLM) with a dedicated embedding provider like OpenAI's `text-embedding-3-small`.

---

## Section 2 · Offline Testing and Fake Providers

---

**Q6. Why does a production AI platform need a fake AI provider at all?**

**A.** Three reasons:

1. **Automated tests (CI/CD).** GitHub Actions runners have no API keys. Tests must pass in a
   clean environment with no network access.

2. **Local development.** Developers should be able to run the full platform on a laptop without
   paying per-API-call fees or needing an internet connection.

3. **Determinism.** Real AI models are non-deterministic — the same question can produce different
   answers on different runs. Fake responses are deterministic, so tests are reproducible.

The fake provider is not a shortcut — it is a **first-class feature** that makes the whole
offline-first architecture possible.

---

**Q7. How does `FakeLLM` decide what to respond?**

**A.** `_pick_fake_response(prompt)` looks for keywords in the prompt text (lowercased):

| Keyword in prompt | Response |
|-------------------|----------|
| "intent", "analyze", "entities" | JSON with intent, entities, time_range |
| "complexity" | JSON with `{"complexity": "complex"}` |
| "decompose", "sub_question" | JSON with 4 scripted sub-questions |
| "route", "strategy" | JSON with `{"strategy": "hybrid"}` |
| "synthesize", "answer" | A cited answer paragraph |
| "verify", "claim" | JSON with `{"verified": true}` |
| Anything else | Generic `{"result": "ok"}` fallback |

This matches the prompts that the 13 workflow nodes will send. The fake responses are scripted to
produce the canonical question's expected output — 4 sub-questions, 3 retrieval strategies, etc.

---

**Q8. How are the fake embedding vectors generated, and why use SHA-256?**

**A.** Each text is hashed with SHA-256, then the hash is extended to 1,536 dimensions by
iteratively re-hashing with an incrementing counter. The resulting bytes are converted to floats
in `[-1, 1]` and then normalised to unit length.

SHA-256 was chosen because:
- **Standard library.** No ML package required.
- **Deterministic.** Same text → same hash → same vector, forever.
- **Uniform distribution.** SHA-256 produces uniformly distributed bytes, so the resulting
  vectors spread out in the embedding space rather than clustering near zero.
- **Cheap.** A SHA-256 hash is orders of magnitude faster than a real embedding call.

The normalisation step ensures `‖v‖ = 1.0`, which is the assumption cosine similarity makes.
Without it, dot-product similarity would give misleading results.

---

**Q9. Can a test override the fake responses to test a specific scenario?**

**A.** Yes. `FakeLLM` accepts a `responses` dictionary:

```python
llm = FakeLLM(responses={"What is my policy?": '{"complexity": "simple"}'})
result = llm.invoke("What is my policy?")
# result == '{"complexity": "simple"}'
```

Exact-match overrides take priority over keyword matching. This lets tests for edge cases (e.g.,
"what if the LLM returns simple instead of complex?") inject controlled responses without
monkeypatching the entire LLM module.

---

## Section 3 · Evidence Schema

---

**Q10. Why does every retriever return the same `Evidence` model instead of a custom type
per retriever?**

**A.** Because the downstream layers — the citation system, the verification node, and the
answer synthesis node — need to treat all evidence uniformly:

- The citation node assigns `[1]`, `[2]`, `[3]` to items without caring whether they came
  from a PDF, a SQL row, or a graph traversal.
- The verification node checks whether a claim is "supported by evidence" — the check is the
  same regardless of source type.

If each retriever returned a different type, the downstream nodes would need type-specific branches
for every retriever. Adding a new retriever (e.g., a Confluence search) would require changing
every downstream node. With the uniform `Evidence` model, adding a new retriever changes only the
retriever — the downstream nodes are untouched.

This is the **Open/Closed Principle**: open for extension (new retrievers), closed for modification
(downstream nodes).

---

**Q11. What is the `locator` field on `Evidence`, and why is it important?**

**A.** `locator` is a string that points back to the original source:
- For a document: a file path (e.g., `sample_data/documents/payments-postmortem.md`)
- For SQL: the query that produced the result
- For a graph traversal: the Cypher path (e.g., `(Service:svc-payments)-[:OWNED_BY]->(Team)`)

It matters for two reasons:
1. **Auditability.** An analyst can click on a citation and see exactly where it came from.
2. **Re-fetching.** If the evidence needs to be re-verified, the system can re-execute the
   locator to get a fresh copy.

Without `locator`, citations would be black boxes — the user would have to trust the AI without
any way to verify.

---

**Q12. Why is the `score` field capped at `[0.0, 1.0]`?**

**A.** For consistency. Different retrieval methods produce different raw scores:
- Vector search produces cosine similarity: naturally in `[-1, 1]`, typically `[0, 1]`
- BM25 (keyword search) produces an unbounded positive float
- SQL query results have no natural score — they are assigned `1.0` (fully relevant by definition)
- Graph traversals have no distance score — also `1.0` by default

Normalising to `[0, 1]` before returning `Evidence` means the collect-and-rerank step can compare
scores across retrieval types without worrying about scale differences. Pydantic enforces the range
at the boundary (`ge=0.0, le=1.0`), so out-of-range scores are caught immediately at the retriever,
not silently corrupted downstream.

---

**Q13. Why does `Evidence` use Pydantic `BaseModel` while `ResearchState` uses `TypedDict`?**

**A.** Different lifecycle and validation requirements.

`Evidence` is a **data transfer object** that is:
- Validated on creation (at the retriever boundary)
- Serialised to JSON for the API response and for storage in `workflow_events`
- Compared for deduplication
- Pydantic's `.model_dump()` and schema generation are valuable here

`ResearchState` is a **workflow state container** that is:
- Mutated in-place as it flows through 13 nodes
- Read by LangGraph's checkpointer (which expects a plain dict)
- Never leaves the server as a whole structure
- Never validated externally — it is an internal agreement between workflow nodes

LangGraph's `StateGraph` specifically requires a `TypedDict` for its state annotation.
Using `BaseModel` would require wrapping and unwrapping at every node transition, adding overhead
and complexity with no benefit.

---

## Section 4 · System Design

---

**Q14. What is an embedding, and why does the research platform need them?**

**A.** An embedding is a list of numbers (a vector) that represents the **meaning** of a piece of
text. Text with similar meanings has similar vectors — the numbers are close together in a
high-dimensional space.

The research platform uses embeddings in Phase 6 (RAG) for **semantic search**: finding documents
that are relevant to a question even when they do not share any exact words. For example:

```
Question: "What caused the payment failure?"
Relevant doc: "The latency spike in the Payments API triggered cascading timeouts."
```

These share no keywords, but their embeddings are close — both are about payment problems.
Traditional keyword search would miss this document; embedding-based search finds it.

---

**Q15. What is the difference between an LLM and an embedding model?**

**A.**

| | LLM (Language Model) | Embedding Model |
|---|---|---|
| Input | A prompt (text) | A piece of text |
| Output | Generated text | A vector of numbers |
| Purpose | Understand, reason, write | Measure semantic similarity |
| When called | At each workflow node | At document ingest and query time |
| Cost | High (per token) | Lower (per batch) |

In this platform, the LLM is the "brain" that reasons about questions and writes answers. The
embedding model is the "search index" that finds relevant content without reading every document.

---

**Q16. The platform supports 8 LLM providers. How do you ensure they all behave the same way
from the workflow's perspective?**

**A.** Through LangChain's unified interface. All 8 providers implement `BaseLLM` or
`BaseChatModel`, which defines the same `invoke(prompt)` method. The workflow nodes call
`llm.invoke(prompt)` without knowing or caring which underlying provider responds.

LangChain acts as an **adapter layer**: it translates the standard `invoke()` call into each
provider's specific API (OpenAI's `POST /v1/chat/completions`, Anthropic's `POST /v1/messages`,
etc.). We get provider portability without writing adapter code.

---

**Q17. How does Phase 5 relate to the "offline-first" invariant stated in CLAUDE.md?**

**A.** Phase 5 is what *makes* offline-first possible for the AI layer.

The invariant requires that `make test` and `make demo` run with no API key. Without Phase 5, any
call to an LLM would fail in a test environment. The `FakeLLM` and `FakeEmbeddings` classes provide
deterministic, in-process stand-ins that make the entire research pipeline testable without any
external service.

The design enforces this through the `Settings.llm_provider` default of `"fake"`. Unless explicitly
overridden in `.env`, the system never attempts an external AI connection.

---

## Section 5 · Behavioural and Process

---

**Q18. This phase is marked as runnable in parallel with Phases 2, 3, and 4. How did you
coordinate to avoid conflicts?**

**A.** Phase 5 touches only two new files (`llm.py` and `common.py`) and adds no routes, no
middleware, and no database models. It has no imports from other phases and other phases have no
imports from it (until Phase 6 starts using `get_embedding_model()`).

The only shared resource is `config.py`. Phase 5 adds `llm_provider` to `Settings`, which is a
purely additive change — it adds a field, it does not rename or remove anything. Phase 1 already
established `Settings`, so there is no ownership conflict.

This is by design. The TASKS.md dependency graph deliberately keeps Phase 5 self-contained so it
can be built by a separate developer (or in a separate git branch) without coordination overhead.

---

**Q19. Why are the scripted fake responses in `_FAKE_RESPONSES` a module-level constant rather
than hardcoded inside `_pick_fake_response()`?**

**A.** For readability and testability. Having the responses in a named dictionary means:
- A developer can read all canned responses in one place without parsing if-else branches
- Tests can import and inspect `_FAKE_RESPONSES` to validate the scripted content
- Future maintainers can update the scripts without understanding the dispatch logic

It also makes it easy to override responses in tests via the `FakeLLM(responses={...})` parameter,
which merges with or overrides the module-level defaults.

---

**Q20. What would you change about Phase 5 if you were scaling this to a team of 20 engineers?**

**A.** Three things:

1. **Provider registration via plugin.** Instead of a long `if/elif` chain in `get_llm()`, define
   a provider registry (a dictionary of `{name: factory_function}`) that teams can extend without
   modifying the core module. This avoids merge conflicts when two teams add providers simultaneously.

2. **Connection pooling and retry logic.** Real providers have rate limits and transient failures.
   I would add a thin retry wrapper (`tenacity`) with exponential backoff around `get_llm()` calls.

3. **Observability on embedding calls.** Embedding latency adds up during bulk ingest. I would add
   span tracing (`tracer.span("embed_documents")`) around `embed_documents()` calls so the ops
   team can see embedding throughput on the dashboard.

The core design (factory function, offline-first, uniform Evidence shape) would stay as-is — these
are good decisions at any scale.
