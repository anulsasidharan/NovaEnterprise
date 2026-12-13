"use client";

import { useEffect, useRef, useState, type MouseEvent as ReactMouseEvent, type WheelEvent as ReactWheelEvent } from "react";
import type { GraphEdge, GraphNode } from "@/lib/types";
import { nodeColor, nodeName } from "@/lib/format";
import { useForceLayout, type Position } from "@/lib/useForceLayout";
import { cn } from "@/lib/cn";

interface GraphCanvasProps {
  nodes: GraphNode[];
  edges: GraphEdge[];
  selectedId: string | null;
  onSelect: (id: string | null) => void;
  height?: number;
}

/**
 * Interactive SVG graph: force layout (lib/useForceLayout.ts), zoom with the wheel,
 * pan by dragging the background, drag nodes to pin them, click to select.
 * TEACHING POINT: no charting library — students can read every line.
 */
export function GraphCanvas({ nodes, edges, selectedId, onSelect, height = 560 }: GraphCanvasProps) {
  const containerRef = useRef<HTMLDivElement>(null);
  const [width, setWidth] = useState(900);
  const [transform, setTransform] = useState({ x: 0, y: 0, k: 1 });
  const [pinned, setPinned] = useState<Map<string, Position>>(new Map());
  const drag = useRef<{ type: "pan" | "node"; id?: string; startX: number; startY: number; originX: number; originY: number; moved: boolean } | null>(null);

  useEffect(() => {
    const el = containerRef.current;
    if (!el) return;
    const update = () => setWidth(Math.max(320, el.clientWidth));
    update();
    const ro = new ResizeObserver(update);
    ro.observe(el);
    return () => ro.disconnect();
  }, []);

  const positions = useForceLayout(nodes, edges, width, height, pinned);

  function onWheel(e: ReactWheelEvent<SVGSVGElement>) {
    e.preventDefault();
    const rect = containerRef.current?.getBoundingClientRect();
    const px = e.clientX - (rect?.left ?? 0);
    const py = e.clientY - (rect?.top ?? 0);
    const factor = e.deltaY < 0 ? 1.12 : 1 / 1.12;
    setTransform((t) => {
      const k = Math.max(0.3, Math.min(3, t.k * factor));
      // Zoom around the cursor position.
      const x = px - ((px - t.x) * k) / t.k;
      const y = py - ((py - t.y) * k) / t.k;
      return { x, y, k };
    });
  }

  function onBackgroundMouseDown(e: ReactMouseEvent<SVGSVGElement>) {
    if (e.button !== 0) return;
    drag.current = { type: "pan", startX: e.clientX, startY: e.clientY, originX: transform.x, originY: transform.y, moved: false };
  }

  function onNodeMouseDown(e: ReactMouseEvent<SVGGElement>, id: string) {
    e.stopPropagation();
    if (e.button !== 0) return;
    const p = positions.get(id);
    if (!p) return;
    drag.current = { type: "node", id, startX: e.clientX, startY: e.clientY, originX: p.x, originY: p.y, moved: false };
  }

  function onMouseMove(e: ReactMouseEvent<SVGSVGElement>) {
    const d = drag.current;
    if (!d) return;
    const dx = e.clientX - d.startX;
    const dy = e.clientY - d.startY;
    if (Math.abs(dx) + Math.abs(dy) > 3) d.moved = true;
    if (d.type === "pan") {
      setTransform((t) => ({ ...t, x: d.originX + dx, y: d.originY + dy }));
    } else if (d.id) {
      const id = d.id;
      const next = new Map(pinned);
      next.set(id, { x: d.originX + dx / transform.k, y: d.originY + dy / transform.k });
      setPinned(next);
    }
  }

  function onMouseUp() {
    const d = drag.current;
    drag.current = null;
    if (d && d.type === "node" && !d.moved && d.id) onSelect(d.id === selectedId ? null : d.id);
    if (d && d.type === "pan" && !d.moved) onSelect(null);
  }

  const neighbourIds = new Set<string>();
  if (selectedId) {
    edges.forEach((e) => {
      if (e.source === selectedId) neighbourIds.add(e.target);
      if (e.target === selectedId) neighbourIds.add(e.source);
    });
  }

  return (
    <div ref={containerRef} className="relative w-full overflow-hidden rounded-xl bg-slate-50 ring-1 ring-inset ring-slate-200" style={{ height }}>
      <svg
        width={width}
        height={height}
        role="img"
        aria-label="Knowledge graph"
        className="cursor-grab select-none active:cursor-grabbing"
        onWheel={onWheel}
        onMouseDown={onBackgroundMouseDown}
        onMouseMove={onMouseMove}
        onMouseUp={onMouseUp}
        onMouseLeave={onMouseUp}
      >
        <defs>
          <marker id="kg-arrow" markerWidth="10" markerHeight="10" refX="9" refY="5" orient="auto" markerUnits="userSpaceOnUse">
            <path d="M0,1 L9,5 L0,9 z" fill="#94a3b8" />
          </marker>
        </defs>
        <g transform={`translate(${transform.x},${transform.y}) scale(${transform.k})`}>
          {edges.map((e) => {
            const a = positions.get(e.source);
            const b = positions.get(e.target);
            if (!a || !b) return null;
            const dim = selectedId !== null && e.source !== selectedId && e.target !== selectedId;
            const dx = b.x - a.x;
            const dy = b.y - a.y;
            const dist = Math.sqrt(dx * dx + dy * dy) || 1;
            // Shorten so the arrowhead ends at the circle border.
            const r = 16;
            const x2 = b.x - (dx / dist) * r;
            const y2 = b.y - (dy / dist) * r;
            const x1 = a.x + (dx / dist) * r;
            const y1 = a.y + (dy / dist) * r;
            return (
              <g key={e.id} opacity={dim ? 0.15 : 1}>
                <line x1={x1} y1={y1} x2={x2} y2={y2} stroke="#cbd5e1" strokeWidth={1.4} markerEnd="url(#kg-arrow)" />
                <text x={(x1 + x2) / 2} y={(y1 + y2) / 2 - 4} fontSize={8} textAnchor="middle" fill="#64748b" className="pointer-events-none">
                  {e.type}
                </text>
              </g>
            );
          })}
          {nodes.map((n) => {
            const p = positions.get(n.id);
            if (!p) return null;
            const color = nodeColor(n.label);
            const isSelected = n.id === selectedId;
            const dim = selectedId !== null && !isSelected && !neighbourIds.has(n.id);
            const name = nodeName(n);
            return (
              <g
                key={n.id}
                transform={`translate(${p.x},${p.y})`}
                onMouseDown={(e) => onNodeMouseDown(e, n.id)}
                className="cursor-pointer"
                opacity={dim ? 0.25 : 1}
                data-testid="graph-node"
              >
                {isSelected && <circle r={22} fill={color} opacity={0.18} />}
                <circle r={14} fill="#fff" stroke={color} strokeWidth={isSelected ? 3 : 2} />
                <circle r={6} fill={color} />
                <text y={26} fontSize={10} textAnchor="middle" fill="#0f172a" fontWeight={isSelected ? 600 : 500} className="pointer-events-none">
                  {name.length > 22 ? `${name.slice(0, 21)}…` : name}
                </text>
              </g>
            );
          })}
        </g>
      </svg>
      <div className="pointer-events-none absolute bottom-2 left-3 text-[11px] text-slate-400">Scroll to zoom · drag background to pan · drag a node to pin it · click to select</div>
      <div className="absolute right-2 top-2 flex gap-1">
        <button type="button" className={btn} onClick={() => setTransform((t) => ({ ...t, k: Math.min(3, t.k * 1.2) }))} aria-label="Zoom in">+</button>
        <button type="button" className={btn} onClick={() => setTransform((t) => ({ ...t, k: Math.max(0.3, t.k / 1.2) }))} aria-label="Zoom out">−</button>
        <button type="button" className={cn(btn, "px-2 text-[11px]")} onClick={() => { setTransform({ x: 0, y: 0, k: 1 }); setPinned(new Map()); }}>Reset</button>
      </div>
    </div>
  );
}

const btn = "flex h-7 min-w-7 items-center justify-center rounded-md bg-white px-1.5 text-sm text-slate-600 shadow-sm ring-1 ring-inset ring-slate-200 hover:bg-slate-50";
