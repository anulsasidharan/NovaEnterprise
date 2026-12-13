"use client";

import type { AgentsResponse } from "@/lib/types";

/**
 * Deterministic layered layout for a small DAG: assign each node a depth
 * (longest path from a root) and render depth columns left-to-right with SVG edges.
 */
export function GraphDiagram({ graph }: { graph: AgentsResponse["graph"] }) {
  const { nodes, edges } = graph;
  if (nodes.length === 0) return <p className="text-sm text-slate-500">Graph not available.</p>;

  const depth = new Map<string, number>();
  const incoming = new Map<string, string[]>();
  nodes.forEach((n) => incoming.set(n.id, []));
  edges.forEach((e) => incoming.get(e.target)?.push(e.source));
  const resolve = (id: string, seen = new Set<string>()): number => {
    if (depth.has(id)) return depth.get(id)!;
    if (seen.has(id)) return 0;
    seen.add(id);
    const parents = incoming.get(id) ?? [];
    const d = parents.length === 0 ? 0 : Math.max(...parents.map((p) => resolve(p, seen))) + 1;
    depth.set(id, d);
    return d;
  };
  nodes.forEach((n) => resolve(n.id));

  const columns = new Map<number, string[]>();
  nodes.forEach((n) => {
    const d = depth.get(n.id) ?? 0;
    columns.set(d, [...(columns.get(d) ?? []), n.id]);
  });
  const colCount = Math.max(...columns.keys()) + 1;
  const rowCount = Math.max(...Array.from(columns.values()).map((c) => c.length));
  const W = 150;
  const H = 64;
  const pos = new Map<string, { x: number; y: number }>();
  columns.forEach((ids, col) => {
    ids.forEach((id, row) => {
      const offset = ((rowCount - ids.length) * H) / 2;
      pos.set(id, { x: col * W + 10, y: row * H + offset + 10 });
    });
  });
  const width = colCount * W + 20;
  const height = rowCount * H + 20;
  const label = (id: string) => nodes.find((n) => n.id === id)?.label ?? id;

  return (
    <div className="overflow-x-auto">
      <svg width={width} height={height} className="text-slate-700" role="img" aria-label="Workflow graph">
        <defs>
          <marker id="arrow" markerWidth="8" markerHeight="8" refX="7" refY="4" orient="auto">
            <path d="M0,0 L8,4 L0,8 z" fill="#94a3b8" />
          </marker>
        </defs>
        {edges.map((e, i) => {
          const a = pos.get(e.source);
          const b = pos.get(e.target);
          if (!a || !b) return null;
          const x1 = a.x + 120;
          const y1 = a.y + 20;
          const x2 = b.x;
          const y2 = b.y + 20;
          const mid = (x1 + x2) / 2;
          return (
            <g key={i}>
              <path d={`M${x1},${y1} C${mid},${y1} ${mid},${y2} ${x2},${y2}`} fill="none" stroke="#cbd5e1" strokeWidth="1.5" markerEnd="url(#arrow)" />
              {e.label && (
                <text x={mid} y={(y1 + y2) / 2 - 4} fontSize="9" textAnchor="middle" fill="#64748b">
                  {e.label}
                </text>
              )}
            </g>
          );
        })}
        {nodes.map((n) => {
          const p = pos.get(n.id)!;
          const terminal = n.id === "__start__" || n.id === "__end__" || n.id === "START" || n.id === "END";
          return (
            <g key={n.id} transform={`translate(${p.x},${p.y})`}>
              <rect width="120" height="40" rx="10" fill={terminal ? "#f1f5f9" : "#ecfdf5"} stroke={terminal ? "#cbd5e1" : "#a7f3d0"} />
              <text x="60" y="24" fontSize="10" textAnchor="middle" fill={terminal ? "#475569" : "#065f46"} fontWeight="600">
                {label(n.id).length > 20 ? `${label(n.id).slice(0, 19)}…` : label(n.id)}
              </text>
            </g>
          );
        })}
      </svg>
    </div>
  );
}
