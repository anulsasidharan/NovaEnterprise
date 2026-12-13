# 05 – RAG: The Knowledge Pipeline and the Retrieval Architecture

## What are we building?

Two halves of the same system:

1. **Ingestion** – documents become chunks, entities, relationships, vectors and graph edges.
2. **Retrieval** – vector, keyword, hybrid, rerank, SQL, graph, multi-query, multi-hop and corrective.

## Why?

Basic RAG (embed everything, top-k, stuff the prompt) fails the canonical question in three ways: it
cannot count records, it cannot traverse relationships, and it happily returns the nearest chunk even when
the corpus has no answer. Each stage below fixes one of those failures.

## Which concept does it teach?

That "RAG" is a *pipeline of decisions*, not a library call: what a chunk is, what a citation points at,
how two rankings merge, when to re-query, and how to notice you have nothing useful.

---

## 1. The ingestion pipeline

```text
sample_data/documents/*.md          upload (.md .txt .pdf)
        │                                │
        ▼                                ▼
   rag/parsing.py            parse_file / parse_bytes  (front-matter, title, slug, pypdf for PDF)
        │
        ▼
   rag/chunking.py           split_markdown()  -> (heading, section) pairs
                             window(size=900, overlap=150)
                             chunk id = "<slug>#chunk<N>"      ← this is the citation locator
        │
        ├──► rag/entity_extraction.py     dictionary match + INC-/ADR-/PRJ-/TKT- patterns (+ optional LLM)
        ├──► rag/relationship_extraction.py  co-occurrence rules (+ optional LLM)
        │
        ▼
   embeddings via get_embedding_model()
        │
        ├──► Qdrant / in-memory vector store   (chunk vectors + metadata)
        ├──► PostgreSQL  documents + document_chunks
        └──► Neo4j / in-memory graph  (Document)-[:MENTIONS]->(Entity)
```

Chunking is **heading-aware first, window second**, so a chunk rarely straddles two topics:

```python
def split_markdown(text: str) -> list[tuple[str, str]]:
    """Return (heading, section_text) pairs."""
    ...
    m = re.match(r"^(#{1,3})\s+(.*)", line)
```

Entity extraction is deterministic by design – it matches against the *known* catalogue plus id patterns,
so it works with `LLM_PROVIDER=fake` and never invents an entity:

```python
PATTERN_ENTITIES = [
    (re.compile(r"\bINC-\d{4}\b"), "Incident"),
    (re.compile(r"\bADR-\d{3}\b"), "Decision"),
    (re.compile(r"\bPRJ-\d{2}\b"), "Project"),
    (re.compile(r"\bTKT-\d{4}\b"), "Ticket"),
]
```

`llm_extract_entities` / `llm_extract_relationships` add recall **only** when a real provider is
configured; `merge_entities` unions the two.

Every document is scanned on the way in and flagged, never trusted:

```python
scan = scan_for_injection(parsed.content)  # rag/ingest.py
```

## 2. The retrieval architecture

| Strategy | Where | When it is chosen |
|---|---|---|
| semantic | `rag/retriever.py` `retrieve(mode="semantic")` | meaning-based document questions |
| keyword (BM25) | `KeywordIndex.search` | exact identifiers such as `INC-2031`, `PgBouncer` |
| hybrid (default) | RRF over both, weighted by `HYBRID_ALPHA` | most document questions |
| rerank | `heuristic_rerank` always, `llm_rerank` with a real provider | after fusion |
| multi-query | `multi_query_retrieve` + `rewrite_queries` | corrective round |
| SQL | `rag/sql_retrieval.py` | records, filters, counts |
| graph | `rag/graph_store.py` traversals | relationships, ownership, impact |
| corrective | `agents/nodes/corrective_retrieval.py` | when evidence is missing |

Reciprocal rank fusion merges two rankings without normalising incompatible score scales:

```python
def reciprocal_rank_fusion(result_lists, k=60, weights=None):
    for idx, hits in enumerate(result_lists):
        weight = weights[idx] if weights and idx < len(weights) else 1.0
        for rank, hit in enumerate(hits):
            score, existing = fused.get(hit.id, (0.0, hit))
            fused[hit.id] = (score + weight / (k + rank + 1), existing)
```

The cheap reranker boosts title/heading overlap and exact identifiers:

```python
boost = 0.15 * len(q_tokens & title_tokens) / (len(q_tokens) or 1)
if identifiers and any(i in h.text.lower() for i in identifiers):
    boost += 0.2
```

The most important 15 lines in the whole file are the **relevance gate**, because they are what makes
"I don't know" possible:

```python
def relevance_filter(query, hits, min_ratio=0.3):
    """TEACHING POINT: vector search ALWAYS returns top-k, even for questions the corpus cannot
    answer. A cheap lexical overlap gate turns "nearest garbage" into "no evidence", which is what
    lets the corrective-retrieval loop and the caveats work honestly."""
```

Results from every strategy converge on one `Evidence` shape, which is why a single citation list can mix
sources:

```python
Evidence(id=..., source_type="document", title=..., snippet=..., score=...,
         metadata={"locator": "doc:<slug>#chunk<N>", ...}, document_id=..., chunk_id=...)
```

`source_type` is `document`, `sql` or `graph`; the locator is `doc:slug#chunkN`, `sql:incidents,services`
or `graph:Customer(Acme Logistics)`.

## 3. Multi-hop and corrective retrieval

Multi-hop happens through **decomposition**: sub-question 4 ("what decisions prevent recurrence") depends
on the incidents found by sub-question 2. Each hop is its own retrieval with its own strategy, and the
dependency is recorded in `SubQuestion.depends_on`.

Corrective retrieval is a bounded loop:

```text
collect_evidence → check_missing_evidence ─┬─ missing & rounds < MAX_CORRECTIVE_ROUNDS
                                           │      → corrective_retrieval → collect_evidence
                                           └─ otherwise → verify_evidence
```

`corrective_retrieval` re-queries with rewritten phrasings (`rewrite_queries`) using `multi_query_retrieve`.
If it still finds nothing, the missing sub-question is reported honestly in `missing_evidence` and as a
caveat on the answer, rather than being answered from nothing.

## 4. Caching

`retrieve()` caches evidence in Redis for 300 s under
`rag:<mode>:<doc_type>:<top_k>:<query>` and reports `cache: hit|miss` in its debug dict. With fakeredis
the cache is in-process, so tests still exercise the code path.

## Files to open

- `rag/parsing.py`, `rag/chunking.py`
- `rag/entity_extraction.py`, `rag/relationship_extraction.py`
- `rag/ingest.py` – `ingest_document`, `ingest_documents`, `reindex_document`
- `rag/retriever.py` – `retrieve`, `reciprocal_rank_fusion`, `heuristic_rerank`, `relevance_filter`, `multi_query_retrieve`
- `rag/vector_store.py` – the `VectorStoreService` protocol and both implementations
- `tests/rag/test_retrieval_graph.py`

## Command to run

```bash
make ingest                      # run the pipeline over sample_data/documents
.venv/Scripts/python.exe -m pytest tests/rag -q
```

## What students should observe

Ingestion prints its counters:

```text
ingested documents: {'documents': 15, 'chunks': 69, 'entities': 152, 'relationships': 80, 'flagged': 1}
```

The MCP example (`make mcp`) shows hybrid search scores directly:

```text
  * Postmortem INC-2031 - Payments API outage (connection pool exhaustion) (score 0.1654)
  * Postmortem INC-2031 - Payments API outage (connection pool exhaustion) (score 0.1289)
  graph paths for Payments API: 23
```

Three chunks of the same postmortem rank highest – the document *is* the answer to that query, and
chunk-level retrieval finds the right sections of it.

## Modification students can try

Set `HYBRID_ALPHA=1.0` (pure semantic) and re-run `pytest tests/rag -q`. Then try `HYBRID_ALPHA=0.0`
(pure keyword) and search for `INC-2031` versus "payment outage last quarter". Keyword wins on the
identifier, semantic wins on the paraphrase; the default 0.5 is what makes both work.

Then set `min_ratio=0.0` in `relevance_filter` and re-run
`pytest tests/workflow/test_graph.py::test_corrective_retrieval_triggers_for_unanswerable_part`. It fails,
because without the gate the system "finds" evidence for the Zurich parking policy that does not exist.

## Common errors

- Changing chunking and not reindexing → citations point at chunk ids that no longer exist. Run `make ingest` (it resets by default).
- Switching `EMBEDDING_PROVIDER` without re-embedding → old vectors have different dimensions; `EMBEDDING_DIMENSIONS` must match and Qdrant collections are dimension-typed.
- Expecting `LLM_PROVIDER=fake` embeddings to be semantic. They are deterministic hashed bags of words: overlapping vocabulary is similar, paraphrase is not.

## Production extension

Swap the heuristic reranker for a cross-encoder (Cohere Rerank, Voyage, `bge-reranker`), add
sentence-window or parent-document retrieval, store chunk vectors in Qdrant with payload filters per
tenant, and schedule incremental re-ingestion instead of the full reset.
