# Phase 6 — Interview Q&A

> All possible interview questions arising from Phase 6 (RAG Pipeline), with model answers.
> Questions are grouped by topic and difficulty. Use these to prepare for technical, design,
> and behavioural rounds.

---

## Section 1 · RAG and Retrieval Fundamentals

---

**Q1. What does RAG stand for, and why do you need it in this platform?**

**A.** RAG stands for **Retrieval-Augmented Generation**. It is a pattern where, before the AI
generates an answer, the system first *retrieves* relevant evidence from a data source and passes
that evidence to the AI as context.

Without RAG, the AI would have to answer purely from its training data — which does not include
NovaEnterprise's incident history, internal ADRs, or specific customer relationships. With RAG,
the AI is grounded in the actual company data: postmortem documents, incident records, and the
knowledge graph. The answers are cited, verifiable, and specific to the organisation's reality.

---

**Q2. What are the three retrieval strategies used in this platform?**

**A.** The platform uses three distinct retrieval strategies, chosen per sub-question at runtime:

| Strategy | Mechanism | Best for |
|----------|-----------|---------|
| `vector` | Semantic (embedding) search | Conceptual questions about documents |
| `sql` | Parameterised SQL templates | Structured questions about incidents, customers |
| `graph` | Typed graph traversals | Relationship questions (who owns what, who was impacted) |
| `hybrid` | Semantic + BM25 + RRF | Multi-faceted questions needing both concepts and facts |

The routing decision is made by the `route_retrieval` node (Phase 9/10) for each sub-question
independently. The canonical question requires all three strategies simultaneously, which is why
a single fixed retriever would not work.

---

**Q3. What is a document chunk, and why do you chunk documents instead of indexing them whole?**

**A.** A chunk is a short excerpt of a document — typically 300–600 characters, roughly one
paragraph. Documents are chunked for three reasons:

1. **Context length:** AI models have a maximum number of tokens they can receive. A 10-page
   postmortem would exceed the limit; 10 chunks of 500 characters each would not.

2. **Relevance precision:** When a user asks about connection pool exhaustion, you want to return
   the paragraph about connection pools, not the entire postmortem. A chunk-level match is a
   more precise citation than a document-level match.

3. **Embedding quality:** Shorter texts produce more precise semantic vectors. An embedding of
   10 pages averages out all the topics discussed; an embedding of one paragraph is specific to
   that paragraph's meaning.

The 64-character overlap between consecutive chunks prevents an answer from being split across
a chunk boundary.

---

**Q4. What is an embedding vector, and what is cosine similarity?**

**A.** An embedding vector is a list of numbers (e.g., 1,536 floats) that represents the
*semantic meaning* of a piece of text. Similar meanings produce similar vectors; dissimilar
meanings produce very different vectors.

Cosine similarity measures the angle between two vectors. If two vectors point in almost the same
direction (small angle), they are similar — cosine similarity close to 1.0. If they point in
opposite directions, it is close to -1.0. For retrieval, we convert the query to a vector and
find the stored document chunks whose vectors have the highest cosine similarity to the query.

```
query_vec · doc_vec
─────────────────────  ← this is cosine similarity
|query_vec| × |doc_vec|
```

When vectors are unit-normalised (magnitude = 1.0, as in our fake embeddings), cosine similarity
reduces to a simple dot product.

---

## Section 2 · Vector Store

---

**Q5. Why is the vector store behind a protocol instead of importing Qdrant directly?**

**A.** For the same reason `get_llm()` is behind a factory: **to decouple the agent code from the
backing technology**.

If `retriever.py` imported `qdrant_client` directly, then:
- Running tests would require Qdrant to be running (or a mock)
- Switching to Pinecone later would require changing every file that imports the Qdrant client
- The agent code would need to know Qdrant API details instead of just calling `search()`

With the protocol (`VectorStoreService`), the agent calls `search(query, top_k)` and receives a
list of `Evidence` objects — it does not care whether the answer came from a Python list or a
Qdrant cluster. The concrete adapter is chosen once in `get_vector_store()` based on the
`VECTOR_STORE` environment variable.

This is the **Liskov Substitution Principle** in practice: the in-memory store and the Qdrant
store are interchangeable anywhere the protocol is expected.

---

**Q6. How does the in-memory vector store handle the cosine similarity calculation?**

**A.** For each stored chunk, the store computes the dot product between the query vector and the
chunk's vector, divided by the product of their magnitudes. Since the fake embeddings produce
unit-normalised vectors (magnitude = 1.0), this reduces to just the dot product.

The implementation does a **linear scan** over all stored chunks — O(n) per query. For the sample
dataset of ~70 chunks, this is fast enough. For a production dataset of millions of chunks, a
proper Approximate Nearest Neighbour (ANN) index (like Qdrant's HNSW graph) is essential. That is
exactly what the Qdrant adapter provides — the protocol ensures the swap is transparent.

---

**Q7. How does the vector store ensure scores are always in [0, 1]?**

**A.** Cosine similarity for real embeddings can range from -1.0 to 1.0. The store clamps the
score using `max(0.0, min(1.0, score))` before creating the `Evidence` object. This matches the
`ge=0.0, le=1.0` constraint on the `Evidence.score` field, which Pydantic enforces at creation
time.

For the fake embeddings (SHA-256-based), the vectors are unit-normalised but not constrained to
the positive hemisphere, so cosine similarity can in theory be negative. The clamp ensures
downstream code never receives a negative score, which would confuse the RRF fusion step.

---

## Section 3 · Graph Store and Typed Traversals

---

**Q8. What is a knowledge graph, and why is it useful for the canonical question?**

**A.** A knowledge graph represents entities (people, services, incidents) and the **relationships**
between them (owns, affects, impacted). It is useful when the question asks not "what is X" but
"how is X related to Y?"

For the canonical question:
- *"Which customers were impacted?"* — requires following a 3-hop path:
  `Payments API ← affects — Incident — impacted → Customer`
- *"Which teams own the service?"* — requires a 1-hop path:
  `Payments API — owned_by → Payments Team`

A SQL database could answer the second question with a JOIN, but the first requires a multi-hop
traversal that is natural in a graph and awkward in relational SQL. The knowledge graph is
genuinely the right tool for relationship queries.

---

**Q9. Why do you use typed traversals instead of letting the AI generate Cypher queries?**

**A.** For safety and correctness. CLAUDE.md invariant 2 states: "Graph access goes through
typed traversals that also return their Cypher. Do not run free-form generated Cypher."

If the AI generated Cypher:
1. **Safety:** A malicious document could inject a Cypher command (`MERGE`, `DELETE`) via prompt
   injection. The injected query would run against the production graph.
2. **Correctness:** The AI might generate syntactically correct but semantically wrong Cypher
   that returns no results, or returns results for the wrong entity.
3. **Auditability:** Free-form queries are hard to audit. Typed traversal functions have fixed,
   human-reviewed logic.

Each traversal function takes typed parameters (a service name) and executes a fixed traversal.
It also returns its equivalent Cypher string for display — the analyst can see exactly what query
ran, without that query ever being AI-generated.

---

**Q10. How does the graph store handle the case when a service is not found?**

**A.** Each traversal method calls `_find_service(service_name)` which does a case-insensitive
name lookup. If the service is not found, the method returns an empty list of Evidence and the
Cypher string (with the service name substituted in):

```python
svc = self._find_service(service_name)
if svc is None:
    return [], cypher  # empty evidence, but cypher is still returned for observability
```

This is **graceful degradation**: the sub-question that relied on the graph traversal will have
no evidence, which the `check_missing_evidence` node (Phase 10) will detect and potentially
trigger corrective retrieval for. The workflow does not crash; it adapts.

---

**Q11. The graph has 85 nodes and 260 edges. How is this seeded?**

**A.** The seed data is in two pure Python functions in `graph_store.py`:
- `_build_seed_nodes()` → 85 `GraphNode` objects (services, teams, customers, incidents,
  decisions/ADRs, employees, projects, tickets)
- `_build_seed_edges()` → 260 `GraphEdge` triples (from_id, relation, to_id)

`InMemoryGraphStore.__init__()` calls `_seed()` which loads both into `self._nodes` (a dict)
and `self._edges` (a list). This runs once at startup, in the same Python process, with no
network or file I/O.

The seed data matches the NovaEnterprise universe defined in `backend/app/api/browse.py` — the
same 10 customers, 12 incidents, and 8 services appear in both places.

---

## Section 4 · Hybrid Retriever and BM25

---

**Q12. What is BM25, and why did you implement it from scratch instead of using a library?**

**A.** BM25 (Best Match 25) is a classic probabilistic ranking function used by Elasticsearch,
Apache Solr, and early Google. It ranks documents by term frequency adjusted for document length
and term rarity across the corpus.

The implementation from scratch uses only Python standard library modules (`re`, `math`,
`collections`) — no extra installation required. This is important because:
1. The offline-first invariant requires `make test` to work with no packages beyond those in
   `requirements.txt`
2. BM25 is well-understood and compact — the full implementation is ~50 lines
3. External BM25 libraries often require a persistent index file; the in-process version
   rebuilds from the candidate set at query time (acceptable for ~70 chunks)

For a production corpus of millions of documents, a persistent Elasticsearch or Vespa index
would replace this with no changes to the calling code.

---

**Q13. What is Reciprocal Rank Fusion (RRF), and why use it over weighted sum?**

**A.** RRF merges multiple ranked lists into one by assigning a score of `1/(k + rank)` to each
item based on its position in each list, then summing across all lists. `k=60` is the standard
constant from the original paper by Cormack et al. (2009).

The key advantage over weighted sum is **robustness**:
- With weighted sum, you must tune the weights (how much to trust semantic vs. keyword?).
  Getting this wrong can hurt recall significantly.
- With RRF, there are no weights to tune. A document ranked highly in *both* lists is reliably
  boosted. The formula is parameter-free once `k` is set.
- RRF is insensitive to the absolute score magnitude from each ranker — it only uses rank
  position, so you do not need to normalise scores across different scoring systems.

> "Items appearing in both lists get a multiplicative boost because they accumulate scores from
> two terms instead of one." — from the RRF paper

---

**Q14. Can the hybrid retriever fall back gracefully if the vector store is empty?**

**A.** Yes. The `_build_bm25_corpus()` method calls `self._vs.search(query, fetch_k=50)`. If the
vector store has no documents, it returns an empty list. `HybridRetriever.search()` checks:

```python
if not candidates:
    return []
```

The search returns empty results — the sub-question will have no evidence, which the
`check_missing_evidence` node handles. The workflow does not crash. This is the graceful
degradation behaviour required by CLAUDE.md invariant 7.

---

## Section 5 · SQL Retrieval and Safety

---

**Q15. What are the two layers of SQL safety, and why are both needed?**

**A.** The two layers are:

**Layer 1: SQL Templates.** A fixed dictionary of pre-written, human-reviewed SQL queries
(e.g., `incidents_by_service`, `incidents_last_quarter`). The AI picks a template name and
provides parameters. The SQL text itself is never AI-generated.

**Layer 2: `validate_sql()`.** Before any SQL executes, it passes through a validator that
checks: starts with SELECT, no semicolons, no DML/DDL keywords, tables are from the allowlist.

Both layers are needed because:
- Templates alone are not enough if a future phase allows the AI to *augment* a template with
  additional WHERE clauses (a valid enhancement). Those additions must be validated.
- The validator alone is not enough — it is regex-based, so a sufficiently clever injection
  might theoretically slip through. Templates eliminate that entire attack surface for the
  default case.

Together they provide **defence in depth**: an attacker would have to bypass both independently.

---

**Q16. The `validate_sql()` function uses regex instead of parsing the SQL AST. What are the
tradeoffs?**

**A.** Using a full SQL parser (like `sqlglot` or `sqlparse`) would give exact, unambiguous
results. Regex is simpler but has known limitations:

| Approach | Pros | Cons |
|----------|------|------|
| Regex | No extra dependency, simple, fast | Edge cases: comments, multi-line SQL, obfuscation |
| SQL parser | Exact AST analysis, handles all edge cases | Extra dependency, more complex |

For this use case, the regex approach is intentionally conservative: it has **false positives**
(it may block safe queries that happen to look dangerous) but very few false negatives. For
example, the check blocks any query containing the word "drop" anywhere in the string — including
`WHERE title LIKE '%drop%'` — because the validator cannot know whether "drop" is a column value
or a SQL keyword without full parsing.

The deliberate choice: false positives (analyst cannot run a certain query) are acceptable;
false negatives (a destructive query executes) are not.

---

**Q17. The SQLite in-memory database is seeded at startup. What happens if the seeding fails?**

**A.** `_create_in_memory_db()` is called in `SQLRetriever.__init__()`. If `sqlite3.connect()`
fails (which should never happen for `:memory:` on a normal Python installation), the retriever
will raise an exception during initialization, which the `get_sql_retriever()` singleton will
propagate to the caller. The caller (Phase 10 retrieval node) will catch the error and add it to
`state["errors"]` — consistent with CLAUDE.md invariant 7 (graceful degradation). The sub-question
will have no SQL evidence; the workflow does not crash.

---

## Section 6 · System Design and Architecture

---

**Q18. The Evidence model is used by all three retrievers. How does the citation system benefit
from this uniform shape?**

**A.** The citation system (Phase 10 `synthesize_answer` node) writes answers with markers like
`[1]`, `[2]`, `[3]`. Each citation number maps to an `Evidence` object in the state. The
`verify_citations` node then checks that each `[n]` marker corresponds to an actual evidence item.

Because all three retrievers (vector, SQL, graph) return the same `Evidence` shape, the citation
system does not need to know the source type. It just iterates over `state["evidence"]` and
assigns sequential citation numbers:

```
[1] → Evidence(source_type="document", locator="payments-postmortem-q4-2023.md")
[2] → Evidence(source_type="sql",      locator="SELECT id FROM incidents WHERE service='Payments API'")
[3] → Evidence(source_type="graph",    locator="(Service:svc-payments)-[:OWNED_BY]->(Team:team-payments)")
```

The user can click any citation and get the original source, regardless of type. This is the
**Open/Closed Principle** in action: adding a fourth retriever type (Confluence search, for
example) requires adding only the retriever — the downstream citation system is unchanged.

---

**Q19. How does Phase 6 support the offline-first invariant?**

**A.** All three retrieval stores have offline defaults:
- **Vector:** `InMemoryVectorStore` with `FakeEmbeddings` (SHA-256-based, no AI API)
- **Graph:** `InMemoryGraphStore` seeded from pure Python functions (no Neo4j)
- **SQL:** In-memory SQLite (`:memory:`, no PostgreSQL)

`VECTOR_STORE=memory` and `GRAPH_STORE=memory` are the defaults in `config.py`. The only way to
trigger an external connection is to set `VECTOR_STORE=qdrant` or `GRAPH_STORE=neo4j` explicitly.

This means `make test` and `make demo` run with zero external services — CLAUDE.md invariant 1.
The 69 Phase 6 tests all pass in this offline mode.

---

**Q20. If you were scaling this platform to handle 10 million document chunks, what would you
change in the Phase 6 layer?**

**A.** Three changes:

1. **Vector store:** Replace `InMemoryVectorStore` (linear scan O(n)) with a Qdrant collection
   using HNSW (approximate nearest neighbour, O(log n)). The `VectorStoreService` protocol means
   agent code is unchanged — just set `VECTOR_STORE=qdrant`.

2. **BM25:** The in-process `BM25Index` rebuilds from a 50-candidate set, so it scales with the
   candidate pool, not the full corpus. For 10M documents, the semantic pre-filter (top-50 by
   vector) would still be used; BM25 would run on those 50, unchanged. Alternatively, Qdrant's
   full-text payload filter could replace BM25 at query time.

3. **Graph store:** The in-memory dict scales to ~100K nodes before memory becomes an issue. For
   10M nodes, replace with Neo4j (Bolt). Again, the `GraphStoreService` protocol means agent code
   is unchanged — just set `GRAPH_STORE=neo4j`.

The key architectural decision that enables this scaling story: **the protocol abstractions in
Phase 6 are not prematurely optimised, but they are not prematurely locked either.** Both the
in-memory and production adapters are genuinely usable as-is. The swap is a config change, not
a rewrite.

---

## Section 7 · Behavioural and Process

---

**Q21. The TASKS.md says Phase 6 depends on Phase 5 (schemas). What specifically does Phase 6
use from Phase 5?**

**A.** Two things:

1. **`Evidence`** (from `backend/app/schemas/common.py`): The return type of every retriever.
   Phase 6 cannot be built without it because the type annotation `list[Evidence]` would be
   undefined. The whole retrieval layer is about populating `Evidence` objects.

2. **`get_embedding_model()`** (from `backend/app/core/llm.py`): Used by `InMemoryVectorStore`
   to convert document chunks and queries into vectors. Phase 6 calls this function; Phase 5
   defined it. Without `FakeEmbeddings` (also Phase 5), the vector store would have no offline
   embedding option, breaking the offline-first invariant.

---

**Q22. The graph store seed data has 85 nodes and 260 edges in Python code. Would you move this
to a data file in production?**

**A.** Yes. For the development phase, hardcoding the seed in Python is appropriate — it is
easy to review, version-controlled alongside the code, and requires no file parsing at startup.

In production, the graph would be populated from a database migration or a JSON seed file
(like `sample_data/organizational_memory.json`). The `InMemoryGraphStore` would read that file
rather than hardcoded Python. For Neo4j, the seed would be a Cypher `CREATE` migration managed
by a migration tool.

The important thing is that the *traversal methods stay the same* regardless of how the data
was loaded. The seed function and the traversal methods are cleanly separated: the former
populates `_nodes` and `_edges`; the latter reads from them.

---

**Q23. Phase 6 adds 69 new tests. How do they maintain the offline-first invariant?**

**A.** All 69 tests in `tests/rag/` run entirely in-process:

- `test_ingest.py` uses `tmp_path` (pytest's temporary directory) — no external files
- `test_vector_store.py` creates `InMemoryVectorStore` directly — no Qdrant
- `test_graph_store.py` creates `InMemoryGraphStore` directly — no Neo4j
- `test_sql_retrieval.py` creates `SQLRetriever` with an in-memory SQLite — no PostgreSQL
- `test_retriever.py` creates `InMemoryVectorStore` and `HybridRetriever` directly — no AI API

The conftest already sets `LLM_PROVIDER=fake` as the default. No test imports `qdrant_client`
or `neo4j`. Running `make test` requires only the packages in `requirements.txt`.
