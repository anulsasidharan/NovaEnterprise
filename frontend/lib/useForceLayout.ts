"use client";

import { useEffect, useMemo, useRef, useState } from "react";

export interface LayoutNode {
  id: string;
}

export interface LayoutEdge {
  source: string;
  target: string;
}

export interface Position {
  x: number;
  y: number;
}

interface Body extends Position {
  vx: number;
  vy: number;
  fixed?: boolean;
}

export interface ForceOptions {
  width: number;
  height: number;
  iterations?: number;
  linkDistance?: number;
  repulsion?: number;
  gravity?: number;
}

/**
 * Deterministic seed positions on a circle so the graph looks the same on each load.
 */
function seedPositions(nodes: LayoutNode[], width: number, height: number, previous?: Map<string, Position>): Map<string, Body> {
  const bodies = new Map<string, Body>();
  const r = Math.min(width, height) * 0.38;
  nodes.forEach((n, i) => {
    const prev = previous?.get(n.id);
    if (prev) {
      bodies.set(n.id, { ...prev, vx: 0, vy: 0 });
      return;
    }
    const angle = (i / Math.max(1, nodes.length)) * Math.PI * 2;
    bodies.set(n.id, { x: width / 2 + Math.cos(angle) * r, y: height / 2 + Math.sin(angle) * r, vx: 0, vy: 0 });
  });
  return bodies;
}

/**
 * Run a simple force simulation synchronously: pairwise repulsion (Coulomb-like),
 * spring attraction along edges, and weak gravity towards the centre.
 * Exported as a pure function so it can be unit-tested without React.
 */
export function simulateForces(nodes: LayoutNode[], edges: LayoutEdge[], options: ForceOptions, previous?: Map<string, Position>, pinned?: Map<string, Position>): Map<string, Position> {
  const { width, height, iterations = 220, linkDistance = 110, repulsion = 30000, gravity = 0.02 } = options;
  const bodies = seedPositions(nodes, width, height, previous);
  pinned?.forEach((pos, id) => {
    const b = bodies.get(id);
    if (b) Object.assign(b, { x: pos.x, y: pos.y, fixed: true });
  });
  const ids = nodes.map((n) => n.id);
  const validEdges = edges.filter((e) => bodies.has(e.source) && bodies.has(e.target));

  for (let iter = 0; iter < iterations; iter++) {
    const temperature = 1 - iter / iterations; // cools down so the layout settles
    // Repulsion between every pair (O(n²) — fine for a few hundred nodes).
    for (let i = 0; i < ids.length; i++) {
      const a = bodies.get(ids[i])!;
      for (let j = i + 1; j < ids.length; j++) {
        const b = bodies.get(ids[j])!;
        let dx = a.x - b.x;
        let dy = a.y - b.y;
        let dist2 = dx * dx + dy * dy;
        if (dist2 < 1) {
          dx = (Math.random() - 0.5) * 2;
          dy = (Math.random() - 0.5) * 2;
          dist2 = dx * dx + dy * dy || 1;
        }
        const force = repulsion / dist2;
        const dist = Math.sqrt(dist2);
        const fx = (dx / dist) * force;
        const fy = (dy / dist) * force;
        a.vx += fx;
        a.vy += fy;
        b.vx -= fx;
        b.vy -= fy;
      }
    }
    // Spring attraction along edges.
    for (const e of validEdges) {
      const a = bodies.get(e.source)!;
      const b = bodies.get(e.target)!;
      const dx = b.x - a.x;
      const dy = b.y - a.y;
      const dist = Math.sqrt(dx * dx + dy * dy) || 1;
      const stretch = (dist - linkDistance) * 0.05;
      const fx = (dx / dist) * stretch;
      const fy = (dy / dist) * stretch;
      a.vx += fx;
      a.vy += fy;
      b.vx -= fx;
      b.vy -= fy;
    }
    // Gravity + integrate.
    for (const b of bodies.values()) {
      if (b.fixed) {
        b.vx = 0;
        b.vy = 0;
        continue;
      }
      b.vx += (width / 2 - b.x) * gravity;
      b.vy += (height / 2 - b.y) * gravity;
      b.vx *= 0.6;
      b.vy *= 0.6;
      const maxStep = 30 * temperature + 1;
      b.x += Math.max(-maxStep, Math.min(maxStep, b.vx));
      b.y += Math.max(-maxStep, Math.min(maxStep, b.vy));
      b.x = Math.max(24, Math.min(width - 24, b.x));
      b.y = Math.max(24, Math.min(height - 24, b.y));
    }
  }
  const out = new Map<string, Position>();
  bodies.forEach((b, id) => out.set(id, { x: b.x, y: b.y }));
  return out;
}

/**
 * React hook: recompute positions whenever the node/edge set changes, keeping the
 * previous positions of nodes that are still present so "Expand" feels incremental.
 */
export function useForceLayout(nodes: LayoutNode[], edges: LayoutEdge[], width: number, height: number, pinned?: Map<string, Position>) {
  const prevRef = useRef<Map<string, Position>>(new Map());
  const [positions, setPositions] = useState<Map<string, Position>>(new Map());
  const nodeKey = useMemo(() => nodes.map((n) => n.id).join("|"), [nodes]);
  const edgeKey = useMemo(() => edges.map((e) => `${e.source}>${e.target}`).join("|"), [edges]);
  const pinKey = useMemo(() => (pinned ? Array.from(pinned.entries()).map(([k, v]) => `${k}:${Math.round(v.x)},${Math.round(v.y)}`).join("|") : ""), [pinned]);

  const structureKey = `${nodeKey}#${edgeKey}#${width}x${height}`;
  const lastStructure = useRef<string>("");

  useEffect(() => {
    // Full simulation when the graph changes; a short relaxation while a node is dragged
    // (pins change on every mouse move) so interaction stays smooth on larger graphs.
    const structureChanged = lastStructure.current !== structureKey;
    lastStructure.current = structureKey;
    const next = simulateForces(nodes, edges, { width, height, iterations: structureChanged ? 220 : 12 }, prevRef.current, pinned);
    prevRef.current = next;
    setPositions(next);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [structureKey, pinKey]);

  return positions;
}
