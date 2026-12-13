// Typed API client for the NovaEnterprise Intelligence backend.
// TEACHING POINT: one place owns the base URL, the bearer token, request IDs and
// error normalisation. Pages never call fetch() directly.

import type {
  AgentsResponse,
  ApprovalRequest,
  AuditLog,
  Customer,
  CustomerDetail,
  DashboardSummary,
  Decision,
  DecisionDetail,
  Document,
  DocumentDetail,
  GraphEdge,
  GraphNode,
  GraphPath,
  Incident,
  IncidentDetail,
  MyMemoryResponse,
  Paginated,
  Project,
  ReadyResponse,
  ResearchSession,
  ResearchSummary,
  Role,
  Service,
  SettingsResponse,
  Strategy,
  Team,
  User,
  WorkflowEvent,
} from "./types";

export const API_BASE_URL = (process.env.NEXT_PUBLIC_API_URL || "http://localhost:8001").replace(/\/$/, "");
export const API_PREFIX = "/api/v1";
export const DEMO_MODE = (process.env.NEXT_PUBLIC_DEMO_MODE ?? "true") !== "false";

const TOKEN_KEY = "novaenterprise.token";
const USER_KEY = "novaenterprise.user";

export class ApiError extends Error {
  status: number;
  requestId: string | null;
  constructor(message: string, status: number, requestId: string | null = null) {
    super(message);
    this.name = "ApiError";
    this.status = status;
    this.requestId = requestId;
  }
}

export class NetworkError extends Error {
  constructor(message = `Backend unreachable at ${API_BASE_URL}`) {
    super(message);
    this.name = "NetworkError";
  }
}

// ---- token storage (browser only) ----
export function getToken(): string | null {
  if (typeof window === "undefined") return null;
  try {
    return window.localStorage.getItem(TOKEN_KEY);
  } catch {
    return null;
  }
}

export function setSession(token: string, user: User) {
  try {
    window.localStorage.setItem(TOKEN_KEY, token);
    window.localStorage.setItem(USER_KEY, JSON.stringify(user));
  } catch {
    /* storage unavailable (private mode) */
  }
}

export function getStoredUser(): User | null {
  if (typeof window === "undefined") return null;
  try {
    const raw = window.localStorage.getItem(USER_KEY);
    return raw ? (JSON.parse(raw) as User) : null;
  } catch {
    return null;
  }
}

export function clearSession() {
  try {
    window.localStorage.removeItem(TOKEN_KEY);
    window.localStorage.removeItem(USER_KEY);
  } catch {
    /* ignore */
  }
}

/** Build a query string, skipping empty values. Exported for tests. */
export function buildQuery(params: Record<string, string | number | boolean | undefined | null>): string {
  const search = new URLSearchParams();
  Object.entries(params).forEach(([key, value]) => {
    if (value === undefined || value === null || value === "") return;
    search.set(key, String(value));
  });
  const qs = search.toString();
  return qs ? `?${qs}` : "";
}

/** Normalise any error payload from FastAPI ({detail: string | [{msg}]}) into a message. */
export function extractErrorMessage(payload: unknown, fallback: string): string {
  if (!payload || typeof payload !== "object") return fallback;
  const detail = (payload as { detail?: unknown }).detail;
  if (typeof detail === "string") return detail;
  if (Array.isArray(detail)) {
    const msgs = detail
      .map((d) => (d && typeof d === "object" && "msg" in d ? String((d as { msg: unknown }).msg) : null))
      .filter(Boolean);
    if (msgs.length) return msgs.join("; ");
  }
  return fallback;
}

interface RequestOptions {
  method?: "GET" | "POST" | "PATCH" | "PUT" | "DELETE";
  body?: unknown;
  formData?: FormData;
  auth?: boolean;
  prefix?: boolean;
}

async function request<T>(path: string, options: RequestOptions = {}): Promise<T> {
  const { method = "GET", body, formData, auth = true, prefix = true } = options;
  const url = `${API_BASE_URL}${prefix ? API_PREFIX : ""}${path}`;
  const headers: Record<string, string> = { Accept: "application/json" };
  if (body !== undefined) headers["Content-Type"] = "application/json";
  const token = auth ? getToken() : null;
  if (token) headers.Authorization = `Bearer ${token}`;

  let response: Response;
  try {
    response = await fetch(url, {
      method,
      headers,
      body: formData ?? (body === undefined ? undefined : JSON.stringify(body)),
      cache: "no-store",
    });
  } catch {
    throw new NetworkError();
  }

  const requestId = response.headers.get("x-request-id");

  if (response.status === 401 && auth && typeof window !== "undefined") {
    clearSession();
    if (!window.location.pathname.startsWith("/login")) {
      window.location.href = "/login?reason=expired";
    }
  }

  if (!response.ok) {
    let payload: unknown = null;
    try {
      payload = await response.json();
    } catch {
      /* non-json error body */
    }
    throw new ApiError(extractErrorMessage(payload, `${response.status} ${response.statusText}`), response.status, requestId);
  }

  if (response.status === 204) return undefined as T;
  return (await response.json()) as T;
}

// ---- health ----
export const health = {
  ready: () => request<ReadyResponse>("/health/ready", { auth: false, prefix: false }),
  basic: () => request<{ status: string; version?: string }>("/health", { auth: false, prefix: false }),
};

// ---- auth ----
export const auth = {
  demoLogin: (email: string, role: Role) =>
    request<{ access_token: string; token_type: string; user: User }>("/auth/demo-login", {
      method: "POST",
      body: { email, role },
      auth: false,
    }),
  me: () => request<User>("/auth/me"),
};

// ---- dashboard ----
export const dashboard = {
  summary: () => request<DashboardSummary>("/dashboard/summary"),
};

// ---- research ----
export interface ResearchOptions {
  max_subquestions?: number;
  strategies?: Strategy[];
}

export const research = {
  start: (question: string, options?: ResearchOptions, conversation_id?: string) =>
    request<{ session_id: string; status: string }>("/research", {
      method: "POST",
      body: { question, options, conversation_id },
    }),
  list: (params: { page?: number; page_size?: number } = {}) =>
    request<Paginated<ResearchSummary>>(`/research${buildQuery(params)}`),
  get: (id: string) => request<ResearchSession>(`/research/${id}`),
  events: (id: string) => request<WorkflowEvent[]>(`/research/${id}/events`),
  feedback: (id: string, rating: number, comment?: string) =>
    request<{ ok: boolean }>(`/research/${id}/feedback`, { method: "POST", body: { rating, comment } }),
};

// ---- documents ----
export const documents = {
  list: (params: { search?: string; doc_type?: string; page?: number; page_size?: number } = {}) =>
    request<Paginated<Document>>(`/documents${buildQuery(params)}`),
  get: (id: string) => request<DocumentDetail>(`/documents/${id}`),
  upload: (file: File, doc_type: string) => {
    const form = new FormData();
    form.append("file", file);
    form.append("doc_type", doc_type);
    return request<Document>("/documents/upload", { method: "POST", formData: form });
  },
  reindex: (id: string) => request<{ status: string }>(`/documents/${id}/reindex`, { method: "POST" }),
  remove: (id: string, confirm = false) =>
    request<{ approval_request_id?: string } | undefined>(`/documents/${id}${buildQuery({ confirm })}`, { method: "DELETE" }),
};

// ---- knowledge graph ----
export const graph = {
  overview: () => request<{ nodes: GraphNode[]; edges: GraphEdge[]; counts: Record<string, number> }>("/graph/overview"),
  node: (id: string) => request<{ node: GraphNode; neighbours: GraphNode[]; edges: GraphEdge[] }>(`/graph/node/${encodeURIComponent(id)}`),
  search: (q: string) => request<GraphNode[]>(`/graph/search${buildQuery({ q })}`),
  query: (cypher: string) =>
    request<{ columns: string[]; rows: unknown[][]; paths: GraphPath[] }>("/graph/query", { method: "POST", body: { cypher } }),
};

// ---- domain ----
export const domain = {
  customers: (search?: string) => request<Customer[]>(`/customers${buildQuery({ search })}`),
  customer: (id: string) => request<CustomerDetail>(`/customers/${id}`),
  incidents: (params: { severity?: string; service_id?: string; from?: string; to?: string } = {}) =>
    request<Incident[]>(`/incidents${buildQuery(params)}`),
  incident: (id: string) => request<IncidentDetail>(`/incidents/${id}`),
  decisions: (status?: string) => request<Decision[]>(`/decisions${buildQuery({ status })}`),
  decision: (id: string) => request<DecisionDetail>(`/decisions/${id}`),
  services: () => request<Service[]>("/services"),
  teams: () => request<Team[]>("/teams"),
  projects: () => request<Project[]>("/projects"),
};

// ---- agents / approvals / audit / settings / memory ----
export const agents = {
  overview: () => request<AgentsResponse>("/agents"),
};

export const approvals = {
  list: (status?: string) => request<ApprovalRequest[]>(`/approvals${buildQuery({ status })}`),
  approve: (id: string, note?: string) => request<ApprovalRequest>(`/approvals/${id}/approve`, { method: "POST", body: { note } }),
  reject: (id: string, note?: string) => request<ApprovalRequest>(`/approvals/${id}/reject`, { method: "POST", body: { note } }),
};

export const audit = {
  list: (params: { page?: number; page_size?: number; actor?: string; action?: string } = {}) =>
    request<{ items: AuditLog[]; total: number }>(`/audit${buildQuery(params)}`),
};

export const settingsApi = {
  get: () => request<SettingsResponse>("/settings"),
};

export const memory = {
  me: () => request<MyMemoryResponse>("/memory/me"),
  clear: () => request<void>("/memory/me", { method: "DELETE" }),
};

export const api = {
  health,
  auth,
  dashboard,
  research,
  documents,
  graph,
  domain,
  agents,
  approvals,
  audit,
  settings: settingsApi,
  memory,
};

export default api;
