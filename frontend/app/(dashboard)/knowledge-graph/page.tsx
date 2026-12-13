"use client";

import { useRouter, useSearchParams } from "next/navigation";
import { Suspense, useEffect, useMemo, useState, type FormEvent } from "react";
import { api, getStoredUser } from "@/lib/api";
import { useAction, useAsync } from "@/lib/hooks";
import type { GraphEdge, GraphNode } from "@/lib/types";
import { cn } from "@/lib/cn";
import { NODE_LABELS, nodeColor, nodeName } from "@/lib/format";
import { Badge, Button, Card, EmptyState, ErrorState, PageHeader, SearchInput, Skeleton, Tabs, Textarea } from "@/components/ui";
import { GraphCanvas } from "@/components/graph/GraphCanvas";
import { GraphPathChain } from "@/components/research/GraphPathChain";

const EXAMPLE_CYPHER = `MATCH (c:Customer)-[:USES]->(s:Service)<-[:AFFECTED]-(i:Incident)
MATCH (s)-[:OWNED_BY]->(t:Team)
OPTIONAL MATCH (d:Decision)-[:ADDRESSES]->(i)
RETURN c.name AS customer, s.name AS service, i.incident_number AS incident, t.name AS team, d.title AS decision
LIMIT 25`;

function KnowledgeGraphInner() {
  const params = useSearchParams();
  const router = useRouter();
  const focus = params.get("focus");
  const [tab, setTab] = useState<"explore" | "cypher">("explore");
  const [selected, setSelected] = useState<string | null>(focus);
  const [enabled, setEnabled] = useState<Set<string>>(new Set(NODE_LABELS));
  const [extraNodes, setExtraNodes] = useState<GraphNode[]>([]);
  const [extraEdges, setExtraEdges] = useState<GraphEdge[]>([]);
  const [query, setQuery] = useState("");
  const role = getStoredUser()?.role;
  const canQuery = role === "admin" || role === "analyst";

  const overview = useAsync(() => api.graph.overview());
  const detail = useAsync(() => (selected ? api.graph.node(selected) : Promise.resolve(null)), [selected]);
  const search = useAsync(() => (query.trim().length >= 2 ? api.graph.search(query.trim()) : Promise.resolve([] as GraphNode[])), [query]);

  useEffect(() => {
    if (focus) setSelected(focus);
  }, [focus]);

  // Merge base overview with nodes expanded on demand, then apply label filters.
  const { nodes, edges } = useMemo(() => {
    const byId = new Map<string, GraphNode>();
    (overview.data?.nodes ?? []).forEach((n) => byId.set(n.id, n));
    extraNodes.forEach((n) => byId.set(n.id, n));
    const edgeMap = new Map<string, GraphEdge>();
    (overview.data?.edges ?? []).forEach((e) => edgeMap.set(e.id, e));
    extraEdges.forEach((e) => edgeMap.set(e.id, e));
    const visible = Array.from(byId.values()).filter((n) => enabled.has(n.label));
    const visibleIds = new Set(visible.map((n) => n.id));
    return { nodes: visible, edges: Array.from(edgeMap.values()).filter((e) => visibleIds.has(e.source) && visibleIds.has(e.target)) };
  }, [overview.data, extraNodes, extraEdges, enabled]);

  function toggleLabel(label: string) {
    setEnabled((prev) => {
      const next = new Set(prev);
      if (next.has(label)) next.delete(label);
      else next.add(label);
      return next;
    });
  }

  function expand() {
    if (!detail.data) return;
    setExtraNodes((prev) => [...prev, ...detail.data!.neighbours]);
    setExtraEdges((prev) => [...prev, ...detail.data!.edges]);
    setEnabled((prev) => {
      const next = new Set(prev);
      detail.data!.neighbours.forEach((n) => next.add(n.label));
      return next;
    });
  }

  function select(id: string | null) {
    setSelected(id);
    router.replace(id ? `/knowledge-graph?focus=${encodeURIComponent(id)}` : "/knowledge-graph");
  }

  const counts = overview.data?.counts ?? {};

  return (
    <>
      <PageHeader
        title="Knowledge graph"
        description="Entities and relationships mined from documents and operational data, stored in Neo4j. Graph RAG answers relationship-heavy questions vector search cannot."
        actions={
          <Tabs
            items={[
              { key: "explore", label: "Explore" },
              { key: "cypher", label: "Cypher (read-only)" },
            ]}
            value={tab}
            onChange={setTab}
          />
        }
      />

      {overview.error && !overview.data && <ErrorState message={overview.error} onRetry={overview.refresh} />}

      {tab === "explore" ? (
        <div className="grid gap-6 lg:grid-cols-4">
          <div className="space-y-4 lg:col-span-3">
            <Card padded={false}>
              <div className="flex flex-col gap-3 border-b border-slate-100 p-3 sm:flex-row sm:items-center">
                <div className="relative sm:w-72">
                  <SearchInput placeholder="Find a node (customer, service, incident…)" value={query} onChange={(e) => setQuery(e.target.value)} />
                  {query.trim().length >= 2 && (
                    <div className="absolute z-20 mt-1 w-full rounded-lg bg-white p-1 shadow-lg ring-1 ring-slate-200">
                      {search.loading ? (
                        <p className="px-2 py-1.5 text-xs text-slate-400">Searching…</p>
                      ) : (search.data ?? []).length === 0 ? (
                        <p className="px-2 py-1.5 text-xs text-slate-400">No matches</p>
                      ) : (
                        (search.data ?? []).slice(0, 8).map((n) => (
                          <button
                            key={n.id}
                            type="button"
                            className="flex w-full items-center gap-2 rounded-md px-2 py-1.5 text-left text-xs hover:bg-slate-50"
                            onClick={() => {
                              setExtraNodes((prev) => (prev.some((p) => p.id === n.id) ? prev : [...prev, n]));
                              select(n.id);
                              setQuery("");
                            }}
                          >
                            <span className="h-2 w-2 rounded-full" style={{ background: nodeColor(n.label) }} />
                            <span className="font-medium text-slate-800">{nodeName(n)}</span>
                            <span className="text-slate-400">{n.label}</span>
                          </button>
                        ))
                      )}
                    </div>
                  )}
                </div>
                <div className="flex flex-wrap gap-1.5">
                  {NODE_LABELS.map((label) => {
                    const on = enabled.has(label);
                    return (
                      <button
                        key={label}
                        type="button"
                        onClick={() => toggleLabel(label)}
                        aria-pressed={on}
                        className={cn("flex items-center gap-1.5 rounded-md px-2 py-1 text-xs ring-1 ring-inset transition", on ? "bg-white text-slate-700 ring-slate-200" : "bg-slate-50 text-slate-400 ring-slate-100 line-through")}
                      >
                        <span className="h-2 w-2 rounded-full" style={{ background: nodeColor(label), opacity: on ? 1 : 0.4 }} />
                        {label}
                        <span className="tabular-nums text-slate-400">{counts[label] ?? 0}</span>
                      </button>
                    );
                  })}
                </div>
              </div>
              <div className="p-3">
                {overview.loading && !overview.data ? (
                  <Skeleton className="h-[560px] w-full" />
                ) : nodes.length === 0 ? (
                  <EmptyState title="Graph is empty" description="Seed the graph with `make seed` or enable more node labels." className="h-[560px]" />
                ) : (
                  <GraphCanvas nodes={nodes} edges={edges} selectedId={selected} onSelect={select} />
                )}
              </div>
            </Card>
          </div>

          <div className="space-y-4">
            <Card title={detail.data ? nodeName(detail.data.node) : "Node details"} description={detail.data ? detail.data.node.label : "Click a node to inspect it"}>
              {!selected ? (
                <p className="text-sm text-slate-400">Nothing selected.</p>
              ) : detail.loading && !detail.data ? (
                <Skeleton className="h-32" />
              ) : detail.error ? (
                <ErrorState message={detail.error} onRetry={detail.refresh} />
              ) : detail.data ? (
                <div className="space-y-4">
                  <dl className="space-y-1.5 text-xs">
                    {Object.entries(detail.data.node.properties).slice(0, 12).map(([k, v]) => (
                      <div key={k} className="flex justify-between gap-3">
                        <dt className="shrink-0 font-medium text-slate-500">{k}</dt>
                        <dd className="truncate text-right text-slate-800">{typeof v === "object" ? JSON.stringify(v) : String(v)}</dd>
                      </div>
                    ))}
                  </dl>
                  <div>
                    <div className="mb-1.5 flex items-center justify-between">
                      <p className="text-xs font-semibold uppercase tracking-wide text-slate-500">Neighbours ({detail.data.neighbours.length})</p>
                      <Button size="sm" variant="secondary" onClick={expand} disabled={detail.data.neighbours.length === 0}>Expand</Button>
                    </div>
                    <ul className="max-h-64 space-y-1 overflow-y-auto scroll-thin">
                      {detail.data.neighbours.map((n) => {
                        const rel = detail.data!.edges.find((e) => (e.source === n.id && e.target === selected) || (e.target === n.id && e.source === selected));
                        const outgoing = rel?.source === selected;
                        return (
                          <li key={n.id}>
                            <button type="button" onClick={() => { setExtraNodes((prev) => (prev.some((p) => p.id === n.id) ? prev : [...prev, n])); select(n.id); }} className="flex w-full items-center gap-2 rounded-md px-1.5 py-1 text-left text-xs hover:bg-slate-50">
                              <span className="h-2 w-2 shrink-0 rounded-full" style={{ background: nodeColor(n.label) }} />
                              <span className="truncate font-medium text-slate-800">{nodeName(n)}</span>
                              <span className="ml-auto shrink-0 text-[10px] text-slate-400">{outgoing ? "→" : "←"} {rel?.type ?? ""}</span>
                            </button>
                          </li>
                        );
                      })}
                    </ul>
                  </div>
                </div>
              ) : null}
            </Card>

            <Card title="Legend">
              <ul className="space-y-1.5 text-xs text-slate-700">
                {NODE_LABELS.map((l) => (
                  <li key={l} className="flex items-center gap-2">
                    <span className="h-2.5 w-2.5 rounded-full" style={{ background: nodeColor(l) }} />
                    {l}
                  </li>
                ))}
              </ul>
              <p className="mt-3 text-[11px] text-slate-400">Relationships: USES, OWNED_BY, MEMBER_OF, AFFECTED, IMPACTED, ADDRESSES, IMPROVES, DOCUMENTS.</p>
            </Card>
          </div>
        </div>
      ) : (
        <CypherPanel canQuery={canQuery} />
      )}
    </>
  );
}

function CypherPanel({ canQuery }: { canQuery: boolean }) {
  const [cypher, setCypher] = useState(EXAMPLE_CYPHER);
  const run = useAction((q: string) => api.graph.query(q));
  const [result, setResult] = useState<Awaited<ReturnType<typeof api.graph.query>> | null>(null);

  async function submit(e: FormEvent) {
    e.preventDefault();
    const r = await run.run(cypher);
    if (r) setResult(r);
  }

  return (
    <div className="grid gap-6 lg:grid-cols-3">
      <Card title="Read-only Cypher" description="The backend rejects CREATE / MERGE / DELETE / SET / REMOVE / CALL. Only traversal and RETURN are allowed." className="lg:col-span-1">
        {!canQuery ? (
          <p className="text-sm text-slate-500">Cypher queries require the analyst or admin role.</p>
        ) : (
          <form onSubmit={submit} className="space-y-3">
            <Textarea value={cypher} onChange={(e) => setCypher(e.target.value)} className="min-h-[220px] font-mono text-xs" spellCheck={false} />
            <div className="flex items-center justify-between">
              <button type="button" className="text-xs text-accent-600 hover:underline" onClick={() => setCypher(EXAMPLE_CYPHER)}>Reset example</button>
              <Button type="submit" loading={run.busy}>Run query</Button>
            </div>
            {run.error && <p className="rounded-lg bg-rose-50 px-3 py-2 text-xs text-rose-700 ring-1 ring-inset ring-rose-200">{run.error}</p>}
          </form>
        )}
      </Card>
      <Card title="Results" description={result ? `${result.rows.length} rows · ${result.paths.length} paths` : "Run a query to see rows and paths"} className="lg:col-span-2">
        {!result ? (
          <EmptyState title="No results yet" className="py-10" />
        ) : (
          <div className="space-y-4">
            {result.rows.length > 0 && (
              <div className="overflow-x-auto rounded-lg ring-1 ring-slate-200">
                <table className="min-w-full text-xs">
                  <thead className="bg-slate-50 text-left text-[11px] uppercase tracking-wide text-slate-500">
                    <tr>
                      {result.columns.map((c) => (
                        <th key={c} className="px-2 py-1.5 font-semibold">{c}</th>
                      ))}
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-slate-100">
                    {result.rows.slice(0, 50).map((r, i) => (
                      <tr key={i}>
                        {r.map((v, j) => (
                          <td key={j} className="max-w-[240px] truncate px-2 py-1 text-slate-700">{typeof v === "object" && v !== null ? JSON.stringify(v) : String(v ?? "")}</td>
                        ))}
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            )}
            {result.paths.length > 0 && (
              <div className="space-y-2">
                <p className="text-xs font-semibold uppercase tracking-wide text-slate-500">Paths</p>
                {result.paths.slice(0, 10).map((p, i) => (
                  <GraphPathChain key={i} path={p} />
                ))}
              </div>
            )}
            {result.rows.length === 0 && result.paths.length === 0 && <Badge>Query returned nothing</Badge>}
          </div>
        )}
      </Card>
    </div>
  );
}

export default function KnowledgeGraphPage() {
  return (
    <Suspense fallback={<Skeleton className="h-96 w-full" />}>
      <KnowledgeGraphInner />
    </Suspense>
  );
}
