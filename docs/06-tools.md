# 06 – Tools: Safe SQL, Read-Only Cypher, Policy and MCP

## What are we building?

Four LangChain tools, a `ToolPolicy` registry that decides what may execute without a human, two
validators that make dangerous queries structurally impossible, and an MCP server that exposes the safe
subset to any MCP-capable agent.

## Why?

A "SQL agent" that can run whatever the model writes is a remote-code-execution feature with a friendly
name. The same is true of a Cypher agent. This project treats the validator, not the prompt, as the
security boundary.

## Which concept does it teach?

Capability design: *propose* freely, *execute* narrowly. Also the difference between a guardrail that asks
the model nicely and one that rejects the statement.

---

## 1. The tools

```python
# backend/app/tools/research_tools.py
@tool
async def search_documents(query: str, top_k: int = 5, mode: str = "hybrid") -> dict[str, Any]: ...
@tool
async def run_sql_readonly(sql: str) -> dict[str, Any]: ...
@tool
async def graph_neighbours(name: str) -> dict[str, Any]: ...
@tool
async def graph_traverse(...) -> dict[str, Any]: ...
```

## 2. The policy

```python
TOOL_POLICIES: dict[str, ToolPolicy] = {
    "search_documents": ToolPolicy("search_documents", "Hybrid search over indexed documents"),
    "run_sql_readonly": ToolPolicy(
        "run_sql_readonly",
        "Validated read-only SQL over the allowlisted schema",
        roles_allowed=("analyst", "admin"),
    ),
    "graph_traverse": ToolPolicy("graph_traverse", "Typed Cypher traversal over the knowledge graph"),
    "graph_neighbours": ToolPolicy("graph_neighbours", "Neighbours of a graph node"),
    "delete_document": ToolPolicy("delete_document", "...", requires_approval=True, roles_allowed=("admin",)),
    "reindex_all": ToolPolicy("reindex_all", "...", requires_approval=True, roles_allowed=("admin",)),
    "graph_mutation": ToolPolicy("graph_mutation", "...", requires_approval=True, roles_allowed=("admin",)),
}
```

The default for anything unrecognised is refusal, not execution:

```python
def needs_approval(tool_name: str) -> tuple[bool, str]:
    policy = TOOL_POLICIES.get(tool_name)
    if policy is None:
        return True, f"unknown tool '{tool_name}' is never auto-executed"
```

`ToolRegistry.execute(name, args, approved=False)` returns a `ToolResult` with
`approval_required=True` instead of running a consequential tool. `GET /api/v1/mcp/tools` renders the
same table for the Settings page.

## 3. The SQL validator – the lesson of this stage

`rag/sql_retrieval.py` layers four defences:

1. **Allowlisted schema.** Only 11 tables exist as far as the agent is concerned.
2. **Statement validation.** `validate_sql()` rejects everything that is not a single read query.
3. **Forced `LIMIT`.** Added if missing, capped if present (`SQL_ROW_LIMIT`, default 50).
4. **Read-only execution.** `run_read_only()` executes and then `rollback()`s.

```python
FORBIDDEN = re.compile(
    r"\b(insert|update|delete|drop|alter|create|truncate|grant|revoke|attach|detach|"
    r"pragma|vacuum|replace|exec|execute|copy|merge|call)\b",
    re.I,
)


def validate_sql(sql: str, row_limit: int | None = None) -> SqlValidation:
    if ";" in cleaned:
        return SqlValidation(False, "multiple statements are not allowed")
    if "--" in cleaned or "/*" in cleaned:
        return SqlValidation(False, "comments are not allowed")
    if not re.match(r"^(select|with)\b", ...):
        return SqlValidation(False, "only SELECT statements are allowed")
    if FORBIDDEN.search(cleaned):
        return SqlValidation(False, "statement contains a forbidden keyword")
    unknown = [t for t in tables if t not in ALLOWED_TABLES]
    if unknown:
        return SqlValidation(False, f"table(s) not allowed: ...")
```

Errors are **returned, not raised** – a rejected statement shows up in the UI as
`sql_queries[].error`, and the workflow continues.

On top of that, eight **parameterised templates** (`TEMPLATES` in the same file) cover the questions the
demo asks. `choose_template()` picks one from the sub-question wording, so the offline demo runs real SQL
with bound parameters and no model in the loop:

```python
"customers_impacted_by_service_period": (
    "SELECT DISTINCT c.name AS customer, c.tier, i.incident_number, i.started_at\n"
    "FROM incident_customers ic JOIN customers c ON c.id = ic.customer_id ...")
```

With a real provider the `SQLAgent` generates SQL (schema in the prompt, `GeneratedSql` structured
output) and it goes through the exact same validator.

## 4. The read-only Cypher validator

```python
FORBIDDEN_CYPHER = re.compile(
    r"\b(create|merge|delete|detach|set|remove|drop|call|load\s+csv|foreach|apoc\.|dbms\.)\b", re.I)

def validate_read_only_cypher(cypher: str) -> tuple[bool, str]:
    # must start with MATCH / OPTIONAL MATCH / WITH / UNWIND / RETURN, must RETURN something,
    # single statement, no writes, no procedure calls
```

It guards `POST /api/v1/graph/query`, the analyst-facing Cypher console. Note `apoc.` and `dbms.` are
blocked explicitly: procedure calls are how a "read-only" Cypher query stops being read-only.

The agents do not write Cypher at all. `GraphAgent` picks one of seven **named traversals**, and the store
returns the Cypher it corresponds to for display:

```python
CYPHER = {
  "impacted_customers": "MATCH p=(s:Service {name: $service})<-[:AFFECTED]-(i:Incident)-[:IMPACTED]->(c:Customer) ...",
  "owning_team":        "MATCH p=(s:Service {name: $service})-[:OWNED_BY]->(t:Team) RETURN p",
  ...
}
```

Safe by construction, and students still see the query.

## 5. MCP

```text
Agent (any MCP-capable client)
  ↓
MCP client   integrations/mcp/client_example.py
  ↓
MCP server   integrations/mcp/server.py      (stdio)
  ↓
Business tools  app/tools/research_tools.py  (same ToolPolicy as the API)
```

Only the read-only tools are exposed. MCP is optional – nothing in the workflow depends on it – but it
shows how the same permissioned tools can be offered to an external agent.

## Files to open

- `backend/app/tools/policy.py` – `ToolPolicy`, `needs_approval`, `ToolRegistry`
- `backend/app/tools/research_tools.py`
- `rag/sql_retrieval.py` – `validate_sql`, `TEMPLATES`, `choose_template`, `run_read_only`
- `rag/graph_store.py` – `validate_read_only_cypher`, `CYPHER`
- `integrations/mcp/server.py`, `integrations/mcp/client_example.py`, `integrations/mcp/README.md`
- `tests/unit/test_sql_validator.py`

## Command to run

```bash
.venv/Scripts/python.exe -m pytest tests/unit/test_sql_validator.py -q
make mcp        # runs the MCP client against the MCP server
```

Try the validator by hand:

```bash
# PYTHONPATH must include the project root and backend/ (make does this for you)
.venv/Scripts/python.exe -c "
from rag.sql_retrieval import validate_sql
for s in ['DROP TABLE customers',
          'SELECT * FROM customers; DELETE FROM customers',
          'SELECT * FROM auth_users',
          'SELECT name FROM customers']:
    v = validate_sql(s); print(f'{v.ok!s:5} {v.reason or v.sql}')"
```

## What students should observe

```text
False only SELECT statements are allowed
False multiple statements are not allowed
False table(s) not allowed: auth_users
True  SELECT name FROM customers LIMIT 50
```

Three different attacks, three different refusals, and the legitimate query silently gains a `LIMIT`.
Note the order of the checks: `DROP TABLE` is caught by the "must start with SELECT/WITH" rule before the
forbidden-keyword rule ever runs. Defence in depth means the first layer usually gets there first.

`make mcp` prints the tool catalogue the server advertises:

```text
Tools exposed by the MCP server:
  - search_documents: Hybrid search over NovaEnterprise documents (postmortems, ADRs, policies, meeting notes).
  - graph_neighbours: Direct relationships of a customer, service, team, incident, decision or project in the knowledge graph.
```

## Modification students can try

Add a `run_cypher_readonly` tool to `research_tools.py` and register it with `requires_approval=False` but
`roles_allowed=("admin",)`. Then try to call it as an analyst and watch `ToolRegistry` refuse. Next, try to
sneak `CALL apoc.util.sleep(1000)` past `validate_read_only_cypher`.

## Common errors

- Writing the allowlist as a *deny* list. Deny lists always miss something; `ALLOWED_TABLES` is an allow list.
- Forgetting that `--` starts a SQL comment and can hide a payload; the validator rejects comments outright.
- Assuming a prompt ("never write destructive SQL") is a control. It is a suggestion; the validator is the control.

## Production extension

Execute research SQL through a dedicated Postgres role with `SELECT` on **views only**, log every
statement with the request id, and put a statement timeout on the connection. For Neo4j, use a read-only
user and a separate read replica.
