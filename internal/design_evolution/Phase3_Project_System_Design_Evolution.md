# Phase 3 — Project System Design Evolution

> This document traces how the system design grows across the four sub-tasks of Phase 3.
> Each diagram shows the state of the architecture **at the end of that sub-task**.
> Mermaid diagrams render on GitHub, GitLab, and most modern markdown viewers.

---

## Overview of Phase 3 (Identity and Request Guards)

Phase 3 adds the security layer: authentication, authorisation, rate limiting, and audit logging.
No new business features appear — this phase is purely about *who* can call *what*, and at *what rate*.

| Sub-Task | What It Adds |
|----------|-------------|
| P3-1 | `security.py` — JWT creation/verification, `require_role()` dependency factory, `TokenData` model |
| P3-2 | `auth.py` router — login, demo-token, /me; role-scoped example routes |
| P3-3 | `RateLimitMiddleware` — sliding-window token bucket backed by Redis/fakeredis |
| P3-4 | `AuditMiddleware` — structured log on mutating requests; correct middleware ordering in `main.py` |

---

## System State Inherited from Phases 1 and 2

Before Phase 3 starts, the system has:

```mermaid
flowchart TD
    subgraph phase12 ["Phase 1 + 2 baseline"]
        CFG["config.py\nSettings singleton"]
        LOG["logging.py\nStructured logger"]
        HEALTH["health.py\n/health/live, /health/ready"]
        REQCTX["request_context.py\nX-Request-ID middleware"]
        MAIN["main.py\nFastAPI factory"]
    end

    ENV[".env"] -->|"reads"| CFG
    CFG -->|"log level, env"| LOG
    MAIN --> HEALTH
    MAIN --> REQCTX
```

Phase 3 adds three new components (security, rate limit, audit) and wires the middleware stack into a
deliberate order.

---

## Design at P3-1 · JWT Auth and RBAC

### Core security model

```mermaid
flowchart TD
    subgraph security ["backend/app/core/security.py"]
        CT["create_access_token(sub, role)\n→ signed JWT string"]
        GCU["get_current_user(token)\n→ TokenData\nor 401"]
        RR["require_role(*roles)\n→ dependency factory\nreturns 403 if rank too low"]
        TD["TokenData\nsub: str\nrole: str"]
    end

    subgraph roles ["Role hierarchy"]
        V["viewer   rank 0"]
        A["analyst  rank 1"]
        AD["admin   rank 2"]
        V -->|"promoted to"| A
        A -->|"promoted to"| AD
    end

    JWT["JWT\n{sub, role, exp}\nsigned with SECRET_KEY"]

    CT -->|"produces"| JWT
    JWT -->|"decoded by"| GCU
    GCU -->|"produces"| TD
    TD -->|"inspected by"| RR
```

### JWT lifecycle

```mermaid
sequenceDiagram
    participant U as User / Client
    participant API as FastAPI Route
    participant SEC as security.py
    participant JWT as JWT (string in HTTP header)

    U->>API: POST /token {username, password}
    API->>SEC: create_access_token(sub, role)
    SEC-->>API: "eyJhbGci..." (signed string)
    API-->>U: {access_token, role}

    Note over U, JWT: User stores the token

    U->>API: GET /me  Authorization: Bearer eyJhbGci...
    API->>SEC: get_current_user(token)
    SEC->>SEC: jose.jwt.decode() — verify signature + expiry
    SEC-->>API: TokenData(sub="analyst@nova.com", role="analyst")
    API-->>U: {sub, role}

    Note over U, API: Token expires after jwt_expire_minutes
    U->>API: any request with expired token
    API-->>U: 401 Unauthorized
```

### `require_role` dependency chain

```mermaid
flowchart LR
    REQ["HTTP Request\n+ Bearer token"]
    OA2["oauth2_scheme\nextracts token string"]
    GCU["get_current_user()\ndecodes JWT → TokenData"]
    RR["require_role('admin')\nchecks rank ≥ 2"]
    HANDLER["Route handler"]
    E401["401 Unauthorized"]
    E403["403 Forbidden"]

    REQ -->|"no token"| E401
    REQ --> OA2 --> GCU
    GCU -->|"bad/expired token"| E401
    GCU --> RR
    RR -->|"role rank too low"| E403
    RR -->|"rank ok"| HANDLER
```

### Key design decisions at this stage

| Decision | Why |
|----------|-----|
| Stateless JWT (no session table) | Verification is a pure cryptographic operation — no DB round-trip per request. Scales to many replicas. |
| Role rank encoded as integer | `require_role("analyst", "admin")` is `min_rank = 1`; admin (rank 2) passes automatically. No need to enumerate every superior role. |
| `require_role()` returns a FastAPI dependency | Routes self-document their access requirement in one line. The OpenAPI docs show it. |
| `python-jose` for JWT | Battle-tested library; supports HS256 (HMAC-SHA256) and RS256. Phase 3 uses HS256 with a shared secret. |

---

## Design at P3-2 · Demo Auth Routes

P3-2 creates the publicly reachable auth router. The core security module from P3-1 is now wrapped in HTTP endpoints.

```mermaid
flowchart TD
    subgraph router ["backend/app/api/auth.py  (prefix: /api/v1/auth)"]
        LOGIN["POST /token\nOAuth2PasswordRequestForm\n→ Token"]
        DEMO["GET /demo-token/{role}\n→ Token (dev only)"]
        ME["GET /me\n→ UserInfo\nrequires: any authenticated role"]
        ADMIN["GET /admin-only\nrequires: admin"]
        ANALYST["GET /analyst-only\nrequires: analyst | admin"]
    end

    subgraph users ["Hardcoded demo users (Phase 3)"]
        U1["viewer@nova.com / viewer123 / viewer"]
        U2["analyst@nova.com / analyst123 / analyst"]
        U3["admin@nova.com / admin123 / admin"]
    end

    subgraph security ["core/security.py (from P3-1)"]
        CT["create_access_token()"]
        GCU["get_current_user()"]
        RR["require_role()"]
    end

    LOGIN -->|"verifies against"| users
    LOGIN -->|"calls"| CT
    DEMO -->|"calls"| CT
    ME --> GCU
    ADMIN --> RR
    ANALYST --> RR
```

### Complete request map after P3-2

```mermaid
flowchart LR
    subgraph open ["No auth required"]
        H1["/health/live"]
        H2["/health/ready"]
        L["/api/v1/auth/token"]
        DT["/api/v1/auth/demo-token/{role}"]
    end

    subgraph any_auth ["Any authenticated role"]
        ME["/api/v1/auth/me"]
    end

    subgraph analyst_up ["analyst or admin only"]
        AO["/api/v1/auth/analyst-only\n(example)"]
    end

    subgraph admin_only ["admin only"]
        ADO["/api/v1/auth/admin-only\n(example)"]
    end
```

### Key design decisions at this stage

| Decision | Why |
|----------|-----|
| `GET /demo-token/{role}` exists | Allows the test suite and `make demo` to mint tokens without a real password flow. Removed in production. |
| Standard `OAuth2PasswordRequestForm` for login | FastAPI generates the correct OpenAPI `securitySchemes` automatically. The Swagger UI "Authorize" button works out of the box. |
| Hardcoded demo users (not DB) | Phase 3 has no DB migrations yet. Phase 12 replaces this with a `UserRepository` and bcrypt hashing. |

---

## Design at P3-3 · Redis Sliding-Window Rate Limiter

P3-3 adds `RateLimitMiddleware`. It wraps every request before it reaches a route handler.

```mermaid
flowchart TD
    subgraph rlmw ["RateLimitMiddleware  (rate_limit.py)"]
        RL_INIT["__init__(app, redis_client, limit)\ncreates or reuses Redis client"]
        RL_DISP["dispatch(request)\n1. zremrangebyscore(key, 0, now-60)\n2. count = zcard(key)\n3. if count ≥ limit → 429\n4. zadd(key, now)\n5. expire(key, 60)"]
    end

    subgraph redis ["Redis / fakeredis"]
        SS["Sorted Set\nkey: rl:{client_ip}\nmember: timestamp:request_id\nscore: unix_timestamp"]
    end

    subgraph response ["Response headers added"]
        RLH["X-RateLimit-Limit\nX-RateLimit-Remaining\n(+ Retry-After on 429)"]
    end

    REQ["HTTP Request"] --> RL_DISP
    RL_DISP <-->|"atomic ops"| SS
    RL_DISP -->|"over limit"| R429["429 Too Many Requests"]
    RL_DISP -->|"under limit"| HANDLER["Route Handler"]
    HANDLER --> RLH
```

### Sliding-window mechanics

```mermaid
gantt
    title Sliding window — 4 requests, limit=3, window=60s
    dateFormat  s
    axisFormat  %Ss

    section Redis sorted set
    req-1 (score=0)   :milestone, 0, 0s
    req-2 (score=10)  :milestone, 10, 0s
    req-3 (score=40)  :milestone, 40, 0s
    Request at t=61 — req-1 evicted, count=2 → ALLOWED :done, 61, 2s
    Request at t=55 — count=3 → REJECTED (429) :crit, 55, 2s
```

### Key design decisions at this stage

| Decision | Why |
|----------|-----|
| Sliding window (not fixed-window) | Fixed windows allow bursts at window boundaries. Sliding is smoother and fairer. |
| Redis sorted set (not counter) | Sorted set lets you evict only entries older than 60 s, giving a true sliding window. A counter only knows the total. |
| `limit` constructor override | Tests can inject `limit=3` without touching `@lru_cache` settings. No monkeypatching needed. |
| Key per IP, not per user | Phase 3 has no per-user rate limiting. Phase 11 will add per-user buckets once research sessions are live. |
| fakeredis in tests | `USE_FAKE_REDIS=true` by default. Tests pass offline with no Redis process. |

---

## Design at P3-4 · Audit Middleware and Middleware Ordering (Complete Phase 3 Picture)

P3-4 adds `AuditMiddleware` and locks in the middleware stack order.

### The complete middleware stack

```mermaid
flowchart TD
    subgraph request_path ["Incoming request (top → bottom)"]
        RCM["RequestContextMiddleware\n1st to touch request\nStamps X-Request-ID"]
        AUD["AuditMiddleware\n2nd\nLogs mutating requests (POST/PUT/PATCH/DELETE)"]
        RLM["RateLimitMiddleware\n3rd (innermost guard)\nRejects over-quota before any route runs"]
        ROUTE["Route handler\n(auth, health, research, ...)"]
    end

    subgraph response_path ["Outgoing response (bottom → top)"]
        R1["RateLimitMiddleware\nAdds X-RateLimit-* headers"]
        R2["AuditMiddleware\nLogs final status_code + duration_ms"]
        R3["RequestContextMiddleware\nCopies X-Request-ID to response header"]
    end

    RCM --> AUD --> RLM --> ROUTE
    ROUTE --> R1 --> R2 --> R3
```

### Why this ordering is a correctness requirement

```mermaid
flowchart LR
    subgraph correct ["Correct order"]
        C1["RequestContext → sets request.state.request_id"]
        C2["Audit → reads request.state.request_id  ✓"]
        C3["RateLimit → rejects cheap, 429 still has X-Request-ID  ✓"]
    end

    subgraph wrong ["Wrong order (audit before request-id)"]
        W1["Audit → reads request.state.request_id  ✗ AttributeError"]
        W2["RequestContext → sets request_id (too late)"]
    end

    C1 --> C2 --> C3
    W1 --> W2
```

### `add_middleware` call order vs runtime order

```mermaid
sequenceDiagram
    participant Code as main.py (startup)
    participant Stack as Middleware Stack

    Code->>Stack: add_middleware(RateLimitMiddleware)
    Note over Stack: innermost
    Code->>Stack: add_middleware(AuditMiddleware)
    Note over Stack: middle
    Code->>Stack: add_middleware(RequestContextMiddleware)
    Note over Stack: outermost ← Starlette reverses order

    Note over Stack: At runtime: Request hits RequestContextMiddleware first
```

Starlette's `add_middleware` builds the stack so that **the last added is the outermost** (first to handle requests). This is the opposite of the call order, which is why `RequestContextMiddleware` is the last `add_middleware` call but the first layer a request encounters.

### Complete Phase 3 architecture

```mermaid
flowchart TD
    subgraph client ["HTTP Client (browser / curl / TestClient)"]
        C1["Any request"]
    end

    subgraph middleware ["Middleware Stack  (backend/app/middleware/)"]
        RCM["request_context.py\nRequestContextMiddleware\n→ X-Request-ID on every req/resp"]
        AUD["audit.py\nAuditMiddleware\n→ structured log for POST/PUT/PATCH/DELETE"]
        RLM["rate_limit.py\nRateLimitMiddleware\n→ 429 when over RATE_LIMIT_PER_MINUTE"]
    end

    subgraph api ["API Routers  (backend/app/api/)"]
        HR["health.py\n/health/live, /health/ready"]
        AR["auth.py\n/api/v1/auth/token\n/api/v1/auth/demo-token/{role}\n/api/v1/auth/me\n/api/v1/auth/admin-only\n/api/v1/auth/analyst-only"]
    end

    subgraph core ["Core  (backend/app/core/)"]
        CFG["config.py\nSettings — JWT keys, rate limit, etc."]
        SEC["security.py\ncreate_access_token()\nget_current_user()\nrequire_role()"]
        RC["redis.py\nget_redis() — real or fakeredis"]
        LOG["logging.py\nStructured logger"]
    end

    subgraph stores ["Backing Stores"]
        RED["Redis / fakeredis\nrate-limit sorted sets"]
    end

    C1 --> RCM --> AUD --> RLM --> HR & AR
    AR --> SEC
    RLM --> RC --> RED
    AUD --> LOG
    AR --> CFG
    SEC --> CFG
```

### File map at the end of Phase 3

```mermaid
mindmap
  root((NovaEnterprise))
    backend
      app
        core
          config.py
          logging.py
          security.py
          redis.py
        api
          health.py
          auth.py
        middleware
          request_context.py
          rate_limit.py
          audit.py
        main.py
    tests
      conftest.py
      api
        test_auth.py
        test_rate_limit.py
      unit
        test_smoke.py
    pyproject.toml
    requirements.txt
    .env.example
    Makefile
```

---

## Design Principles Established in Phase 3

```mermaid
flowchart LR
    P3["Phase 3 Principles"]

    P3 --> A["Stateless auth\nJWT — no session table, no DB per request"]
    P3 --> B["Role hierarchy\nviewer < analyst < admin — one rank check covers all promotions"]
    P3 --> C["Shared rate limit\nRedis — consistent across all server replicas"]
    P3 --> D["Middleware order = correctness\nRequest-ID before Audit before RateLimit"]
    P3 --> E["Offline-first security\nfakeredis, fake JWT secret — no real services needed"]

    A -.->|"relied on by"| F["Every protected route in Phases 4–13"]
    B -.->|"relied on by"| G["require_role() throughout the codebase"]
    C -.->|"relied on by"| H["Production deployment (Phase 14)"]
    D -.->|"must not be changed in"| I["main.py middleware stack"]
```

---

## Evolution Summary

| Sub-task | What Exists | Runs? | Auth Enforced? | Rate Limited? | Audited? |
|----------|------------|-------|---------------|--------------|---------|
| Before Phase 3 | Health routes only | Yes | No | No | No |
| After P3-1 | JWT + RBAC logic | Yes (no routes yet) | Yes (internally) | No | No |
| After P3-2 | Auth routes wired | Yes, full auth flow | Yes (on example routes) | No | No |
| After P3-3 | Rate limiter active | Yes, 429 possible | Yes | Yes | No |
| After P3-4 | Audit middleware + correct order | Yes, production-grade | Yes | Yes | Yes |
