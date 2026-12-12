# API Contract — NovaEnterprise Research Platform

> **Version:** 0.1.0  
> **Base URL:** `http://localhost:8001`  
> **Auth scheme:** Bearer JWT (obtain via `POST /api/v1/auth/token` or `GET /api/v1/auth/demo-token/{role}`)  
> **Every response** carries `X-Request-ID` (UUID v4).

---

## 1. Global Conventions

| Convention | Detail |
|------------|--------|
| Auth header | `Authorization: Bearer <jwt>` |
| Content type | `application/json` on all POST/PUT bodies |
| Error envelope | `{"detail": "<message>"}` (FastAPI default) |
| Paging | Query params `skip` (default 0) and `limit` (default 50, max 200) |
| Timestamps | ISO-8601 UTC strings, e.g. `2024-10-15T14:32:01Z` |
| IDs | String UUIDs (v4) unless noted |

### Standard error codes

| HTTP Status | Meaning |
|-------------|---------|
| 400 | Validation failure (bad input) |
| 401 | Missing or invalid token |
| 403 | Valid token but role insufficient |
| 404 | Resource not found |
| 422 | Pydantic schema error |
| 429 | Rate limit exceeded (`Retry-After` header set) |

---

## 2. Auth Routes (`/api/v1/auth`)

### `POST /api/v1/auth/token`

Standard OAuth2 password flow. Body is `application/x-www-form-urlencoded`.

**Request body:**
```
username=analyst@nova.com&password=analyst123
```

**Response `200`:**
```json
{
  "access_token": "eyJhbGci...",
  "token_type": "bearer",
  "role": "analyst"
}
```

---

### `GET /api/v1/auth/demo-token/{role}`

Returns an instant JWT for `viewer`, `analyst`, or `admin`. Development/demo only.

**Path params:** `role` — one of `viewer`, `analyst`, `admin`

**Response `200`:**
```json
{
  "access_token": "eyJhbGci...",
  "token_type": "bearer",
  "role": "viewer"
}
```

**Response `400`:** Invalid role name.

---

### `GET /api/v1/auth/me`

Returns the identity encoded in the current JWT.

**Auth required:** any role.

**Response `200`:**
```json
{
  "sub": "analyst@nova.com",
  "role": "analyst"
}
```

---

## 3. Health Routes

### `GET /health/live`

Kubernetes liveness probe. No auth required.

**Response `200`:** `{"status": "ok"}`

---

### `GET /health/ready`

Readiness probe — checks all backing services.

**Response `200`:**
```json
{
  "status": "ready",
  "checks": {
    "llm": "ok (fake)",
    "vector_store": "ok (memory)",
    "graph_store": "ok (memory)",
    "redis": "ok (fakeredis)"
  }
}
```

If any non-critical service is down, `status` becomes `"degraded"` and the failing key shows an error message.

---

## 4. Browse Routes — Customers (`/api/v1/customers`)

**Minimum role:** `viewer`

### `GET /api/v1/customers`

List all customers with optional pagination.

**Query params:**
| Param | Type | Default | Description |
|-------|------|---------|-------------|
| `skip` | int | 0 | Offset |
| `limit` | int | 50 | Max items (≤ 200) |
| `tier` | str | — | Filter: `enterprise`, `mid-market`, `smb` |

**Response `200`:**
```json
{
  "items": [
    {
      "id": "cust-001",
      "name": "Acme Corp",
      "tier": "enterprise",
      "industry": "Financial Services",
      "contact_email": "ops@acme.com"
    }
  ],
  "total": 10
}
```

---

### `GET /api/v1/customers/{id}`

Get a single customer by ID.

**Response `200`:** Customer object (same shape as list items).  
**Response `404`:** `{"detail": "Customer not found"}`

---

## 5. Browse Routes — Incidents (`/api/v1/incidents`)

**Minimum role:** `viewer`

### `GET /api/v1/incidents`

**Query params:**
| Param | Type | Default | Description |
|-------|------|---------|-------------|
| `skip` | int | 0 | Offset |
| `limit` | int | 50 | Max items |
| `service` | str | — | Filter by service name |
| `severity` | str | — | Filter: `P1`, `P2`, `P3` |
| `status` | str | — | Filter: `open`, `resolved` |
| `quarter` | str | — | Filter: `Q1`, `Q2`, `Q3`, `Q4` |

**Response `200`:**
```json
{
  "items": [
    {
      "id": "inc-001",
      "title": "Payments API latency spike",
      "service": "Payments API",
      "severity": "P1",
      "status": "resolved",
      "started_at": "2024-07-15T09:00:00Z",
      "resolved_at": "2024-07-15T12:30:00Z",
      "impacted_customers": ["cust-001", "cust-003"]
    }
  ],
  "total": 12
}
```

---

### `GET /api/v1/incidents/{id}`

Get a single incident by ID.

**Response `200`:** Incident object (same shape as list items).  
**Response `404`:** `{"detail": "Incident not found"}`

---

## 6. Browse Routes — Decisions (`/api/v1/decisions`)

**Minimum role:** `viewer`

Decisions include Architecture Decision Records (ADRs) and postmortems.

### `GET /api/v1/decisions`

**Query params:**
| Param | Type | Default | Description |
|-------|------|---------|-------------|
| `skip` | int | 0 | Offset |
| `limit` | int | 50 | Max items |
| `decision_type` | str | — | Filter: `adr`, `postmortem`, `policy` |
| `service` | str | — | Filter by service name |

**Response `200`:**
```json
{
  "items": [
    {
      "id": "adr-001",
      "title": "Adopt async task processing for research workflow",
      "decision_type": "adr",
      "service": "Research Platform",
      "created_at": "2024-06-01T00:00:00Z",
      "summary": "Use FastAPI BackgroundTasks with a future Celery migration path."
    }
  ],
  "total": 8
}
```

---

### `GET /api/v1/decisions/{id}`

Get a single decision by ID.

**Response `200`:** Decision object.  
**Response `404`:** `{"detail": "Decision not found"}`

---

## 7. Browse Routes — Graph Entities (`/api/v1/graph`)

**Minimum role:** `viewer`

### `GET /api/v1/graph/entities`

**Query params:**
| Param | Type | Default | Description |
|-------|------|---------|-------------|
| `skip` | int | 0 | Offset |
| `limit` | int | 50 | Max items |
| `label` | str | — | Filter: `Service`, `Team`, `Customer`, `Incident`, `Employee` |

**Response `200`:**
```json
{
  "items": [
    {
      "id": "svc-payments",
      "label": "Service",
      "name": "Payments API",
      "properties": {"status": "active", "owner_team": "Payments Team"},
      "neighbor_count": 12
    }
  ],
  "total": 85
}
```

---

### `GET /api/v1/graph/entities/{id}`

Get a single graph entity with its direct neighbors.

**Response `200`:**
```json
{
  "id": "svc-payments",
  "label": "Service",
  "name": "Payments API",
  "properties": {"status": "active"},
  "neighbor_count": 12,
  "neighbors": [
    {
      "id": "team-payments",
      "label": "Team",
      "name": "Payments Team",
      "properties": {},
      "neighbor_count": 8
    }
  ]
}
```

**Response `404`:** `{"detail": "Entity not found"}`

---

## 8. Research Routes (`/api/v1/research`)

### `POST /api/v1/research`

Start a new research session.

**Minimum role:** `analyst`

**Request body:**
```json
{
  "question": "Which customers were impacted by the Payments API last quarter?"
}
```

Validation: `question` must be 5–2000 characters.

**Response `202`:**
```json
{
  "session_id": "uuid-...",
  "status": "pending",
  "message": "Research session created. Poll GET /api/v1/research/{session_id} for progress."
}
```

The workflow runs as a background task. The endpoint **always** returns 202 immediately.

---

### `GET /api/v1/research`

List research sessions for the current user.

**Minimum role:** `viewer`

**Query params:** `skip` (default 0), `limit` (default 20)

**Response `200`:**
```json
{
  "items": [
    {
      "id": "uuid-...",
      "question": "Which customers...",
      "status": "completed",
      "created_at": "2024-10-15T14:30:00Z",
      "completed_at": "2024-10-15T14:30:07Z",
      "answer": "Three enterprise customers were impacted...",
      "strategies_used": ["graph", "sql", "vector"],
      "evidence_count": 9,
      "sub_question_count": 4,
      "corrective_rounds": 0,
      "verification_ratio": 1.0
    }
  ],
  "total": 3
}
```

---

### `GET /api/v1/research/{session_id}`

Get a single research session, including the final answer when complete.

**Minimum role:** `viewer`

**Response `200`:** Session object (same shape as list items).  
**Response `404`:** `{"detail": "Session not found"}`

The frontend should poll this endpoint every 2 seconds until `status` is `completed` or `failed`.

#### Status lifecycle

```
pending → running → completed
                 ↘ failed
```

---

### `GET /api/v1/research/{session_id}/events`

Get the ordered list of workflow node execution events.

**Minimum role:** `viewer`

**Response `200`:**
```json
{
  "session_id": "uuid-...",
  "events": [
    {
      "id": "evt-001",
      "session_id": "uuid-...",
      "node_name": "analyze_query",
      "started_at": "2024-10-15T14:30:00.100Z",
      "completed_at": "2024-10-15T14:30:00.450Z",
      "duration_ms": 350,
      "payload": {
        "intent": "incident_investigation",
        "entities": ["Payments API"],
        "time_range": "last_quarter"
      },
      "error": null
    }
  ],
  "total": 13
}
```

**Response `404`:** Session not found.

---

## 9. Rate Limiting

All routes enforce a **sliding-window rate limit** of `RATE_LIMIT_PER_MINUTE` (default 120) requests per client per minute.

**Response headers on every request:**
```
X-RateLimit-Limit: 120
X-RateLimit-Remaining: 118
```

**When limit exceeded — `429`:**
```
Retry-After: 60
X-RateLimit-Limit: 120
X-RateLimit-Remaining: 0
```

---

## 10. Polling Contract (Frontend ↔ Backend)

The frontend polls `GET /api/v1/research/{id}` every 2 seconds to show progress.

```
t=0s   POST /api/v1/research          → 202  status=pending
t=2s   GET  /api/v1/research/{id}     → 200  status=running
t=4s   GET  /api/v1/research/{id}     → 200  status=running
t=6s   GET  /api/v1/research/{id}     → 200  status=completed  (answer present)
t=6s   GET  /api/v1/research/{id}/events → 200  (13 events)
```

The frontend **stops polling** when status is `completed` or `failed`.
