"use client";

import Link from "next/link";
import type { GraphPath } from "@/lib/types";
import { nodeColor, nodeName } from "@/lib/format";

/**
 * Render a graph path as a horizontal chain: (Node) —REL→ (Node) —REL→ (Node).
 * Nodes link to the knowledge graph with `?focus=<id>`.
 */
export function GraphPathChain({ path }: { path: GraphPath }) {
  const { nodes, relationships } = path;
  if (nodes.length === 0) return <p className="text-xs text-slate-400">Empty path</p>;
  // Order relationships by walking the node sequence when possible.
  const relFor = (a: string, b: string) => relationships.find((r) => (r.source === a && r.target === b) || (r.source === b && r.target === a));
  const nodeW = 132;
  const relW = 96;
  const width = nodes.length * nodeW + (nodes.length - 1) * relW + 8;
  const height = 48;

  return (
    <div className="overflow-x-auto">
      <svg width={width} height={height} role="img" aria-label="Graph path" className="text-slate-700">
        <defs>
          <marker id="path-arrow" markerWidth="8" markerHeight="8" refX="7" refY="4" orient="auto">
            <path d="M0,0 L8,4 L0,8 z" fill="#94a3b8" />
          </marker>
        </defs>
        {nodes.map((n, i) => {
          const x = 4 + i * (nodeW + relW);
          const color = nodeColor(n.label);
          const name = nodeName(n);
          const rel = i < nodes.length - 1 ? relFor(n.id, nodes[i + 1].id) : null;
          const reversed = rel ? rel.source === nodes[i + 1].id : false;
          return (
            <g key={`${n.id}-${i}`}>
              <Link href={`/knowledge-graph?focus=${encodeURIComponent(n.id)}`}>
                <g transform={`translate(${x},6)`} className="cursor-pointer">
                  <rect width={nodeW} height={36} rx={10} fill="#fff" stroke={color} strokeWidth={1.5} />
                  <circle cx={14} cy={18} r={5} fill={color} />
                  <text x={26} y={16} fontSize={10} fill="#64748b">
                    {n.label}
                  </text>
                  <text x={26} y={28} fontSize={10} fontWeight={600} fill="#0f172a">
                    {name.length > 16 ? `${name.slice(0, 15)}…` : name}
                  </text>
                </g>
              </Link>
              {i < nodes.length - 1 && (
                <g>
                  <line
                    x1={reversed ? x + nodeW + relW - 2 : x + nodeW + 2}
                    y1={24}
                    x2={reversed ? x + nodeW + 2 : x + nodeW + relW - 2}
                    y2={24}
                    stroke="#cbd5e1"
                    strokeWidth={1.5}
                    markerEnd="url(#path-arrow)"
                  />
                  <text x={x + nodeW + relW / 2} y={18} fontSize={9} textAnchor="middle" fill="#475569" fontWeight={600}>
                    {rel?.type ?? "RELATED"}
                  </text>
                </g>
              )}
            </g>
          );
        })}
      </svg>
    </div>
  );
}
