"use client";

import { useRouter } from "next/navigation";
import { useState, type FormEvent } from "react";
import { api } from "@/lib/api";
import { useAsync } from "@/lib/hooks";
import type { ResearchSummary, Strategy } from "@/lib/types";
import { cn } from "@/lib/cn";
import { formatDuration, formatPercent, formatRelative, researchTone, strategyTone } from "@/lib/format";
import { Badge, Button, Card, EmptyState, ErrorState, PageHeader, Pagination, SkeletonRows, StatusPill, Table } from "@/components/ui";
import type { Column } from "@/components/ui";

const EXAMPLES = [
  "Which customers were impacted by the Payments API last quarter, what incidents occurred, which teams own those services, and what decisions were taken to prevent recurrence?",
  "What is our data retention policy for enterprise customers, and which services store customer PII?",
  "Which team owns the Notification Service and what projects are improving it?",
  "Summarise all sev1 incidents this year and the architectural decisions they triggered.",
  "Which enterprise customers in EMEA use services owned by the Platform team?",
];

const ALL_STRATEGIES: Strategy[] = ["vector", "sql", "graph", "hybrid"];
const PAGE_SIZE = 10;

export default function SearchPage() {
  const router = useRouter();
  const [question, setQuestion] = useState("");
  const [maxSub, setMaxSub] = useState(4);
  const [strategies, setStrategies] = useState<Strategy[]>(ALL_STRATEGIES);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [page, setPage] = useState(1);
  const sessions = useAsync(() => api.research.list({ page, page_size: PAGE_SIZE }), [page]);

  function toggle(s: Strategy) {
    setStrategies((prev) => (prev.includes(s) ? prev.filter((x) => x !== s) : [...prev, s]));
  }

  async function submit(e: FormEvent) {
    e.preventDefault();
    if (!question.trim()) return;
    setBusy(true);
    setError(null);
    try {
      const result = await api.research.start(question.trim(), { max_subquestions: maxSub, strategies });
      router.push(`/research/${result.session_id}`);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Could not start research");
      setBusy(false);
    }
  }

  const columns: Column<ResearchSummary>[] = [
    { key: "q", header: "Question", render: (s) => <span className="line-clamp-2 text-slate-900">{s.question}</span>, className: "max-w-xl" },
    {
      key: "strategies",
      header: "Strategies",
      render: (s) => (
        <span className="flex flex-wrap gap-1">
          {s.strategies_used.length === 0 ? <span className="text-xs text-slate-400">—</span> : s.strategies_used.map((st) => <Badge key={st} tone={strategyTone(st)} size="xs">{st}</Badge>)}
        </span>
      ),
    },
    { key: "conf", header: "Confidence", render: (s) => <span className="tabular-nums">{formatPercent(s.confidence)}</span> },
    { key: "dur", header: "Duration", render: (s) => <span className="tabular-nums">{formatDuration(s.duration_ms)}</span> },
    { key: "status", header: "Status", render: (s) => <StatusPill label={s.status} tone={researchTone(s.status)} pulse={s.status === "running"} /> },
    { key: "when", header: "Asked", render: (s) => <span className="text-slate-500">{formatRelative(s.created_at)}</span> },
  ];

  return (
    <>
      <PageHeader title="Research" description="Ask a question that spans documents, databases and relationships. The supervisor decomposes it and routes each part to the right retrieval strategy." />

      <Card>
        <form onSubmit={submit} className="space-y-4">
          <label className="block">
            <span className="mb-1.5 block text-sm font-semibold text-slate-900">Ask an enterprise question</span>
            <textarea
              value={question}
              onChange={(e) => setQuestion(e.target.value)}
              rows={3}
              placeholder="e.g. Which customers were impacted by Service X last quarter, what incidents occurred, and what decisions were taken?"
              className="block w-full resize-y rounded-xl border-0 bg-white px-4 py-3 text-base text-slate-900 shadow-sm ring-1 ring-inset ring-slate-300 placeholder:text-slate-400 focus:ring-2 focus:ring-inset focus:ring-accent-500"
            />
          </label>

          <div className="flex flex-wrap gap-2">
            {EXAMPLES.map((ex) => (
              <button
                key={ex}
                type="button"
                onClick={() => setQuestion(ex)}
                className="rounded-full bg-slate-100 px-3 py-1 text-left text-xs text-slate-700 ring-1 ring-inset ring-slate-200 hover:bg-accent-50 hover:text-accent-700 hover:ring-accent-200"
              >
                {ex.length > 90 ? `${ex.slice(0, 89)}…` : ex}
              </button>
            ))}
          </div>

          <div className="flex flex-col gap-4 border-t border-slate-100 pt-4 sm:flex-row sm:items-end sm:justify-between">
            <div className="flex flex-wrap items-end gap-6">
              <label className="block">
                <span className="mb-1 block text-xs font-medium text-slate-600">Max sub-questions</span>
                <input
                  type="number"
                  min={1}
                  max={8}
                  value={maxSub}
                  onChange={(e) => setMaxSub(Number(e.target.value) || 1)}
                  className="block w-24 rounded-lg border-0 bg-white px-3 py-1.5 text-sm shadow-sm ring-1 ring-inset ring-slate-300 focus:ring-2 focus:ring-accent-500"
                />
              </label>
              <div>
                <span className="mb-1 block text-xs font-medium text-slate-600">Allowed strategies</span>
                <div className="flex gap-1.5">
                  {ALL_STRATEGIES.map((s) => {
                    const on = strategies.includes(s);
                    return (
                      <button
                        key={s}
                        type="button"
                        onClick={() => toggle(s)}
                        aria-pressed={on}
                        className={cn(
                          "rounded-md px-2.5 py-1 text-xs font-medium ring-1 ring-inset transition",
                          on ? "bg-accent-50 text-accent-700 ring-accent-200" : "bg-white text-slate-500 ring-slate-200 hover:bg-slate-50",
                        )}
                      >
                        {s}
                      </button>
                    );
                  })}
                </div>
              </div>
            </div>
            <Button type="submit" loading={busy} disabled={!question.trim() || strategies.length === 0}>
              Run research
            </Button>
          </div>
          {error && <p className="rounded-lg bg-rose-50 px-3 py-2 text-xs text-rose-700 ring-1 ring-inset ring-rose-200">{error}</p>}
        </form>
      </Card>

      <Card className="mt-6" title="Previous sessions" description="Every research run is inspectable: decomposition, queries, evidence, verification and citations." padded={false}>
        {sessions.error && !sessions.data && <div className="p-4"><ErrorState message={sessions.error} onRetry={sessions.refresh} /></div>}
        {sessions.loading && !sessions.data ? (
          <SkeletonRows />
        ) : (
          <Table
            columns={columns}
            rows={sessions.data?.items ?? []}
            rowKey={(s) => s.id}
            onRowClick={(s) => router.push(`/research/${s.id}`)}
            emptyState={<EmptyState title="No research sessions yet" description="Pick an example question above to see the workflow." />}
            dense
          />
        )}
        {sessions.data && <Pagination page={page} pageSize={PAGE_SIZE} total={sessions.data.total} onChange={setPage} />}
      </Card>
    </>
  );
}
