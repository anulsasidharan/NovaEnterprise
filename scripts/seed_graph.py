"""Build the knowledge graph (Neo4j or memory) and write database/neo4j/seed.cypher.

python scripts/seed_graph.py
"""

from __future__ import annotations

import asyncio
from pathlib import Path

from app.core.config import settings
from app.core.logging import setup_logging
from rag.graph_seed import seed_graph, to_cypher_script


async def main() -> None:
    setup_logging()
    counts = await seed_graph()
    out = Path(__file__).resolve().parents[1] / "database" / "neo4j" / "seed.cypher"
    out.write_text(to_cypher_script(), encoding="utf-8")
    print(f"graph store={settings.graph_store} seeded: {counts}; cypher written to {out}")


if __name__ == "__main__":
    asyncio.run(main())
