# Phase 3 — Interview Q&A

> All possible interview questions arising from Phase 3 (Identity and Request Guards), with model
> answers. Questions are grouped by topic and difficulty. Use these to prepare for technical, design,
> and behavioural rounds.

---

## Section 1 · JWT Authentication

---

**Q1. What is a JSON Web Token (JWT), and why does this application use it instead of session cookies?**

**A.** A JWT is a compact, URL-safe string that carries a set of *claims* — `sub` (subject/user), `role`, and `exp` (expiry) — and is cryptographically *signed*. The signature guarantees that the token was issued by this server and has not been tampered with.

| Dimension | Session cookie | JWT |
|-----------|--------------|-----|
| Where state lives | Server (session DB / Redis) | The token itself |
| DB call per request | Yes (look up session) | No (verify signature only) |
| Horizontal scaling | Requires shared session store | Stateless — any replica works |
| Revocation | Instant (delete session row) | Only at expiry (or block-list) |

This application is designed for horizontal scaling (multiple FastAPI replicas in Phase 14). JWTs mean every replica can verify any token independently — no shared session table is needed.

---

**Q2. What is in the JWT payload for this application?**

**A.** Three claims:

```json
{
  "sub": "analyst@nova.com",
  "role": "analyst",
  "exp": 1744303921
}
```

- `sub` — the subject (the user's email address). Standard JWT claim.
- `role` — the user's access level: `viewer`, `analyst`, or `admin`. Custom claim.
- `exp` — expiry as a Unix timestamp. `python-jose` enforces this automatically on decode.

The payload is **base-64 encoded, not encrypted**. Anyone who has the token can read the payload. Never put secrets (passwords, credit card numbers) in JWT claims.

---

**Q3. How does the server verify a JWT without hitting the database?**

**A.** JWT uses a *symmetric signature* (HS256 — HMAC-SHA256). The server signs the payload with `JWT_SECRET_KEY` when it creates the token. When a request arrives, `python-jose` re-computes the signature from the payload and the same secret key. If the computed signature matches the one in the token, the token is genuine. If someone altered the payload (e.g., changed `"role": "viewer"` to `"role": "admin"`), the signature would not match and `jose.JWTError` is raised → 401.

The only requirement is that `JWT_SECRET_KEY` is kept secret on the server. If it leaks, anyone can forge tokens.

---

**Q4. What is HS256, and what would RS256 give you that HS256 does not?**

**A.**

- **HS256** (HMAC-SHA256): symmetric — the same secret key signs and verifies. Simple. Both operations require the secret. If you have multiple services that need to *verify* tokens, they all need a copy of the secret.
- **RS256** (RSA-SHA256): asymmetric — a *private key* signs the token; a *public key* verifies it. Services that only verify tokens need only the public key, which is safe to share.

For Phase 3 (single service, one secret), HS256 is simpler and correct. For a microservices architecture where many downstream services need to verify tokens without being able to issue them, RS256 is better.

---

**Q5. What happens when a JWT expires?**

**A.** When `python-jose` decodes the token, it checks the `exp` claim against the current UTC time. If `exp` is in the past, it raises `JWTError`, which is caught in `get_current_user()` and re-raised as a `401 Unauthorized`. The client must re-authenticate (call `POST /api/v1/auth/token` again) to get a fresh token.

`jwt_expire_minutes` (default: 60) controls how long tokens last. Shorter expiry = more security (stolen tokens go stale faster). Longer expiry = better UX (users are not forced to log in frequently).

---

## Section 2 · Role-Based Access Control (RBAC)

---

**Q6. Explain the role hierarchy and why it matters.**

**A.** There are three roles in ascending order:

```
viewer (rank 0) < analyst (rank 1) < admin (rank 2)
```

The hierarchy means `require_role("analyst", "admin")` does not need to list `admin` explicitly — it computes `min_rank = 1` and accepts any role with rank ≥ 1. An admin (rank 2 ≥ 1) passes. A viewer (rank 0 < 1) is rejected with 403.

This prevents the classic mistake of listing roles individually and forgetting to add `admin` to a new privileged route. Admin can always do anything a lower role can do.

---

**Q7. How does `require_role()` work as a FastAPI dependency?**

**A.** `require_role()` is a **dependency factory** — it is a function that returns a FastAPI dependency (another async function). Usage:

```python
@router.get("/analyst-only")
async def handler(user: Annotated[TokenData, Depends(require_role("analyst", "admin"))]):
    ...
```

FastAPI's dependency injection system calls `require_role("analyst", "admin")` at application startup, which returns `_dependency` (a coroutine function). At request time, FastAPI calls `_dependency`, which in turn calls `get_current_user()` to decode the JWT, then checks the role rank. If the check fails, it raises `HTTPException(403)` before the route handler ever runs.

The result: **every protected route is protected in one line**, with no boilerplate. The OpenAPI docs also show the security requirement automatically.

---

**Q8. A viewer tries to call `POST /api/v1/research` (start a research session, Phase 11). Walk through the entire request lifecycle.**

**A.**

1. The client sends `POST /api/v1/research` with `Authorization: Bearer <viewer-JWT>`.
2. `RequestContextMiddleware` stamps a UUID as `X-Request-ID`.
3. `AuditMiddleware` notes method=POST, records start time.
4. `RateLimitMiddleware` checks Redis — count is below 120, adds entry.
5. The route handler has `Depends(require_role("analyst", "admin"))`.
6. FastAPI calls `get_current_user()` → decodes JWT → `TokenData(sub=..., role="viewer")`.
7. `require_role` computes `min_rank = 1`; viewer rank = 0 < 1 → raises `HTTPException(403)`.
8. Response is `403 Forbidden {"detail": "Role 'viewer' cannot access this resource..."}`.
9. `AuditMiddleware` logs method=POST, path=/api/v1/research, status=403.
10. `RequestContextMiddleware` adds `X-Request-ID` to the response header.

The viewer's request is logged, rate-counted, traced, and rejected — all correctly.

---

**Q9. How would you add a new role (e.g., `ops`) without breaking existing routes?**

**A.**

1. Add `"ops"` to the `ROLES` tuple in `security.py` at the appropriate position (rank).
2. Update `_ROLE_RANK` automatically (it is built from `ROLES`).
3. Add `"ops"` to the `_DEMO_USERS` dict in `auth.py` for testing.
4. Any route that calls `require_role("analyst", "admin")` will also accept `"ops"` if it has rank ≥ 1 — or not, if it has rank < 1.

Existing routes do not change. The `require_role` min-rank logic handles it transparently.

---

## Section 3 · Rate Limiting

---

**Q10. What is the difference between a fixed-window and sliding-window rate limiter? Why did you choose sliding?**

**A.**

**Fixed window** — divide time into fixed 60-second buckets (e.g., 00:00–01:00, 01:00–02:00). Each bucket has a counter. Reset at the boundary.

Problem: a client can send 120 requests at 00:59 and 120 more at 01:01 — 240 requests in 2 seconds, with no violation recorded. This is the *boundary burst* problem.

**Sliding window** — always look at the most recent 60 seconds from *now*. No fixed boundaries.

```
t=0:   [req1, req2, ... req120]   count=120 → limit hit
t=61:  req1 is now 61s old → evicted. count=119 → allowed
```

The sliding window is smoother and fairer. It is implemented here with a Redis sorted set where each member is timestamped. The `ZREMRANGEBYSCORE` command atomically removes expired entries before counting.

---

**Q11. Why does the rate limiter use a Redis sorted set instead of a simple Redis string counter?**

**A.**

A simple `INCR`/`EXPIRE` counter only tells you *how many requests in this minute*. It has no memory of *when* each request arrived. You cannot do a true sliding window with a plain counter — you can only do a fixed window.

A **sorted set** stores one entry per request with the timestamp as the score. This lets you:
- Remove entries older than 60 seconds with `ZREMRANGEBYSCORE key 0 (now-60)`.
- Count remaining entries with `ZCARD`.

The sorted set is O(log N) for inserts and O(M + log N) for range removal — both fast for N < 1000 (typical requests-per-minute).

---

**Q12. The `RateLimitMiddleware` has a `limit` constructor parameter. Why is this better than monkeypatching `get_settings()` in tests?**

**A.** `get_settings()` is decorated with `@lru_cache`, which caches the return value forever in the process. Even if you monkeypatch `get_settings` in the module where it is defined, any module that imported it before the patch retains the old reference.

The `limit` override is an explicit parameter passed at construction time. The middleware stores it as `self._limit_override`. In `dispatch()`, `self._limit_override or get_settings().rate_limit_per_minute` uses the override when present. This is:

1. **Explicit** — the test is clear about what it is overriding.
2. **Reliable** — no dependency on import order or cache state.
3. **Composable** — you can create two middleware instances with different limits in the same test.

The rule of thumb: prefer constructor injection for testability over relying on module-level globals, even when wrapped with `@lru_cache`.

---

**Q13. How does the rate limiter behave when multiple server replicas run behind a load balancer?**

**A.** All replicas connect to the same Redis instance. When a request arrives at replica A, it performs `ZREMRANGEBYSCORE` and `ZADD` on the shared sorted set for that client IP. When the next request arrives at replica B, it reads the same sorted set — which already includes the entry from replica A.

Result: the rate limit is consistent across all replicas. Without a shared store, each replica would have its own counter and the effective limit would multiply by the number of replicas.

---

## Section 4 · Audit Middleware

---

**Q14. What is an audit log and why is it important in an enterprise system?**

**A.** An audit log is an append-only record of every action that *changed* system state. It answers the question: "who did what, to which resource, and when?"

Audit logs are important for:
- **Security forensics** — if a document was deleted without authorisation, the audit log shows who did it.
- **Compliance** — regulations like GDPR, SOC 2, and HIPAA require evidence that data was accessed and changed only by authorised parties.
- **Debugging** — the audit log plus the request ID let you reconstruct exactly what happened during an incident.
- **Accountability** — the system can prove it only performed approved operations (CLAUDE.md invariant #10).

---

**Q15. Why does the audit middleware only log POST, PUT, PATCH, and DELETE? Why not GET?**

**A.** Only *state-changing* operations are audited because:

1. **Volume** — a research platform might serve thousands of `GET /health/ready` and `GET /api/v1/research/{id}` polls per minute. Logging all of them would flood the audit log with noise that obscures real events.
2. **Relevance** — read operations are observable from access logs (which all web servers produce anyway). Audit logs are specifically for *mutations*.
3. **Privacy** — logging every `GET` would record when users read sensitive documents, which might not be desirable or legal.

The standard for enterprise audit logs is CRUD: Create (POST), Update (PUT/PATCH), Delete (DELETE) are audited. Reads may be audited separately (access logs) or only for specific sensitive resources (a future `@audit_read` decorator).

---

**Q16. The audit middleware reads `request.state.request_id`. What would happen if `RequestContextMiddleware` were removed from the stack?**

**A.** `request.state` is a plain namespace. If `RequestContextMiddleware` is not in the stack, `request.state.request_id` is never set. `getattr(request.state, "request_id", "unknown")` would return `"unknown"` (the default) rather than raising an `AttributeError`.

The audit entry would still be written, but the `request_id` field would be `"unknown"`, making it impossible to correlate the audit entry with the trace logs from that request. The system degrades gracefully (no crash) but loses traceability.

This is why the middleware ordering contract from P3-4 is critical: `RequestContextMiddleware` must be the outermost layer.

---

## Section 5 · Middleware Architecture

---

**Q17. Starlette middleware is added with `add_middleware()`. Explain why the last-added middleware runs first.**

**A.** Each `add_middleware(X)` call wraps the current app object in a new middleware layer. The first call wraps the route handlers; the second call wraps the first layer; and so on. The result is an *onion*:

```
app.add_middleware(A)   →  app = A(route_handlers)
app.add_middleware(B)   →  app = B(A(route_handlers))
app.add_middleware(C)   →  app = C(B(A(route_handlers)))
```

An incoming request hits `C` first (the outermost wrapper), then `B`, then `A`, then the route handler. So the **last-added** middleware is the **outermost** and runs **first** on requests.

In `main.py`:
```python
app.add_middleware(RateLimitMiddleware)      # innermost
app.add_middleware(AuditMiddleware)          # middle
app.add_middleware(RequestContextMiddleware) # outermost — runs first on requests
```

---

**Q18. What is `BaseHTTPMiddleware` and what trade-off does it involve?**

**A.** `BaseHTTPMiddleware` is Starlette's helper class for writing middleware as Python coroutines. You subclass it and implement `async def dispatch(self, request, call_next)`. `call_next` runs all subsequent layers and the route handler.

**Trade-off:** `BaseHTTPMiddleware` buffers the response body, which introduces a small memory overhead for large responses. For streaming responses (Server-Sent Events, large file downloads), this can cause issues. The alternative is writing a "pure ASGI" middleware, which is more complex but avoids buffering.

For this application's response sizes (JSON payloads, never streaming in Phase 3), `BaseHTTPMiddleware` is the right choice.

---

**Q19. How would you add per-user rate limiting instead of per-IP rate limiting?**

**A.** Currently the bucket key is `rl:{client_ip}`. To rate-limit per authenticated user:

1. Decode the JWT inside `RateLimitMiddleware.dispatch()` before checking the bucket.
2. If decoding succeeds, use `rl:user:{sub}` as the key.
3. If there is no token (unauthenticated request), fall back to `rl:ip:{client_ip}`.

This requires importing `security.py` from the middleware, which is allowed (middleware can import from `core`). The only complication is that `get_current_user()` raises `HTTPException` for invalid tokens — you would need to call `jwt.decode()` directly in a try/except inside the middleware, rather than using the FastAPI dependency.

---

## Section 6 · Testing Strategy

---

**Q20. The rate-limit tests inject `limit=3` via a constructor parameter instead of using `monkeypatch`. Explain the full reasoning.**

**A.**

The root cause of the difficulty is `@lru_cache` on `get_settings()`. Once called, it returns the same `Settings` object forever in the process — even if you replace the `get_settings` function in its own module, other modules that imported it before the patch hold the original reference.

**Approaches compared:**

| Approach | Works? | Why |
|----------|--------|-----|
| `monkeypatch.setattr("backend.app.core.config.get_settings", ...)` | No | `rate_limit.py` imported `get_settings` before the patch; it has the old reference |
| `monkeypatch.setattr("backend.app.middleware.rate_limit.get_settings", ...)` | Yes | Patches the reference in the module that uses it |
| `RateLimitMiddleware(app, limit=3)` | Yes (chosen) | No patching — explicit injection at construction time |

The constructor injection approach is chosen because it is:
- **Explicit** — the test parameter is visible in the fixture code.
- **Reusable** — you can create two middleware instances with different limits without any global state.
- **Framework-agnostic** — it does not depend on pytest's monkeypatch or import machinery.

---

**Q21. The `test_auth.py` suite uses a `session`-scoped `client` fixture. What does that mean and why?**

**A.** A `scope="session"` fixture is created once for the entire test session and shared across all tests. The FastAPI `TestClient` spins up the full ASGI app stack — routing, middleware, dependency injection — which takes non-trivial time.

If the client were `scope="function"` (one per test), that startup cost would be paid 32 times. With `scope="session"`, it is paid once.

The trade-off: tests share the same app instance, so any app-level state (e.g., the in-memory fakeredis in `RateLimitMiddleware`) is shared. This is why the rate-limit tests use `_make_tight_app()` to build a *fresh* app with a *fresh* fakeredis for each test — they cannot rely on the shared `client` fixture because they need isolated state.

---

## Section 7 · Security and Production Concerns

---

**Q22. What are the security risks of storing `JWT_SECRET_KEY=change-me-in-production` and not changing it?**

**A.** If the secret is predictable or publicly known:

1. Anyone can forge a JWT for any user and any role — including `admin`.
2. There is no cryptographic guarantee that the token was issued by this server.
3. An attacker with access to any leaked token (network sniff, log file) can forge elevated-privilege tokens.

In production, `JWT_SECRET_KEY` must be a cryptographically random string of at least 32 bytes (256 bits), generated once and stored in a secret manager (AWS Secrets Manager, HashiCorp Vault, Kubernetes Secrets). It must not appear in git history, log files, or error messages.

---

**Q23. How would you revoke a JWT before it expires?**

**A.** JWTs are stateless — the server does not store a list of valid tokens. To revoke one before `exp`:

**Option 1 — Block list (simplest)**
Add a Redis set `revoked_tokens`. On logout, add the JWT's `jti` (JWT ID) claim to the set with a TTL equal to the token's remaining lifetime. In `get_current_user()`, check whether the token's `jti` is in the block list.

**Option 2 — Short expiry + refresh tokens**
Set `JWT_EXPIRE_MINUTES=15`. Issue a long-lived *refresh token* (stored in a DB). The client uses the refresh token to get new access tokens. To revoke access, delete the refresh token row.

**Option 3 — Token generation counter**
Store `token_version` per user in the DB. Include it in the JWT. On verify, check that the `token_version` in the JWT matches the DB. To invalidate all tokens for a user, increment the counter.

For Phase 3 (60-minute expiry, internal enterprise use), no revocation is implemented. The acceptable risk is that a stolen token is valid for up to 60 minutes. This is a documented trade-off.

---

**Q24. What is the `python-multipart` dependency used for?**

**A.** `OAuth2PasswordRequestForm` in FastAPI reads the username and password from an HTTP **form body** (`application/x-www-form-urlencoded`), not a JSON body. FastAPI requires `python-multipart` to parse form data. Without it, `POST /api/v1/auth/token` raises a 422 error.

This is a standard OAuth2 requirement — the token endpoint must accept form data, not JSON, so it is compatible with standard OAuth2 clients (browsers, Postman, curl).

---

**Q25. Describe three things you would change before deploying Phase 3 to production.**

**A.**

1. **Replace hardcoded demo users with a real user repository and bcrypt password hashing.** The current `_DEMO_USERS` dict in `auth.py` is a development shortcut. Production needs a `users` table (Phase 2 models), `passlib[bcrypt]` for password storage, and `GET /api/v1/auth/demo-token/{role}` removed or feature-flagged off.

2. **Use an asymmetric key pair (RS256) instead of a shared secret (HS256).** This allows downstream services to verify tokens using the public key without having access to the signing private key. The private key lives only in the auth service.

3. **Store `JWT_SECRET_KEY` in a secrets manager (AWS Secrets Manager / Vault), not in `.env`.** The settings class would read it via the secrets manager SDK at startup, never from a file on disk. Rotation is then safe and audited.
