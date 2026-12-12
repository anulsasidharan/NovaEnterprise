# Phase 11 — Graph Orchestration and Research Service: Plain-English Explanation

> **Audience:** Interview boards and recruiters with no technical background.
> **Goal:** Explain what was built in Phase 11 and *why* it matters.

---

## Where We Left Off

After Phase 10, we had all the **pieces** of the research machine:
- 10 individual processing steps (nodes), each doing one job
- A rules engine, SQL specialist, graph specialist, vector search, memory service, and guardrails

What was missing: **the railway that connects all the stations**.  The nodes existed as separate Python functions, but nothing was wiring them together and no real research session could run end-to-end.

**Phase 11 builds four things that make the system actually run:**
1. A **checkpoint recorder** — saves progress at each step
2. A **graph conductor** — connects all 10 nodes in the right order
3. An **event stopwatch** — times every step so it can be shown to users
4. A **session manager** — the project manager who starts, tracks, and stores research sessions

---

## The Big Idea: From Blueprint to Running Factory

Imagine a car factory. After Phase 10, all the machines on the assembly line existed: the welding robot, the paint booth, the testing station. But they weren't wired together and no car had actually been built.

**Phase 11 wires the assembly line, turns on the power, and builds the first car.**

---

## Component 1: The Checkpoint Recorder (P11-1)

**What it does:** Saves a snapshot of the research state after every step.

**Why it matters:**
- If the system crashes mid-research, it can resume from the last saved checkpoint instead of starting over
- Each snapshot is stored in memory keyed by "session ID" — like a named save slot in a video game
- In production (a future phase), this would save to a database so work survives server restarts

**Simple analogy:** A clipboard on the assembly line. Every time a station finishes, the supervisor writes the current status on the clipboard so the next shift knows where things stand.

---

## Component 2: The Graph Conductor (P11-2)

**What it does:** Connects all 10 workflow nodes into a directed graph with one special decision point.

**The railway analogy:**

```
Station 1: Analyze Question
     ↓
Station 2: Assess Complexity  
     ↓
Station 3: Decompose into Sub-Questions
     ↓
Station 4: Route Each Sub-Question
     ↓
Station 5: Collect Evidence
     ↓
Station 6: Check for Gaps
     ↓
     ├─── If gaps exist → Station 7: Corrective Retrieval
     │                          ↓
     └─── If all answered ──────┤
                                ↓
Station 8: Verify Evidence
     ↓
Station 9: Write the Answer
     ↓
Station 10: Verify Citations
     ↓
   DONE
```

**The one decision point:** After checking for gaps (Station 6), there is a fork in the railway:
- If some sub-questions still have no evidence AND the system hasn't tried correcting yet → take the corrective loop track
- If everything is answered OR we've already tried correcting → skip the loop

This fork is called a **conditional edge** in LangGraph. It prevents infinite loops because the loop is capped at 1 retry by default.

---

## Component 3: The Event Stopwatch (P11-3)

**What it does:** Times every node execution and records what happened.

**What it records for each step:**
- Which node ran (e.g., "analyze_query")
- When it started and when it finished
- How long it took (in milliseconds)
- Whether it succeeded or encountered an error

**Why it matters:**
- The frontend can display a live progress bar: "✓ Analyzing question (45ms) ✓ Assessing complexity (12ms) ⏳ Collecting evidence..."
- If something goes wrong, the event log tells exactly which step failed and why
- Gives the team visibility into performance bottlenecks

**Simple analogy:** A race official with a stopwatch at each hurdle. After the race, they can tell you exactly where the athlete slowed down.

---

## Component 4: The Research Session Manager (P11-4)

**What it does:** Manages the entire lifecycle of a research question from "submitted" to "answered".

**The lifecycle:**

| Stage | What happens |
|-------|--------------|
| `pending` | Question received, session ID assigned, waiting for the workflow to start |
| `running` | The 10-node assembly line is actively processing the question |
| `completed` | Answer ready with citations, evidence count, and verification score |
| `failed` | Something went wrong — the error is stored and the session is marked failed gracefully |

**The 202-and-Poll pattern explained simply:**

Imagine you call a restaurant to order a cake for a party. The kitchen says: "We've received your order. Here's your order number: #42. Call us back to check if it's ready." You don't stay on the phone for 20 minutes while they bake. You call back every 10 minutes to check.

That's exactly what happens:
1. The analyst submits a question → the system immediately says "Here's your session ID" (this is the **202 Accepted** response)
2. The heavy research work runs in the background (the LangGraph workflow)
3. The frontend's browser polls the status endpoint every 2 seconds: "Is it done yet? Is it done yet?"
4. When done, the full answer is there to display

**Why not just wait?** Research takes 5-30 seconds. Web browsers will time out if they wait that long. The 202 pattern keeps the HTTP connection fast while the work runs separately.

---

## How the Service Manager Calls the Graph

```
Analyst submits question
        │
        ▼
API receives POST /api/v1/research
        │
        ├── Creates session record (status=pending)
        ├── Returns 202 immediately ◄── Analyst gets session ID right away
        │
        ▼
Background Task starts AFTER the response is sent:
        │
        ├── Status → "running"
        ├── Builds the LangGraph workflow with the stopwatch attached
        ├── Runs all 10 nodes in order
        ├── Saves timing events from the stopwatch
        ├── Status → "completed" (with answer, citation count, verification score)
        │
        ▼
Analyst polls GET /api/v1/research/{id} every 2 seconds
        │
        ▼
When status == "completed" → answer is displayed
```

---

## What the System Can Do After Phase 11

This is the first phase where **a real answer is produced end-to-end**:
- Submit any question via the API
- Get a session ID immediately (202)
- Watch the research progress through the events endpoint
- Retrieve a cited, verified answer when complete

The demo command (`make demo`) now runs the full pipeline with the fake LLM and prints the actual workflow output — no more stub answers.

---

## The Test Strategy

Phase 11 added `tests/unit/test_graph_orchestration.py` with **19 tests** covering:

| Test | What it checks |
|------|---------------|
| `test_graph_nodes_list_has_expected_count` | GRAPH_NODES has exactly 10 entries |
| `test_graph_nodes_contains_all_required_nodes` | No node name is missing |
| `test_build_graph_compiles_without_error` | Graph builds without import or wiring errors |
| `test_build_graph_with_tracer_compiles` | Graph builds when a tracer is attached |
| `test_checkpointer_stores_and_retrieves` | Put + get round-trip works |
| `test_checkpointer_returns_latest_put` | Second put overwrites first in get() |
| `test_tracer_records_successful_node` | Timing event created for a successful node |
| `test_tracer_records_error_and_reraises` | Error is recorded AND exception propagates |
| `test_research_service_run_workflow_simple` | Simple question completes offline |
| `test_research_service_run_workflow_canonical` | Canonical question runs without crashing |
| `test_canonical_question_end_to_end` | Full end-to-end: status set, events recorded |

**All 19 tests run offline** — no API key, no network, no Docker.

---

## The One-Sentence Summary

> Phase 11 wires the 10 workflow nodes into a running LangGraph graph, adds a stopwatch on every step, connects it to a session manager that returns a tracking ID immediately, and runs the full research pipeline in the background — turning all the previous phases from individual parts into a working end-to-end research machine.

**Status:** Completed ✅
