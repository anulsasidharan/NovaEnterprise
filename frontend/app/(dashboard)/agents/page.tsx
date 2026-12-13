"use client";

import Link from "next/link";
import { api } from "@/lib/api";
import { useAsync } from "@/lib/hooks";
import type { ResearchSummary } from "@/lib/types";
import { formatCost, formatDuration, formatNumber, formatPercent, formatRelative, researchTone, strategyTone, titleCase } from "@/lib/format";
import { Badge, Card, EmptyState, ErrorState, PageHeader, SkeletonCards, SkeletonRows, StatCard, StatusPill, Table } from "@/components/ui";
import type { Column } from "@/components/ui";
import { GraphDiagram } from "@/components/graph/GraphDiagram";

export default function AgentsPage() {
  const { data, loading, error, refresh } = useAsync(() => api.agents.overview());

  const runColumns: Column<ResearchSummary>[] = [
    { key: "id", header: "Session", render: (r) => <Link href={`/research/${r.id}`} className="font-mono text-xs text-accent-600 hover:underline">{r.id.slice(0, 8)}</Link> },
    { key: "q", header: "Question", render: (r) => <span className="line-clamp-1">{r.question}</span>, className: "max-w-md" },
    { key: "status", header: "Status", render: (r) => <StatusPill label={r.status} tone={researchTone(r.status)} pulse={r.status === "running"} /> },
    { key: "strategies", header: "Strategies", render: (r) => <span className="flex flex-wrap gap-1">{r.strategies_used.map((s) => <Badge key={s} tone={strategyTone(s)} size="xs">{s}</Badge>)}</span> },
    { key: "conf", header: "Confidence", render: (r) => <span className="tabular-nums">{formatPercent(r.confidence)}</span> },
    { key: "dur", header: "Duration", render: (r) => <span className="tabular-nums">{formatDuration(r.duration_ms)}</span> },
    { key: "started", header: "Started", render: (r) => <span className="text-slate-500">{formatRelative(r.created_at)}</span> },
  ];

  const usage = data?.stats.strategy_usage ?? {};
  const usageMax = Math.max(1, ...Object.values(usage));

  return (
    <>
      <PageHeader title="Agents" description="The specialist agents orchestrated by the Research Supervisor, the LangGraph they run in, and how they have been performing." />
      {error && !data && <ErrorState message={error} onRetry={refresh} />}

      {loading && !data ? (
        <SkeletonCards count={5} />
      ) : data ? (
        <div className="grid gap-4 sm:grid-cols-2 xl:grid-cols-5">
          <StatCard label="Total runs" value={data.stats.runs_total} />
          <StatCard label="Completed" value={data.stats.runs_completed} tone="success" />
          <StatCard label="Failed" value={data.stats.runs_failed} tone={data.stats.runs_failed ? "danger" : "neutral"} />
          <StatCard label="Avg duration" value={formatDuration(data.stats.avg_duration_ms)} />
          <StatCard label="Est. LLM cost" value={formatCost(data.stats.total_estimated_cost_usd)} hint={`${formatNumber(data.stats.total_tokens)} tokens`} />
        </div>
      ) : null}

      <div className="mt-6 grid gap-4 md:grid-cols-2 xl:grid-cols-3">
        {data?.agents.map((a) => (
          <Card key={a.name}>
            <div className="flex items-start justify-between gap-2">
              <div>
                <h3 className="font-semibold text-slate-900">{a.name}</h3>
                <p className="text-xs uppercase tracking-wide text-accent-600">{a.role}</p>
              </div>
              <span className="rounded-lg bg-slate-100 px-2 py-1 text-xs tabular-nums text-slate-600">{a.runs} runs</span>
            </div>
            <p className="mt-2 text-sm text-slate-600">{a.description}</p>
            <div className="mt-3 flex flex-wrap gap-1">
              {a.tools.length === 0 ? <span className="text-xs text-slate-400">No tools</span> : a.tools.map((t) => <Badge key={t} size="xs"><code className="font-mono">{t}</code></Badge>)}
            </div>
            <div className="mt-3 flex justify-between text-xs text-slate-500">
              <span>Avg {formatDuration(a.avg_duration_ms)}</span>
              <span>{a.last_run_at ? `Last run ${formatRelative(a.last_run_at)}` : "Never run"}</span>
            </div>
          </Card>
        ))}
      </div>

      <div className="mt-6 grid gap-6 lg:grid-cols-3">
        <Card className="lg:col-span-2" title="Research graph" description="Nodes and edges of the LangGraph StateGraph (agents/graph.py). Conditional edges route to vector / SQL / graph / hybrid retrieval.">
          {data ? <GraphDiagram graph={data.graph} /> : <SkeletonRows rows={3} />}
        </Card>
        <Card title="Strategy usage" description="How often each retrieval path ran">
          {Object.keys(usage).length === 0 ? <p className="text-sm text-slate-400">No data yet.</p> : (
            <ul className="space-y-3">
              {Object.entries(usage).map(([k, v]) => (
                <li key={k}>
                  <div className="mb-1 flex justify-between text-xs"><span className="font-medium text-slate-700">{titleCase(k)}</span><span className="tabular-nums text-slate-500">{v}</span></div>
                  <div className="h-2 rounded-full bg-slate-100"><div className="h-2 rounded-full bg-accent-500" style={{ width: `${Math.max(2, (v / usageMax) * 100)}%` }} /></div>
                </li>
              ))}
            </ul>
          )}
        </Card>
      </div>

      <Card className="mt-6" title="Recent runs" padded={false}>
        {loading && !data ? <SkeletonRows /> : <Table columns={runColumns} rows={data?.recent_runs ?? []} rowKey={(r) => r.id} emptyState={<EmptyState title="No runs yet" description="Ask a question on the Research page." />} dense />}
      </Card>
    </>
  );
}
