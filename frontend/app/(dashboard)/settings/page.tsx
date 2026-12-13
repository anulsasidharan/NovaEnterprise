"use client";

import { useState } from "react";
import { API_BASE_URL, api, getStoredUser } from "@/lib/api";
import { useAction, useAsync } from "@/lib/hooks";
import type { ApprovalRequest } from "@/lib/types";
import { formatRelative, titleCase } from "@/lib/format";
import { Badge, Button, Card, EmptyState, ErrorState, KeyValue, PageHeader, SkeletonRows } from "@/components/ui";

export default function SettingsPage() {
  const settings = useAsync(() => api.settings.get());
  const health = useAsync(() => api.health.ready());
  const isAdmin = getStoredUser()?.role === "admin";
  const s = settings.data;

  return (
    <>
      <PageHeader title="Settings" description="Read-only view of the backend configuration. Values come from environment variables; secrets are never exposed." />
      {settings.error && !s && <ErrorState message={settings.error} onRetry={settings.refresh} />}

      <div className="grid gap-4 lg:grid-cols-2">
        <Card title="Runtime" description="Where the app is running and which stores it uses.">
          {s ? (
            <KeyValue
              items={[
                { label: "Environment", value: s.environment },
                { label: "Demo mode", value: <Badge tone={s.demo_mode ? "warning" : "success"}>{s.demo_mode ? "Enabled" : "Disabled"}</Badge> },
                { label: "Backend URL", value: <code className="text-xs">{API_BASE_URL}</code> },
                { label: "Database", value: s.database === "postgres" ? "PostgreSQL (Supabase)" : "SQLite (local demo)" },
                { label: "Vector store", value: s.vector_store },
                { label: "Graph store", value: s.graph_store === "neo4j" ? "Neo4j" : "In-memory graph (demo fallback)" },
                { label: "Redis", value: s.redis === "real" ? "Redis server" : "In-process fake (fakeredis)" },
              ]}
            />
          ) : <SkeletonRows rows={3} />}
        </Card>

        <Card title="LLM provider" description="Configured through LLM_PROVIDER / LLM_MODEL / LLM_API_KEY.">
          {s ? (
            <KeyValue
              items={[
                { label: "Chat provider", value: s.llm.llm_provider },
                { label: "Chat model", value: s.llm.llm_model },
                { label: "Embedding provider", value: s.llm.embedding_provider },
                { label: "Embedding model", value: s.llm.embedding_model },
                { label: "API key", value: <Badge tone={s.llm.api_key_configured ? "success" : "warning"}>{s.llm.api_key_configured ? "Configured" : "Not set (offline fake provider)"}</Badge> },
                { label: "LangSmith tracing", value: <Badge tone={s.llm.tracing ? "success" : "neutral"}>{s.llm.tracing ? "On" : "Off"}</Badge> },
              ]}
            />
          ) : <SkeletonRows rows={3} />}
        </Card>

        <Card title="Retrieval settings" description="Tuning knobs for hybrid search, reranking and the corrective loop.">
          {s ? (
            <KeyValue
              items={[
                { label: "Hybrid alpha (vector ↔ keyword)", value: s.retrieval.hybrid_alpha },
                { label: "Reranking", value: <Badge tone={s.retrieval.rerank_enabled ? "success" : "neutral"}>{s.retrieval.rerank_enabled ? "Enabled" : "Disabled"}</Badge> },
                { label: "Max sub-questions", value: s.retrieval.max_subquestions },
                { label: "Max corrective rounds", value: s.retrieval.max_corrective_rounds },
              ]}
            />
          ) : <SkeletonRows rows={3} />}
        </Card>

        <Card title="Dependency health" description="GET /health/ready — used by load balancers and the deployment agent.">
          {health.data ? (
            <ul className="divide-y divide-slate-100 text-sm">
              {Object.entries(health.data.checks).map(([name, check]) => (
                <li key={name} className="flex items-center justify-between py-2">
                  <span className="capitalize text-slate-700">{name.replace(/_/g, " ")}</span>
                  <span className="flex items-center gap-2">
                    {check.detail && <span className="max-w-[240px] truncate text-xs text-slate-400">{check.detail}</span>}
                    <Badge tone={check.status === "ok" ? "success" : "danger"}>{check.status}</Badge>
                  </span>
                </li>
              ))}
            </ul>
          ) : health.error ? <ErrorState message={health.error} onRetry={health.refresh} /> : <SkeletonRows rows={3} />}
        </Card>
      </div>

      <div className="mt-4 grid gap-4 lg:grid-cols-2">
        <MemoryPanel />
        <ApprovalsPanel isAdmin={isAdmin} />
      </div>
    </>
  );
}

function MemoryPanel() {
  const mem = useAsync(() => api.memory.me());
  const clear = useAction(() => api.memory.clear());
  async function onClear() {
    await clear.run();
    await mem.refresh();
  }
  return (
    <Card title="My memory" description="User memory persisted across sessions (separate from conversation, organizational and research memory)." actions={<Button size="sm" variant="secondary" onClick={onClear} loading={clear.busy}>Clear</Button>}>
      {mem.loading && !mem.data ? <SkeletonRows rows={3} /> : mem.error ? <ErrorState message={mem.error} onRetry={mem.refresh} /> : mem.data ? (
        <div className="space-y-4">
          {mem.data.user_memory.length === 0 ? <p className="text-sm text-slate-400">Nothing remembered yet. Run a few research sessions.</p> : (
            <ul className="space-y-1.5">
              {mem.data.user_memory.map((m) => (
                <li key={m.id} className="rounded-lg bg-slate-50 px-3 py-2 text-xs text-slate-700 ring-1 ring-inset ring-slate-100">
                  <Badge size="xs" className="mr-2">{m.scope}</Badge>{m.content}
                  <span className="ml-2 text-slate-400">{formatRelative(m.created_at)}</span>
                </li>
              ))}
            </ul>
          )}
          {mem.data.recent_conversations.length > 0 && (
            <div>
              <p className="mb-1 text-xs font-semibold uppercase tracking-wide text-slate-500">Recent conversations</p>
              <ul className="space-y-1 text-xs text-slate-600">
                {mem.data.recent_conversations.map((c) => (
                  <li key={c.conversation_id} className="flex justify-between gap-2"><span className="line-clamp-1">{c.last_question}</span><span className="shrink-0 text-slate-400">{formatRelative(c.updated_at)}</span></li>
                ))}
              </ul>
            </div>
          )}
          {clear.error && <p className="text-xs text-rose-600">{clear.error}</p>}
        </div>
      ) : null}
    </Card>
  );
}

function ApprovalsPanel({ isAdmin }: { isAdmin: boolean }) {
  const [status, setStatus] = useState("pending");
  const list = useAsync(() => api.approvals.list(status), [status]);
  const approve = useAction((id: string) => api.approvals.approve(id));
  const reject = useAction((id: string) => api.approvals.reject(id));
  async function decide(fn: typeof approve, id: string) {
    const r = await fn.run(id);
    if (r) await list.refresh();
  }
  const tone = (a: ApprovalRequest) => (a.status === "approved" ? "success" : a.status === "rejected" ? "danger" : "warning");
  return (
    <Card
      title="Approvals"
      description="Administrative actions (document deletion, full reindex, graph mutation) are gated by a human decision."
      actions={
        <select value={status} onChange={(e) => setStatus(e.target.value)} className="rounded-md border-0 bg-white py-1 pl-2 pr-7 text-xs shadow-sm ring-1 ring-inset ring-slate-300">
          <option value="pending">Pending</option>
          <option value="approved">Approved</option>
          <option value="rejected">Rejected</option>
          <option value="">All</option>
        </select>
      }
    >
      {list.loading && !list.data ? <SkeletonRows rows={3} /> : list.error ? <ErrorState message={list.error} onRetry={list.refresh} /> : (list.data ?? []).length === 0 ? <EmptyState title="No approval requests" className="py-6" /> : (
        <ul className="divide-y divide-slate-100">
          {(list.data ?? []).map((a) => (
            <li key={a.id} className="flex flex-col gap-2 py-3 sm:flex-row sm:items-center sm:justify-between">
              <div className="min-w-0">
                <p className="text-sm font-medium text-slate-900">{titleCase(a.action)} <Badge tone={tone(a)} size="xs" className="ml-1">{a.status}</Badge></p>
                <p className="text-xs text-slate-500">{a.reason} · requested by {a.requested_by} · {formatRelative(a.created_at)}</p>
              </div>
              {a.status === "pending" && isAdmin && (
                <div className="flex shrink-0 gap-2">
                  <Button size="sm" variant="success" onClick={() => decide(approve, a.id)} loading={approve.busy}>Approve</Button>
                  <Button size="sm" variant="danger" onClick={() => decide(reject, a.id)} loading={reject.busy}>Reject</Button>
                </div>
              )}
            </li>
          ))}
        </ul>
      )}
      {(approve.error || reject.error) && <p className="mt-2 text-xs text-rose-600">{approve.error ?? reject.error}</p>}
    </Card>
  );
}
