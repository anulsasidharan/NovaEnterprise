# MCP integration (optional)

```text
Agent  →  MCP client  →  MCP server (integrations/mcp/server.py)  →  Business tools (app/tools/research_tools.py)
```

The Model Context Protocol lets any MCP-capable agent (Claude Desktop, IDEs, a LangGraph agent using
`langchain-mcp-adapters`) discover and call the research tools without custom glue code.

## Run the demo

```bash
export PYTHONPATH=".;backend"        # Windows: set PYTHONPATH=.;backend
python -m integrations.mcp.client_example
```

Expected output: the two tools (`search_documents`, `graph_neighbours`), three cited document hits for
"Payments API outage decisions" and the number of graph paths around the Payments API.

## Use from Claude Desktop

```json
{
  "mcpServers": {
    "novaenterprise-research": {
      "command": "python",
      "args": ["-m", "integrations.mcp.server"],
      "cwd": "<path>/project-02-enterprise-intelligence",
      "env": { "PYTHONPATH": ".;backend", "DEMO_MODE": "true" }
    }
  }
}
```

## Security

* Only **read-only** tools are exposed. Document deletion, full reindex and graph mutation stay behind
  the API's approval flow (`ToolPolicy`).
* The server reuses the same `ToolRegistry`, so timeouts, policies and telemetry apply.
