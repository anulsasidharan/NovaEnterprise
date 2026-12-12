# Phase 9 — Deterministic Rules and Specialist Agents: Plain-English Explanation

> **Audience:** Interview boards and recruiters with no technical background.
> **Goal:** Explain what was built in Phase 9 and *why* it matters.

---

## Where We Left Off

After Phases 1–8, the platform had:
- A complete data retrieval library (documents, database, knowledge graph)
- An AI brain that understands language
- Security guards and four types of memory

What was still missing: **the intelligence layer that decides HOW to answer a question**. Something needed to look at a question and say "this requires a database query", or "this requires following relationship links", or "this question has four parts and needs four different retrieval strategies".

**Phase 9 builds that decision layer** — the rules engine and the specialist workers.

---

## The Problem in Plain English

Imagine you are a research director managing a team of three specialist analysts:
1. A **database analyst** who is brilliant at writing structured queries ("give me all incidents from Q3 sorted by severity")
2. A **relationship analyst** who is brilliant at mapping connections ("who does this service connect to?")
3. A **document analyst** who is brilliant at finding relevant documents

Before Phase 9, the AI had no **dispatcher** — no one to read a question, decide which specialist(s) should handle it, and hand the work off in the right way.

Phase 9 builds both the **rules engine** (the smart dispatcher) and the **specialist workers** (the SQL agent and graph agent).

---

## The Three Components Built in Phase 9

### Component 1: The Rules Engine — `agents/rules.py` (P9-1)

**What it does:** Applies deterministic rules on top of LLM analysis to guarantee correct routing — no matter what the AI says.

**Why deterministic rules?** Large language models sometimes make mistakes in routing decisions. For example, an AI might say "this question about team relationships should use a document search" — which is wrong. The rules engine overrides this.

**The three rule categories:**

**Analysis rules (what is this question about?):**
- If the question mentions "Payments API", always include that as an entity
- If the question mentions "last quarter", always extract that as the time range
- If the question uses words like "impacted", "owned by", "connected to" → force `needs_relationships = True`
- If the question uses words like "how many", "count", "total" → force `needs_aggregation = True`

**Decomposition rules (how many sub-questions?):**
- Never exceed 4 sub-questions (configurable)
- Remove duplicate sub-questions
- Always assign unique IDs

**Routing rules (which retrieval strategy for each sub-question?):**
- Sub-question asks about *relationships between entities* → **must use "graph"**
- Sub-question asks for *counts or aggregations* → **must use "sql"**
- Sub-question asks about *documents, policies, procedures* → **must use "vector"**
- Otherwise: keep the AI's suggestion

**The critical invariant:** A question about which teams own a service can NEVER be routed to vector search alone — it requires graph traversal. This rule is enforced by deterministic code, not AI judgment.

---

### Component 2: The SQL Specialist Agent — `agents/nodes/sql_agent.py` (P9-2)

**What it does:** Executes database queries for sub-questions that need structured data.

**Simple analogy:** A specialist database analyst who only deals with structured queries. You hand them a question like "which incidents happened in Q3?" and they produce a precise SQL query to find the answer.

**Two-step process:**
1. First, run pre-written **safe templates** (questions like "incidents by service" have ready-made queries)
2. Optionally, ask the AI to write **additional SQL** — but only if that SQL passes the SQL safety validator first (from Phase 7)

**The safety guarantee:** The SQL agent NEVER executes a SQL query that hasn't been validated. This means even if the AI generates `DELETE FROM customers`, the validator blocks it before it reaches the database.

**What it returns:** Evidence objects with `source_type = "sql"`, same format as documents and graph results.

---

### Component 3: The Graph Specialist Agent — `agents/nodes/graph_agent.py` (P9-3)

**What it does:** Answers questions by traversing the knowledge graph using typed, pre-defined paths.

**Simple analogy:** A specialist organisational chart analyst. You ask "who owns the Payments API?" and they follow the ownership links in the org chart to find the answer.

**The critical safety rule (CLAUDE.md invariant 2):**
- The AI is NEVER allowed to write its own graph queries (Cypher)
- Only 4 pre-defined traversal paths exist, and the agent can only call those
- This prevents the AI from accessing data it shouldn't or causing unexpected side effects

**The 4 allowed traversals:**
| Traversal | What it finds |
|-----------|---------------|
| `get_service_customers` | Customers impacted by a service's incidents |
| `get_service_owners` | Teams that own a service |
| `get_service_incidents` | Incidents that affected a service |
| `get_related_decisions` | ADRs/postmortems linked to a service |

**How it decides which traversal to use:** Keyword rules, same approach as the routing engine — relationship keywords map to specific traversals.

---

### Component 4: Integration Protocols — `integrations/protocols.py` (P9-4)

**What it does:** Defines the standard contract (interface) for any new external data source.

**Simple analogy:** A job description for new employees. Any new document source that wants to plug into this platform must have two abilities: `list_documents()` (show me what you have) and `fetch(id)` (give me this specific document).

**Two adapters built:**
1. **MockDocumentSource** — returns fake documents, used for testing offline
2. **FileSystemDocumentSource** — reads real `.md` and `.txt` files from the `sample_data/documents/` folder

**Why it matters:** New integrations (SharePoint, Confluence, S3 buckets, etc.) can be added in the future by just implementing these two methods — without touching any agent or retrieval code.

---

## How the Components Work Together

```
Analyst's question
        │
        ▼
[Rules Engine — agents/rules.py]
  "This is a complex question. It has relationship queries,
   database queries, and document questions."
        │
        ├──► Sub-question 1: "Who owns Payments API?"  → graph
        │             │
        │             ▼
        │    [Graph Agent] → typed traversal → Knowledge Graph → Evidence
        │
        ├──► Sub-question 2: "What incidents occurred?" → sql
        │             │
        │             ▼
        │    [SQL Agent] → validated SQL → Database → Evidence
        │
        └──► Sub-question 3: "What decisions prevent recurrence?" → vector/hybrid
                      │
                      ▼
             [Hybrid Retriever] → Document Search → Evidence

All Evidence streams merged → Answer
```

---

## Why Rules + AI Together?

You might ask: "If you have an AI, why do you also need rules?"

**The honest answer:** AI is powerful but not perfectly reliable. Rules are reliable but not flexible. The best systems combine both:

| Alone | Problems |
|-------|---------|
| AI only | Sometimes routes graph questions to vector search; can't guarantee safety |
| Rules only | Too rigid, can't handle open-ended natural language |
| Rules + AI | AI handles language understanding; rules enforce correctness and safety |

This is called **human-in-the-loop design at the system level** — the rules act as a human sanity-check on the AI's decisions.

---

## What This Means for the Business

| Risk | Without Phase 9 | With Phase 9 |
|------|-----------------|--------------|
| AI routes relationship question to wrong retriever | Gets wrong answer or no answer | Rules force correct "graph" strategy |
| AI writes arbitrary database queries | Could access or modify any data | SQL agent validates and blocks unsafe SQL |
| AI writes arbitrary graph queries | Could traverse restricted data | Graph agent uses only 4 typed traversals |
| New data source added | Requires changing retrieval code | Implement 2-method protocol, plug in |

---

## The Test Strategy

Phase 9 added two test files with **12 tests** each:

1. **`tests/unit/test_rules.py`** — 12 tests proving:
   - Entity extraction finds known service names
   - Time ranges are extracted correctly
   - Relationship keywords force graph strategy
   - Aggregation keywords force SQL strategy
   - Policy keywords force vector strategy
   - Unknown strategies are normalised to "hybrid"

2. **`tests/unit/test_agents.py`** — covers SQL and Graph agents run offline with fake data

---

## The One-Sentence Summary

> Phase 9 builds the brain's decision layer: a rules engine that deterministically corrects AI routing decisions, a SQL specialist that only executes validated database queries, a graph specialist that only uses pre-defined traversal paths, and an integration protocol that lets any new data source plug in without changing the AI.

**Status:** Completed ✅
