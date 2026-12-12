# Phase 9 — Interview Q&A: Rules Engine and Specialist Agents

> All possible interview questions about Phase 9 (Deterministic Rules and Specialist Agents).

---

## Conceptual / Design Questions

**Q1: Why do you need a deterministic rules engine if you already have an LLM?**

A: LLMs are powerful but non-deterministic — the same question can produce different routing decisions across runs, and they can make mistakes. For a research platform handling business-critical data, we need a guarantee: "a question about team relationships will ALWAYS use the graph strategy." Rules provide that guarantee. The LLM handles natural language flexibility; the rules handle correctness and safety invariants. This is hybrid intelligence — neither alone is sufficient.

---

**Q2: What is a "structural typing" protocol in Python and why use it for `DocumentSource`?**

A: Python's `typing.Protocol` defines an interface structurally — any class that has the right methods automatically satisfies the protocol, without needing to inherit from it. This is called "duck typing" at the type level. We use it for `DocumentSource` because:
- External adapters (SharePoint, S3) don't need to import our codebase to satisfy the interface
- It avoids the "diamond inheritance" problems of ABCs
- `runtime_checkable` lets us verify protocol compliance with `isinstance()` at runtime

---

**Q3: Why does the SQL agent validate SQL twice — both in `sql_agent.py` and in `execute_raw()`?**

A: Defence in depth. `sql_agent.py` validates before calling `execute_raw()`. `execute_raw()` calls `validate_sql()` again internally. This protects against two scenarios:
1. A future developer calls `execute_raw()` directly, bypassing the agent
2. A code refactor removes the outer validation but keeps the inner call

This is the same principle as door locks: you have both a deadbolt and a chain lock. Either one alone would stop most attackers; together they handle edge cases.

---

**Q4: Why does the graph agent use keyword matching to select traversals instead of asking the LLM?**

A: Three reasons:
1. **Safety:** Letting the LLM choose which graph traversal to call could allow it to access data it shouldn't (e.g., choosing `get_related_decisions` when the question asks about customers)
2. **Reliability:** Keyword rules are deterministic and testable; LLM traversal selection would be non-deterministic
3. **Performance:** An extra LLM call just to pick a traversal name would add 100–500ms latency for no quality gain

The routing rules in `rules.py` already classified the sub-question by topic (relationship type). The graph agent just maps that classification to the appropriate traversal.

---

**Q5: What would happen if you removed the routing rules and "trusted the LLM" for strategy selection?**

A: Several problems would emerge:
- The canonical question's sub-question "Which teams own the services?" might be routed to vector search, which would miss the answer entirely (it's only in the graph)
- "How many incidents occurred?" might be routed to vector/graph, returning narrative text instead of a precise count
- Routing would vary between runs, making the system non-reproducible
- LLM hallucinations could generate strategy names that don't exist

The rules are a safety net that makes the system production-reliable regardless of LLM quality.

---

## Technical Questions

**Q6: How does `apply_routing_rules` handle the case where a sub-question matches multiple keyword categories?**

A: Priority-ordered if/elif chain — first match wins:
1. Relationship keywords → "graph" (highest priority)
2. Aggregation keywords → "sql"
3. Document keywords → "vector"
4. Fallback: `needs_relationships == True` + strategy "vector" → "hybrid"

A sub-question like "How many customers were impacted by the Payments API?" would match both aggregation keywords AND relationship keywords. Rule 1 fires first → strategy = "graph". This is intentional: relationship traversal in the graph is more precise than a SQL count for this type of question.

---

**Q7: How does `_extract_service()` in the graph agent work?**

A: It iterates over a fixed list of 8 known service names (`_SERVICE_NAMES`) and checks whether each appears (case-insensitively) in the sub-question text. It returns the first match found, defaulting to "Payments API" if no service name is found. This deterministic approach handles the most common case; a production version could use an LLM-extracted entity from `state["entities"]` as the primary source.

---

**Q8: What are the 4 typed traversals and what Cypher would each correspond to?**

A: | Traversal | Cypher equivalent |
|-----------|-------------------|
| `get_service_customers` | `MATCH (s:Service {name:$svc})<-[:AFFECTS]-(i:Incident)-[:IMPACTED]->(c:Customer) RETURN c` |
| `get_service_owners` | `MATCH (s:Service {name:$svc})-[:OWNED_BY]->(t:Team) RETURN t` |
| `get_service_incidents` | `MATCH (s:Service {name:$svc})<-[:AFFECTS]-(i:Incident) RETURN i` |
| `get_related_decisions` | `MATCH (s:Service {name:$svc})<-[:RELATED_TO]-(d:Decision) RETURN d` |

The Python implementation is in `rag/graph_store.py`. The Cypher is generated but never executed via a Cypher engine — it is returned as a string in the evidence metadata for transparency.

---

**Q9: How does `FileSystemDocumentSource` handle large documents?**

A: `list_documents()` returns `DocumentRecord` objects with `content = ""` (empty). Content is loaded lazily only when `fetch(doc_id)` is called. This prevents loading all 15 documents into memory when the caller only needs to know what files exist. The `size_bytes` metadata is populated during `list_documents()` from `stat()` so callers can filter by size before fetching.

---

**Q10: The `MockDocumentSource` returns fixed documents. How do you test with different data?**

A: The `_MOCK_DOCUMENTS` list and `_MOCK_INDEX` dict are module-level constants. In tests, you can either:
1. Use `MockDocumentSource` as-is for the standard test cases
2. Create a `FileSystemDocumentSource` pointed at a `tmp_path/docs/` directory where you've written test `.md` files
3. Create a custom class that implements the `DocumentSource` protocol with its own test data

Option 2 is the most common pattern in the test suite — it verifies the actual file reading logic without depending on the fixed mock content.

---

## Architecture Questions

**Q11: What is the difference between `agents/rules.py` and `agents/nodes/`?**

A: `rules.py` contains **pure logic functions** — they take Python dicts and return Python dicts, with no I/O. They can be called from anywhere.

`agents/nodes/` contains **workflow node functions** — they are the pipeline stages that orchestrate LLM calls, retriever calls, and rule applications. Each node function matches the LangGraph node signature `(state: ResearchState) -> dict`.

Keeping them separate makes the rules independently testable (12 pure-function tests) and reusable across multiple nodes.

---

**Q12: Why is `integrations/` a top-level directory instead of inside `backend/app/` or `rag/`?**

A: Layer boundaries (CLAUDE.md §2). The `integrations/` directory holds adapters for external systems — it needs to import from `rag/ingest.py` to feed documents to the RAG pipeline. If it were inside `backend/app/`, it would create a circular import when `rag/` tried to use it. If it were inside `rag/`, it would couple retrieval logic to external system details. As a top-level directory it can import from both `backend/app/core/` and `rag/` without violating the import rules.

---

**Q13: How would you add a Confluence adapter as a new `DocumentSource`?**

A: Create `integrations/confluence.py`:
```python
class ConfluenceDocumentSource:
    def __init__(self, base_url, api_token, space_key): ...
    def list_documents(self) -> Iterator[DocumentRecord]:
        # call Confluence REST API
    def fetch(self, doc_id: str) -> DocumentRecord | None:
        # call Confluence REST API for page content
```
Wire it into the ingestion pipeline by passing it to `rag/ingest.py`. No changes to agents, rules, or the LangGraph workflow — the `DocumentSource` protocol is the extension point.

---

**Q14: What would you change in the routing rules to support a new retrieval strategy — e.g., "streaming"?**

A: Two changes:
1. Add `streaming = "streaming"` to `StrategyEnum` in `backend/app/schemas/common.py`
2. Add a new keyword pattern to `apply_routing_rules()`:
   ```python
   if _STREAMING_KEYWORDS.search(text):
       current = "streaming"
   ```
3. Add a `streaming` dispatcher branch in `collect_evidence.py`

No changes to `decompose.py`, `route_retrieval.py`, or any agent code. The strategy enum is the single point of truth for valid strategy values.

---

**Q15: How does the graph agent know which service to query when the sub-question mentions multiple services?**

A: `_extract_service()` returns the FIRST matching service name in the iteration order of `_SERVICE_NAMES`. This is intentional simplicity: each sub-question from `decompose` is scoped to one service by design (the decomposition rules try to create focused sub-questions). If a user genuinely asks about multiple services, decompose would create separate sub-questions per service, each of which would correctly extract its own service name.
