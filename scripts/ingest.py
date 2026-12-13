"""(Re)run the knowledge pipeline over sample_data/documents.   python scripts/ingest.py"""

from __future__ import annotations

import asyncio

from app.core.database import create_tables
from app.core.logging import setup_logging
from rag.ingest import ingest_documents


async def main() -> None:
    setup_logging()
    await create_tables()
    totals = await ingest_documents()
    print("ingested:", totals)


if __name__ == "__main__":
    asyncio.run(main())
