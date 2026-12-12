/**
 * Typed API client for /api/v1 — Phase 13 (P13-2).
 * All fetch calls go through the Next.js rewrite proxy to :8001.
 */

const BASE = "/api/v1";

export interface ResearchSession {
  id: string;
  question: string;
  status: "pending" | "running" | "completed" | "failed";
  created_at: string;
  completed_at?: string;
  answer?: string;
  strategies_used: string[];
  evidence_count: number;
  sub_question_count: number;
  corrective_rounds: number;
  verification_ratio?: number;
}

export interface WorkflowEvent {
  id: string;
  session_id: string;
  node_name: string;
  started_at: string;
  completed_at?: string;
  duration_ms?: number;
  payload: Record<string, unknown>;
  error?: string;
}

export interface TokenResponse {
  access_token: string;
  token_type: string;
  role: string;
}

export interface Customer {
  id: string;
  name: string;
  tier: string;
}

export interface Incident {
  id: string;
  title: string;
  service: string;
  severity: string;
  date: string;
}

export interface GraphEntity {
  id: string;
  label: string;
  type: string;
  properties: Record<string, unknown>;
}

export interface Document {
  id: string;
  filename: string;
  size_bytes: number;
  status: string;
  uploaded_at: string;
}

function getAuthHeaders(token: string): HeadersInit {
  return { Authorization: `Bearer ${token}`, "Content-Type": "application/json" };
}

export async function getDemoToken(role: "viewer" | "analyst" | "admin"): Promise<TokenResponse> {
  const r = await fetch(`${BASE}/auth/demo-token/${role}`);
  if (!r.ok) throw new Error(`Failed to get demo token: ${r.status}`);
  return r.json();
}

export async function createResearchSession(
  token: string,
  question: string
): Promise<{ session_id: string; status: string; message: string }> {
  const r = await fetch(`${BASE}/research`, {
    method: "POST",
    headers: getAuthHeaders(token),
    body: JSON.stringify({ question }),
  });
  if (!r.ok) throw new Error(`Failed to start session: ${r.status}`);
  return r.json();
}

export async function getResearchSession(token: string, sessionId: string): Promise<ResearchSession> {
  const r = await fetch(`${BASE}/research/${sessionId}`, { headers: getAuthHeaders(token) });
  if (!r.ok) throw new Error(`Session ${sessionId} not found: ${r.status}`);
  return r.json();
}

export async function getSessionEvents(token: string, sessionId: string): Promise<WorkflowEvent[]> {
  const r = await fetch(`${BASE}/research/${sessionId}/events`, { headers: getAuthHeaders(token) });
  if (!r.ok) return [];
  const data = await r.json();
  return data.events ?? [];
}

export async function listSessions(token: string): Promise<ResearchSession[]> {
  const r = await fetch(`${BASE}/research`, { headers: getAuthHeaders(token) });
  if (!r.ok) return [];
  const data = await r.json();
  return data.items ?? [];
}

export async function getCustomers(token: string): Promise<Customer[]> {
  const r = await fetch(`${BASE}/browse/customers`, { headers: getAuthHeaders(token) });
  if (!r.ok) return [];
  const data = await r.json();
  return data.items ?? [];
}

export async function getIncidents(token: string): Promise<Incident[]> {
  const r = await fetch(`${BASE}/browse/incidents`, { headers: getAuthHeaders(token) });
  if (!r.ok) return [];
  const data = await r.json();
  return data.items ?? [];
}

export async function getGraphEntities(token: string): Promise<GraphEntity[]> {
  const r = await fetch(`${BASE}/browse/entities`, { headers: getAuthHeaders(token) });
  if (!r.ok) return [];
  const data = await r.json();
  return data.items ?? [];
}

export async function listDocuments(token: string): Promise<Document[]> {
  const r = await fetch(`${BASE}/documents`, { headers: getAuthHeaders(token) });
  if (!r.ok) return [];
  const data = await r.json();
  return data.items ?? [];
}

export async function requestDocumentDelete(
  token: string,
  docId: string
): Promise<{ request_id: string; status: string }> {
  const r = await fetch(`${BASE}/documents/${docId}`, {
    method: "DELETE",
    headers: getAuthHeaders(token),
  });
  if (!r.ok) throw new Error(`Delete request failed: ${r.status}`);
  return r.json();
}
