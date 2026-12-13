"""Facade over the four memory scopes used by the research workflow.

    User memory            -> DB `user_memory`          (per analyst, long-lived)
    Conversation memory    -> Redis list `conv:<id>`    (per conversation, TTL)
    Organizational memory  -> DB `organizational_memory` (curated facts, shared)
    Previous research      -> vector store, kind=research_session (similar past questions)

TEACHING POINT: keeping the scopes separate lets us explain *where* a fact
came from and apply different retention / privacy rules to each.
"""

from __future__ import annotations

from typing import Any

from sqlalchemy import select

from app.core.database import session_scope
from app.models import OrganizationalMemory
from memory.short_term import short_term_memory
from memory.user_memory import user_memory
from rag.retriever import tokenize
from rag.vector_store import VectorDocument, get_vector_store


class MemoryService:
    # ---- organizational memory ----
    async def organizational_facts(self, question: str, limit: int = 3) -> list[str]:
        q_tokens = set(tokenize(question))
        async with session_scope() as db:
            rows = list((await db.execute(select(OrganizationalMemory))).scalars())
        scored = []
        for row in rows:
            tokens = set(tokenize(f"{row.topic} {row.content} {' '.join(row.tags or [])}"))
            overlap = len(q_tokens & tokens)
            # fiscal calendar is always useful when a time phrase is present
            if row.topic == "fiscal_calendar" and any(
                t in question.lower() for t in ("quarter", "q1", "q2", "q3", "q4", "year")
            ):
                overlap += 3
            if overlap:
                scored.append((overlap, f"[{row.topic}] {row.content}"))
        scored.sort(key=lambda x: x[0], reverse=True)
        return [s for _, s in scored[:limit]]

    # ---- conversation memory ----
    async def conversation(self, conversation_id: str | None, last_n: int = 6) -> list[str]:
        if not conversation_id:
            return []
        turns = await short_term_memory.conversation(conversation_id, last_n=last_n)
        return [f"{t['role']}: {t['content'][:300]}" for t in turns]

    async def append_conversation(self, conversation_id: str | None, role: str, content: str) -> None:
        if conversation_id:
            await short_term_memory.append_turn(conversation_id, role, content)

    # ---- user memory ----
    async def user_facts(self, user_id: str, limit: int = 5) -> list[str]:
        async with session_scope() as db:
            return await user_memory.recall(db, user_id, limit)

    async def remember_user_interest(self, user_id: str, question: str, entities: list[str]) -> None:
        if not entities:
            return
        async with session_scope() as db:
            await user_memory.remember(
                db, user_id, f"Interested in: {', '.join(entities[:5])}", {"question": question[:200]}
            )

    # ---- previous research ----
    async def similar_research(
        self, question: str, exclude_session_id: str | None = None, limit: int = 3
    ) -> list[dict[str, Any]]:
        hits = await get_vector_store().search(
            question, top_k=limit + 1, filters={"kind": "research_session"}
        )
        out = []
        for h in hits:
            if h.metadata.get("session_id") == exclude_session_id:
                continue
            out.append(
                {
                    "session_id": h.metadata.get("session_id"),
                    "question": h.text,
                    "similarity": round(float(h.score), 3),
                }
            )
        return out[:limit]

    async def index_research(self, session_id: str, question: str, answer_text: str | None) -> None:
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

    # ---- all together ----
    async def load_for_question(
        self, *, user_id: str, conversation_id: str | None, question: str, session_id: str
    ) -> dict[str, Any]:
        return {
            "user_memory": await self.user_facts(user_id),
            "conversation_memory": await self.conversation(conversation_id),
            "organizational_memory": await self.organizational_facts(question),
            "previous_research": await self.similar_research(question, exclude_session_id=session_id),
        }


memory_service = MemoryService()
