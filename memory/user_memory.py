"""User memory: what an individual analyst cares about (DB table `user_memory`).

Kept separate from conversation memory (Redis, short-lived), organisational
memory (curated facts) and previous-research memory (past sessions).
"""

from __future__ import annotations

from sqlalchemy import delete, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.guardrails import redact_secrets
from app.models import UserMemory


class UserMemoryService:
    async def remember(
        self, db: AsyncSession, user_id: str, content: str, meta: dict | None = None, scope: str = "user"
    ) -> None:
        cleaned = redact_secrets(content).strip()
        if not cleaned:
            return
        existing = await self.list(db, user_id, limit=100)
        if any(m.content == cleaned for m in existing):
            return
        db.add(UserMemory(user_id=user_id, scope=scope, content=cleaned, meta=meta or {}))

    async def list(self, db: AsyncSession, user_id: str, limit: int = 20) -> list[UserMemory]:
        res = await db.execute(
            select(UserMemory)
            .where(UserMemory.user_id == user_id)
            .order_by(UserMemory.created_at.desc())
            .limit(limit)
        )
        return list(res.scalars())

    async def recall(self, db: AsyncSession, user_id: str, limit: int = 5) -> list[str]:
        return [m.content for m in await self.list(db, user_id, limit)]

    async def clear(self, db: AsyncSession, user_id: str) -> int:
        result = await db.execute(delete(UserMemory).where(UserMemory.user_id == user_id))
        return int(result.rowcount or 0)


user_memory = UserMemoryService()
