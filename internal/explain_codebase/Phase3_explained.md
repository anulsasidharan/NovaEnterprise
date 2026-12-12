# Phase 3 — Identity and Request Guards: Plain-English Explanation

> **Audience:** Interview boards and recruiters with no technical background.
> **Goal:** Explain what was built in Phase 3 and *why* it matters, as if explaining to a smart
> friend who has never coded.

---

## What Phase 3 Is About

Imagine you have built a beautiful research library (Phase 1 gave it walls and electricity; Phase 2
stocked it with books and filing cabinets). Now you need:

1. **A front door with a keycard reader** — so only authorised people can get in.
2. **Different keycard types** — a visitor card, a staff card, an admin card — each opens different doors.
3. **A turnstile** — so the library does not get overwhelmed if someone sends a robot to make 10,000 requests per second.
4. **A visitor logbook** — so you know who did what, and when.

That is exactly what Phase 3 builds. No new research features — this phase is about **trust, identity, and control**.

---

## The Four Sub-Tasks

| Task | Simple Analogy |
|------|---------------|
| P3-1 · JWT auth and RBAC | Keycard system + different access levels per card type |
| P3-2 · Demo auth routes | A key-cutting desk where you can get a keycard instantly for testing |
| P3-3 · Redis rate limiting | A turnstile that counts how many times you enter in one minute |
| P3-4 · Audit middleware and ordering | A logbook at reception that records every entry and exit |

---

## Task by Task

### P3-1 — JWT Auth and Role-Based Access Control (RBAC)

#### What is a JWT?

JWT stands for **JSON Web Token**. Think of it like a wristband you get at a concert.

When you show your ticket at the door, security gives you a wristband. The wristband:
- Has your name, your seat section, and an expiry (tonight only).
- Is impossible to fake (it has a special holographic seal).
- Works at every bar, every door, every area in the venue — you just show the wristband.
- You do not have to go back to the ticket desk every time.

In the application:
1. You log in with your username and password.
2. The server verifies you and gives you a JWT (the wristband).
3. Every future request you send includes that JWT in the header.
4. The server can verify the JWT **instantly**, without going to the database — it just checks the holographic seal (a cryptographic signature).
5. The JWT expires after 60 minutes (configurable). After that, you log in again.

```
User          Server
  │                │
  │  POST /token   │  ← username + password
  │───────────────▶│
  │                │  ← creates JWT: "sub=analyst@nova.com, role=analyst, exp=60min"
  │◀───────────────│
  │   JWT token    │
  │                │
  │  GET /me       │  ← Bearer eyJhbGci... (the JWT)
  │───────────────▶│
  │                │  ← verifies signature, reads role instantly (no DB call)
  │◀───────────────│
  │  {role:analyst}│
```

#### What is RBAC?

RBAC stands for **Role-Based Access Control**. Think of it as keycards with different access levels in an office building.

The building has three card types:

| Role | What they can do |
|------|-----------------|
| `viewer` | Browse dashboards, read documents, view research sessions |
| `analyst` | Everything viewer can do, **plus** run research queries and upload documents |
| `admin` | Everything — including deleting documents and approving sensitive operations |

When someone calls a protected route, the system checks their JWT for the `role` field. A `viewer` trying to call `POST /api/v1/research` (start a research session) gets back a **403 Forbidden** response — the same as a visitor badge not opening the server room.

The key insight: **roles are ranked**. `admin` outranks `analyst` which outranks `viewer`. An admin can do anything an analyst can do. This is enforced by one reusable function called `require_role()`.

```python
# Any route can protect itself in one line:
@router.get("/admin-only")
async def handler(user = Depends(require_role("admin"))):
    ...
```

---

### P3-2 — Demo Auth Routes and Role-Scoped Tokens

For the system to be testable and demonstrable without a full user database, three routes are added:

| Route | What it does |
|-------|--------------|
| `POST /api/v1/auth/token` | Standard login — username + password → JWT |
| `GET /api/v1/auth/demo-token/{role}` | Instant JWT for `viewer`, `analyst`, or `admin` (demo/dev only) |
| `GET /api/v1/auth/me` | Show who the current token belongs to |

The demo token route is like a master key room in the building — you go in, say "I need a staff card," and it prints one. This only exists in development. In production, every token comes from the proper login flow.

**Demo credentials (hardcoded for Phase 3):**

| Email | Password | Role |
|-------|----------|------|
| viewer@nova.com | viewer123 | viewer |
| analyst@nova.com | analyst123 | analyst |
| admin@nova.com | admin123 | admin |

---

### P3-3 — Redis Token-Bucket Rate Limiting

#### The Problem

What if someone (or a buggy script) sends 10,000 requests per second to the API? Without protection:
- The server runs out of CPU and memory.
- Legitimate users cannot get responses.
- Costs spike if the AI provider is called.

#### The Solution: Sliding Window Rate Limiter

The system uses a **sliding window** algorithm backed by Redis (an ultra-fast in-memory database). Here is how it works, step by step:

Imagine a 60-second bucket. Each request you send drops a marble into the bucket. When you try to add a marble:
1. First, any marbles older than 60 seconds are removed.
2. The marbles are counted.
3. If there are 120 or more → **429 Too Many Requests**. Wait a moment.
4. Otherwise, your marble is added and your request goes through.

```
Client          Redis           Server
  │                │                │
  │  GET /health   │                │
  │───────────────▶│ zremrangebyscore (remove old)
  │                │ zcard = 45 (under limit)
  │                │ zadd (record this request)
  │                │────────────────▶│
  │                │                │  ← processes request
  │◀───────────────────────────────│
  │  200 OK        │                │
  │  X-RateLimit-Limit: 120         │
  │  X-RateLimit-Remaining: 74      │
```

If the client hits 120:
```
  │  GET /health   │                │
  │───────────────▶│ zcard = 120 (at limit)
  │                │ ← BLOCK before reaching server
  │◀───────────────│
  │  429 Too Many Requests         │
  │  Retry-After: 60               │
```

The API sends back these headers so clients can self-manage:
- `X-RateLimit-Limit: 120` — the allowed number per minute
- `X-RateLimit-Remaining: 45` — how many you have left
- `Retry-After: 60` — wait this many seconds before retrying (only on 429)

**Why Redis?** Because it is a shared store. If you run three copies of the server for high availability, they all talk to the same Redis, so the rate limit is consistent across all copies. A simple in-memory counter inside Python would be reset on every server restart and would not work across multiple servers.

For offline testing, the system uses **fakeredis** — an in-memory Redis clone that behaves identically but needs no real Redis server.

---

### P3-4 — Audit Middleware and Middleware Ordering

#### The Logbook

An **audit log** records every action that changes data: document uploads, research sessions started, documents deleted. It is a legal and security requirement in enterprise systems.

The audit middleware watches all `POST`, `PUT`, `PATCH`, and `DELETE` requests and writes a log entry:

```json
{
  "timestamp": "2025-04-10T14:32:01Z",
  "request_id": "uuid-abc-123",
  "method": "POST",
  "path": "/api/v1/research",
  "status_code": 202,
  "duration_ms": 45
}
```

Read-only requests (`GET`, `HEAD`, `OPTIONS`) are **not** audited — they don't change anything, so they don't need a paper trail.

#### The Order Matters

There are now three middleware layers, and their order is deliberate:

```
Incoming Request:
  1. RequestContextMiddleware  → stamps X-Request-ID UUID on the request
  2. AuditMiddleware           → records the request (now has the Request-ID)
  3. RateLimitMiddleware       → rejects over-quota requests before any work is done
  → Route Handler

Outgoing Response (reverse order):
  Route Handler
  3. RateLimitMiddleware       → adds X-RateLimit-Limit and X-RateLimit-Remaining headers
  2. AuditMiddleware           → logs the final status code and duration
  1. RequestContextMiddleware  → copies X-Request-ID to the response header
```

**Why this exact order?**

| Order decision | Reason |
|----------------|--------|
| RequestContext first (outermost) | X-Request-ID must exist before the audit log tries to record it |
| Rate limit before the route handler | Reject the request cheaply, before any AI calls or DB work |
| Audit after Request-ID | The audit log includes the Request-ID for traceability |
| RequestContext wraps everything | Even 429 responses get X-Request-ID in the header |

If you scrambled the order, you would get audit logs missing the Request-ID, or 429 responses without tracing headers. Order is a correctness concern, not a style preference.

---

## How Phase 3 Fits the Big Picture

```
Phase 1:  Skeleton     → Config, Logging, Health, Test Harness, Makefile
Phase 2:  Persistence  → Database models and seed data
Phase 3:  Security     → Login, RBAC, rate limiting, audit logging   ← YOU ARE HERE
Phase 5:  AI Layer     → LLM and embedding providers
Phase 6:  RAG          → Document and knowledge retrieval
Phase 10: Workflow     → The 13-step research pipeline
Phase 11: Orchestration → LangGraph wiring everything together
Phase 13: Frontend     → The Next.js research UI
```

**Phase 3 is the gatekeeper.** Every future feature — research sessions, document uploads, graph queries — will use `require_role()` to enforce who can do what. Without Phase 3, any anonymous user could start a 10,000-token AI research job and exhaust the company's API budget.

---

## Three Things to Say in an Interview

1. **"JWT lets us verify identity without hitting the database on every request. The token is self-contained — the server just checks the cryptographic signature and reads the role directly."**
   This is the key insight. Stateless auth at scale requires signed tokens, not session lookups.

2. **"The sliding-window rate limiter uses Redis sorted sets so the limit is enforced consistently across multiple server replicas. A single in-memory counter would be bypassed by simply starting a second server."**
   This shows you think about distributed systems, not just single-server demos.

3. **"The middleware ordering is a correctness constraint, not a style choice. If you put the rate limiter outside the Request-ID middleware, 429 responses would be missing their trace header, which breaks distributed logging."**
   This shows you understand the dependency relationships between cross-cutting concerns.
