# Phase 1 — Runtime Skeleton: Plain-English Explanation

> **Audience:** Interview boards and recruiters with no technical background.
> **Goal:** Explain what was built in Phase 1 and *why* it matters, as if explaining to a smart friend who has never coded.

---

## What is NovaEnterprise?

Imagine a smart research assistant for a large company. Instead of a human analyst spending days reading hundreds of documents, checking databases, and mapping out relationships — this platform does it in seconds.

You type one question. The platform:
1. Figures out what kind of question it is.
2. Looks in the right places (documents, databases, relationship maps).
3. Gives back a clear answer with references you can verify.

**Phase 1 is not the smart assistant yet.** Phase 1 is building the building itself — the foundation, the electrical wiring, and the front door — before any furniture goes in.

---

## What Does "Runtime Skeleton" Mean?

A **skeleton** in software is the bare structure that holds everything else together. Before you build bedrooms, you need walls, a roof, plumbing, and electricity. Phase 1 is exactly that for our platform.

The four jobs in Phase 1:

| Task | Simple Explanation |
|------|--------------------|
| P1-1 · Settings & Logging | The control panel and logbook |
| P1-2 · Health Routes & Request ID | The front-door intercom and visitor badge system |
| P1-3 · Offline Test Harness | A rehearsal room that needs no real equipment |
| P1-4 · Makefile, .env, README | The instruction manual and power switches |

---

## Task by Task

### P1-1 — Settings, Config, and JSON Structured Logging

#### Settings and Config — the Control Panel

Every application has settings: what database to use, how many items to process, which AI provider to call. In Phase 1, all of these are gathered into **one single place** called a `Settings` file.

Think of it like a pilot's cockpit. All the dials and switches are in one panel. You do not go hunting around the aircraft to change the speed — you go to the cockpit.

In this project, the cockpit is a file called `config.py` inside `backend/app/core/`. It reads settings from a `.env` file (a plain text file with values like `LLM_PROVIDER=fake`) and makes them available to the whole application.

**Why this matters:**
- If you want to change from a test AI provider to a real one (say OpenAI), you change **one line** in the `.env` file. No code change needed.
- If you want to increase the maximum document size, change one setting. Done.
- In a job interview: this demonstrates you know the principle of *separation of concerns* — keep configuration separate from code logic.

#### JSON Structured Logging — the Logbook

A **log** is a diary the application keeps of everything it does. When something goes wrong at 3 AM, the engineer looks at the log to understand what happened.

A regular log looks like:
```
ERROR: Something went wrong at 14:32:01
```

A **structured JSON log** looks like:
```json
{
  "timestamp": "2025-04-10T14:32:01Z",
  "level": "ERROR",
  "message": "Research session failed",
  "session_id": "abc-123",
  "user": "analyst@nova.com",
  "duration_ms": 450
}
```

The second format can be **searched, filtered, and analysed by tools**. Modern monitoring systems (like Datadog, Splunk, or AWS CloudWatch) read JSON logs and let you ask questions like "show me all errors for session abc-123 in the last hour."

**Why this matters:**
- Shows an understanding of production operations.
- In a large company, thousands of requests happen per second. Finding the one that failed requires machine-readable logs, not human-readable text.

---

### P1-2 — Health Routes and Request-ID Middleware

#### Health Routes — the Intercom System

The application exposes two special web addresses (called **endpoints** or **routes**):

- **`/health/live`** — Is the application running at all? (Simple: yes/no)
- **`/health/ready`** — Is the application ready to handle real work? (Detailed: checks the database, the AI provider, the cache, etc.)

Imagine a hospital with a reception desk. A visitor can ring the doorbell to check if anyone is home (`/live`), or they can call ahead and ask "are all the doctors, nurses, and operating rooms available?" (`/ready`).

```
GET /health/ready → Response:
{
  "status": "ready",
  "checks": {
    "database":     "ok",
    "redis":        "ok",
    "vector_store": "ok  (memory, 70 chunks)",
    "graph_store":  "ok  (memory, 85 nodes, 260 edges)",
    "llm":          "ok  (fake provider)"
  }
}
```

If a service goes down (say the graph database is unreachable), the response changes to `"degraded"`. The application keeps working for other questions, but graph-related ones show an error message. **It does not crash.**

**Why this matters:**
- Kubernetes, AWS ECS, and other deployment platforms use these health checks to decide whether to route traffic to the application or restart it.
- Shows you understand **graceful degradation** — the system stays partly working rather than fully failing.

#### Request-ID Middleware — the Visitor Badge

Every request (every question someone sends to the platform) gets a **unique ID**, like a visitor badge. This ID travels with the request through every part of the system.

If a user reports "my search at 2 PM gave a strange answer," an engineer can search all logs for that request ID and see exactly what happened, step by step, across all services.

This is called **distributed tracing** in the professional world.

**Why this matters:**
- In complex systems with many moving parts, bugs can happen in unexpected places. The request ID is the thread you pull to unravel what happened.

---

### P1-3 — Offline Pytest Harness and Conftest Fixtures

#### The Rehearsal Room

A **test suite** is a collection of automated checks. After every change to the code, these checks run to verify nothing was broken.

The challenge: this application uses many external services — a database, an AI provider, a cache, a graph database. Running tests that require all of these is:
- Slow (you have to start them up).
- Expensive (AI providers charge money per use).
- Fragile (if one service is down, all tests fail).

The **offline test harness** solves this by using stand-ins:

| Real Service | Stand-In Used in Tests |
|---|---|
| PostgreSQL database | SQLite (a lightweight file database) |
| Redis cache | fakeredis (a fake Redis in memory) |
| Qdrant vector database | In-memory vector store |
| Neo4j graph database | In-memory graph store |
| Real AI provider (OpenAI, Anthropic, etc.) | Fake LLM (returns scripted answers) |

It is exactly like a **flight simulator**. Pilots train on simulators before they fly real planes. The simulator behaves like the real thing, but nothing crashes if something goes wrong.

The **`conftest.py`** file is a special pytest file that sets up these stand-ins before every test and tears them down after. It is the stage crew of the rehearsal room.

**Why this matters:**
- `make test` runs the full test suite in seconds, with no internet connection and no paid services.
- Shows you understand the principle of **test isolation** and **dependency injection**.

---

### P1-4 — Makefile, `.env.example`, and README

#### Makefile — the Power Switches

A Makefile is a file of shortcut commands. Instead of remembering a long, complex command to start the server, you type `make backend`. Instead of typing ten steps to set up the project, you type `make setup`.

```bash
make setup     → install everything, create the .env file
make demo      → run the canonical question and see the full output
make backend   → start the web server
make test      → run all tests offline
make ingest    → index the sample documents
```

The Makefile is the instruction panel on a factory floor: big green buttons labelled with what they do.

**Why this matters:**
- A new engineer joins the team. They type `make setup` and `make demo` and immediately see the whole system working. That is a 10-minute onboarding.
- Shows you value **developer experience** (DX) — a real-world professional concern.

#### `.env.example` — the Blank Settings Template

The `.env` file contains sensitive information (API keys, database passwords). It is **never committed to version control** (the `.gitignore` excludes it).

The `.env.example` file is the blank template — it shows every setting that exists and what it does, with safe placeholder values. When a new developer clones the project, they copy `.env.example` to `.env` and fill in their own values.

```
LLM_PROVIDER=fake          # or openai, anthropic, google, ...
VECTOR_STORE=memory        # or qdrant
GRAPH_STORE=memory         # or neo4j
MAX_SUBQUESTIONS=4
SECRET_KEY=change-me
```

**Why this matters:**
- Shows you understand **security hygiene** — secrets never go in source code.
- Shows you think about team workflows, not just solo development.

#### README.md — the Front Door

The README is the first file anyone reads when they arrive at the project. It explains:
- What this project is.
- How to run it in one minute.
- What the canonical demo question shows.
- Where to find more details.

**Why this matters:**
- A README is the difference between a project someone can use and a project that sits on a shelf.

---

## How Phase 1 Fits the Big Picture

Here is how Phase 1 relates to the complete application:

```
Phase 1:  Skeleton     → Config, Logging, Health, Test Harness, Makefile
Phase 2:  Persistence  → Database models and seed data
Phase 3:  Security     → Login, roles, rate limiting
Phase 5:  AI Layer     → LLM and embedding providers
Phase 6:  RAG          → Document and knowledge retrieval
Phase 10: Workflow     → The 13-step research pipeline
Phase 11: Orchestration → LangGraph wiring everything together
Phase 13: Frontend     → The Next.js research UI
```

**Phase 1 is the reason every other phase can run offline, can be tested in isolation, and can be changed without fear.** Without Phase 1, adding a new feature would be like adding a new room to a building that has no walls.

---

## Three Things to Say in an Interview

1. **"Phase 1 taught me that configuration, observability, and testability are not optional extras — they are the first things you build."**
   Every professional project starts here. Junior developers skip this; senior engineers don't.

2. **"The offline test harness means every developer can run the full test suite on a laptop with no internet and no cost. That is what makes continuous integration practical."**
   This is a real engineering trade-off: invest a few hours in fixtures, save hundreds of hours over the life of the project.

3. **"The health endpoint with graceful degradation means the system never crashes — it reports what is wrong and keeps doing what it can."**
   This is the difference between a system that pages an engineer at 3 AM and one that silently limps along until morning.
