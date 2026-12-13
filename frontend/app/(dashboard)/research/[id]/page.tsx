"use client";

import Link from "next/link";
import { useParams } from "next/navigation";
import { useEffect, useMemo, useState, type ReactNode } from "react";
import { api } from "@/lib/api";
import { useAction, useAsync } from "@/lib/hooks";
import type { Citation, WorkflowEvent } from "@/lib/types";
import { cn } from "@/lib/cn";
import { complexityTone, confidenceTone, formatCost, formatDate, formatDuration, formatNumber, formatPercent, researchTone, sourceTone, strategyTone, titleCase } from "@/lib/format";
import { Badge, Card, EmptyState, ErrorState, PageHeader, Skeleton, SkeletonRows, StatusPill, Table } from "@/components/ui";
import type { Column } from "@/components/ui";
import { deriveResearchSteps, ResearchSteps } from "@/components/research/ResearchSteps";
import { CitedText } from "@/components/research/CitedText";
import { GraphPathChain } from "@/components/research/GraphPathChain";
import { EvidenceList } from "@/components/research/EvidenceList";

const SUBQ_TONE = { pending: "neutral", done: "success", failed: "danger" } as const;

export default function ResearchSessionPage() {
  const params = useParams<{ id: string }>();
  const id = params.id;
  const [highlight, setHighlight] = useState<string | null>(null);
  const [showEvents, setShowEvents] = useState(false);

  // TEACHING POINT: the research workflow runs as a backend background task, so the
  // page polls the session endpoint every 2 s until the status is terminal.
  const session = useAsync(() => api.research.get(id), [id]);
  const data = session.data;
  const running = data?.status === "running";
  const refreshSession = session.refresh;
  useEffect(() => {
    if (!running) return;
    const t = window.setInterval(() => void refreshSession(), 2000);
    return () => window.clearInterval(t);
  }, [running, refreshSession]);

  const events = useAsync(() => (showEvents ? api.research.events(id) : Promise.resolve([] as WorkflowEvent[])), [id, showEvents]);
  const refreshEvents = events.refresh;
  useEffect(() => {
    if (!running || !showEvents) return;
    const t = window.setInterval(() => void refreshEvents(), 3000);
    return () => window.clearInterval(t);
  }, [running, showEvents, refreshEvents]);

  const steps = useMemo(() => deriveResearchSteps(data ?? null), [data]);

  if (session.error && !data) {
    return (
      <>
        <PageHeader title="Research session" breadcrumb={<Link href="/search" className="hover:text-accent-600">← Research</Link>} />
        <ErrorState message={session.error} onRetry={session.refresh} />
      </>
    );
  }

  if (!data) {
    return (
      <>
        <PageHeader title="Research session" breadcrumb={<Link href="/search" className="hover:text-accent-600">← Research</Link>} />
        <Skeleton className="h-24 w-full" />
        <div className="mt-6 grid gap-6 lg:grid-cols-3">
          <Skeleton className="h-64" />
          <Skeleton className="h-64 lg:col-span-2" />
        </div>
      </>
    );
  }

  function jumpToCitation(c: Citation | null) {
    if (!c) return;
    setHighlight(c.evidence_id);
    document.getElementById(`evidence-${c.evidence_id}`)?.scrollIntoView({ behavior: "smooth", block: "center" });
  }

  return (
    <>
      <PageHeader
        title={<span className="text-lg leading-snug">{data.question}</span>}
        breadcrumb={<Link href="/search" className="hover:text-accent-600">← Research</Link>}
        description={
          <span className="mt-2 flex flex-wrap items-center gap-2">
            <StatusPill label={data.status} tone={researchTone(data.status)} pulse={running} />
            {data.complexity && <Badge tone={complexityTone(data.complexity)}>{titleCase(data.complexity)} query</Badge>}
            {data.confidence !== null && <Badge tone={confidenceTone(data.confidence)}>Confidence {formatPercent(data.confidence)}</Badge>}
            {data.strategies_used.map((s) => (
              <Badge key={s} tone={strategyTone(s)} size="xs">{s}</Badge>
            ))}
            {data.corrective_rounds > 0 && <Badge tone="warning" size="xs">{data.corrective_rounds} corrective round{data.corrective_rounds > 1 ? "s" : ""}</Badge>}
            <span className="text-xs text-slate-400">Session {data.id.slice(0, 8)} · {formatDate(data.created_at)}</span>
          </span>
        }
      />

      {data.errors.length > 0 && (
        <div className="mb-6 rounded-xl border border-rose-200 bg-rose-50 px-4 py-3 text-sm text-rose-800">
          <p className="font-medium">Workflow errors</p>
          <ul className="mt-1 list-inside list-disc text-xs">
            {data.errors.map((e, i) => (
              <li key={i}>{e}</li>
            ))}
          </ul>
        </div>
      )}

      <div className="grid gap-6 lg:grid-cols-3">
        {/* LEFT: execution + decomposition */}
        <div className="space-y-6">
          <Card title="Agent execution" description="LangGraph node transitions" actions={<button type="button" className="text-xs font-medium text-accent-600 hover:underline" onClick={() => setShowEvents((v) => !v)}>{showEvents ? "Hide log" : "Show log"}</button>}>
            <ResearchSteps steps={steps} />
            {showEvents && <EventLog events={events.data ?? []} loading={events.loading && !events.data} />}
          </Card>

          <Card title="Query analysis" description="What the supervisor understood">
            {data.analysis ? (
              <dl className="space-y-2 text-sm">
                <Row label="Intent" value={data.analysis.intent} />
                <Row label="Time range" value={data.analysis.time_range ?? "—"} />
                <Row label="Needs relationships" value={<YesNo value={data.analysis.requires_relationships} />} />
                <Row label="Needs aggregation" value={<YesNo value={data.analysis.requires_aggregation} />} />
                <div>
                  <dt className="text-xs font-medium text-slate-500">Entities</dt>
                  <dd className="mt-1 flex flex-wrap gap-1">
                    {data.analysis.entities.length === 0 ? <span className="text-xs text-slate-400">none</span> : data.analysis.entities.map((e, i) => <Badge key={i} size="xs">{e.name} <span className="text-slate-400">· {e.type}</span></Badge>)}
                  </dd>
                </div>
              </dl>
            ) : (
              <Pending running={running} />
            )}
          </Card>

          <Card title="Query decomposition" description={`${data.subquestions.length} sub-question${data.subquestions.length === 1 ? "" : "s"}`}>
            {data.subquestions.length === 0 ? (
              <Pending running={running} label="Not decomposed (simple query)" />
            ) : (
              <ol className="space-y-2">
                {data.subquestions.map((sq, i) => (
                  <li key={sq.id} className="rounded-lg bg-slate-50 px-3 py-2 ring-1 ring-inset ring-slate-100">
                    <div className="flex items-start gap-2">
                      <span className="mt-0.5 text-xs font-semibold text-slate-400">Q{i + 1}</span>
                      <p className="flex-1 text-sm text-slate-800">{sq.text}</p>
                    </div>
                    <div className="mt-1.5 flex flex-wrap items-center gap-1.5 pl-6">
                      <Badge tone={strategyTone(sq.strategy)} size="xs">{sq.strategy}</Badge>
                      <Badge tone={SUBQ_TONE[sq.status]} size="xs">{sq.status}</Badge>
                      {sq.depends_on.length > 0 && <span className="text-[11px] text-slate-400">depends on {sq.depends_on.join(", ")}</span>}
                    </div>
                  </li>
                ))}
              </ol>
            )}
          </Card>

          <Card title="Retrieval strategies" description="Routing decisions per sub-question">
            {data.retrieval_plan && data.retrieval_plan.steps.length > 0 ? (
              <ul className="space-y-2">
                {data.retrieval_plan.steps.map((s, i) => (
                  <li key={i} className="flex items-start gap-2 text-sm">
                    <Badge tone={strategyTone(s.strategy)} size="xs" className="mt-0.5 shrink-0">{s.strategy}</Badge>
                    <div className="min-w-0">
                      <p className="text-xs text-slate-400">{s.subquestion_id}</p>
                      <p className="text-slate-700">{s.reason}</p>
                    </div>
                  </li>
                ))}
              </ul>
            ) : (
              <Pending running={running} />
            )}
          </Card>

          <Card title="Memory used" description="Four separate memory scopes">
            <div className="grid grid-cols-2 gap-2">
              <MemoryBox title="User" items={data.memory_used.user_memory} />
              <MemoryBox title="Conversation" items={data.memory_used.conversation_memory} />
              <MemoryBox title="Organizational" items={data.memory_used.organizational_memory} />
              <MemoryBox title="Previous research" items={data.memory_used.previous_research.map((p) => `${p.question} (${formatPercent(p.similarity)})`)} links={data.memory_used.previous_research.map((p) => `/research/${p.session_id}`)} />
            </div>
          </Card>
        </div>

        {/* RIGHT (2 cols): evidence + answer */}
        <div className="space-y-6 lg:col-span-2">
          <Card title="Final response" description={data.answer ? `${data.answer.citations.length} citations` : undefined}>
            {data.answer ? (
              <>
                <CitedText text={data.answer.text} citations={data.answer.citations} onCite={(c) => jumpToCitation(c)} />
                {data.answer.caveats.length > 0 && (
                  <div className="mt-4 rounded-lg bg-amber-50 px-3 py-2 text-xs text-amber-800 ring-1 ring-inset ring-amber-200">
                    <p className="font-medium">Caveats</p>
                    <ul className="mt-1 list-inside list-disc">
                      {data.answer.caveats.map((c, i) => (
                        <li key={i}>{c}</li>
                      ))}
                    </ul>
                  </div>
                )}
                <div className="mt-4 border-t border-slate-100 pt-3">
                  <p className="mb-2 text-xs font-medium text-slate-500">Citations</p>
                  <ol className="space-y-1">
                    {data.answer.citations.map((c, i) => (
                      <li key={c.id} className="flex items-start gap-2 text-xs">
                        <button type="button" onClick={() => jumpToCitation(c)} className="shrink-0 rounded bg-accent-50 px-1 font-semibold text-accent-700 ring-1 ring-inset ring-accent-200">
                          {i + 1}
                        </button>
                        <span className="text-slate-700">{c.title}</span>
                        <Badge tone={sourceTone(c.source_type)} size="xs">{c.source_type}</Badge>
                        <code className="font-mono text-[11px] text-slate-400">{c.locator}</code>
                      </li>
                    ))}
                  </ol>
                </div>
                {data.citation_check && (
                  <p className="mt-3 text-xs text-slate-500">
                    Citation check: <span className={cn("font-medium", data.citation_check.invalid.length ? "text-rose-600" : "text-emerald-600")}>{data.citation_check.valid}/{data.citation_check.total} valid</span>
                    {data.citation_check.invalid.length > 0 && <span> · invalid: {data.citation_check.invalid.join(", ")}</span>}
                  </p>
                )}
                <Feedback sessionId={data.id} />
              </>
            ) : (
              <Pending running={running} label={running ? "The answer will appear once evidence has been verified." : "No answer produced."} />
            )}
          </Card>

          <Card title="Evidence verification" description={data.verification ? `${formatPercent(data.verification.supported_ratio)} of claims supported` : "Are the conclusions actually backed by evidence?"}>
            {data.verification ? <ClaimsTable claims={data.verification.claims} onSelect={(eid) => { setHighlight(eid); document.getElementById(`evidence-${eid}`)?.scrollIntoView({ behavior: "smooth", block: "center" }); }} /> : <Pending running={running} />}
          </Card>

          <Card title="SQL queries" description="Read-only, constrained SQL generated by the SQL agent">
            {data.sql_queries.length === 0 ? (
              <Pending running={running} label="No SQL retrieval in this session." />
            ) : (
              <div className="space-y-4">
                {data.sql_queries.map((q, i) => (
                  <div key={i}>
                    <div className="mb-1 flex flex-wrap items-center gap-2 text-xs text-slate-500">
                      <span className="font-medium text-slate-700">{q.subquestion_id}</span>
                      <span>· tables: {q.tables.join(", ") || "—"}</span>
                      <span>· {formatNumber(q.row_count)} rows</span>
                      <span>· {formatDuration(q.duration_ms)}</span>
                      {q.error && <Badge tone="danger" size="xs">error</Badge>}
                    </div>
                    <pre className="overflow-x-auto rounded-lg bg-slate-900 p-3 font-mono text-xs text-slate-100">{q.sql}</pre>
                    {q.error ? <p className="mt-1 text-xs text-rose-600">{q.error}</p> : <RowsPreview rows={q.rows_preview} />}
                  </div>
                ))}
              </div>
            )}
          </Card>

          <Card title="Graph paths" description="Relationship traversals from Neo4j (click a node to explore)">
            {data.graph_queries.length === 0 ? (
              <Pending running={running} label="No graph retrieval in this session." />
            ) : (
              <div className="space-y-4">
                {data.graph_queries.map((g, i) => (
                  <div key={i}>
                    <div className="mb-1 flex flex-wrap items-center gap-2 text-xs text-slate-500">
                      <span className="font-medium text-slate-700">{g.subquestion_id}</span>
                      <span>· {g.node_count} nodes</span>
                      <span>· {formatDuration(g.duration_ms)}</span>
                      {g.error && <Badge tone="danger" size="xs">error</Badge>}
                    </div>
                    <pre className="overflow-x-auto rounded-lg bg-slate-900 p-3 font-mono text-xs text-slate-100">{g.cypher}</pre>
                    {g.error && <p className="mt-1 text-xs text-rose-600">{g.error}</p>}
                    <div className="mt-2 space-y-2">
                      {g.paths.slice(0, 8).map((p, pi) => (
                        <GraphPathChain key={pi} path={p} />
                      ))}
                      {g.paths.length > 8 && <p className="text-xs text-slate-400">+{g.paths.length - 8} more paths</p>}
                    </div>
                  </div>
                ))}
              </div>
            )}
          </Card>

          <Card title="Vector evidence" description="Semantic + keyword (hybrid) retrieval from Qdrant, reranked">
            <EvidenceList items={data.vector_evidence} emptyTitle={running ? "Retrieving…" : "No vector evidence"} highlight={highlight} />
          </Card>

          <Card title="Merged evidence & sources" description={`${data.evidence.length} items after de-duplication`}>
            <EvidenceList items={data.evidence} emptyTitle={running ? "Collecting…" : "No evidence collected"} highlight={highlight} />
            {data.missing_evidence.length > 0 && (
              <div className="mt-3 rounded-lg bg-amber-50 px-3 py-2 text-xs text-amber-800 ring-1 ring-inset ring-amber-200">
                <p className="font-medium">Missing evidence detected → corrective retrieval</p>
                <ul className="mt-1 list-inside list-disc">
                  {data.missing_evidence.map((m, i) => (
                    <li key={i}>{m}</li>
                  ))}
                </ul>
              </div>
            )}
          </Card>

          <div className="flex flex-wrap items-center justify-between gap-2 rounded-xl border border-slate-200 bg-white px-4 py-3 text-xs text-slate-500 shadow-card">
            <span>Tokens: <span className="font-medium text-slate-700">{formatNumber(data.token_usage.total_tokens)}</span> ({formatNumber(data.token_usage.prompt_tokens)} in / {formatNumber(data.token_usage.completion_tokens)} out)</span>
            <span>Est. cost: <span className="font-medium text-slate-700">{formatCost(data.token_usage.estimated_cost_usd)}</span></span>
            <span>Duration: <span className="font-medium text-slate-700">{formatDuration(data.duration_ms)}</span></span>
            <span>Nodes completed: <span className="font-medium text-slate-700">{data.completed_nodes.length}</span></span>
          </div>
        </div>
      </div>
    </>
  );
}

function Row({ label, value }: { label: string; value: ReactNode }) {
  return (
    <div className="flex items-start justify-between gap-3">
      <dt className="text-xs font-medium text-slate-500">{label}</dt>
      <dd className="text-right text-sm text-slate-800">{value}</dd>
    </div>
  );
}

function YesNo({ value }: { value: boolean }) {
  return <Badge tone={value ? "accent" : "neutral"} size="xs">{value ? "Yes" : "No"}</Badge>;
}

function Pending({ running, label }: { running: boolean; label?: string }) {
  return <p className="text-sm text-slate-400">{label ?? (running ? "Waiting for this step…" : "Not available.")}</p>;
}

function MemoryBox({ title, items, links }: { title: string; items: string[]; links?: string[] }) {
  return (
    <div className="rounded-lg bg-slate-50 p-2.5 ring-1 ring-inset ring-slate-100">
      <p className="text-[11px] font-semibold uppercase tracking-wide text-slate-500">{title}</p>
      {items.length === 0 ? (
        <p className="mt-1 text-xs text-slate-400">none</p>
      ) : (
        <ul className="mt-1 space-y-1">
          {items.slice(0, 4).map((it, i) => (
            <li key={i} className="line-clamp-2 text-xs text-slate-700">
              {links?.[i] ? <Link href={links[i]} className="hover:text-accent-600">{it}</Link> : it}
            </li>
          ))}
        </ul>
      )}
    </div>
  );
}

function ClaimsTable({ claims, onSelect }: { claims: { claim: string; supported: boolean; evidence_ids: string[]; note?: string | null }[]; onSelect: (eid: string) => void }) {
  if (claims.length === 0) return <EmptyState title="No claims verified" className="py-6" />;
  const columns: Column<(typeof claims)[number]>[] = [
    { key: "ok", header: "", render: (c) => <span className={cn("text-base", c.supported ? "text-emerald-600" : "text-rose-600")}>{c.supported ? "✓" : "✗"}</span>, className: "w-8" },
    { key: "claim", header: "Claim", render: (c) => <span className="text-slate-800">{c.claim}{c.note && <span className="block text-xs text-slate-400">{c.note}</span>}</span> },
    {
      key: "ev",
      header: "Evidence",
      render: (c) => (
        <span className="flex flex-wrap gap-1">
          {c.evidence_ids.length === 0 ? <span className="text-xs text-slate-400">none</span> : c.evidence_ids.map((eid) => <button key={eid} type="button" onClick={() => onSelect(eid)} className="rounded bg-slate-100 px-1.5 font-mono text-[10px] text-slate-600 hover:bg-accent-50 hover:text-accent-700">{eid.slice(0, 8)}</button>)}
        </span>
      ),
    },
  ];
  return <Table columns={columns} rows={claims} rowKey={(c) => c.claim} dense />;
}

function RowsPreview({ rows }: { rows: Record<string, unknown>[] }) {
  if (rows.length === 0) return <p className="mt-1 text-xs text-slate-400">No rows returned.</p>;
  const cols = Object.keys(rows[0]);
  return (
    <div className="mt-2 overflow-x-auto rounded-lg ring-1 ring-slate-200">
      <table className="min-w-full text-xs">
        <thead className="bg-slate-50 text-left text-[11px] uppercase tracking-wide text-slate-500">
          <tr>
            {cols.map((c) => (
              <th key={c} className="px-2 py-1.5 font-semibold">{c}</th>
            ))}
          </tr>
        </thead>
        <tbody className="divide-y divide-slate-100">
          {rows.slice(0, 10).map((r, i) => (
            <tr key={i}>
              {cols.map((c) => (
                <td key={c} className="max-w-[220px] truncate px-2 py-1 text-slate-700">{typeof r[c] === "object" && r[c] !== null ? JSON.stringify(r[c]) : String(r[c] ?? "")}</td>
              ))}
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}

function EventLog({ events, loading }: { events: WorkflowEvent[]; loading: boolean }) {
  if (loading) return <SkeletonRows rows={3} />;
  if (events.length === 0) return <p className="mt-3 text-xs text-slate-400">No events recorded.</p>;
  return (
    <ul className="mt-4 max-h-72 space-y-1.5 overflow-y-auto border-t border-slate-100 pt-3 scroll-thin">
      {events.map((e) => (
        <li key={e.id} className="text-xs">
          <span className={cn("mr-1.5 inline-block h-1.5 w-1.5 rounded-full", e.event_type === "error" ? "bg-rose-500" : e.event_type === "retrieval" ? "bg-sky-500" : e.event_type === "workflow_completed" ? "bg-emerald-500" : "bg-slate-300")} />
          <span className="font-medium text-slate-700">{e.node ?? e.tool ?? e.event_type}</span>
          <span className="text-slate-500"> · {e.message}</span>
          {e.duration_ms !== null && <span className="text-slate-400"> · {formatDuration(e.duration_ms)}</span>}
        </li>
      ))}
    </ul>
  );
}

function Feedback({ sessionId }: { sessionId: string }) {
  const [rating, setRating] = useState(0);
  const [sent, setSent] = useState(false);
  const action = useAction((r: number) => api.research.feedback(sessionId, r));
  async function rate(r: number) {
    setRating(r);
    const ok = await action.run(r);
    if (ok) setSent(true);
  }
  return (
    <div className="mt-4 flex items-center gap-2 border-t border-slate-100 pt-3 text-xs text-slate-500">
      <span>Was this answer useful?</span>
      <div className="flex">
        {[1, 2, 3, 4, 5].map((r) => (
          <button key={r} type="button" onClick={() => rate(r)} disabled={sent} aria-label={`${r} star`} className={cn("px-0.5 text-lg leading-none", r <= rating ? "text-amber-400" : "text-slate-300 hover:text-amber-300")}>
            ★
          </button>
        ))}
      </div>
      {sent && <span className="text-emerald-600">Thanks — feedback recorded.</span>}
      {action.error && <span className="text-rose-600">{action.error}</span>}
    </div>
  );
}
