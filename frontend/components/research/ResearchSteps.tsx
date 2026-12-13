import { cn } from "@/lib/cn";
import type { ResearchSession } from "@/lib/types";

/** Node ids of agents/graph.py in execution order (mirrors the LangGraph StateGraph). */
export const RESEARCH_NODES: { id: string; label: string; agent: string }[] = [
  { id: "analyze_query", label: "Analyze query", agent: "Research Supervisor" },
  { id: "assess_complexity", label: "Query complexity", agent: "Research Supervisor" },
  { id: "decompose", label: "Decomposition", agent: "Research Agent" },
  { id: "route_retrieval", label: "Retrieval router", agent: "Research Supervisor" },
  { id: "vector_retrieval", label: "Vector retrieval", agent: "Vector Retrieval Agent" },
  { id: "sql_retrieval", label: "SQL retrieval", agent: "SQL Agent" },
  { id: "graph_retrieval", label: "Graph retrieval", agent: "Graph Agent" },
  { id: "collect_evidence", label: "Evidence collection", agent: "Document Agent" },
  { id: "check_missing_evidence", label: "Missing evidence?", agent: "Research Supervisor" },
  { id: "corrective_retrieval", label: "Corrective retrieval", agent: "Research Agent" },
  { id: "verify_evidence", label: "Evidence verification", agent: "Evidence Verification Agent" },
  { id: "synthesize_answer", label: "Answer synthesis", agent: "Answer Synthesis Agent" },
  { id: "verify_citations", label: "Citation verification", agent: "Answer Synthesis Agent" },
];

export type StepState = "done" | "current" | "pending" | "skipped" | "failed";

export interface ResearchStep {
  id: string;
  label: string;
  agent: string;
  state: StepState;
}

/**
 * Derive a displayable step list purely from the session state.
 * TEACHING POINT: pure functions like this are trivial to unit-test and keep the
 * rendering component free of business rules.
 */
export function deriveResearchSteps(session: Pick<ResearchSession, "status" | "current_node" | "completed_nodes" | "corrective_rounds" | "strategies_used"> | null): ResearchStep[] {
  if (!session) return RESEARCH_NODES.map((n) => ({ ...n, state: "pending" }));
  const completed = new Set(session.completed_nodes);
  const terminal = session.status === "completed" || session.status === "failed" || session.status === "needs_clarification";
  return RESEARCH_NODES.map((n) => {
    let state: StepState = "pending";
    if (completed.has(n.id)) state = "done";
    else if (session.current_node === n.id) state = session.status === "failed" ? "failed" : "current";
    else if (terminal) {
      // Optional branches that did not run are shown as skipped rather than pending.
      state = "skipped";
    }
    if (n.id === "corrective_retrieval" && !completed.has(n.id) && session.corrective_rounds === 0 && terminal) state = "skipped";
    return { ...n, state };
  });
}

const DOT: Record<StepState, string> = {
  done: "bg-emerald-500 text-white",
  current: "bg-accent-600 text-white ring-4 ring-accent-100",
  pending: "bg-white text-slate-400 ring-1 ring-slate-300",
  skipped: "bg-slate-100 text-slate-400 ring-1 ring-slate-200",
  failed: "bg-rose-500 text-white",
};

export function ResearchSteps({ steps, compact = false }: { steps: ResearchStep[]; compact?: boolean }) {
  return (
    <ol className={cn("relative", compact ? "space-y-1.5" : "space-y-2.5")} data-testid="research-steps">
      {steps.map((step, i) => (
        <li key={step.id} className="flex items-start gap-3" data-state={step.state}>
          <div className="flex flex-col items-center">
            <span className={cn("flex h-5 w-5 shrink-0 items-center justify-center rounded-full text-[10px] font-semibold", DOT[step.state])}>
              {step.state === "done" ? "✓" : step.state === "failed" ? "!" : step.state === "skipped" ? "–" : i + 1}
            </span>
            {i < steps.length - 1 && <span className={cn("mt-1 w-px flex-1", compact ? "min-h-[10px]" : "min-h-[14px]", step.state === "done" ? "bg-emerald-300" : "bg-slate-200")} />}
          </div>
          <div className="min-w-0 flex-1 pb-1">
            <p className={cn("text-sm leading-5", step.state === "pending" || step.state === "skipped" ? "text-slate-400" : "font-medium text-slate-900")}>
              {step.label}
              {step.state === "current" && <span className="ml-2 text-xs font-normal text-accent-600">running…</span>}
              {step.state === "skipped" && <span className="ml-2 text-xs font-normal">skipped</span>}
            </p>
            {!compact && <p className="text-[11px] text-slate-400">{step.agent}</p>}
          </div>
        </li>
      ))}
    </ol>
  );
}
