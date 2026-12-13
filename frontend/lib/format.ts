import type { Complexity, IncidentSeverity, NodeLabel, ResearchStatus, SourceType, Strategy } from "./types";

export function formatDate(value?: string | null): string {
  if (!value) return "—";
  const d = new Date(value);
  if (Number.isNaN(d.getTime())) return value;
  return d.toLocaleString(undefined, {
    year: "numeric",
    month: "short",
    day: "numeric",
    hour: "2-digit",
    minute: "2-digit",
  });
}

export function formatDay(value?: string | null): string {
  if (!value) return "—";
  const d = new Date(value);
  if (Number.isNaN(d.getTime())) return value;
  return d.toLocaleDateString(undefined, { year: "numeric", month: "short", day: "numeric" });
}

export function formatRelative(value?: string | null): string {
  if (!value) return "—";
  const then = new Date(value).getTime();
  if (Number.isNaN(then)) return value;
  const diff = Date.now() - then;
  const minutes = Math.round(diff / 60000);
  if (Math.abs(minutes) < 1) return "just now";
  if (Math.abs(minutes) < 60) return `${minutes} min ago`;
  const hours = Math.round(minutes / 60);
  if (Math.abs(hours) < 24) return `${hours} h ago`;
  const days = Math.round(hours / 24);
  return `${days} d ago`;
}

export function formatDuration(ms?: number | null): string {
  if (ms === null || ms === undefined) return "—";
  if (ms < 1000) return `${Math.round(ms)} ms`;
  if (ms < 60000) return `${(ms / 1000).toFixed(1)} s`;
  return `${(ms / 60000).toFixed(1)} min`;
}

export function formatCurrency(value?: number | null, currency = "USD"): string {
  if (value === null || value === undefined) return "—";
  return new Intl.NumberFormat(undefined, { style: "currency", currency, maximumFractionDigits: 0 }).format(value);
}

export function formatCost(value?: number | null): string {
  if (value === null || value === undefined) return "—";
  return `$${value.toFixed(4)}`;
}

export function formatNumber(value?: number | null): string {
  if (value === null || value === undefined) return "—";
  return new Intl.NumberFormat().format(value);
}

export function formatPercent(value?: number | null): string {
  if (value === null || value === undefined) return "—";
  return `${Math.round(value * 100)}%`;
}

export function titleCase(value?: string | null): string {
  if (!value) return "—";
  return value.replace(/[_-]+/g, " ").replace(/\b\w/g, (c) => c.toUpperCase());
}

export function truncate(value: string, max = 120): string {
  return value.length > max ? `${value.slice(0, max - 1)}…` : value;
}

export function initials(name?: string | null): string {
  if (!name) return "?";
  return name
    .split(/\s+/)
    .slice(0, 2)
    .map((p) => p[0]?.toUpperCase() ?? "")
    .join("");
}

export type Tone = "neutral" | "info" | "success" | "warning" | "danger" | "accent";

export function researchTone(status?: ResearchStatus | null): Tone {
  switch (status) {
    case "running":
      return "accent";
    case "completed":
      return "success";
    case "failed":
      return "danger";
    case "needs_clarification":
      return "warning";
    default:
      return "neutral";
  }
}

export function complexityTone(c?: Complexity | null): Tone {
  if (c === "complex") return "danger";
  if (c === "moderate") return "warning";
  if (c === "simple") return "success";
  return "neutral";
}

export function strategyTone(s?: Strategy | null): Tone {
  switch (s) {
    case "vector":
      return "info";
    case "sql":
      return "warning";
    case "graph":
      return "accent";
    case "hybrid":
      return "success";
    case "keyword":
      return "neutral";
    default:
      return "neutral";
  }
}

export function sourceTone(s?: SourceType | null): Tone {
  if (s === "sql") return "warning";
  if (s === "graph") return "accent";
  if (s === "document") return "info";
  return "neutral";
}

export function severityTone(s?: IncidentSeverity | null): Tone {
  switch (s) {
    case "sev1":
      return "danger";
    case "sev2":
      return "warning";
    case "sev3":
      return "info";
    case "sev4":
      return "success";
    default:
      return "neutral";
  }
}

export function confidenceTone(value?: number | null): Tone {
  if (value === null || value === undefined) return "neutral";
  if (value >= 0.75) return "success";
  if (value >= 0.5) return "warning";
  return "danger";
}

/** Colour per graph node label — used by the knowledge graph canvas and legends. */
export const NODE_COLORS: Record<NodeLabel, string> = {
  Customer: "#0ea5e9",
  Service: "#059669",
  Team: "#8b5cf6",
  Employee: "#64748b",
  Incident: "#ef4444",
  Decision: "#f59e0b",
  Project: "#14b8a6",
  Document: "#a16207",
};

export const NODE_LABELS: NodeLabel[] = ["Customer", "Service", "Team", "Employee", "Incident", "Decision", "Project", "Document"];

export function nodeColor(label: string): string {
  return NODE_COLORS[label as NodeLabel] ?? "#94a3b8";
}

/** Display name for a graph node: `name`/`title` property, else the id. */
export function nodeName(node: { id: string; properties: Record<string, unknown> }): string {
  const p = node.properties ?? {};
  const candidate = p.name ?? p.title ?? p.incident_number ?? p.decision_number ?? node.id;
  return String(candidate);
}
