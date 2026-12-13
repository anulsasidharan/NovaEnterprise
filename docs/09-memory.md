# 09 – Memory: Four Scopes, Kept Separate

## What are we building?

Four independent memory scopes, each in its own store, surfaced per research session as
`memory_used` and rendered as four separate boxes in the UI.

```text
User memory            → PostgreSQL  user_memory            per analyst, long-lived
Conversation memory    → Redis       conv:<conversation_id> per conversation, TTL
Organizational memory  → PostgreSQL  organizational_memory  curated, shared by everyone
Previous research      → vector store, kind=research_session  similar past questions
```

## Why?

"Memory" as a single bucket becomes unexplainable and unsafe: you cannot tell a user *why* the system
knew something, you cannot delete just their data, and one person's private context leaks into another's
answer. Separating the scopes makes provenance, retention and deletion all tractable.

## Which concept does it teach?

That memory scope is a *product* decision before it is a storage decision: who owns the fact, how long it
lives, and who may see it.

---

## 1. The four scopes

| Scope | Store | Lifetime | Visibility | Written by |
|---|---|---|---|---|
| user | `user_memory` table | until the user clears it | that user only | `remember_user_interest` after each question |
| conversation | Redis list, TTL | short (TTL) | that conversation | `append_conversation` per turn |
| organizational | `organizational_memory` table | curated / seeded | everyone | seeded from `sample_data/organizational_memory.json` |
| previous research | vector store, `kind=research_session` | as long as sessions are kept | everyone | `index_research` when a session completes |

The facade loads all four in one call:

```python
# memory/memory_service.py
async def load_for_question(self, *, user_id, conversation_id, question, session_id) -> dict[str, Any]:
    return {
        "user_memory": await self.user_facts(user_id),
        "conversation_memory": await self.conversation(conversation_id),
        "organizational_memory": await self.organizational_facts(question),
        "previous_research": await self.similar_research(question, exclude_session_id=session_id),
    }
```

That dict is `ResearchState["memory_used"]`, and the contract type is `MemoryUsed`
(`backend/app/schemas/research.py`). The UI never has to guess where a fact came from.

## 2. Organizational memory does real work

It is not decoration. The canonical question says "last quarter" – a phrase the system can only resolve
because the fiscal calendar is a curated organizational fact:

```python
# fiscal calendar is always useful when a time phrase is present
if row.topic == "fiscal_calendar" and any(
    t in question.lower() for t in ("quarter", "q1", "q2", "q3", "q4", "year")
):
    overlap += 3
```

`rag/time_ranges.py` then turns "last quarter" into `2026-04-01 … 2026-07-01`, which is what both the SQL
template and the Cypher traversal filter on.

## 3. Previous-research memory is retrieval, not storage

A completed session is embedded **by its question** and indexed with `kind=research_session`:

```python
await get_vector_store().add_documents(
    [
        VectorDocument(
            id=f"research:{session_id}",
            text=question,
            metadata={
                "kind": "research_session",
                "session_id": session_id,
                "answer": (answer_text or "")[:500],
            },
        )
    ]
)
```

Asking a similar question later surfaces the earlier session with a similarity score, so an analyst can
open it rather than re-running the work. The `filters={"kind": ...}` argument is what keeps session
vectors and document-chunk vectors from polluting each other in the same collection.

## 4. Privacy controls

- `redact_secrets(content)` runs before anything is written to `user_memory`.
- Duplicate facts are dropped (`if any(m.content == cleaned for m in existing): return`).
- `GET /api/v1/memory/me` shows a user exactly what is stored about them.
- `DELETE /api/v1/memory/me` clears it – one scope, one owner, one delete.
- Conversation memory expires on its own via the Redis TTL.

Nothing writes customer PII or credentials into memory; what is stored is interests
(`"Interested in: Payments API"`) and curated organisational facts.

## Files to open

- `memory/memory_service.py` – `MemoryService`, `load_for_question`
- `memory/user_memory.py` – `remember`, `recall`, `clear`
- `memory/short_term.py` – Redis conversation, agent state, session, cache helpers
- `sample_data/organizational_memory.json`
- `rag/time_ranges.py` – `resolve_time_range`
- `backend/app/api/misc.py` – `/memory/me` routes

## Command to run

```bash
make demo
# then, with the backend running:
curl -s localhost:8001/api/v1/memory/me -H "Authorization: Bearer $TOKEN" | python -m json.tool
```

## What students should observe

The last line of `make demo` reports how many facts each scope contributed:

```text
  memory used: {'user_memory': 1, 'conversation_memory': 0, 'organizational_memory': 3, 'previous_research': 0}
```

Run `make demo` a **second** time and `previous_research` becomes non-zero – the first session is now a
memory. `user_memory` grows only when the question mentions entities the system recognises;
`conversation_memory` stays 0 until you pass a `conversation_id` (the `/search` page does).

## Modification students can try

Add a fifth scope, "team memory": a table keyed by `team_id`, loaded in `load_for_question`, and rendered
as a fifth box. Then ask the harder question: when two scopes disagree, which one wins? Encode your answer
in `synthesize_answer` and write a test for it.

## Common errors

- Putting everything in one table with a `scope` column and then finding you cannot honour "delete my
  data" without touching shared facts.
- Forgetting `filters={"kind": "research_session"}` and retrieving past questions as if they were
  document evidence.
- Storing whole answers in user memory: it grows without bound and re-injects stale conclusions. Store the
  interest, retrieve the session.

## Production extension

Add TTL and review workflows to organizational memory (curated facts go stale), summarise conversation
memory once it exceeds N turns, encrypt user memory at rest, and add an export endpoint alongside the
delete one for data-subject requests.
