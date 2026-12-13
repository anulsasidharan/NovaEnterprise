# Project 2 – Backend API Contract (v1)

Base URL `http://localhost:8001` (env `NEXT_PUBLIC_API_URL`). Prefix `/api/v1` for everything except health.
Auth: `Authorization: Bearer <jwt>` (demo login available when `DEMO_MODE=true`). Every response carries `X-Request-ID`.
Errors: `{ "detail": string }`.

## Health (no prefix, no auth)
| GET `/health` | `{status:"ok", service, version, environment}` |
| GET `/health/live` | `{status:"alive"}` |
| GET `/health/ready` | `{status:"ready"|"degraded", checks:{database, redis, vector_store, graph_store, llm}}` |

## Auth
| POST `/auth/demo-login` `{email?, role?: "admin"|"analyst"|"viewer"}` → `{access_token, token_type, user: User}` |
| GET `/auth/me` → `User = { id, email, full_name, role, department? }` |

## Dashboard
`GET /dashboard/summary` → `{ documents_indexed, chunks_indexed, graph_nodes, graph_edges, research_sessions_total, research_sessions_today, open_incidents, avg_research_seconds, recent_sessions: ResearchSummary[], strategy_usage: {vector:number, sql:number, graph:number, hybrid:number}, recent_events: WorkflowEvent[] }`

## Research (the core)
| Method | Path | Notes |
|---|---|---|
| POST | `/research` | body `{ question: string, conversation_id?: string, options?: { max_subquestions?: number, strategies?: ("vector"|"sql"|"graph"|"hybrid")[] } }` → `{ session_id, status:"running" }` (background task) |
| GET | `/research` | `{ items: ResearchSummary[], total, page, page_size }` |
| GET | `/research/{id}` | `ResearchSession` (full inspectable state) |
| GET | `/research/{id}/events` | `WorkflowEvent[]` |
| POST | `/research/{id}/feedback` | `{ rating: 1..5, comment? }` → `{ok:true}` |

```ts
type Strategy = "vector"|"sql"|"graph"|"hybrid"|"keyword";
ResearchSummary = { id, question, status:"running"|"completed"|"failed"|"needs_clarification", complexity:"simple"|"moderate"|"complex"|null, strategies_used: Strategy[], confidence:number|null, created_at, finished_at?, duration_ms? }
ResearchSession = ResearchSummary & {
  user_id, conversation_id: string|null,
  analysis: { intent: string, entities: {name,type}[], time_range: string|null, requires_relationships: boolean, requires_aggregation: boolean } | null,
  subquestions: SubQuestion[],
  retrieval_plan: { steps: { subquestion_id, strategy: Strategy, reason }[] } | null,
  sql_queries: { subquestion_id, sql: string, tables: string[], row_count: number, rows_preview: object[], duration_ms, error?: string }[],
  graph_queries: { subquestion_id, cypher: string, paths: GraphPath[], node_count, duration_ms, error?: string }[],
  vector_evidence: Evidence[],
  evidence: Evidence[],                       // merged + deduped, each with source_type
  corrective_rounds: number,
  missing_evidence: string[],
  verification: { claims: { claim: string, supported: boolean, evidence_ids: string[], note?: string }[], supported_ratio: number } | null,
  answer: { text: string, citations: Citation[], confidence: number, caveats: string[] } | null,
  citation_check: { total: number, valid: number, invalid: string[] } | null,
  memory_used: { user_memory: string[], conversation_memory: string[], organizational_memory: string[], previous_research: {session_id, question, similarity}[] },
  current_node: string|null, completed_nodes: string[], errors: string[],
  token_usage: { prompt_tokens, completion_tokens, total_tokens, estimated_cost_usd }
}
SubQuestion = { id, text, strategy: Strategy, status:"pending"|"done"|"failed", depends_on: string[] }
Evidence = { id, source_type:"document"|"sql"|"graph", title, snippet, score: number, metadata: object, document_id?: string, chunk_id?: string }
Citation = { id, evidence_id, label: string, source_type, title, locator: string }   // locator = "doc:slug#chunk3" | "sql:incidents" | "graph:Incident(INC-2031)"
GraphPath = { nodes: GraphNode[], relationships: GraphEdge[] }
GraphNode = { id, label: "Customer"|"Service"|"Team"|"Employee"|"Incident"|"Decision"|"Project"|"Document", properties: object }
GraphEdge = { id, source, target, type: string, properties?: object }
WorkflowEvent = { id, session_id, event_type: "node_started"|"node_completed"|"tool_called"|"llm_called"|"retrieval"|"error"|"workflow_completed", node, tool?, message, duration_ms, payload, created_at }
```

## Documents
| GET `/documents?search=&doc_type=&page=&page_size=` → `{ items: Document[], total }` |
| GET `/documents/{id}` → `Document & { content, chunks: {id, index, text, token_count}[], entities: {name,type}[], relationships: {source,type,target}[] }` |
| POST `/documents/upload` multipart (`file`: .md/.txt/.pdf ≤ 5 MB, `doc_type`) → `Document` (validated: extension, size, mime; content screened for prompt injection and flagged, not rejected) then ingested in background |
| POST `/documents/{id}/reindex` (admin) → `{ status:"queued" }` |
| DELETE `/documents/{id}` (admin, approval gate: returns 202 + `approval_request_id` unless `?confirm=true` with admin) |

`Document = { id, slug, title, doc_type: "policy"|"meeting_notes"|"architecture_decision"|"runbook"|"report"|"contract"|"other", source, owner_team?, created_at, updated_at, chunk_count, status:"indexed"|"processing"|"failed", injection_flagged: boolean }`

## Knowledge graph
| GET `/graph/overview` → `{ nodes: GraphNode[], edges: GraphEdge[], counts: {[label]:number} }` (capped ~300 nodes) |
| GET `/graph/node/{id}` → `{ node: GraphNode, neighbours: GraphNode[], edges: GraphEdge[] }` |
| GET `/graph/search?q=` → `GraphNode[]` |
| POST `/graph/query` (admin|analyst) body `{ cypher }` → read-only validated Cypher (rejects CREATE/MERGE/DELETE/SET/REMOVE/CALL) → `{ columns, rows, paths: GraphPath[] }` |

## Domain browse pages
| GET `/customers?search=` → `Customer[]`; GET `/customers/{id}` → `Customer & { services: Service[], incidents: Incident[], tickets: Ticket[], documents: Document[] }` |
| GET `/incidents?severity=&service_id=&from=&to=` → `Incident[]`; GET `/incidents/{id}` → `Incident & { service, impacted_customers: Customer[], decisions: Decision[], owning_team: Team }` |
| GET `/decisions?status=` → `Decision[]`; GET `/decisions/{id}` → `Decision & { incidents: Incident[], services: Service[], document?: Document }` |
| GET `/services` → `Service[]`; GET `/teams` → `Team[]`; GET `/projects` → `Project[]` |

```ts
Customer = { id, name, industry, tier:"enterprise"|"mid_market"|"smb", region, arr, status, since }
Service = { id, name, slug, description, tier:"critical"|"important"|"standard", owning_team_id, status }
Team = { id, name, lead_employee_id, member_count, focus }
Employee = { id, name, title, team_id, email }
Incident = { id, incident_number, title, severity:"sev1"|"sev2"|"sev3"|"sev4", service_id, started_at, resolved_at?, root_cause, impact_summary, status }
Decision = { id, decision_number, title, status:"proposed"|"accepted"|"superseded", decided_at, summary, rationale, owner_team_id }
Project = { id, name, status, team_id, service_ids: string[], start_date, target_date, summary }
Ticket = { id, ticket_number, customer_id, subject, status, created_at }
```

## Agents / observability
`GET /agents` → `{ agents: AgentInfo[], graph: {nodes:{id,label}[], edges:{source,target,label?}[]}, recent_runs: ResearchSummary[], stats: { runs_total, runs_completed, runs_failed, avg_duration_ms, total_tokens, total_estimated_cost_usd, strategy_usage } }`

## Approvals (admin actions)
| GET `/approvals?status=` → `ApprovalRequest[]`; POST `/approvals/{id}/approve|reject` `{note?}` |
`ApprovalRequest = { id, action: "delete_document"|"reindex_all"|"graph_mutation", payload, reason, requested_by, status, created_at, decided_at?, decided_by? }`

## Audit / Settings
`GET /audit?page=&page_size=&actor=&action=` → `{ items: AuditLog[], total }` (same shape as Project 1)
`GET /settings` → `{ demo_mode, environment, llm: {...}, vector_store, graph_store: "neo4j"|"memory", redis, database, retrieval: { hybrid_alpha, rerank_enabled, max_subquestions, max_corrective_rounds } }`
`GET /memory/me` → `{ user_memory: MemoryItem[], recent_conversations: {conversation_id, last_question, updated_at}[] }`; `DELETE /memory/me` → clears user memory.
`MemoryItem = { id, scope:"user"|"conversation"|"organizational"|"research", content, created_at, metadata }`
