# Phase 5 — LLM and Schema Foundation: Plain-English Explanation

> **Audience:** Interview boards and recruiters with no technical background.
> **Goal:** Explain what was built in Phase 5 and *why* it matters, as if explaining to a smart
> friend who has never coded.

---

## Where We Left Off

By the end of Phase 4, our research platform had:
- **A building with walls, electricity, and filing cabinets** (Phases 1–2 — config, logging, database, seed data).
- **A front door with a keycard reader** (Phase 3 — login, roles, rate limiting).
- **Windows and a catalogue** (Phase 4 — browse routes, research session polling contract).

You could log in, look up incidents and customers, and start a research question that immediately said
"I accepted it." But the system could not *actually think*. There was no brain. No way to understand
language. No common vocabulary for passing evidence between the parts that do the work.

**Phase 5 is about adding the brain and agreeing on the vocabulary.** It answers two questions:

1. **Brain:** "How does the system talk to AI models like GPT, Claude, or Gemini — and how does
   it work offline when no AI is available?"
2. **Vocabulary:** "What is a piece of evidence, and how does the whole research pipeline pass
   information between its stages?"

---

## The Three Sub-Tasks

| Task | Simple Explanation |
|------|--------------------|
| P5-1 · LLM Provider Abstraction | Build a universal remote control that can operate 8 different AI models without changing the TV channels |
| P5-2 · Fake LLM and Fake Embeddings | Build a stunt double for the AI model — one that always behaves perfectly in tests with no network needed |
| P5-3 · Evidence Schema and ResearchState | Agree on what a "piece of evidence" looks like and what information the research pipeline carries at each step |

---

## Task by Task

### P5-1 — LLM Provider Abstraction (the Universal Remote Control)

#### The Problem It Solves

Imagine you are building a smart home where any manufacturer's light bulb should work with your app.
You do not want to rewrite your app every time you switch from IKEA bulbs to Philips ones. You want
one standard socket and many interchangeable bulbs.

That is exactly the problem this task solves. The research platform needs an AI "brain" to:
- Understand questions written in plain English
- Classify their complexity
- Break them into smaller parts
- Synthesise a final answer with citations

There are **8 different AI providers** the platform can use:

| Provider | Real-world AI service |
|----------|-----------------------|
| `fake` | No AI at all — a scripted stand-in for tests |
| `openai` | OpenAI GPT models (ChatGPT's engine) |
| `anthropic` | Anthropic Claude |
| `azure` | OpenAI models hosted on Microsoft Azure |
| `bedrock` | AI models on Amazon Web Services |
| `vertex` | Google Gemini on Google Cloud |
| `cohere` | Cohere's Command models |
| `huggingface` | Open-source models from Hugging Face |

#### How It Works

The file `backend/app/core/llm.py` defines two functions:

```
get_llm()             → returns the configured AI language model
get_embedding_model() → returns the configured embedding model
```

The choice of provider is set in one place: a single environment variable called `LLM_PROVIDER`.
To switch from OpenAI to Anthropic, you change one line in a config file and restart the server.
No code changes needed anywhere else.

This design pattern has a name: **Strategy Pattern**. The strategy (which AI to use) is separated
from the behaviour (what the AI is asked to do). It is one of the classic software design patterns.

> **Interview point:** "We used the Strategy Pattern to decouple the AI provider from the business
> logic. The rest of the system calls `get_llm()` and does not care whether it gets GPT-4o or Claude
> 3 — the interface is the same."

#### Lazy Loading — Keeping the App Lightweight

Installing packages for all 8 providers at once would bloat the application significantly.
Most deployments only ever use one provider. So the real provider packages are loaded **lazily** —
only when needed. If a package is missing, the app shows a helpful error:

```
ImportError: Install langchain-openai: pip install langchain-openai
```

rather than a cryptic crash on startup.

---

### P5-2 — Fake LLM and Fake Embeddings (the Stunt Double)

#### Why Does a "Fake AI" Exist?

There are three situations where you need an AI that works without a real API key:
1. **Running tests automatically** (CI/CD pipelines have no API keys)
2. **Running the demo** on a developer's laptop with no internet
3. **Local development** without paying per-request API fees

The `FakeLLM` is a scripted actor that returns pre-written responses based on what kind of question
it is asked. If the prompt contains the word "intent", it returns a JSON blob with an intent field.
If it contains "complexity", it returns `{"complexity": "complex"}`. It is deterministic — the same
input always produces the same output.

#### Embeddings: The Numerical Language of Meaning

An **embedding** is a list of numbers (called a **vector**) that represents the meaning of a piece
of text. Text that means similar things gets similar numbers, so the system can find related
documents without matching exact words.

```
"The Payments API was down"  → [0.12, -0.34, 0.87, ...]  (1,536 numbers)
"Payments service outage"    → [0.11, -0.33, 0.85, ...]  (very similar!)
"The weather is nice today"  → [-0.72, 0.44, -0.21, ...]  (very different)
```

The `FakeEmbeddings` class produces consistent vectors using a mathematical hash function (SHA-256):
the same text always gets the same vector, every time, forever, with no AI needed. This means the
vector search system works identically in tests as in production — just without the semantic meaning
of real embeddings.

> **Interview point:** "We used SHA-256-seeded deterministic vectors for offline testing. The vectors
> are consistent (same input → same output) and unit-normalised (magnitude of 1.0) so cosine
> similarity comparisons behave the same as with real embeddings."

---

### P5-3 — Evidence Schema and ResearchState (the Shared Vocabulary)

#### The Evidence Model: One Shape for Everything

The research platform has three completely different ways of retrieving information:
1. **Documents** — searching through postmortems and ADRs (like a library search)
2. **SQL** — querying the incidents database (like a spreadsheet filter)
3. **Knowledge Graph** — traversing relationships (like following links on Wikipedia)

Each method retrieves information in a totally different format. But when it comes time to write the
final answer, the system needs to treat all evidence the same way — to put citation numbers on it,
to verify it, and to say "this claim is supported by [1], [2], [3]."

The `Evidence` model is the **universal container** for all retrieved information:

```
Evidence
  ├── id           → "ev-001"  (the citation number)
  ├── source_type  → "document" | "sql" | "graph"
  ├── locator      → where to find it (file path / SQL query / graph node ID)
  ├── content      → the actual text that was retrieved
  ├── score        → 0.0 to 1.0 — how relevant is it?
  └── metadata     → any extras (page number, chunk index, etc.)
```

A document evidence item and a SQL evidence item look identical to the answer-writing step —
they both have an `id`, a `content`, and a `score`. This is the **key design decision** that allows
one citation mechanism to cover all three retrieval types.

> **Interview point:** "We designed a single `Evidence` model so the citation layer is retrieval-
> agnostic. The same `[n]` citation mechanism works whether the source is a PDF, a database row,
> or a graph traversal — because every retriever outputs the same shape."

#### ResearchState: The Shared Notebook

Imagine a relay race where each runner must pass a baton to the next. The baton carries everything
the next runner needs to know. If the first runner knows the competitor's speed, they write it on
the baton, and the last runner reads it to plan the final sprint.

The `ResearchState` is the baton in the research workflow. It is a dictionary that every one of
the 13 workflow nodes can read and write. At each step, one node fills in a few more fields:

```
Step 1 (analyze_query):    adds → intent, entities, time_range
Step 2 (assess_complexity): adds → complexity ("complex")
Step 3 (decompose):         adds → sub_questions [sq1, sq2, sq3, sq4]
Step 4 (route_retrieval):   adds → strategy for each sub-question
Step 5 (retrieval):         adds → evidence items
...and so on through 13 steps
Step 13 (verify_citations): adds → citation_valid = true/false
```

By the end, the `ResearchState` contains a complete record of everything the system did —
the question, the complexity decision, every piece of evidence, and the verified answer.
This record is what enables the **step-by-step transparency** view in the UI.

#### Why TypedDict?

The `ResearchState` is a Python `TypedDict` rather than a Pydantic class. This is a deliberate choice:
- **LangGraph** (the workflow engine used in Phase 11) expects its state to be a `TypedDict`
- `TypedDict` has no overhead — it is just a type hint, not a runtime class
- Pydantic's validation overhead would run on every state transition (13 times per question)
- The state never leaves the server, so external validation is not needed

---

## How Phase 5 Fits the Big Picture

```
Phase 1:  Skeleton     → Config, Logging, Health
Phase 2:  Persistence  → Database and seed data
Phase 3:  Security     → Login, roles, rate limiting
Phase 4:  API Contract → Browse routes, research polling API
Phase 5:  AI Layer     → LLM providers + Fake AI + Evidence schema  ← YOU ARE HERE
Phase 6:  RAG          → Vector, SQL, and graph retrieval
Phase 7:  Guardrails   → SQL injection, prompt injection protection
Phase 8:  Memory       → Conversation and session memory
Phase 9:  Rules        → Deterministic routing and agent rules
Phase 10: Workflow     → The 13-step research pipeline nodes
Phase 11: Orchestration → LangGraph wiring everything together
```

**Phase 5 is the prerequisite for everything AI-related.** Without it:
- Phase 6 (RAG) cannot call an embedding model to index documents
- Phase 9 (Rules) cannot call an LLM to route questions
- Phase 10 (Workflow) cannot pass state between nodes — there is no state shape defined
- The demo cannot run offline — the fake provider does not exist

Phase 5 also establishes two "contracts" that every later phase must respect:
1. `get_llm()` / `get_embedding_model()` are the only ways to get an AI model — no direct imports
2. All retrievers return `Evidence` objects — no custom shapes per retriever

---

## Three Things to Say in an Interview

1. **"We used the Strategy Pattern to decouple the AI provider from the business logic. One
   function — `get_llm()` — returns the configured provider. Switching from OpenAI to Anthropic
   is a one-line config change. The rest of the codebase never imports a provider directly."**
   This shows you understand design patterns and dependency inversion.

2. **"The fake provider is not just a placeholder — it is a first-class feature. It uses SHA-256
   hashing to produce deterministic, unit-normalised embedding vectors. This means the vector
   similarity math works identically in tests as in production. We can run the entire demo,
   including all 13 workflow nodes, with no API key, no internet, and no Docker."**
   This shows you understand offline-first design and test reliability.

3. **"The Evidence model is the central data contract of the retrieval layer. Every retriever —
   document search, SQL query, graph traversal — returns the same shape. The citation system,
   the verification node, and the answer synthesis node all work with one uniform interface.
   Adding a fourth retrieval type would not change a single line of the downstream code."**
   This shows you understand data contract design and open/closed principle.
