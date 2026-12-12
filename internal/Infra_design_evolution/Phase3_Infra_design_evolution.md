# Phase 3 — Infrastructure Design Evolution

> This document explains the infrastructure wiring, component routing, and networking
> introduced in Phase 3 (Identity and Request Guards). Each sub-task is illustrated with
> Mermaid diagrams and plain-language explanations.
>
> **Scope of Phase 3 infrastructure:** No Docker Compose yet (Phase 14). Phase 3 adds
> Redis as the first stateful backing service, plus a multi-layer middleware stack with a
> strict ordering contract.

---

## 1. What "Infrastructure" Means in Phase 3

| Phase 1–2 infrastructure | Phase 3 infrastructure adds |
|--------------------------|----------------------------|
| Process routing (port, entry point) | Redis connection (new external dependency) |
| Middleware stack (one layer) | Three-layer middleware stack with ordering |
| Env → Config → Logger wiring | JWT secret key propagation from config |
| Offline SQLite DB | fakeredis for offline testing of rate limits |

---

## 2. Infrastructure at P3-1 · Security Module Wiring

The security module reads `jwt_secret_key` and `jwt_algorithm` from `Settings`. At this stage the
wiring is entirely in-process — no new network services are introduced.

```mermaid
flowchart TD
    subgraph disk ["File System"]
        ENV[".env\nJWT_SECRET_KEY=change-me\nJWT_ALGORITHM=HS256\nJWT_EXPIRE_MINUTES=60"]
    end

    subgraph process ["Python Process"]
        subgraph core ["backend/app/core/"]
            CFG["config.py\nSettings\n@lru_cache"]
            SEC["security.py\ncreate_access_token()\nget_current_user()\nrequire_role()"]
        end
    end

    ENV -->|"pydantic-settings reads"| CFG
    CFG -->|"jwt_secret_key\njwt_algorithm\njwt_expire_minutes"| SEC
```

### JWT signing key flow

```mermaid
sequenceDiagram
    participant ENV as .env
    participant CFG as Settings (cached)
    participant SEC as security.py
    participant JOSE as python-jose

    ENV->>CFG: JWT_SECRET_KEY="change-me"
    Note over CFG: Loaded once at startup, cached forever

    SEC->>CFG: get_settings()
    CFG-->>SEC: Settings(jwt_secret_key="change-me")

    SEC->>JOSE: jwt.encode(payload, secret, algorithm="HS256")
    JOSE-->>SEC: "eyJhbGciOiJIUzI1NiIsInR5cCI6IkpXVCJ9..."

    Note over SEC, JOSE: Verification is symmetric — same key decodes the token
    SEC->>JOSE: jwt.decode(token, secret, algorithms=["HS256"])
    JOSE-->>SEC: {sub, role, exp}
```

**Production implication:** `JWT_SECRET_KEY` must be a long, random, secret value in production.
Rotating it invalidates all existing tokens (all users are logged out). This is a planned phase-out
strategy when you need to force a mass logout.

---

## 3. Infrastructure at P3-2 · Auth Router Wiring

P3-2 mounts the auth router on the FastAPI app. The OAuth2 token endpoint is now reachable at
`POST /api/v1/auth/token`.

```mermaid
flowchart TD
    subgraph app ["FastAPI Application"]
        MAIN["main.py\ncreate_app()"]
        subgraph routers ["Routers"]
            HR["health.py\n/health/live, /health/ready"]
            AR["auth.py\n/api/v1/auth/token\n/api/v1/auth/demo-token/{role}\n/api/v1/auth/me\n/api/v1/auth/admin-only\n/api/v1/auth/analyst-only"]
        end
    end

    subgraph openapi ["FastAPI auto-generated OpenAPI"]
        SWAGGER["Swagger UI (/docs)\nshows securitySchemes: OAuth2PasswordBearer\nlockpad on protected routes"]
    end

    MAIN -->|"include_router"| HR & AR
    AR -->|"OAuth2PasswordBearer\nconfig"| SWAGGER
```

### Client → server routing (P3-2 state)

```mermaid
flowchart LR
    CURL["curl / browser\nlocalhost:8001"]

    subgraph routes ["Routed by FastAPI"]
        R1["POST /api/v1/auth/token\n→ auth.login()"]
        R2["GET /api/v1/auth/demo-token/analyst\n→ auth.demo_token()"]
        R3["GET /api/v1/auth/me\n→ auth.me() [requires JWT]"]
        R4["GET /health/live\n→ health.liveness()"]
    end

    CURL -->|"HTTP"| R1
    CURL -->|"HTTP"| R2
    CURL -->|"HTTP + Bearer token"| R3
    CURL -->|"HTTP"| R4
```

---

## 4. Infrastructure at P3-3 · Redis Integration

P3-3 introduces **Redis** as the first real backing service. In development and testing, `fakeredis`
replaces it transparently.

```mermaid
flowchart TD
    subgraph process ["Python Process  (:8001)"]
        RLM["RateLimitMiddleware\n(wraps every request)"]
        RC["core/redis.py\nget_redis()\nreturns FakeRedis or redis.Redis"]
    end

    subgraph offline ["Offline / Test  (USE_FAKE_REDIS=true)"]
        FR["fakeredis.FakeRedis\nin-process, no network"]
    end

    subgraph production ["Production  (USE_FAKE_REDIS=false)"]
        RD["Redis Server\n:6379\nPersist sorted sets\nrate-limit buckets"]
    end

    RLM -->|"creates once at init"| RC
    RC -->|"USE_FAKE_REDIS=true"| FR
    RC -->|"USE_FAKE_REDIS=false"| RD
```

### Redis data model for rate limiting

```mermaid
erDiagram
    SORTED_SET {
        string key   "rl:{client_ip}  e.g. rl:192.168.1.1"
        string member "timestamp:request_object_id  e.g. 1744300321:139..."
        float  score  "unix timestamp of the request"
    }
```

Each entry in the sorted set is a single HTTP request. The score is the Unix timestamp of when it
arrived. Entries older than 60 seconds are removed before counting.

### Rate-limit operation sequence

```mermaid
sequenceDiagram
    participant CLT as Client (192.168.1.1)
    participant RLM as RateLimitMiddleware
    participant RED as Redis Sorted Set (rl:192.168.1.1)
    participant RTE as Route Handler

    CLT->>RLM: GET /health/live
    RLM->>RED: ZREMRANGEBYSCORE 0 (now-60)
    Note over RED: evict stale entries
    RLM->>RED: ZCARD
    RED-->>RLM: count=45
    RLM->>RED: ZADD {now:id → now}
    RLM->>RED: EXPIRE 60
    RLM->>RTE: forward request
    RTE-->>RLM: 200 OK
    RLM-->>CLT: 200 OK  X-RateLimit-Remaining: 74

    Note over CLT, RED: (after 120 requests in 60 s)

    CLT->>RLM: GET /health/live
    RLM->>RED: ZREMRANGEBYSCORE 0 (now-60)
    RLM->>RED: ZCARD
    RED-->>RLM: count=120
    RLM-->>CLT: 429 Too Many Requests  Retry-After: 60
    Note over RLM: Request never reaches route handler
```

### Multi-replica consistency

```mermaid
flowchart LR
    subgraph lb ["Load Balancer  (Phase 14)"]
        LB["nginx / AWS ALB"]
    end

    subgraph replicas ["App Replicas"]
        A1["FastAPI :8001"]
        A2["FastAPI :8001"]
        A3["FastAPI :8001"]
    end

    subgraph shared ["Shared Store"]
        RD["Redis\n(single truth for rate limits)"]
    end

    LB --> A1 & A2 & A3
    A1 & A2 & A3 -->|"ZREMRANGEBYSCORE / ZADD"| RD
```

If each replica used an in-memory counter instead of Redis, a client could bypass the 120 req/min
limit by round-robining across three replicas — effectively tripling the quota. Redis is shared, so
the limit holds regardless of which replica receives the request.

---

## 5. Infrastructure at P3-4 · Full Middleware Stack (Complete Phase 3 Picture)

P3-4 adds `AuditMiddleware` and fixes the final middleware ordering in `main.py`.

### The complete middleware wiring

```mermaid
flowchart TD
    CLIENT["HTTP Client"]

    subgraph app ["FastAPI Process  (:8001)"]
        subgraph mw_stack ["Middleware Stack (outermost → innermost)"]
            RCM["RequestContextMiddleware\n① Generates / propagates X-Request-ID UUID\n② Stores in request.state.request_id\n③ Copies to response header"]
            AUD["AuditMiddleware\n① Skips GET/HEAD/OPTIONS\n② On POST/PUT/PATCH/DELETE:\n   - reads request_id from state\n   - calls route\n   - logs method, path, status, duration_ms"]
            RLM["RateLimitMiddleware\n① Looks up client IP\n② Checks Redis sorted set\n③ 429 if over limit\n④ Otherwise proceeds\n⑤ Adds X-RateLimit-* headers"]
        end

        subgraph handlers ["Route Handlers"]
            HR["health.py"]
            AR["auth.py"]
        end
    end

    subgraph redis_layer ["Redis / fakeredis"]
        RED["Sorted sets\nrl:{ip}"]
    end

    subgraph log_sink ["Log Sink"]
        STDOUT["stdout (dev)\nJSON (prod)"]
    end

    CLIENT -->|"HTTP request"| RCM
    RCM -->|"passes to"| AUD
    AUD -->|"passes to"| RLM
    RLM -->|"on accept"| handlers
    RLM <-->|"ZADD / ZCARD"| RED
    AUD -->|"log entry"| STDOUT
```

### Request lifecycle through all four middleware layers

```mermaid
sequenceDiagram
    participant CLT as Client
    participant RCM as RequestContextMiddleware
    participant AUD as AuditMiddleware
    participant RLM as RateLimitMiddleware
    participant RTE as Route Handler
    participant RED as Redis

    CLT->>RCM: POST /api/v1/auth/token
    Note over RCM: generate X-Request-ID = uuid4()
    Note over RCM: request.state.request_id = "uuid-abc"

    RCM->>AUD: forward (method=POST → will audit)
    Note over AUD: record start = time.monotonic()

    AUD->>RLM: forward
    RLM->>RED: ZREMRANGEBYSCORE / ZCARD
    RED-->>RLM: count=10 (under limit)
    RLM->>RED: ZADD / EXPIRE

    RLM->>RTE: forward
    RTE-->>RLM: 200 {access_token: "eyJ..."}

    RLM-->>AUD: 200 + X-RateLimit headers
    Note over AUD: duration_ms = 23\nlog {request_id, POST, /api/v1/auth/token, 200, 23ms}

    AUD-->>RCM: 200
    Note over RCM: set response header X-Request-ID = "uuid-abc"
    RCM-->>CLT: 200 + X-Request-ID: uuid-abc
```

### Middleware order in `main.py` — the counter-intuitive rule

```mermaid
flowchart LR
    subgraph code ["main.py — call order"]
        C1["app.add_middleware(RateLimitMiddleware)   ← 1st call"]
        C2["app.add_middleware(AuditMiddleware)        ← 2nd call"]
        C3["app.add_middleware(RequestContextMiddleware) ← 3rd call"]
    end

    subgraph runtime ["Runtime — request hits in this order"]
        R1["RequestContextMiddleware  ← outermost (3rd added)"]
        R2["AuditMiddleware            ← middle (2nd added)"]
        R3["RateLimitMiddleware        ← innermost (1st added)"]
        ROUTE["Route Handler"]
    end

    C3 -.->|"becomes"| R1
    C2 -.->|"becomes"| R2
    C1 -.->|"becomes"| R3
    R1 --> R2 --> R3 --> ROUTE
```

**Rule:** Starlette middleware added **last** runs **first** on incoming requests. This is the standard Starlette/ASGI middleware wrapping model — each call to `add_middleware` wraps the existing app in a new outer layer.

### Environment variable propagation — full Phase 3 view

```mermaid
flowchart TD
    ENV[".env"]

    subgraph settings ["Settings (cached with @lru_cache)"]
        JK["jwt_secret_key"]
        JA["jwt_algorithm"]
        JE["jwt_expire_minutes"]
        FR["use_fake_redis"]
        RU["redis_url"]
        RL["rate_limit_per_minute"]
        ENV_T["environment (dev/prod)"]
        LL["log_level"]
    end

    ENV --> settings

    JK & JA & JE -->|"used by"| SEC["security.py"]
    FR & RU -->|"used by"| RC["redis.py"]
    RL -->|"used by"| RLM["RateLimitMiddleware"]
    ENV_T & LL -->|"used by"| LOG["logging.py / AuditMiddleware"]
```

---

## 6. Port and Process Map

```mermaid
flowchart LR
    subgraph dev ["Development (make backend)"]
        DEV_API["FastAPI + uvicorn\nlocalhost:8001\nreload=True"]
        DEV_REDIS["fakeredis\nin-process, no port"]
        DEV_API --- DEV_REDIS
    end

    subgraph test ["Tests (make test)"]
        TEST_TC["TestClient\nin-process, no port"]
        TEST_FAKEREDIS["fakeredis\nper-test instance"]
        TEST_TC --- TEST_FAKEREDIS
    end

    subgraph future ["Production (Phase 14)"]
        PROD_API["FastAPI container\n:8001"]
        PROD_REDIS["Redis container\n:6379"]
        PROD_API -->|"TCP"| PROD_REDIS
    end
```

---

## 7. Security Infrastructure Summary

```mermaid
flowchart TD
    subgraph threats ["Threats Mitigated in Phase 3"]
        T1["Unauthenticated access\n→ 401 (no JWT)"]
        T2["Insufficient privilege\n→ 403 (wrong role)"]
        T3["Quota abuse / DoS\n→ 429 (rate limiter)"]
        T4["Tampered tokens\n→ 401 (signature fails)"]
        T5["Expired tokens\n→ 401 (exp claim)"]
    end

    subgraph controls ["Controls Added"]
        C1["JWT + python-jose\nsigned with HS256"]
        C2["require_role() dependency\nrole rank check"]
        C3["RateLimitMiddleware\nsliding window, Redis"]
        C4["JWT signature verification\njose.jwt.decode()"]
        C5["JWT exp claim\nauto-checked by jose"]
    end

    T1 --> C1
    T2 --> C2
    T3 --> C3
    T4 --> C4
    T5 --> C5
```
