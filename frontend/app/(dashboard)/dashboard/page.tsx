"use client";

import Link from "next/link";
import { useRouter } from "next/navigation";
import { api } from "@/lib/api";
import { useAsync } from "@/lib/hooks";
import type { ResearchSummary, WorkflowEvent } from "@/lib/types";
import { formatNumber, formatRelative, researchTone, strategyTone, titleCase, truncate } from "@/lib/format";
import { Badge, Card, EmptyState, ErrorState, PageHeader, SkeletonCards, SkeletonRows, StatCard, StatusPill, Table, Timeline } from "@/components/ui";
import type { Column } from "@/components/ui";

export default function DashboardPage() {
  const router = useRouter();
  const { data, loading, error, refresh } = useAsync(() => api.dashboard.summary());

  const columns: Column<ResearchSummary>[] = [
    { key: "q", header: "Question", render: (s) => <span className="line-clamp-1 text-slate-900">{s.question}</span> },
    {
      key: "strategies",
      header: "Strategies",
      render: (s) => (
        <span className="flex flex-wrap gap-1">
          {s.strategies_used.map((st) => (
            <Badge key={st} tone={strategyTone(st)} size="xs">{st}</Badge>
          ))}
        </span>
      ),
    },
    { key: "status", header: "Status", render: (s) => <StatusPill label={s.status} tone={researchTone(s.status)} pulse={s.status === "running"} /> },
    { key: "created", header: "Asked", render: (s) => <span className="text-slate-500">{formatRelative(s.created_at)}</span> },
  ];

  return (
    <>
      <PageHeader
        title="Dashboard"
        description="What the platform knows, how it is being asked, and how the research agents are performing."
        actions={<Link href="/search" className="inline-flex h-9 items-center rounded-lg bg-accent-600 px-4 text-sm font-medium text-white shadow-sm hover:bg-accent-700">Ask a question</Link>}
      />

      {error && !data && <ErrorState message={error} onRetry={refresh} />}
      {loading && !data ? (
        <SkeletonCards count={6} />
      ) : data ? (
        <div className="grid gap-4 sm:grid-cols-2 xl:grid-cols-6">
          <StatCard label="Documents" value={formatNumber(data.documents_indexed)} hint={`${formatNumber(data.chunks_indexed)} chunks`} />
          <StatCard label="Graph nodes" value={formatNumber(data.graph_nodes)} hint={`${formatNumber(data.graph_edges)} relationships`} tone="accent" />
          <StatCard label="Sessions today" value={data.research_sessions_today} hint={`${formatNumber(data.research_sessions_total)} total`} />
          <StatCard label="Open incidents" value={data.open_incidents} tone={data.open_incidents > 0 ? "danger" : "neutral"} />
          <StatCard label="Avg research time" value={`${data.avg_research_seconds.toFixed(1)} s`} />
          <StatCard label="Corrective loops" value={data.strategy_usage.hybrid} hint="Hybrid strategy runs" />
        </div>
      ) : null}

      <div className="mt-6 grid gap-6 lg:grid-cols-3">
        <Card title="Retrieval strategy usage" description="Which retrieval paths the supervisor routed to">
          {data ? <StrategyBars data={data.strategy_usage} /> : <SkeletonRows rows={4} />}
        </Card>
        <Card title="Recent research" className="lg:col-span-2" padded={false} actions={<Link href="/search" className="text-xs font-medium text-accent-600 hover:underline">View all</Link>}>
          {loading && !data ? (
            <SkeletonRows />
          ) : (
            <Table
              columns={columns}
              rows={data?.recent_sessions ?? []}
              rowKey={(s) => s.id}
              onRowClick={(s) => router.push(`/research/${s.id}`)}
              emptyState={<EmptyState title="No research yet" description="Ask an enterprise question to see the multi-strategy retrieval workflow." />}
              dense
            />
          )}
        </Card>
      </div>

      <Card className="mt-6" title="Recent agent events" description="Node transitions, retrievals and tool calls (no hidden reasoning)">
        {data ? <EventsFeed events={data.recent_events} /> : <SkeletonRows rows={5} />}
      </Card>
    </>
  );
}

function StrategyBars({ data }: { data: Record<string, number> }) {
  const entries: Array<["vector" | "sql" | "graph" | "hybrid", number]> = [
    ["vector", data.vector ?? 0],
    ["sql", data.sql ?? 0],
    ["graph", data.graph ?? 0],
    ["hybrid", data.hybrid ?? 0],
  ];
  const max = Math.max(...entries.map(([, v]) => v), 1);
  const colors = { vector: "bg-sky-500", sql: "bg-amber-500", graph: "bg-accent-500", hybrid: "bg-emerald-700" };
  return (
    <ul className="space-y-3">
      {entries.map(([k, v]) => (
        <li key={k}>
          <div className="mb-1 flex justify-between text-xs">
            <span className="font-medium text-slate-700">{titleCase(k)}</span>
            <span className="tabular-nums text-slate-500">{v}</span>
          </div>
          <div className="h-2 rounded-full bg-slate-100">
            <div className={`h-2 rounded-full ${colors[k]}`} style={{ width: `${Math.max(2, (v / max) * 100)}%` }} />
          </div>
        </li>
      ))}
    </ul>
  );
}

function EventsFeed({ events }: { events: WorkflowEvent[] }) {
  if (events.length === 0) return <EmptyState title="No events yet" description="Run a research session to populate this feed." className="py-8" />;
  return (
    <Timeline
      items={events.slice(0, 10).map((e) => ({
        id: e.id,
        title: (
          <Link href={`/research/${e.session_id}`} className="hover:text-accent-600">
            {titleCase(e.node ?? e.tool ?? e.event_type)}
          </Link>
        ),
        meta: formatRelative(e.created_at),
        body: <span className="line-clamp-2 text-xs">{truncate(e.message, 200)}</span>,
        tone: e.event_type === "error" ? "danger" : e.event_type === "workflow_completed" ? "success" : e.event_type === "retrieval" ? "info" : "accent",
      }))}
    />
  );
}
