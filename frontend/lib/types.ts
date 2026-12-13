// Types mirroring ../docs/API_CONTRACT.md (Project 2 – NovaEnterprise Intelligence).
// TEACHING POINT: keeping the contract in one file makes backend changes visible
// as TypeScript errors in every page that consumes them.

export type Role = "admin" | "analyst" | "viewer";

export interface User {
  id: string;
  email: string;
  full_name: string;
  role: Role;
  department?: string | null;
}

export interface Paginated<T> {
  items: T[];
  total: number;
  page?: number;
  page_size?: number;
}

export interface HealthCheck {
  status: "ok" | "error";
  detail?: string;
}

export interface ReadyResponse {
  status: "ready" | "degraded";
  checks: Record<string, HealthCheck>;
}

// ---- research ----
export type Strategy = "vector" | "sql" | "graph" | "hybrid" | "keyword";
export type ResearchStatus = "running" | "completed" | "failed" | "needs_clarification";
export type Complexity = "simple" | "moderate" | "complex";
export type SourceType = "document" | "sql" | "graph";
export type NodeLabel = "Customer" | "Service" | "Team" | "Employee" | "Incident" | "Decision" | "Project" | "Document";

export interface ResearchSummary {
  id: string;
  question: string;
  status: ResearchStatus;
  complexity: Complexity | null;
  strategies_used: Strategy[];
  confidence: number | null;
  created_at: string;
  finished_at?: string | null;
  duration_ms?: number | null;
}

export interface SubQuestion {
  id: string;
  text: string;
  strategy: Strategy;
  status: "pending" | "done" | "failed";
  depends_on: string[];
}

export interface Evidence {
  id: string;
  source_type: SourceType;
  title: string;
  snippet: string;
  score: number;
  metadata: Record<string, unknown>;
  document_id?: string | null;
  chunk_id?: string | null;
}

export interface Citation {
  id: string;
  evidence_id: string;
  label: string;
  source_type: SourceType;
  title: string;
  locator: string;
}

export interface GraphNode {
  id: string;
  label: NodeLabel | string;
  properties: Record<string, unknown>;
}

export interface GraphEdge {
  id: string;
  source: string;
  target: string;
  type: string;
  properties?: Record<string, unknown>;
}

export interface GraphPath {
  nodes: GraphNode[];
  relationships: GraphEdge[];
}

export interface SqlQueryResult {
  subquestion_id: string;
  sql: string;
  tables: string[];
  row_count: number;
  rows_preview: Record<string, unknown>[];
  duration_ms: number;
  error?: string | null;
}

export interface GraphQueryResult {
  subquestion_id: string;
  cypher: string;
  paths: GraphPath[];
  node_count: number;
  duration_ms: number;
  error?: string | null;
}

export interface TokenUsage {
  prompt_tokens: number;
  completion_tokens: number;
  total_tokens: number;
  estimated_cost_usd: number;
}

export interface ResearchSession extends ResearchSummary {
  user_id: string;
  conversation_id: string | null;
  analysis: {
    intent: string;
    entities: { name: string; type: string }[];
    time_range: string | null;
    requires_relationships: boolean;
    requires_aggregation: boolean;
  } | null;
  subquestions: SubQuestion[];
  retrieval_plan: { steps: { subquestion_id: string; strategy: Strategy; reason: string }[] } | null;
  sql_queries: SqlQueryResult[];
  graph_queries: GraphQueryResult[];
  vector_evidence: Evidence[];
  evidence: Evidence[];
  corrective_rounds: number;
  missing_evidence: string[];
  verification: {
    claims: { claim: string; supported: boolean; evidence_ids: string[]; note?: string | null }[];
    supported_ratio: number;
  } | null;
  answer: { text: string; citations: Citation[]; confidence: number; caveats: string[] } | null;
  citation_check: { total: number; valid: number; invalid: string[] } | null;
  memory_used: {
    user_memory: string[];
    conversation_memory: string[];
    organizational_memory: string[];
    previous_research: { session_id: string; question: string; similarity: number }[];
  };
  current_node: string | null;
  completed_nodes: string[];
  errors: string[];
  token_usage: TokenUsage;
}

export type EventType =
  | "node_started"
  | "node_completed"
  | "tool_called"
  | "llm_called"
  | "retrieval"
  | "error"
  | "workflow_completed";

export interface WorkflowEvent {
  id: string;
  session_id: string;
  event_type: EventType;
  node: string | null;
  tool?: string | null;
  message: string;
  duration_ms: number | null;
  payload: Record<string, unknown>;
  created_at: string;
}

// ---- documents ----
export type DocType = "policy" | "meeting_notes" | "architecture_decision" | "runbook" | "report" | "contract" | "other";

export interface Document {
  id: string;
  slug: string;
  title: string;
  doc_type: DocType;
  source: string;
  owner_team?: string | null;
  created_at: string;
  updated_at: string;
  chunk_count: number;
  status: "indexed" | "processing" | "failed";
  injection_flagged: boolean;
}

export interface DocumentDetail extends Document {
  content: string;
  chunks: { id: string; index: number; text: string; token_count: number }[];
  entities: { name: string; type: string }[];
  relationships: { source: string; type: string; target: string }[];
}

// ---- domain ----
export interface Customer {
  id: string;
  name: string;
  industry: string;
  tier: "enterprise" | "mid_market" | "smb";
  region: string;
  arr: number;
  status: string;
  since: string;
}

export interface Service {
  id: string;
  name: string;
  slug: string;
  description: string;
  tier: "critical" | "important" | "standard";
  owning_team_id: string;
  status: string;
}

export interface Team {
  id: string;
  name: string;
  lead_employee_id: string;
  member_count: number;
  focus: string;
}

export interface Employee {
  id: string;
  name: string;
  title: string;
  team_id: string;
  email: string;
}

export type IncidentSeverity = "sev1" | "sev2" | "sev3" | "sev4";

export interface Incident {
  id: string;
  incident_number: string;
  title: string;
  severity: IncidentSeverity;
  service_id: string;
  started_at: string;
  resolved_at?: string | null;
  root_cause: string;
  impact_summary: string;
  status: string;
}

export interface Decision {
  id: string;
  decision_number: string;
  title: string;
  status: "proposed" | "accepted" | "superseded";
  decided_at: string;
  summary: string;
  rationale: string;
  owner_team_id: string;
}

export interface Project {
  id: string;
  name: string;
  status: string;
  team_id: string;
  service_ids: string[];
  start_date: string;
  target_date: string;
  summary: string;
}

export interface Ticket {
  id: string;
  ticket_number: string;
  customer_id: string;
  subject: string;
  status: string;
  created_at: string;
}

export interface CustomerDetail extends Customer {
  services: Service[];
  incidents: Incident[];
  tickets: Ticket[];
  documents: Document[];
}

export interface IncidentDetail extends Incident {
  service: Service | null;
  impacted_customers: Customer[];
  decisions: Decision[];
  owning_team: Team | null;
}

export interface DecisionDetail extends Decision {
  incidents: Incident[];
  services: Service[];
  document?: Document | null;
}

// ---- agents / audit / settings ----
export interface AgentInfo {
  name: string;
  role: string;
  description: string;
  tools: string[];
  last_run_at?: string | null;
  runs: number;
  avg_duration_ms: number;
}

export interface AgentsResponse {
  agents: AgentInfo[];
  graph: { nodes: { id: string; label: string }[]; edges: { source: string; target: string; label?: string | null }[] };
  recent_runs: ResearchSummary[];
  stats: {
    runs_total: number;
    runs_completed: number;
    runs_failed: number;
    avg_duration_ms: number;
    total_tokens: number;
    total_estimated_cost_usd: number;
    strategy_usage?: Record<string, number>;
  };
}

export interface ApprovalRequest {
  id: string;
  action: "delete_document" | "reindex_all" | "graph_mutation";
  payload: Record<string, unknown>;
  reason: string;
  requested_by: string;
  status: "pending" | "approved" | "rejected";
  created_at: string;
  decided_at?: string | null;
  decided_by?: string | null;
}

export interface AuditLog {
  id: string;
  actor: string;
  actor_type: "user" | "agent" | "system";
  action: string;
  resource_type: string;
  resource_id: string | null;
  details: Record<string, unknown>;
  request_id: string | null;
  created_at: string;
}

export interface SettingsResponse {
  demo_mode: boolean;
  environment: string;
  llm: {
    llm_provider: string;
    llm_model: string;
    embedding_provider: string;
    embedding_model: string;
    api_key_configured: boolean;
    tracing: boolean;
  };
  vector_store: string;
  graph_store: "neo4j" | "memory";
  redis: "real" | "fake";
  database: "sqlite" | "postgres";
  retrieval: {
    hybrid_alpha: number;
    rerank_enabled: boolean;
    max_subquestions: number;
    max_corrective_rounds: number;
  };
}

export interface MemoryItem {
  id: string;
  scope: "user" | "conversation" | "organizational" | "research";
  content: string;
  created_at: string;
  metadata: Record<string, unknown>;
}

export interface MyMemoryResponse {
  user_memory: MemoryItem[];
  recent_conversations: { conversation_id: string; last_question: string; updated_at: string }[];
}

export interface DashboardSummary {
  documents_indexed: number;
  chunks_indexed: number;
  graph_nodes: number;
  graph_edges: number;
  research_sessions_total: number;
  research_sessions_today: number;
  open_incidents: number;
  avg_research_seconds: number;
  recent_sessions: ResearchSummary[];
  strategy_usage: { vector: number; sql: number; graph: number; hybrid: number };
  recent_events: WorkflowEvent[];
}
