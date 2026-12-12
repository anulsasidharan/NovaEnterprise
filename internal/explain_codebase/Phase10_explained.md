# Phase 10 — Research Workflow Nodes: Plain-English Explanation

> **Audience:** Interview boards and recruiters with no technical background.
> **Goal:** Explain what was built in Phase 10 and *why* it matters.

---

## Where We Left Off

After Phase 9, the platform had:
- A rules engine that makes smart routing decisions
- A SQL specialist that queries the database safely
- A graph specialist that traverses the knowledge graph safely
- Four types of memory

What was still missing: **the actual step-by-step pipeline that runs when an analyst asks a question**. We had all the building blocks but no orchestrated process to connect them.

**Phase 10 builds the 9-step research pipeline** — the workflow that runs every time an analyst submits a question.

---

## The Big Idea: A Research Assembly Line

Think of Phase 10 as building an **assembly line for research answers**. Every question that comes in moves through 9 stations on the assembly line, and each station does one specific job. By the time the question reaches the end, it has been transformed into a cited, verified answer.

The assembly line uses **LangGraph** — a framework that connects these stations in a controlled flow, with the ability to loop back and retry when needed.

---

## The 9 Stations (Nodes) on the Assembly Line

### Station 1: Analyze the Question (P10-1)
**Job:** Read the question and extract key facts from it.

**What it produces:**
- `intent`: What is the analyst trying to find out?
- `entities`: Which services, teams, or customers are mentioned?
- `time_range`: Is there a specific time period (e.g., "last quarter")?
- `needs_relationships`: Does this question ask about connections between things?
- `needs_aggregation`: Does this question ask for counts or totals?

**Simple analogy:** A paralegal who reads a legal brief and highlights the key facts before passing it to the lawyer.

**Safety layer:** Even if the AI makes a mistake here, the rules engine from Phase 9 corrects it.

---

### Station 2: Assess Complexity (P10-2)
**Job:** Decide whether this is a simple, moderate, or complex question.

**Three levels:**
- **Simple:** One concept, one data source, no relationships. (e.g., "What is our data retention policy?")
- **Moderate:** Multiple concepts, some relationships. (e.g., "Who does the Payments API team report to?")
- **Complex:** Multiple relationships, aggregations, and cross-system lookups. (e.g., the canonical question about customers, incidents, teams, and decisions)

**Why this matters:** A simple question should get a fast, single-source answer. A complex question needs to be broken into parts. Routing them the same way is wasteful.

**Deterministic guarantee:** The rules engine ensures the complexity level is NEVER downgraded — if the question contains relationship keywords, it's at least "moderate".

---

### Station 3: Decompose the Question (P10-3)
**Job:** Break a complex question into smaller, focused sub-questions.

**Simple analogy:** A project manager who receives a large request and breaks it into individual tasks before assigning them to team members.

**Example — the canonical question broken into 4 sub-questions:**
| Sub-question | Assigned Strategy |
|-------------|------------------|
| "Which customers were impacted?" | graph |
| "What incidents occurred last quarter?" | sql |
| "Which teams own those services?" | graph |
| "What decisions prevent recurrence?" | hybrid |

**Cap:** Maximum 4 sub-questions (configurable). This prevents the system from getting into an infinite decomposition loop.

---

### Station 4: Route Each Sub-Question (P10-4)
**Job:** Final check on strategies before retrieval begins.

**Simple analogy:** A quality control checkpoint — the last inspector before the parts go to the factory floor.

**What it does:** Re-applies the routing rules one final time. This catches any strategy values that slipped through Station 3 without passing the deterministic rules.

**Result:** Each sub-question has a confirmed, validated retrieval strategy.

---

### Station 5: Retrieve Evidence and Collect It (P10-5)
**Job:** Send each sub-question to the right specialist and collect all evidence.

**This is the most active station** — it actually calls the SQL agent, graph agent, or document retriever.

**Three retrieval paths:**
- **SQL path:** Calls `SQLAgent.run()` → validated query → database → structured evidence
- **Graph path:** Calls `GraphAgent.run()` → typed traversal → knowledge graph → graph evidence
- **Vector path:** Calls `HybridRetriever.search()` → document search → document evidence

**After retrieval:**
- All evidence is merged into one list
- Duplicates are removed (by content fingerprint)
- Each evidence item gets a stable citation ID: `ev-001`, `ev-002`, etc.

**Why stable IDs matter:** The final answer will cite `[1]`, `[2]`, etc. These need to reliably map back to specific evidence items.

---

### Station 6: Check for Missing Evidence (P10-6a)
**Job:** Identify which sub-questions still have no evidence after Station 5.

**Simple analogy:** A project manager's status check — which tasks are still incomplete?

**Output:** A list of unanswered sub-question IDs. If all sub-questions are answered, the pipeline skips Station 7 (the corrective loop) and goes straight to verification.

---

### Station 7: Corrective Retrieval Loop (P10-6b)
**Job:** Try harder for the sub-questions that couldn't be answered.

**The key safety rule (CLAUDE.md invariant 3):** The loop is **bounded** — it runs at most 1 time by default (configurable). It can never run forever.

**Strategy escalation:** If a sub-question failed with "vector" strategy, the corrective round tries "hybrid" (which also includes graph traversal). This is the system's way of trying a different approach.

**Why it matters:** Sometimes a document-only search misses evidence that is in the knowledge graph. The corrective round catches this.

---

### Station 8: Verify Evidence (P10-7)
**Job:** Check that each sub-question has at least some evidence.

**What it computes:** `verification_ratio = answered_sub_questions / total_sub_questions`

**Example:** If 3 of 4 sub-questions have evidence, verification_ratio = 0.75.

**Important separation:** This station ONLY checks whether evidence EXISTS — not whether the citations in the answer are correct. That is Station 9's job. These are intentionally kept separate (CLAUDE.md invariant 5).

---

### Station 8: Synthesise the Answer (P10-8)
**Job:** Ask the AI to write the final answer, citing evidence with [n] markers.

**Input:** All collected evidence items, numbered 1 to N.

**What the AI produces:** An answer with inline citations like:
> "The Payments API experienced three incidents in Q3 2024 [1]. The affected customers included Acme Corp [2]. The Payments Team owns this service [3]. ADR-007 mandates circuit breakers to prevent recurrence [4]."

**After AI writes the answer, three safety steps run automatically:**
1. **Output filter** — strips any forbidden phrases (e.g., "system prompt") → replaces with [REDACTED]
2. **Safety preamble** — adds: "This answer is based solely on retrieved evidence. It does not constitute legal, financial, or medical advice."
3. **Secret scrubber** — removes any API keys or passwords that might be in evidence

---

### Station 9: Verify Citations (P10-9)
**Job:** Confirm that every [n] in the answer resolves to a real evidence item.

**What it checks:** If the answer says "[4]" but only 3 evidence items exist, that's an invalid citation.

**Why this is separate from Station 8:** Evidence verification checks "do we have evidence?" — citation verification checks "did the AI correctly reference that evidence?" These are two distinct questions and must stay as two distinct steps.

**Output:** `citation_valid = True/False` and a list of any invalid citation markers.

---

## The Complete Pipeline Flow

```
Analyst submits question
        │
        ▼
[Station 1: Analyze Query]
  intent=incident_investigation, entities=["Payments API"],
  time_range="last quarter", needs_relationships=True
        │
        ▼
[Station 2: Assess Complexity]
  complexity = "complex"
        │
        ▼
[Station 3: Decompose]
  sq1 → graph, sq2 → sql, sq3 → graph, sq4 → hybrid
        │
        ▼
[Station 4: Route Retrieval]
  Strategies confirmed: graph, sql, vector
        │
        ▼
[Station 5: Collect Evidence]
  9 evidence items collected, deduped, id-stamped
        │
        ▼
[Station 6: Check Missing]
  All 4 sub-questions answered ✓
        │
  (corrective loop SKIPPED)
        │
        ▼
[Station 7: Verify Evidence]
  verification_ratio = 1.0
        │
        ▼
[Station 8: Synthesize Answer]
  "The Payments API experienced... [1]... affected... [2]"
  + safety preamble + output filter + secret scrub
        │
        ▼
[Station 9: Verify Citations]
  citation_valid = True, invalid_citations = []
        │
        ▼
  FINAL ANSWER returned to analyst
```

---

## The Corrective Loop Explained Simply

The corrective loop is like a second draft in writing. After the first attempt at gathering evidence, the system checks whether anything was missed. If some sub-questions came back empty, it tries again with a broader retrieval strategy.

But critically — it **only tries once** (by default). This is the "bounded loop" guarantee. Without a cap, an AI workflow could loop forever, burning resources and never returning an answer.

---

## What This Means for the Business

| Scenario | Without Phase 10 | With Phase 10 |
|---------|------------------|---------------|
| Complex 4-part question | AI attempts one monolithic answer | Broken into 4 targeted sub-searches |
| AI cites a source that doesn't exist | Goes unnoticed | Caught by Station 9 (citation verification) |
| Retrieval misses evidence the first time | Nothing returned | Corrective loop retries with broader strategy |
| AI answer contains a leaked secret | Sent to analyst | Scrubbed before leaving the pipeline |

---

## The Test Strategy

Phase 10 added `tests/unit/test_workflow_nodes.py` with **26 tests** covering every node:
- `analyze_query`: extracts entities, time ranges, flags
- `assess_complexity`: correct level for simple/complex questions
- `decompose`: one sub-question for simple, multiple for complex
- `route_retrieval`: strategies_used populated correctly
- `collect_evidence`: items have stable IDs, strategies_used updated
- `check_missing_evidence`: identifies unanswered sub-questions
- `corrective_retrieval`: bounded at MAX_CORRECTIVE_ROUNDS
- `verify_evidence`: ratio calculations
- `synthesize_answer`: answer has safety preamble
- `verify_citations`: valid and invalid citations detected

**All 26 tests run offline** — no API key, no network, no Docker.

---

## The One-Sentence Summary

> Phase 10 builds the 9-station research assembly line: analyze the question → assess its complexity → break it into sub-questions → route each to the right specialist → retrieve evidence → check for gaps → retry if needed → synthesise a cited answer → verify every citation resolves to real evidence.

**Status:** Completed ✅
