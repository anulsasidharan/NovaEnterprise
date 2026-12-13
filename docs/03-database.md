# 03 – Database: Relational + Graph

## What are we building?

Two schemas for the same enterprise: a **relational** one (records, chunks, sessions, audit) and a
**graph** one (entities and how they connect). Plus the rules for keeping them consistent.

## Why?

The canonical question needs both. "What incidents occurred in Q2?" is a filtered scan – relational.
"Which customers did those incidents impact, and who owns the service?" is a traversal – graph. Modelling
the same facts twice is a deliberate trade, and students should understand why and what it costs.

## Which concept does it teach?

Polyglot data modelling: choosing a store by *access pattern*, projecting join tables into relationships,
and keeping one store authoritative (Postgres) with the other derived (Neo4j) so they cannot drift.

---

## 1. Relational schema (21 tables)

```mermaid
erDiagram
    TEAMS ||--o{ EMPLOYEES : "employs"
    TEAMS ||--o{ SERVICES : "owns"
    TEAMS ||--o{ PROJECTS : "runs"
    TEAMS ||--o{ DECISIONS : "owner_team_id"
    EMPLOYEES ||--o| TEAMS : "lead_employee_id"
    CUSTOMERS ||--o{ CUSTOMER_SERVICES : ""
    SERVICES ||--o{ CUSTOMER_SERVICES : ""
    SERVICES ||--o{ INCIDENTS : "affected"
    INCIDENTS ||--o{ INCIDENT_CUSTOMERS : ""
    CUSTOMERS ||--o{ INCIDENT_CUSTOMERS : ""
    CUSTOMERS ||--o{ TICKETS : "raised"
    SERVICES ||--o{ TICKETS : "about"
    INCIDENTS ||--o{ TICKETS : "linked"
    DECISIONS ||--o{ DECISION_INCIDENTS : ""
    INCIDENTS ||--o{ DECISION_INCIDENTS : ""
    DOCUMENTS ||--o{ DOCUMENT_CHUNKS : "chunked into"
    RESEARCH_SESSIONS ||--o{ RESEARCH_QUERIES : "issued"
    RESEARCH_SESSIONS ||--o{ WORKFLOW_EVENTS : "emitted"
    PROFILES ||--o{ RESEARCH_SESSIONS : "asked by"
    PROFILES ||--o{ USER_MEMORY : "remembers"
```

Grouped by purpose:

| Group | Tables | Notes |
|---|---|---|
| Organisation | `teams`, `employees` | `teams.lead_employee_id` → `employees.id` |
| Commercial | `customers`, `customer_services` | `customer_services` is `(Customer)-[:USES]->(Service)` in table form |
| Technical | `services`, `projects` | `services.owning_team_id`; `projects.service_ids` is a JSON array |
| Operations | `incidents`, `incident_customers`, `tickets` | `incident_customers.impact_minutes` is the edge property |
| Governance | `decisions`, `decision_incidents` | `decisions.document_slug` links an ADR to its document |
| Knowledge | `documents`, `document_chunks` | `documents.injection_flagged`, `.entities`, `.relationships` (JSON) |
| Workflow | `research_sessions`, `research_queries`, `workflow_events`, `approval_requests` | `research_sessions.state` holds the whole session JSON |
| Memory | `user_memory`, `organizational_memory` | two of the four scopes (see `09-memory.md`) |
| Platform | `profiles`, `audit_logs` | `profiles.id` matches the Supabase `auth.users` id |

Portability rules used throughout `backend/app/models/entities.py`:

- `String(36)` primary keys, not a database-specific UUID type.
- `JSON`, never `JSONB`, so the same models run on SQLite and Postgres.
- ISO date strings compare correctly in both engines, which is why `incidents.started_at` is indexed and
  the SQL templates filter with `>= :start AND < :end`.

## 2. Graph model (Neo4j)

Seven node labels and seven seeded relationship types, built by `rag/graph_seed.py`:

```text
(Customer)-[:USES]->(Service)             35 edges
(Service)-[:OWNED_BY]->(Team)              8
(Employee)-[:MEMBER_OF]->(Team)           20
(Incident)-[:AFFECTED]->(Service)         12
(Incident)-[:IMPACTED]->(Customer)        29
(Decision)-[:ADDRESSES]->(Incident)       10
(Project)-[:IMPROVES]->(Service)           7
                                    ─────────
seeded total: 70 nodes, 121 relationships
```

Ingestion adds one more, so the live graph is larger than the seed:

```text
(Document)-[:MENTIONS]->(Customer|Service|Team|Incident|Decision|Project|Employee)
```

After documents are ingested, `/health/ready` reports `memory (85 nodes, 260 edges)` – the extra 15 nodes
are the documents and the extra edges are their `MENTIONS`.

The traversal that answers the hardest part of the canonical question is one line:

```cypher
MATCH p=(s:Service {name: $service})<-[:AFFECTED]-(i:Incident)-[:IMPACTED]->(c:Customer)
WHERE ($start IS NULL OR i.started_at >= $start) AND ($end IS NULL OR i.started_at < $end)
RETURN p
```

In SQL that is a three-way join through two junction tables; in vectors it is not expressible at all.

## 3. How the two stores relate

```text
sample_data/*.json
      │
      ├──► PostgreSQL / SQLite      (authoritative records)   services/seed_service.py
      │
      └──► Neo4j / in-memory graph  (derived relationships)   rag/graph_seed.py
                    ▲
sample_data/documents/*.md ──► chunks ──► Qdrant / in-memory vectors
                    │                     rag/ingest.py
                    └──► (Document)-[:MENTIONS]->(Entity)
```

Rules that keep them from drifting:

1. **Postgres is authoritative.** The graph is always rebuilt from the same JSON / tables, never edited by hand.
2. **Ids are shared.** `svc-payments-api` is the primary key in `services`, the `id` property in Neo4j, and the
   node id in the API and the UI. One id space means evidence from SQL and evidence from the graph can be
   joined by a human reading the answer.
3. **The graph is disposable.** `make seed-graph` clears and rebuilds it (`MATCH (n) DETACH DELETE n` at the
   top of `database/neo4j/seed.cypher`).
4. **No writes at query time.** Every read path is validated read-only (`validate_sql`, `validate_read_only_cypher`).

## 4. Supabase / Postgres files

| File | Purpose |
|---|---|
| `database/schema.sql` | the 21 tables with indexes and `updated_at` triggers |
| `database/rls_policies.sql` | enables RLS on every table and adds policies |
| `database/seed.sql` | a small subset for a fresh Supabase project |
| `database/migrations/README.md` | how to evolve the schema safely |
| `database/neo4j/seed.cypher` | 200 lines, generated; paste into Neo4j Browser |
| `database/neo4j/README.md` | local container vs Neo4j Aura |

RLS uses a helper so policies read naturally:

```sql
create or replace function app_role() returns text
language sql stable as $$
  select coalesce(
    nullif(current_setting('request.jwt.claims', true), '')::jsonb -> 'app_metadata' ->> 'role',
    'viewer'
  );
$$;
```

The backend connects with the **service role** key and bypasses RLS because it enforces RBAC itself; RLS
is what protects rows when a browser talks to Supabase directly with the anon key.

## Files to open

- `backend/app/models/entities.py` – all 21 models
- `database/schema.sql`, `database/rls_policies.sql`
- `rag/graph_seed.py` – `edge()` and the seven relationship builders
- `rag/graph_store.py` – the `CYPHER` template dictionary
- `database/neo4j/seed.cypher`

## Command to run

```bash
make seed          # relational tables from sample_data
make seed-graph    # graph + regenerates database/neo4j/seed.cypher
make ingest        # documents -> chunks -> vectors -> MENTIONS edges
```

Inspect SQLite without extra tools:

```bash
.venv/Scripts/python.exe -c "import sqlite3;c=sqlite3.connect('data/enterprise.db');\
print(c.execute('select count(*) from incidents').fetchone(),\
c.execute('select count(*) from document_chunks').fetchone())"
```

## What students should observe

`make seed-graph` prints the shape of the graph:

```text
graph seeded: 70 nodes, 121 relationships
```

and `make ingest` shows the pipeline's own counters:

```text
ingested documents: {'documents': 15, 'chunks': 69, 'entities': 152, 'relationships': 80, 'flagged': 1}
```

`flagged: 1` is `vendor-note-processor-update.md` – the hostile document was indexed, not obeyed.

## Modification students can try

Add a `(Team)-[:DEPENDS_ON]->(Service)` relationship: extend `rag/graph_seed.py`, add a traversal helper
plus a `CYPHER` entry in `rag/graph_store.py`, and expose it in `GraphAgent.choose_traversal`. Re-run
`make seed-graph` and query the new edge from `/knowledge-graph`.

## Common errors

- Editing `sample_data/*.json` without reseeding → run `make seed && make seed-graph`, or delete `data/enterprise.db`.
- Running `seed.cypher` against a Neo4j database that matters: line 2 deletes everything. It is a *seed* script.
- `GRAPH_STORE=neo4j` with no password set → authentication failure; the compose file sets `NEO4J_AUTH=neo4j/${NEO4J_PASSWORD:-password}`.
- Expecting `JSONB` operators to work on SQLite. Keep queries engine-neutral.

## Production extension

Keep the graph in sync incrementally instead of rebuilding: emit change events from the relational writes
(triggers, logical replication, or an outbox table) and apply them as `MERGE` statements. Add Neo4j
constraints and indexes for every label you query by name.
