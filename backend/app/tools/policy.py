"""Tool permissioning.

TEACHING POINT: an agent should be able to *propose* any action but only
*execute* safe ones. Every tool is classified read-only or approval-required.
In this project nearly everything is read-only research; the consequential
actions (delete document, reindex everything, mutate the graph) go through
`approval_requests` and an admin decision.
"""

from __future__ import annotations

import asyncio
import time
from dataclasses import dataclass
from typing import Any

from langchain_core.tools import BaseTool

from app.core.config import settings


@dataclass
class ToolPolicy:
    name: str
    description: str
    requires_approval: bool = False
    roles_allowed: tuple[str, ...] = ("viewer", "analyst", "admin")


@dataclass
class ToolResult:
    tool: str
    arguments: dict[str, Any]
    ok: bool
    output: Any = None
    error: str | None = None
    duration_ms: int = 0
    approval_required: bool = False

    def to_dict(self) -> dict[str, Any]:
        return {
            "tool": self.tool,
            "ok": self.ok,
            "output": self.output,
            "error": self.error,
            "duration_ms": self.duration_ms,
            "approval_required": self.approval_required,
        }


TOOL_POLICIES: dict[str, ToolPolicy] = {
    "search_documents": ToolPolicy("search_documents", "Hybrid search over indexed documents"),
    "run_sql_readonly": ToolPolicy(
        "run_sql_readonly",
        "Validated read-only SQL over the allowlisted schema",
        roles_allowed=("analyst", "admin"),
    ),
    "graph_traverse": ToolPolicy("graph_traverse", "Typed Cypher traversal over the knowledge graph"),
    "graph_neighbours": ToolPolicy("graph_neighbours", "Neighbours of a graph node"),
    "delete_document": ToolPolicy(
        "delete_document",
        "Delete a document and its index entries",
        requires_approval=True,
        roles_allowed=("admin",),
    ),
    "reindex_all": ToolPolicy(
        "reindex_all", "Re-run the full ingestion pipeline", requires_approval=True, roles_allowed=("admin",)
    ),
    "graph_mutation": ToolPolicy(
        "graph_mutation", "Write to the knowledge graph", requires_approval=True, roles_allowed=("admin",)
    ),
}


def needs_approval(tool_name: str) -> tuple[bool, str]:
    policy = TOOL_POLICIES.get(tool_name)
    if policy is None:
        return True, f"unknown tool '{tool_name}' is never auto-executed"
    if policy.requires_approval:
        return True, f"'{tool_name}' is a consequential action and requires admin approval"
    return False, ""


class ToolRegistry:
    def __init__(self) -> None:
        self._tools: dict[str, BaseTool] = {}

    def register(self, tool: BaseTool) -> None:
        self._tools[tool.name] = tool

    def names(self) -> list[str]:
        return sorted(self._tools)

    def describe(self) -> list[dict[str, Any]]:
        return [
            {
                "name": name,
                "description": tool.description,
                "requires_approval": TOOL_POLICIES.get(name, ToolPolicy(name, "")).requires_approval,
            }
            for name, tool in sorted(self._tools.items())
        ]

    async def execute(self, name: str, arguments: dict[str, Any], *, approved: bool = False) -> ToolResult:
        start = time.perf_counter()
        required, reason = needs_approval(name)
        if required and not approved:
            return ToolResult(tool=name, arguments=arguments, ok=False, error=reason, approval_required=True)
        tool = self._tools.get(name)
        if tool is None:
            return ToolResult(tool=name, arguments=arguments, ok=False, error=f"unknown tool {name}")
        try:
            output = await asyncio.wait_for(tool.ainvoke(arguments), timeout=settings.tool_timeout_seconds)
            result = ToolResult(tool=name, arguments=arguments, ok=True, output=output)
        except TimeoutError:
            result = ToolResult(tool=name, arguments=arguments, ok=False, error="tool timeout")
        except Exception as exc:  # noqa: BLE001
            result = ToolResult(tool=name, arguments=arguments, ok=False, error=str(exc)[:500])
        result.duration_ms = int((time.perf_counter() - start) * 1000)
        return result


registry = ToolRegistry()
