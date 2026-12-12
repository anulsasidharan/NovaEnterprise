# Phase 8 — Memory: Plain-English Explanation

> **Audience:** Interview boards and recruiters with no technical background.
> **Goal:** Explain what was built in Phase 8 and *why* it matters, as if explaining to a smart
> friend who has never coded.

---

## Where We Left Off

By the end of Phase 7, the system could:
- Find answers from documents, databases, and a knowledge graph (Phase 6)
- Block SQL attacks, injection attacks, and strip secrets from answers (Phase 7)
- Authenticate users with login tokens and control who can do what (Phase 3)

But there was still a gap: **the system had no memory**. Every time an analyst asked a question, the system started completely fresh — it had no recollection of past conversations, no record of what a user preferred, and no way to look up similar questions it had already answered before.

**Phase 8 gives the AI platform four types of memory**, just like how a good human analyst would remember context from previous conversations.

---

## The Problem in Plain English

Imagine hiring a brilliant research assistant. They can find answers from any document, any database, any chart. But at the start of every single meeting, they have **no memory of previous meetings**. They ask the same clarifying questions every time. They don't remember that you prefer bullet points. They can't say "this is similar to what you asked me last month."

That is frustrating and inefficient.

**Phase 8 fixes this.** It gives the assistant four distinct types of memory — each designed for a different need.

---

## The Four Types of Memory

### Memory Type 1: Short-Term Conversation Memory (P8-1)
**What it stores:** The recent back-and-forth turns of one conversation session.

**Simple analogy:** This is like working memory or RAM in a computer — it holds what was said *in this conversation* so the assistant can follow along.

**How it works:** Stored in Redis (a very fast in-memory database) under a key tied to the session. It automatically expires after 1 hour of inactivity, just like a session cookie in a browser.

**Example:** If you first ask "What happened to the Payments API?" and then follow up with "Who was affected?", short-term memory lets the assistant understand that "who" refers to the Payments API.

**Key design detail:** We cap it at 20 turns. This keeps memory from growing forever and focuses attention on what's most recent.

---

### Memory Type 2: Long-Term Persistent Memory (P8-2)
**What it stores:** User preferences and learned patterns that survive across sessions.

**Simple analogy:** This is like an analyst's notebook — the things they write down and bring to every meeting: "This client prefers concise bullet points", "This team uses Q3 2024 as their reference quarter".

**How it works:** Stored in SQLite (a small file database) in a file called `data/memory.db`. Unlike the Redis short-term memory, this never expires automatically — it persists until deleted.

**Example:** "User prefers answers in bullet-point format" is a long-term preference. The next time the same user asks a question, the system knows to format the answer as bullets without being asked.

**What it looks like in the database:**
| Field | Example Value |
|-------|---------------|
| user_id | "analyst-01" |
| category | "preference" |
| content | {"format": "bullet_points"} |
| created_at | "2024-09-25 14:00:00" |

---

### Memory Type 3: Episodic Memory (P8-3a)
**What it stores:** A log of everything that happened during one research session — like a session replay.

**Simple analogy:** A flight data recorder ("black box") for each research session. If something goes wrong, engineers can replay exactly what decisions were made, in what order.

**How it works:** Also stored in Redis (like short-term memory), but instead of conversation turns, it records *workflow events*: "strategy chosen: graph", "node completed: decompose", "evidence found: 3 items".

**Why it matters:** This lets the engineering team debug exactly why the AI gave a certain answer. It also enables a future "explain your reasoning" button in the UI.

---

### Memory Type 4: Semantic Memory (P8-3b)
**What it stores:** Previous questions and their answers, indexed by meaning so similar questions can be found.

**Simple analogy:** A smart filing system where documents are stored not by filename but by what they *mean*. Searching for "data retention rules" also finds documents about "storage policy" because the meaning is similar.

**How it works:** When an answer is generated, the system stores the Q&A pair as a "meaning fingerprint" (called an embedding vector). When a new question arrives, the system checks whether it has answered something similar before and surfaces those past answers.

**Why it matters:** If 10 analysts have all asked similar questions about the Payments API, the 11th analyst gets an answer much faster because the system remembers the previous answers.

---

## How the Four Memories Work Together

```
Analyst asks a new question
        │
        ▼
[Short-term Memory]          ← "What did we say earlier in this conversation?"
        │
        ▼
[Semantic Memory]            ← "Have I answered something like this before?"
        │
        ▼
Research AI runs the workflow
        │
        ▼
[Episodic Memory]            ← "Log every decision made during this session"
        │
        ▼
Answer returned to analyst
        │
        ▼
[Long-term Memory]           ← "Remember preferences for next time"
```

---

## The One File That Does It All (P8-3)

All four memory types are accessed through a single entry point: `memory/memory_service.py`.

This is a design principle called **unified interface**. The workflow nodes and future components never need to know whether they are talking to Redis or SQLite — they just call:

```
memory_service.add_turn(...)
memory_service.store_long_term(...)
memory_service.record_event(...)
memory_service.search_semantic(...)
```

This means if the team ever wants to swap Redis for a different cache system, only the memory service changes — nothing else does.

---

## Safety Design: Failures Never Crash the Workflow

A critical design decision: **every memory operation is wrapped in error handling**. If Redis is down, the assistant keeps working — it just doesn't have access to short-term memory for that session. If the SQLite file is locked, long-term preferences are unavailable but the workflow continues.

This is called **graceful degradation** — a core invariant of this platform (see CLAUDE.md rule 7).

---

## What This Means for the Business

| Scenario | Without Phase 8 | With Phase 8 |
|---------|-----------------|--------------|
| Analyst follows up: "Who was affected?" | AI has no context from prior turns | AI understands "who" = Payments API customers |
| Same analyst asks the same question again | Full retrieval runs from scratch | Similar past answer surfaces immediately |
| Team needs to audit why the AI gave a certain answer | No record exists | Full session event log available for replay |
| User always wants bullet points | Has to specify every time | Stored once, applied automatically |

---

## The Test Strategy

Phase 8 added `tests/unit/test_memory_service.py` with **16 tests** covering:
- Short-term memory: add, get, cap enforcement, isolation, clear
- Long-term memory: store, retrieve, delete, category isolation
- Episodic memory: record, get, session isolation, clear
- Semantic memory: add, search, top-k limit, empty index safety

**All tests run completely offline** — fakeredis replaces Redis, SQLite uses a temp directory. No network, no real database needed.

---

## The One-Sentence Summary

> Phase 8 gives the research AI platform four types of memory: short-term conversation context (Redis), long-term user preferences (SQLite), a session event log for debugging (Redis), and a semantic store that finds similar past answers — all accessed through a single safe interface that never crashes the workflow if a backing store is unavailable.

**Status:** Completed ✅
