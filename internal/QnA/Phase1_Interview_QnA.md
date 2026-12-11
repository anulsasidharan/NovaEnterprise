# Phase 1 — Interview Q&A

> All possible interview questions arising from Phase 1 (Runtime Skeleton), with model answers.
> Questions are grouped by topic and difficulty. Use these to prepare for technical, design, and
> behavioural rounds.

---

## Section 1 · Configuration and Settings

---

**Q1. Why do you centralise all configuration in one file instead of reading `os.environ` directly wherever you need it?**

**A.** Centralising config in a single `Settings` class (using Pydantic `BaseSettings`) gives you:

1. **Type safety at startup** — if `MAX_SUBQUESTIONS` is supposed to be an integer and someone sets it to `"four"`, the application crashes at import time with a clear error, not silently later.
2. **A single source of truth** — when you want to understand what knobs the application has, you open one file.
3. **Easy overriding in tests** — you can monkeypatch `get_settings` to return a test-specific `Settings` object without touching environment variables at all.
4. **Documentation** — the `Settings` class with its field types and default values is better documentation than scattered `os.getenv()` calls.

The `@lru_cache` decorator on `get_settings()` ensures the `.env` file is read exactly once and the object is shared across all callers, so there is no repeated file I/O.

---

**Q2. What is Pydantic `BaseSettings` and why use it here instead of plain Python dataclasses?**

**A.** `BaseSettings` is a Pydantic class that reads field values from environment variables automatically, with type coercion and validation.

| Feature | Plain `os.getenv` | `BaseSettings` |
|---------|-----------------|----------------|
| Type coercion | Manual | Automatic (`"4"` → `4`) |
| Default values | Manual | Declared in class |
| Validation | Manual | Built-in (min, max, regex) |
| Nested config | Very manual | Supported |
| `.env` file support | Needs python-dotenv manually | Built-in (`model_config = SettingsConfigDict(env_file=".env")`) |

For this project, it means adding a new config key is one line: `max_upload_mb: int = 5`.

---

**Q3. Why do you never commit the `.env` file to version control?**

**A.** The `.env` file contains secrets — API keys, database passwords, JWT signing keys. If it were committed:

- Anyone with read access to the repo (including future collaborators, compromised CI runners, or accidental public exposure) would have those secrets.
- Rotating a secret would require rewriting git history, which is expensive and error-prone.

The `.env.example` file is the solution: it documents every setting with a safe placeholder value and is committed. Developers copy it to `.env` and fill in real values locally. The `.gitignore` excludes `.env`.

---

**Q4. What is the difference between `LLM_PROVIDER=fake` and `LLM_PROVIDER=openai`?**

**A.** `LLM_PROVIDER=fake` activates an entirely in-process LLM implementation that returns scripted responses without any network call or API key. It is used for:

- Running `make test` offline and for free.
- Running `make demo` to show the system's routing and evidence pipeline without paying per token.

`LLM_PROVIDER=openai` (or `anthropic`, `google`, etc.) routes through `get_llm()`, which returns the real client for that provider.

The `get_llm()` factory in `backend/app/core/llm.py` reads the setting and returns the appropriate client. No other code knows which provider is active — they all call `get_llm()`. This is the **strategy pattern**: you swap implementations behind a stable interface.

---

## Section 2 · Logging

---

**Q5. What is structured logging and why does it matter at scale?**

**A.** Structured logging means writing log entries as machine-parseable key-value pairs (usually JSON) instead of free-form text strings.

```json
{
  "timestamp": "2025-04-10T14:32:01.123Z",
  "level": "ERROR",
  "message": "Research session failed",
  "request_id": "req-9f3a2b1c",
  "session_id": "sess-abc123",
  "duration_ms": 2341,
  "node": "synthesize_answer"
}
```

At scale, a production system handles thousands of requests per second, all writing logs simultaneously. With free-form text, finding all errors related to one session requires `grep` with fragile regex patterns. With JSON logs, you query your log aggregation platform (Datadog, Splunk, CloudWatch Logs Insights) with:

```
{ $.session_id = "sess-abc123" && $.level = "ERROR" }
```

...and get exactly the events you need in milliseconds.

The `request_id` field is especially important: it links every log entry for a single HTTP request, even if that request triggers work across multiple modules.

---

**Q6. Why do you use different log formats for development vs production?**

**A.** JSON is ideal for machines but hard for humans to scan quickly during development. In development mode (`ENVIRONMENT=development`), the logger emits coloured, indented, human-readable text. In production (`ENVIRONMENT=production`), it emits one-line JSON per entry.

This is controlled by the `environment` setting in `config.py`. The choice of format has no effect on what is logged — only on how it looks. This is the **same principle** as using a debug build vs a release build.

---

## Section 3 · Health Endpoints

---

**Q7. What is the difference between a liveness probe and a readiness probe?**

**A.** These terms come from Kubernetes but apply to any deployment:

| Probe | Question | Action on failure |
|-------|----------|-------------------|
| Liveness (`/health/live`) | Is the process alive and not stuck? | Restart the container |
| Readiness (`/health/ready`) | Can the process handle traffic right now? | Stop routing traffic to this instance |

A process can be alive but not ready — for example, it is still loading 70,000 document chunks into the in-memory vector store at startup. During that time, liveness returns `200 ok` (the process is running) but readiness returns `503` or a degraded status (the vector store is not yet populated). A load balancer that checks readiness will not send requests to it until it is ready.

---

**Q8. What does "graceful degradation" mean in the context of the `/health/ready` endpoint?**

**A.** Graceful degradation means the system continues to serve requests at reduced capability when a non-critical component fails, rather than refusing all requests.

In this application:
- If the **database** is unreachable: the system returns `503 down`. The database is critical — no research session can be created or polled without it.
- If the **graph store** is unreachable: the system returns `206 degraded`. Research questions that need graph traversal will fail for that sub-question and record an error, but the rest of the workflow (vector retrieval, SQL) continues. The session is not lost.

This design decision is made explicit in the health endpoint: each component has its own status, and the aggregate status (`ready` / `degraded` / `down`) is the worst-case. The frontend can read this and show a banner like "Graph search is temporarily unavailable; other searches continue normally."

---

**Q9. How would you test the `/health/ready` endpoint when the graph store is down?**

**A.** There are two ways:

1. **Unit test with mock**: Override `check_graph_store()` to raise a connection error. Assert the aggregate status is `degraded` and the `graph_store` check shows an error detail.

2. **Integration test with environment variable**: Set `GRAPH_STORE=neo4j` in a test fixture but do not start Neo4j. The graph store adapter will fail to connect on the first probe, and the health check should return `degraded`.

The offline test harness in `conftest.py` uses option 1. The key test is that a failed non-critical check does not cause a 500 Internal Server Error — it is expected and handled.

---

## Section 4 · Request-ID Middleware

---

**Q10. What is middleware in a web framework and what is it used for here?**

**A.** Middleware is a layer of code that wraps every request and response, sitting between the web server and the route handlers. It runs before any handler processes a request and after every handler sends a response.

Common middleware uses:
- Authentication (check the JWT before the handler runs)
- Rate limiting (count requests per user before the handler runs)
- Logging (write the final status code after the handler responds)
- Request IDs (add a tracing ID before the handler runs and to the response after)

In Phase 1, `RequestContextMiddleware` does two things:
1. **Injects a request ID**: reads `X-Request-ID` from the incoming request (if the client set one) or generates a new UUID v4. Stores it in a `contextvars.ContextVar` so any code running in this request's async context can read it.
2. **Adds it to the response**: every response has `X-Request-ID` in its headers, so the client can log it and reference it in support tickets.

---

**Q11. Why use `contextvars.ContextVar` instead of a global variable for the request ID?**

**A.** In an async web server (FastAPI + asyncio), multiple requests run concurrently in the same process. A global variable would be shared across all of them — request A would overwrite the ID set by request B.

`contextvars.ContextVar` stores a separate value per async task. Each request runs in its own async task, so each has its own isolated copy of the request ID. When a logger reads the ContextVar, it gets the ID for the current request, not someone else's.

This is exactly why Python 3.7 added `contextvars` — to solve the "task-local storage" problem in async code.

---

## Section 5 · Offline Test Harness

---

**Q12. What is a pytest `conftest.py` and what goes in it?**

**A.** `conftest.py` is a special pytest file that is automatically loaded before any test file in the same directory (or below it). It is where you define **fixtures** — setup/teardown functions that tests can request by name.

In this project, the root `conftest.py` contains fixtures for:
- `settings_override` — patches environment variables for offline mode
- `sqlite_db` — creates a temporary SQLite database
- `fake_redis` — starts an in-process fakeredis instance
- `memory_vector_store` — creates an in-memory vector store
- `memory_graph_store` — creates an in-memory graph store
- `fake_llm` — creates a fake LLM client
- `test_client` — creates an httpx `AsyncClient` pointing at the test app with all the above wired in

Any test function that lists `test_client` in its parameters automatically gets a fully-wired, offline application client.

---

**Q13. What is the difference between `scope="session"` and `scope="function"` in pytest fixtures?**

**A.**

| Scope | Created | Torn down | Use when |
|-------|---------|-----------|----------|
| `"session"` | Once at the start of the whole test run | Once at the end | Expensive setup that is safe to share (memory graph store, settings) |
| `"function"` | Before each test function | After each test function | State that must not bleed between tests (Redis, SQLite DB rows) |
| `"module"` | Once per test file | End of file | Moderate cost, file-scoped sharing |

In this project, `fake_redis` is `scope="function"` because Redis state (cached data, session data) must not carry over between tests. If test A writes a key and test B expects that key to not exist, function scope ensures isolation. The `memory_graph_store` is `scope="session"` because building the graph (85 nodes, 260 edges) takes time and the graph is read-only in most tests.

---

**Q14. How does the fake LLM work without an API key?**

**A.** The `FakeLLM` class implements the same interface (the same method signatures) as the real LLM clients. When the system calls `llm.ainvoke(messages)`, it gets back a scripted response without any network call.

The scripted responses are designed to exercise the full workflow:
- For the complexity assessment: return `"complex"` for the canonical question.
- For decomposition: return a list of four sub-questions.
- For synthesis: return an answer with citation markers `[1]`, `[2]`, etc.

This technique is called a **stub** or a **test double**. The system cannot tell it is talking to a fake — the interface is identical. This is what makes the `make demo` and `make test` commands work offline.

---

**Q15. What would break if you removed the offline test harness and ran tests against real services?**

**A.** Several things:

1. **Cost**: Every test run would call a real LLM API, which charges per token. A test suite running in CI 20 times a day would accumulate significant costs.
2. **Speed**: API round trips add 200–2000 ms per call. A test suite with 100 LLM calls would take 20–2000 seconds instead of a few seconds.
3. **Reliability**: Tests would fail if the API is rate-limited, if the network is down, or if the API returns an unexpected response format after a provider update.
4. **Flakiness**: LLMs are non-deterministic. The exact wording of a response changes between calls, making assertions brittle.
5. **CI environment**: Most CI runners (GitHub Actions, etc.) cannot reach private databases or require them to be explicitly provisioned.

The offline harness eliminates all five problems.

---

## Section 6 · Makefile and Project Scaffolding

---

**Q16. What is a Makefile and why use it in a Python project?**

**A.** A Makefile is a file of named commands (called targets). `make <target>` runs the associated shell command(s). It is the "one command to rule them all" for developer workflows.

Benefits:
- **Discoverability**: a new developer types `make` and sees a list of available commands.
- **Consistency**: everyone runs the same commands in the same order. No more "it works on my machine."
- **Documentation by example**: `make demo` is both the command and the documentation that the demo exists.
- **Composability**: `make setup` can call `make venv` and `make install` in sequence.

In this project, the Makefile wraps: virtual environment creation, dependency installation, server startup, test running, document ingestion, and the demo script. A new developer is fully productive after `make setup && make demo`.

---

**Q17. Why is the `.env` file excluded from the Makefile's `make setup` target's output?**

**A.** `make setup` creates a `.env` file from `.env.example` only if `.env` does not already exist. If it did overwrite an existing `.env`, a developer who had customised their settings (e.g., set a real OpenAI key) would lose those values every time they ran `make setup`.

The Makefile uses a conditional: `[ -f .env ] || cp .env.example .env`. Read as: "if `.env` does not exist, copy `.env.example`."

---

**Q18. What belongs in a project README?**

**A.** A README should answer, in this order:

1. **What is this?** — one-sentence description.
2. **Quick start** — the minimum commands to see something working.
3. **What you will see** — the expected output of the demo, so the developer knows if it worked.
4. **Configuration** — a table of the most important settings.
5. **Commands** — a table of all Makefile targets.
6. **Project structure** — the top-level folders and what they contain.
7. **Testing** — how to run tests and what they cover.

The README should be short enough to read in 5 minutes and complete enough that someone can be productive without asking anyone.

---

## Section 7 · Design and Architecture

---

**Q19. What is "separation of concerns" and how does Phase 1 demonstrate it?**

**A.** Separation of concerns means each module has one job and does not reach into other modules' responsibilities.

Phase 1 enforces this in the layer model:

| Layer | Job | Does NOT |
|-------|-----|----------|
| `config.py` | Provide settings | Make HTTP calls, talk to DB |
| `logging.py` | Format and write log entries | Read config directly (receives it) |
| `health.py` | Check store health | Know how to query documents |
| `request_context.py` | Manage request IDs | Know anything about business logic |

The rule that `app.core.*` must never import from `agents.*` is the same principle applied to the whole architecture. If core imported from agents, changing an agent would risk breaking the config system — a catastrophic coupling.

---

**Q20. What is the layered architecture pattern and what are its trade-offs?**

**A.** A layered architecture organises code into horizontal layers, with strict rules about which layer can call which.

In this project:
```
api → services → repositories → models
agents / rag / memory → app.core
```

**Benefits:**
- Clear boundaries make it easy to understand where a change needs to go.
- Lower layers are stable; upper layers change more often.
- Testing a layer in isolation is straightforward — mock the layer below it.

**Trade-offs:**
- For simple operations (read one record and return it), data passes through every layer, adding boilerplate.
- Cross-cutting concerns (logging, tracing, caching) do not fit neatly into layers and are handled with middleware and dependency injection instead.
- Rigid layers can discourage pragmatic shortcuts, which requires discipline to maintain.

For a complex system like this one (AI workflow + three stores + security), the benefits outweigh the costs.

---

**Q21. Why does Phase 1 use SQLite as the development database instead of PostgreSQL?**

**A.** SQLite is a file-based database that requires no server process. It is built into Python's standard library. For Phase 1, it means:

- `make setup` does not require installing PostgreSQL.
- Tests that use the database start in milliseconds, not seconds.
- The SQLAlchemy ORM works identically with SQLite and PostgreSQL — the same `create_tables()` call works for both.

The switch to PostgreSQL in production requires changing one line in the `.env` file: `DATABASE_URL=postgresql://...`. This is possible because all database access goes through SQLAlchemy's abstraction layer, never raw SQL strings specific to one engine. This is the **adapter pattern** applied to the database layer.

---

## Section 8 · Behavioural Questions

---

**Q22. Tell me about a time you had to balance "do it right" vs "do it fast." How does Phase 1 reflect that trade-off?**

**A. (Framework for your answer):** Phase 1 is 100% investment — it produces no business feature. A researcher cannot answer a single question after Phase 1 is complete. That takes courage to justify.

The trade-off: spend 1–2 days building a proper config system, structured logging, health endpoints, and an offline test harness *before* writing a single line of AI code — or skip all of it and go straight to the AI workflow.

If you skip it:
- Every test requires real services, so testing becomes expensive and slow.
- Configuration is scattered, so changing a setting requires hunting through the codebase.
- When something breaks in production, you have no request IDs to trace it.

The lesson: the "right" way is also the "fast" way *over the lifetime of the project*, even if it looks slow at the beginning.

---

**Q23. How would you explain the importance of health endpoints to a non-technical product manager?**

**A.** "Imagine you have a team of delivery drivers, and before they set off you want to know if each driver's truck is fuelled, the GPS is working, and the radio is on. The health endpoint is like a pre-trip checklist — it tells you in one place whether the system is fully ready, partially working, or down.

When the monitoring system (think: a security guard watching all the trucks via dashboard) sees a truck report 'partially working,' it knows to stop sending new deliveries to that truck but not to panic — the other trucks are fine. When it reports 'down,' it triggers an alert and the team fixes it immediately.

Without health endpoints, you find out the system is broken when a customer complains, not before."

---

**Q24. What would you do differently in Phase 1 if you were starting a new project today?**

**A. (Points to demonstrate seniority):**

1. **Add OpenTelemetry from day one.** The current structured logging and X-Request-ID setup are good but manual. OpenTelemetry provides automatic distributed tracing, metrics, and logs that work with any observability backend (Jaeger, Datadog, Honeycomb) without custom code.

2. **Use `dynaconf` or similar for environment-specific overrides.** `BaseSettings` is excellent, but for multi-environment deployment (dev/staging/prod), a config system with layered overrides (default → environment → secrets manager) is cleaner.

3. **Write the health check contract as an OpenAPI schema.** The health endpoint response shape should be versioned and documented so clients can rely on specific field names.

4. **Add a startup banner** that logs the full resolved settings on startup (excluding secrets). This makes it immediately obvious what configuration is active, which catches "I thought I was running with the fake LLM but actually I had OpenAI set" bugs.

These are improvements, not criticisms of Phase 1 as designed. Phase 1 makes the right choices for a teaching project; production would benefit from the extras above.
