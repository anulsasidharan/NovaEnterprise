"""Example MCP client: an agent discovering and calling tools on the NovaEnterprise MCP server.

Run:  python -m integrations.mcp.client_example      (PYTHONPATH=.;backend)
"""

from __future__ import annotations

import asyncio
import json
import os
import sys

from mcp import ClientSession
from mcp.client.stdio import StdioServerParameters, stdio_client


async def main() -> None:
    env = dict(os.environ)
    env.setdefault("PYTHONPATH", os.pathsep.join([os.getcwd(), os.path.join(os.getcwd(), "backend")]))
    params = StdioServerParameters(command=sys.executable, args=["-m", "integrations.mcp.server"], env=env)
    async with stdio_client(params) as (read, write):
        async with ClientSession(read, write) as session:
            await session.initialize()
            tools = await session.list_tools()
            print("Tools exposed by the MCP server:")
            for tool in tools.tools:
                print(f"  - {tool.name}: {tool.description}")
            result = await session.call_tool(
                "search_documents", {"query": "Payments API outage decisions", "top_k": 3}
            )
            for content in result.content:
                if content.type == "text":
                    data = json.loads(content.text)
                    for hit in data.get("output", {}).get("results", []):
                        print(f"  * {hit['title']} (score {hit['score']})")
            result = await session.call_tool("graph_neighbours", {"name": "Payments API"})
            for content in result.content:
                if content.type == "text":
                    data = json.loads(content.text)
                    print(f"  graph paths for Payments API: {len(data.get('output', {}).get('paths', []))}")


if __name__ == "__main__":
    asyncio.run(main())
