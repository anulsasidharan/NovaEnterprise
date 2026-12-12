# Phase 4 — Browse and Contract API: Plain-English Explanation

> **Audience:** Interview boards and recruiters with no technical background.
> **Goal:** Explain what was built in Phase 4 and *why* it matters, as if explaining to a smart
> friend who has never coded.

---

## Where We Left Off

After Phase 3, our research platform had:
- **A building with walls and electricity** (Phase 1 — config, logging, health checks).
- **Filing cabinets stocked with data** (Phase 2 — database models and seed data).
- **A front door with a keycard reader** (Phase 3 — login, roles, rate limiting).

The building was secure and had everything inside, but there was **no way to look at any of it**.
You could get a keycard, but no window to look through. No catalogue. No way to ask the system "show
me the incidents from last quarter" or "is my research question finished yet?".

**Phase 4 is about creating the windows and the catalogue.** It answers two questions:

1. **Browse:** "What data does this system have, and how do I look at it?"
2. **Contract:** "How exactly does the frontend talk to the backend, and what can it rely on?"

---

## The Three Sub-Tasks

| Task | Simple Explanation |
|------|--------------------|
| P4-1 · API Contract Docs | Write the rulebook — the precise list of every conversation the frontend is allowed to have with the backend |
| P4-2 · Browse Routes | Build the library catalogue — routes that let you look up customers, incidents, decisions, and graph entities |
| P4-3 · Research Session Status API | Build the progress board — routes that let you start a research job and watch it run step by step |

---

## Task by Task

### P4-1 — API Contract and Frontend Assumptions Docs

#### What is an API Contract?

An **API** is a set of agreed ways for two programs to talk to each other. An **API contract** is the
written agreement — like a legal contract — that describes exactly:

- Which web addresses (called **endpoints**) exist
- What you have to send in (the request shape)
- What you get back (the response shape)
- What error codes mean

Think of it like a restaurant menu. The menu (the contract) tells you exactly what dishes are available
(`GET /api/v1/customers`), what you need to order them (a valid keycard token), and what will arrive on
your plate (a list of customers with IDs, names, and tiers). Without the menu, the kitchen and the
waiter would have to guess what each other wanted.

In this project, the contract lives in **`docs/API_CONTRACT.md`**.

#### Why Write This First?

Because the **frontend** (the web page the user sees) and the **backend** (the server doing the work)
are built by different developers, potentially at the same time.

If the frontend team starts building before the contract exists, they will make up endpoint names and
response shapes that do not match what the backend actually builds. When they eventually try to connect,
nothing works, and fixing it is expensive.

The rule in this project: **P4-1 is merged first, before any browse routes or frontend pages exist.**
Every team builds to the same blueprint.

> **Interview point:** "API-first development" means you define the contract before you write the code.
> It is how large teams coordinate without constantly stepping on each other.

#### What is in `FRONTEND_ASSUMPTIONS.md`?

The API contract says "here are the endpoints." The frontend assumptions file says "here are the
*extra* guarantees that go beyond the HTTP shape."

Examples:
- "Every response (including error responses) always carries the `X-Request-ID` header."
- "The `status` field on a research session is **always** one of exactly four values: `pending`,
  `running`, `completed`, `failed`. No other value will ever appear."
- "When `status == completed`, the `answer` field is never null."
- "The frontend must stop polling when status is `completed` or `failed`."

These are the quiet assumptions that break the frontend in subtle ways if the backend ever violates
them. Writing them down means they are *testable promises*, not hopes.

---

### P4-2 — Browse Routes (Customers, Incidents, Decisions, Graph Entities)

#### What Are Browse Routes?

A **route** is a web address (URL) that the application responds to. A **browse route** is a read-only
route that lets you look up data — like a search or a catalogue. No writing, no deleting, just reading.

Phase 4 adds four categories of browse routes:

| Category | Example Route | What It Returns |
|----------|--------------|-----------------|
| Customers | `GET /api/v1/customers` | List of enterprise, mid-market, and SMB clients |
| Incidents | `GET /api/v1/incidents` | List of service outages, filtered by severity and date |
| Decisions | `GET /api/v1/decisions` | Architecture Decision Records (ADRs) and postmortems |
| Graph Entities | `GET /api/v1/graph/entities` | Nodes in the knowledge graph (services, teams, customers) |

#### How Do They Work?

Each route:
1. **Checks the keycard** — is there a valid JWT? If not, 401 (door is locked).
2. **Checks the role** — do you have at least `viewer`? If not, 403 (you do not have clearance).
3. **Applies filters** — the caller can say "only show P1 severity incidents" or "only enterprise customers".
4. **Returns the data** in a standard shape: `{"items": [...], "total": N}`.

The standard shape is consistent across all four categories. This matters because the frontend can
write one reusable component for "a list of things" instead of four different ones.

#### Pagination

Imagine the customer list had 10,000 entries. Sending all 10,000 at once would be slow and wasteful.
**Pagination** lets the caller say "give me items 0–50 on the first call, then 50–100 on the next."

Every list route supports two parameters:
- `skip` — how many items to skip (the starting offset)
- `limit` — how many items to return (capped at 200)

```
GET /api/v1/customers?skip=0&limit=5   → first 5 customers
GET /api/v1/customers?skip=5&limit=5   → next 5 customers
```

This pattern is called **offset pagination** and is one of the most common API patterns in production.

#### Filtering

The incident route supports filters:

```
GET /api/v1/incidents?service=Payments API&severity=P1&status=resolved
```

This would return only P1 (highest priority) incidents on the Payments API that have been resolved.
The canonical question the system must answer — "which customers were impacted by the Payments API last
quarter?" — relies on exactly this kind of filtering.

#### Graph Entity Detail

One route is particularly interesting: `GET /api/v1/graph/entities/{id}`.

When you request a specific entity (say, the **Payments API** service node), the response includes not
just that entity, but all its **direct neighbors** in the knowledge graph:

```json
{
  "id": "svc-payments",
  "label": "Service",
  "name": "Payments API",
  "neighbors": [
    {"id": "team-payments",  "label": "Team",     "name": "Payments Team"},
    {"id": "inc-001",        "label": "Incident", "name": "Payments API Q4 2023 latency"},
    {"id": "cust-001",       "label": "Customer", "name": "Acme Corp"}
  ]
}
```

This is a **one-hop graph traversal** served as a simple REST endpoint. The knowledge-graph browser
page in the frontend uses this to draw the interactive graph diagram the user clicks on.

---

### P4-3 — Research Session Status and Workflow Events API

#### The 202 Pattern: Why Not Just Wait?

When an analyst submits a research question, the system must:

1. Figure out what kind of question it is.
2. Break it into sub-questions.
3. Run SQL queries, graph traversals, and document searches.
4. Verify the evidence.
5. Write an answer with citations.

This takes **several seconds** (or longer with a real AI provider). A web server cannot hold the
connection open for all that time — the browser would time out.

The solution is the **202 Accepted** pattern:

```
Analyst submits question
       ↓
Server: "Got it. Here is a session ID. I will work on it."
       → Returns 202 immediately (no waiting)
       ↓
Workflow runs in the background
       ↓
Analyst's browser polls: "Is it done yet?" every 2 seconds
       ↓
Eventually: "Yes, completed. Here is the answer."
```

The number 202 is an HTTP status code meaning "I accepted your request, but the work is not done yet."

This pattern has a name: **long-running operation with polling**. It is used in cloud services
everywhere — AWS, Azure, Stripe, and others all use this for operations that take more than a second.

#### The Routes

| Route | Method | Purpose |
|-------|--------|---------|
| `POST /api/v1/research` | Analyst only | Start a research session, get a session ID back (202) |
| `GET  /api/v1/research` | Viewer+ | List all research sessions |
| `GET  /api/v1/research/{id}` | Viewer+ | Check status and get the answer (when complete) |
| `GET  /api/v1/research/{id}/events` | Viewer+ | See the step-by-step workflow events |

#### The Session Status Lifecycle

A research session always moves through states in one direction:

```
pending  →  running  →  completed
                    ↘  failed
```

A session never goes *back* from `completed` to `running`. These are called **terminal states**.
The frontend knows it can stop polling as soon as it sees either `completed` or `failed`.

The **`events` endpoint** returns the full log of every node that ran during the workflow:

```json
{
  "events": [
    {"node_name": "analyze_query",     "duration_ms": 120, "payload": {"intent": "incident_investigation"}},
    {"node_name": "assess_complexity", "duration_ms": 45,  "payload": {"complexity": "complex"}},
    {"node_name": "decompose",         "duration_ms": 85,  "payload": {"sub_questions": 4}},
    ...
  ]
}
```

This is the **transparency mechanism** of the platform. An analyst can see exactly what the system
did, what queries it ran, and how long each step took — before they decide whether to trust the answer.

#### Phase 4 vs. Phase 11

In Phase 4, the workflow is a **stub** — it completes immediately and returns a placeholder answer.
The *contract* (the HTTP shape, the status codes, the polling pattern) is fully established.

In Phase 11 (Graph Orchestration and Research Service), the stub is replaced by the real 13-node
LangGraph workflow. The frontend and the tests do not need to change because the contract is the same.

> This is why the contract document exists. It decouples the frontend from the backend internals.
> The frontend does not care whether the answer comes from a stub or a full AI pipeline — it only
> cares about the contract.

---

## The Schemas: What is a Pydantic Schema?

Both the browse routes and the research routes use **Pydantic schemas** to describe their responses.
A Pydantic schema is a Python class that describes the shape of a piece of data:

```python
class CustomerOut(BaseModel):
    id: str
    name: str
    tier: str            # enterprise | mid-market | smb
    industry: str
    contact_email: str
```

When FastAPI sends a response, it passes the data through the schema. The schema:
1. **Validates** the data matches the expected types.
2. **Serialises** the Python objects to JSON automatically.
3. **Documents** the shape in the auto-generated API documentation (`/docs`).

This means the API documentation is never out of date — it is generated directly from the code.

---

## How Phase 4 Fits the Big Picture

```
Phase 1:  Skeleton     → Config, Logging, Health, Test Harness
Phase 2:  Persistence  → Database models and seed data
Phase 3:  Security     → Login, roles, rate limiting
Phase 4:  API Contract → Browse routes, research polling contract  ← YOU ARE HERE
Phase 5:  AI Layer     → LLM and embedding providers
Phase 6:  RAG          → Document and knowledge retrieval
Phase 10: Workflow     → The 13-step research pipeline
Phase 11: Orchestration → LangGraph wiring everything together
Phase 13: Frontend     → The Next.js research UI
```

**Phase 4 is the handshake between the frontend and the backend.** Without it:
- The frontend team has no blueprint to build against.
- Browse pages cannot show customers or incidents.
- The research progress bar has no API to poll.
- Phase 13 (Frontend) cannot start until Phase 4 is done.

Phase 4 is also the proof that the system respects its own RBAC rules end-to-end: a viewer can browse
data but cannot start a research session. Every test verifies this.

---

## Three Things to Say in an Interview

1. **"We wrote the API contract before the browse routes and before the frontend was built. This is called API-first development. It means two teams can work in parallel — the frontend builds against the contract document, and the backend implements the contract. When they connect, it works the first time."**
   This shows you understand parallel development and professional team coordination.

2. **"The research endpoint returns 202 immediately and the frontend polls for the result. This is the long-running operation pattern. It is how AWS S3 uploads, Stripe payment intents, and every cloud service handles work that takes more than a second. You cannot hold an HTTP connection open for 7 seconds — the browser will time out."**
   This shows you understand distributed systems and production HTTP patterns.

3. **"The browse routes use Pydantic schemas for every response. That means the API documentation at /docs is generated automatically from the code — it cannot go out of date. It also means every response is validated before it leaves the server, so the frontend never receives malformed data."**
   This shows you understand type safety and auto-documentation as first-class engineering concerns.
