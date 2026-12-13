"""MCP server exposing read-only NovaEnterprise research tools over stdio.

    Agent (any MCP-capable client)
      ↓
    MCP client  (integrations/mcp/client_example.py)
      ↓
    MCP server  (this file)
      ↓
    Business tools (app/tools/research_tools.py, same ToolPolicy as the API)

Run:  python -m integrations.mcp.server        (PYTHONPATH=.;backend)
"""

from __future__ import annotations

from typing import Any

from mcp.server.mcpserver import MCPServer

server = MCPServer(
    name="novaenterprise-research",
    instructions="Read-only enterprise research tools: document search and knowledge-graph neighbours.",
)


@server.tool()
async def search_documents(query: str, top_k: int = 5) -> dict[str, Any]:
    """Hybrid search over NovaEnterprise documents (postmortems, ADRs, policies, meeting notes)."""
    from app.tools.policy import registry

    return (await registry.execute("search_documents", {"query": query, "top_k": top_k})).to_dict()


@server.tool()
async def graph_neighbours(name: str) -> dict[str, Any]:
    """Direct relationships of a customer, service, team, incident, decision or project in the knowledge graph."""
    from app.tools.policy import registry

    return (await registry.execute("graph_neighbours", {"name": name})).to_dict()


async def _bootstrap() -> None:
    from app.services.seed_service import bootstrap_demo_data

    await bootstrap_demo_data()


if __name__ == "__main__":
    import asyncio

    asyncio.run(_bootstrap())
    server.run(transport="stdio")
