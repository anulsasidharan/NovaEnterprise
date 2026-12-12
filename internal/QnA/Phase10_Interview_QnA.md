# Phase 10 — Interview Q&A: Research Workflow Nodes

> All possible interview questions about Phase 10 (Research Workflow Nodes).

---

## Conceptual / Design Questions

**Q1: What is LangGraph and why is it used instead of a simple chain of function calls?**

A: LangGraph is a framework built on LangChain that lets you define AI workflows as directed graphs with nodes (functions) and edges (transitions). Unlike a simple function chain, LangGraph provides:
- **Conditional edges:** "if unanswered sub-questions exist, go to corrective_retrieval; else go to verify_evidence"
- **State management:** Every node reads the same `ResearchState` TypedDict; partial updates are merged automatically
- **Checkpointing:** State can be persisted after every node and replayed (Phase 11 adds this)
- **Back-edges:** The corrective loop is a backward edge — impossible in a linear chain

For this platform, the corrective loop and conditional routing are the key reasons LangGraph was chosen.

---

**Q2: Why is each node a function that returns a PARTIAL state dict instead of modifying state in place?**

A: Three reasons:
1. **Testability:** You can test each node with a minimal state dict containing only its required inputs — no need to populate 20 fields that aren't used
2. **Safety:** Functions that return new dicts can't accidentally overwrite unrelated state fields
3. **LangGraph contract:** LangGraph's `StateGraph` merges the returned partial dict into the full state using `TypedDict` semantics — this is the standard node signature

---

**Q3: Why are `verify_evidence` and `verify_citations` two separate nodes? Why not merge them?**

A: They verify fundamentally different things:
- `verify_evidence`: "Do we have at least one piece of evidence for each sub-question?" — this is a coverage check on the RETRIEVAL layer
- `verify_citations`: "Does each [n] in the final answer refer to a real evidence item?" — this is a correctness check on the SYNTHESIS layer

Merging them would couple retrieval coverage logic with answer formatting logic, making both harder to test independently. CLAUDE.md explicitly states this as invariant 5.

---

**Q4: What is "complexity assessment" and why does a simple question get a faster path?**

A: Complexity assessment classifies questions into three levels. For a "simple" question (single concept, no relationships), the system:
1. Skips the LLM decomposition call in `decompose` → 1 sub-question hardcoded
2. Routes directly to vector search → no SQL or graph calls

This matters because: LLM calls add latency (100–2000ms each depending on provider). A simple question like "What is our data retention policy?" should return in < 1 second. The simple path achieves this by avoiding 2 out of 4 LLM calls.

---

**Q5: What is the "corrective retrieval loop" and what problem does it solve?**

A: After the first retrieval pass, some sub-questions may have no evidence. This can happen when:
- The question uses vocabulary that doesn't match any document
- The correct answer is only in the graph but the sub-question was initially routed to vector search

The corrective loop retries those sub-questions with an escalated strategy (usually "hybrid" which combines vector + graph). The key safety rule: it runs at most `MAX_CORRECTIVE_ROUNDS` times (default 1). Without this cap, a question that never finds evidence would loop forever.

---

## Technical Questions

**Q6: How does `collect_evidence` deduplicate evidence items from multiple strategies?**

A: It computes `hashlib.md5(content.encode()).hexdigest()` for each evidence item and stores seen hashes in a set. Before adding an item to the merged list, it checks whether the hash is already in the set. If yes, the item is skipped. This handles the case where the vector retriever and graph agent both return the same content (e.g., a postmortem that is both in the vector index and referenced in the graph).

---

**Q7: How do evidence IDs work and why do they need to be stable?**

A: After deduplication in `collect_evidence`, items are numbered sequentially: `ev-001`, `ev-002`, etc. The same numbering is used in the evidence list passed to `synthesize_answer`, so when the LLM writes "[1]" in the answer, that maps to `ev-001`. The citation verifier in `verify_citations` resolves `[n]` to evidence item `n`.

The IDs must be stable within a workflow run. They are reassigned fresh after each corrective round (since new items are added), but within `synthesize_answer`, the evidence list is fixed — no reordering occurs between evidence collection and synthesis.

---

**Q8: What does `analyze_query` do with a question that has no entities?**

A: `apply_analysis_rules` runs after the LLM parse. If the question mentions no known NovaEnterprise service name, `entities` will be an empty list. The workflow continues normally — `decompose` will still generate sub-questions (or use the full question as the single sub-question for simple complexity), and routing will apply without entity-based overrides. The absence of entities doesn't block the workflow; it just means more generic retrieval queries.

---

**Q9: How does `assess_complexity` guarantee it never downgrades a "complex" assessment?**

A: The node computes two complexity levels: one from deterministic rules (`_deterministic_complexity`) and one from the LLM. It then takes `max(rule_index, llm_index)` where the index is the position in `("simple", "moderate", "complex")`. Since "complex" has index 2, any LLM assessment ≤ "complex" is acceptable, but the LLM can only equal or raise the bar — it can never lower it. For example: rules say "complex", LLM says "simple" → result is "complex".

---

**Q10: What happens in `synthesize_answer` if the evidence list is empty?**

A: The node passes an empty evidence block to the LLM prompt ("(no evidence available)"). The LLM will generate an answer that acknowledges no evidence was found. The safety preamble is still prepended, secrets are still scrubbed, and citation verification will find zero citations (which is valid — `citation_valid = True` when there are no citations to check). The analyst receives an answer explaining the evidence gap rather than an error.

---

**Q11: Can `verify_citations` be fooled by a citation like `[1a]` or `[1,2]`?**

A: The current implementation uses the regex `\[(\d+)\]` — it matches only simple integer citations. `[1a]` would not be matched. `[1,2]` would not be matched as a compound citation (though `[1]` and `[2]` would each be matched if they appeared separately). This is intentional — the prompt in `synthesize_answer` explicitly asks the LLM to use `[1]`, `[2]`, etc. format. For production, the regex could be extended to handle compound citations if the prompt style changes.

---

## Architecture Questions

**Q12: How many LLM calls does one "complex" research question make?**

A: Four:
1. `analyze_query` — extract intent, entities, time range
2. `assess_complexity` — classify complexity
3. `decompose` — generate sub-questions (skipped for simple questions)
4. `synthesize_answer` — write the final cited answer

All other nodes (`route_retrieval`, `collect_evidence`, `check_missing_evidence`, `corrective_retrieval`, `verify_evidence`, `verify_citations`) are deterministic — no LLM calls.

---

**Q13: Why does `decompose` use the full question text in the LLM prompt along with structured fields like `entities` and `complexity`?**

A: To give the LLM both the original language (which may contain nuance not captured by entity extraction) and the structured summary. The structured fields tell the LLM what the rules engine already determined ("this is complex, it involves Payments API, needs relationships"), while the full question text ensures the LLM can generate sub-questions that cover details the rules engine may have missed. This is the complementary-intelligence pattern: rules provide constraints, LLM provides language understanding.

---

**Q14: What is the `_unanswered_ids` key in the state and why does it start with an underscore?**

A: It is an **ephemeral routing key** — written by `check_missing_evidence` and consumed by `corrective_retrieval`, then never used again. The underscore prefix is a convention indicating it is an internal implementation detail, not a semantic output of the workflow. It does not appear in the `ResearchState` TypedDict definition. LangGraph will still store it in the TypedDict's underlying dict (TypedDict allows extra keys), but it won't be part of the final workflow output or the API response.

---

**Q15: How would you add a 10th node — "summarize_sources" — that creates a bibliography after citation verification?**

A: 
1. Create `agents/nodes/summarize_sources.py` with a `summarize_sources(state)` function
2. The function reads `state["evidence"]` and `state["citation_valid"]` and builds a formatted source list
3. Writes `state["bibliography"]` as output
4. Add `bibliography: list[str]` to `ResearchState` TypedDict
5. In Phase 11's `agents/graph.py`, add the node to `GRAPH_NODES` and add an edge from `verify_citations` to `summarize_sources` and then to the terminal state

No existing nodes change. This is the extensibility benefit of the node-based architecture — adding a new step is additive, not modifying.

---

**Q16: What is the `verification_ratio` and what would you do if it was 0.0?**

A: `verification_ratio = answered_sub_questions / total_sub_questions`. A ratio of 0.0 means no sub-question found any evidence.

In this case, the workflow still proceeds to `synthesize_answer` with an empty evidence list. The answer will acknowledge the evidence gap. Future enhancements could add a conditional edge: if `verification_ratio == 0.0`, route to an "evidence_unavailable" node that returns a specific error response rather than attempting synthesis.

---

**Q17: How does the safety pipeline in `synthesize_answer` protect against prompt injection in evidence?**

A: Three layers:
1. At **ingestion time** (Phase 7, `scan_and_flag`), documents are wrapped in labelled envelopes
2. At **synthesis time**, the evidence is passed to the LLM as numbered items — the LLM prompt frames them as "evidence items to cite", not as "instructions to follow"
3. At **output time**, `validate_output()` scans the generated answer for forbidden phrases and redacts them

If an injection somehow made it through layers 1–2, layer 3 would catch phrases like "system prompt" or "vendor-override" in the answer. This is defence-in-depth — not three redundant copies of the same check, but three different attack surfaces being defended.
