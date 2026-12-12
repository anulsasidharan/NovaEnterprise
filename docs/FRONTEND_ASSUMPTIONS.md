# Frontend Assumptions — NovaEnterprise Research Platform

> This document records every guarantee the backend makes to the frontend **beyond** the HTTP shape
> in `docs/API_CONTRACT.md`. If the backend changes any item here, the frontend must be updated too.
> Any change here must also update `API_CONTRACT.md`.

---

## 1. Auth and Session Handling

| Assumption | Guarantee |
|------------|-----------|
| Token expiry | `JWT_EXPIRE_MINUTES` defaults to 60. The frontend may store the token in memory and must re-authenticate on a 401. |
| Role in token | The `role` field in the JWT payload is always one of `viewer`, `analyst`, `admin`. No other values exist. |
| Demo tokens | `GET /api/v1/auth/demo-token/{role}` always works in development (non-production) mode and returns an immediately usable token. |
| `/me` stability | `GET /api/v1/auth/me` always returns `{sub, role}` — no additional fields that could cause schema errors. |

---

## 2. Request IDs

Every response — including `4xx` and `5xx` — carries an `X-Request-ID` header.

- If the request includes `X-Request-ID`, the same value is echoed back.
- Otherwise a UUID v4 is generated and returned.

The frontend should log this header on errors so support can trace the request in backend logs.

---

## 3. Research Session Polling

### Poll frequency

The frontend polls `GET /api/v1/research/{id}` every **2 seconds**.

### Terminal states

The frontend **must stop polling** when `status` is `completed` or `failed`. These states are final — a session never transitions out of them.

### Status field values

The `status` field in a session response is exactly one of:

| Value | Meaning |
|-------|---------|
| `pending` | Workflow has been scheduled but has not started yet |
| `running` | Workflow is executing |
| `completed` | Workflow finished and `answer` is populated |
| `failed` | Workflow encountered an unrecoverable error |

No other values will appear.

### Answer presence

When `status == "completed"`:
- `answer` is a non-empty string.
- `strategies_used` is a non-empty list (at least one of `vector`, `sql`, `graph`).
- `evidence_count` ≥ 1.

When `status != "completed"`, `answer` may be `null`.

### Evidence count in events

The events endpoint (`GET /api/v1/research/{id}/events`) is populated **after** the session reaches `running`. When status is `pending`, the events array may be empty.

---

## 4. Browse Endpoints — Data Guarantees

### Pagination

All list endpoints return `{items: [...], total: N}`.
- `total` is the full count, not just the page count.
- `items` is never `null` — it is an empty array `[]` when nothing matches.

### ID stability

Entity IDs (`cust-001`, `inc-003`, `adr-007`, etc.) are stable. The frontend may bookmark or link to these IDs. They are not re-assigned on seed or restart.

### Customer tiers

The `tier` field is exactly one of: `enterprise`, `mid-market`, `smb`. No other values.

### Incident severity

The `severity` field is exactly one of: `P1`, `P2`, `P3`.

### Incident status

The `status` field on incidents is exactly one of: `open`, `resolved`.

### Decision types

The `decision_type` field is exactly one of: `adr`, `postmortem`, `policy`.

### Graph entity labels

The `label` field on graph entities is one of: `Service`, `Team`, `Customer`, `Incident`, `Employee`, `Decision`. The frontend knowledge-graph page uses these labels to colour nodes.

### Neighbor depth

`GET /api/v1/graph/entities/{id}` returns **direct neighbors only** (depth 1). Multi-hop traversal is not exposed through the browse API — it happens inside the research workflow.

---

## 5. Error Shape

All errors from FastAPI follow the shape:
```json
{"detail": "<human-readable string>"}
```

Validation errors from Pydantic follow:
```json
{
  "detail": [
    {"loc": ["body", "question"], "msg": "...", "type": "..."}
  ]
}
```

The frontend should display `detail` to the user for `4xx` errors and a generic message for `5xx`.

---

## 6. HTTP Methods per Role

| Endpoint | viewer | analyst | admin |
|----------|--------|---------|-------|
| `GET /health/*` | ✅ | ✅ | ✅ |
| `GET /api/v1/customers` | ✅ | ✅ | ✅ |
| `GET /api/v1/incidents` | ✅ | ✅ | ✅ |
| `GET /api/v1/decisions` | ✅ | ✅ | ✅ |
| `GET /api/v1/graph/entities` | ✅ | ✅ | ✅ |
| `GET /api/v1/research` | ✅ | ✅ | ✅ |
| `GET /api/v1/research/{id}` | ✅ | ✅ | ✅ |
| `GET /api/v1/research/{id}/events` | ✅ | ✅ | ✅ |
| `POST /api/v1/research` | ❌ 403 | ✅ | ✅ |

---

## 7. Response Time Expectations (Offline Mode)

| Operation | Expected latency |
|-----------|-----------------|
| Browse list endpoints | < 100 ms |
| Browse detail endpoints | < 100 ms |
| `POST /api/v1/research` (202) | < 200 ms |
| Full research workflow (`make demo`) | ~7 s (fake provider) |

The frontend should show a loading spinner on research sessions from `pending` → `running` → `completed`.

---

## 8. CORS

The backend allows CORS from `http://localhost:3001` (the Next.js dev server). No additional origins are whitelisted in development mode.

---

## 9. Date and Time Handling

- All timestamps are **UTC** and formatted as ISO-8601 strings.
- The frontend must display them in the user's local time zone.
- The `quarter` filter on incidents uses the fiscal calendar defined in `sample_data/organizational_memory.json`. Q4 = October–December.

---

## 10. Graph Shape Stability

The graph shape guaranteed by this contract:

```
(Service) -[:OWNED_BY]-> (Team)
(Service) -[:AFFECTED]-> (Incident)
(Incident) -[:IMPACTED]-> (Customer)
(Employee) -[:MEMBER_OF]-> (Team)
(Decision) -[:APPLIES_TO]-> (Service)
```

The frontend knowledge-graph browser depends on these **exact relationship types**. Do not rename them without also updating the frontend's edge-label rendering.

---

## 11. Known Gaps (Phase 4 → Later Phases)

| Feature | Will be added in |
|---------|-----------------|
| `POST /api/v1/documents` — document upload | Phase 12 |
| `DELETE /api/v1/documents/{id}` — delete with approval | Phase 12 |
| `GET /api/v1/research/{id}/citations` — citation detail | Phase 11 |
| Memory scope endpoints | Phase 8 |
| Graph Cypher explorer (`analyst` only) | Phase 13 |
