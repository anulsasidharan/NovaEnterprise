# Phase 6 — RAG Pipeline: Plain-English Explanation

> **Audience:** Interview boards and recruiters with no technical background.
> **Goal:** Explain what was built in Phase 6 and *why* it matters, as if explaining to a smart
> friend who has never coded.

---

## Where We Left Off

By the end of Phase 5, our research platform had:
- **A building with walls, electricity, filing cabinets, and a keycard reader** (Phases 1–3).
- **A catalogue of incidents and customers** (Phase 4 — browse routes).
- **An AI brain that can understand and reason about language** (Phase 5 — LLM providers + schemas).

But there was still a critical missing piece: the brain had nothing to read. The platform could not
actually *find* relevant information. If someone asked "What caused the Payments API outage?", the
system could not look anything up — it had no library, no filing system for documents, and no way
to search through data.

**Phase 6 builds the library — the entire retrieval infrastructure.** It answers: "Given a
question, how does the system find the right evidence from thousands of documents, database records,
and relationship maps — and how does it do it safely?"

---

## The Three Ways to Find Information

The research platform needs to answer questions that cannot be answered with a single search.
Consider the canonical question:

> "Which customers were impacted by the Payments API last quarter, what incidents occurred,
> which teams own those services, and what decisions were taken to prevent recurrence?"

Each part requires a *different kind of search*:

| Sub-question | What kind of information? | Search method |
|---|---|---|
| Which customers were impacted? | Relationships between entities | **Graph search** (like following links) |
| What incidents occurred? | Structured database records | **SQL search** (like a spreadsheet filter) |
| Which teams own these services? | More relationships | **Graph search** again |
| What decisions prevent recurrence? | Documents + relationships | **Hybrid search** (documents + graph) |

Phase 6 builds all three search methods and makes them work together.

---

## The Five Sub-Tasks

| Task | Simple Explanation |
|------|--------------------|
| P6-1 · Document Parsing and Chunking | Chop long documents into bite-sized pieces the AI can read |
| P6-2 · Vector Store | Build a searchable library of document "meanings" using numbers |
| P6-3 · Graph Store | Build a relationship map — who owns what, what broke what, who was affected |
| P6-4 · Hybrid Retriever | Combine two search methods and merge their results intelligently |
| P6-5 · SQL Retrieval | Search the database safely using locked-down templates |

---

## Task by Task

### P6-1 — Document Parsing and Chunking (Chopping Documents into Pieces)

#### The Problem It Solves

Imagine a library where the books are postmortem reports, architecture decisions, runbooks, and
policies. Each document might be 5–20 pages long. When someone asks a question, you do not want
to give the AI the entire 20-page document — that would be slow and expensive.

Instead, you *chop* each document into small, overlapping pieces called **chunks**. Each chunk is
roughly 500 characters long — about a paragraph. When a question is asked, the system finds the
most relevant paragraphs, not the most relevant whole document.

```
"Payments API Q4 2023 Postmortem" (full document)
  ↓ parse
"# Postmortem\n\nThe Payments API experienced..."
  ↓ chunk
  Chunk 1: "The Payments API experienced a severe latency spike during Black Friday..."
  Chunk 2: "Root cause: connection pool exhaustion. The pool had a maximum of 20 connections..."
  Chunk 3: "Corrective actions: 1. Circuit breaker added. 2. Pool size increased to 100..."
```

Each chunk is stored with a pointer back to its source file, so the final answer can include
a citation like: *"This came from payments-postmortem-q4-2023.md, paragraph 3."*

#### The Overlap Trick

Consecutive chunks overlap slightly (about 64 characters). This prevents an answer from being
split across two chunks. If a key sentence lands at the boundary, it appears in both chunks,
so at least one of them will be found.

---

### P6-2 — Vector Store (The Semantic Library)

#### How Do You Search for Meaning, Not Just Words?

Traditional keyword search fails for questions like:
- *"What caused the payment failure?"* — but the document says *"connection pool exhaustion triggered cascading timeouts."*

These share no common words, yet they are about the same thing. **Vector search** solves this by
turning both the question and the documents into numbers that capture *meaning*.

#### How It Works

Imagine mapping every word and phrase onto a giant map, where words with similar meanings appear
close together:

```
"payment failure"     ●  ← very close to each other
"transaction error"   ●

"good weather today"  ●  ← far away from payments
```

The vector store converts every document chunk into a list of 1,536 numbers (a **vector** or
**embedding**). When you search, your question is also converted to a vector, and the store finds
the chunks whose numbers are closest to your question's numbers.

#### The Architecture

The vector store is built as a **protocol** (a contract) with two adapters:

```
VectorStoreService (the contract / protocol)
  ├── InMemoryVectorStore  ← VECTOR_STORE=memory  (default, works offline)
  └── QdrantVectorStore    ← VECTOR_STORE=qdrant   (production, cloud-hosted)
```

The search algorithm uses **cosine similarity** — it measures the angle between two vectors. A
small angle (numbers close together) = high relevance. The store returns the top-N most relevant
chunks as `Evidence` objects.

> **Interview point:** "The vector store is behind a protocol. The agent code never imports Qdrant
> directly — it calls `get_vector_store()`. Switching from in-memory to Qdrant is a one-line config
> change. We can run the entire platform, including vector search, with zero external services."

---

### P6-3 — Graph Store (The Relationship Map)

#### What Is a Knowledge Graph?

Imagine a web of sticky notes pinned to a wall, with strings connecting them:

```
[Payments API] ──owns──► [Payments Team]
[Payments API] ◄──affects── [Incident: Q4 2023 latency spike]
[Incident: Q4 2023] ──impacted──► [Acme Corp]
[Incident: Q4 2023] ──impacted──► [GlobalRetail Group]
```

This is a **knowledge graph**: entities (service, team, customer) connected by relationships
(owns, affects, impacted). To answer *"which customers were impacted by the Payments API?"*,
you just follow the arrows: Payments API → incidents → customers.

#### Typed Traversals — Safe by Construction

A key safety requirement is: **the system never runs arbitrary queries the AI makes up**. Instead,
it only runs pre-approved, typed traversal functions. These are like stored procedures — a fixed
set of questions the graph is allowed to answer:

| Traversal function | Equivalent Cypher query |
|---|---|
| `get_service_customers("Payments API")` | `MATCH (s:Service {name:"Payments API"})<-[:AFFECTS]-(i:Incident)-[:IMPACTED]->(c:Customer) RETURN c,i` |
| `get_service_owners("Payments API")` | `MATCH (s:Service {name:"Payments API"})-[:OWNED_BY]->(t:Team) RETURN t` |
| `get_service_incidents("Payments API")` | `MATCH (i:Incident)-[:AFFECTS]->(s:Service {name:"Payments API"}) RETURN i` |
| `get_related_decisions("Payments API")` | `MATCH (s:Service {name:"Payments API"})-[:HAS_DECISION]->(d:Decision) RETURN d` |

Each function also returns its Cypher string, so the UI can show the analyst exactly what query
was run — full transparency.

#### The Seed Data

The in-memory graph store is pre-loaded with the NovaEnterprise universe:
- **85 nodes**: 8 services, 6 teams, 10 customers, 12 incidents, 12 decisions, 20 employees,
  6 projects, 15 tickets
- **260 edges**: OWNED_BY, AFFECTS, IMPACTED, WORKS_FOR, HAS_DECISION, DEPENDS_ON, RELATES_TO, ASSIGNED_TO, USES, RESPONDED_TO

> **Interview point:** "The graph relationships are encoded as typed traversals. We wrote the
> Cypher templates ourselves — the AI never generates or runs Cypher. This is safe by construction:
> you cannot inject a malicious graph query because there is no path for user input to become a
> query. Each traversal also returns its equivalent Cypher string for full audit trail."

---

### P6-4 — Hybrid Retriever (Two Searches Are Better Than One)

#### Why Combine Two Search Methods?

Neither semantic search nor keyword search is perfect alone:

| Approach | Good at | Bad at |
|---|---|---|
| **Semantic (vector) search** | Finds conceptually related content | Misses specific technical terms (incident IDs, product names) |
| **BM25 keyword search** | Finds exact terms (inc-001, "Payments API") | Misses synonyms and paraphrases |

The hybrid retriever uses **both** and merges the results using a mathematically principled method.

#### BM25 — The Classic Keyword Algorithm

**BM25** (Best Match 25) is the same algorithm that powers Elasticsearch and Google's early search
engines. It ranks documents by how often the query terms appear, adjusted for:
- How rare the term is across all documents (rarer = more valuable)
- How long the document is (penalises long documents that just happen to mention the term once)

The entire BM25 implementation is in pure Python — no external library needed. It runs entirely
in memory, offline, with no network required.

#### RRF — Merging Two Ranked Lists

After getting ranked lists from both semantic search and BM25, the system needs to combine them
into one final ranking. It uses **Reciprocal Rank Fusion (RRF)** — a standard technique from
information retrieval research.

The formula is simple: a document that ranks highly in *both* lists gets a very high final score.
A document that only appears in one list gets a moderate score. Documents that appear in neither
get nothing.

```
Semantic ranking:    [Payments API postmortem, Circuit breaker ADR, Runbook, ...]
BM25 ranking:        [Circuit breaker ADR, Payments API postmortem, ...]

RRF fusion result:   [Payments API postmortem (appeared in both!), Circuit breaker ADR, ...]
```

> **Interview point:** "We implemented BM25 from scratch in pure Python and combined it with
> semantic search using Reciprocal Rank Fusion. RRF is robust and parameter-free — you do not
> need to tune weights. Documents that rank highly in both methods get a multiplicative boost,
> which consistently outperforms either method alone."

---

### P6-5 — SQL Retrieval (Safe Database Search)

#### The Security Problem with SQL and AI

If you let an AI write SQL and run it directly, bad things can happen:
- The AI might accidentally write a query that deletes data
- A malicious document might contain a prompt injection that tricks the AI into writing `DROP TABLE`
- The AI might query tables it should not have access to

The solution is a two-layer safety system:

**Layer 1: SQL Templates** — The system has a fixed set of pre-written, human-reviewed queries.
The AI picks which template to use and provides the parameters, but cannot change the SQL itself.

```
Template: "incidents_by_service"
  SQL: SELECT id, title, service, severity FROM incidents WHERE lower(service) = lower(:service)
  Parameters: { "service": "Payments API" }
  
Result: safe, structured, parameterised SQL
```

**Layer 2: `validate_sql()`** — Before any SQL is executed (including AI-generated additions),
it passes through a validator that:
1. Checks the query starts with `SELECT` (read-only)
2. Rejects any `INSERT`, `UPDATE`, `DELETE`, `DROP`, `CREATE` etc.
3. Rejects semicolons (prevents chaining two statements)
4. Checks every table name is in the approved list

```
validate_sql("DROP TABLE incidents")        → raises ValueError: "SQL must begin with SELECT"
validate_sql("SELECT * FROM users")         → raises ValueError: "users not in allowed schema"
validate_sql("SELECT id FROM incidents")    → passes ✓
```

This is **defence in depth**: even if a future phase allows the AI to suggest SQL, it must pass
the validator before execution. The templates are always safe. The validator is a backstop.

---

## How Phase 6 Fits the Big Picture

```
Phase 1:  Skeleton     → Config, Logging, Health
Phase 2:  Persistence  → Database and seed data
Phase 3:  Security     → Login, roles, rate limiting
Phase 4:  API Contract → Browse routes, research polling API
Phase 5:  AI Layer     → LLM providers + Fake AI + Evidence schema
Phase 6:  RAG Pipeline → Vector, SQL, and graph retrieval  ← YOU ARE HERE
Phase 7:  Guardrails   → SQL injection, prompt injection protection
Phase 8:  Memory       → Conversation and session memory
Phase 9:  Rules        → Deterministic routing and agent rules
Phase 10: Workflow     → The 13-step research pipeline nodes
Phase 11: Orchestration → LangGraph wiring everything together
```

**Phase 6 is the retrieval foundation.** Without it:
- Phase 9 cannot route sub-questions to the right retriever (there are no retrievers)
- Phase 10 cannot execute the retrieval node (the node has nothing to call)
- The canonical question cannot produce evidence (there is no document, graph, or SQL search)
- The demo cannot show evidence items (nothing has been retrieved)

The three retrieval methods built here produce exactly the same `Evidence` shape — the data
contract established in Phase 5. The citation system built in Phase 10 works seamlessly because
every retriever speaks the same language.

---

## Three Things to Say in an Interview

1. **"The graph store uses typed traversals — a fixed set of human-written functions that also
   return their equivalent Cypher queries. The AI never writes or executes Cypher. This makes
   graph access safe by construction, not by policy, while still giving the analyst full
   visibility into what query ran."**
   This shows you understand safety-by-design and auditability.

2. **"The hybrid retriever combines semantic vector search with a pure-Python BM25 keyword
   search, merged using Reciprocal Rank Fusion. BM25 catches exact technical terms that the
   embedding model misses; semantic search catches conceptual matches BM25 misses. Neither alone
   is sufficient; both together are demonstrably better."**
   This shows you understand retrieval quality and information retrieval theory.

3. **"The SQL retrieval has a two-layer safety model: templates that are always safe, plus a
   `validate_sql()` validator that blocks any read-write or DDL statement. This means even if a
   future feature allows the AI to suggest SQL additions, they cannot cause damage — the validator
   is an enforcement point, not a recommendation."**
   This shows you understand defence in depth and trust boundaries.
