import { render } from "@testing-library/react";
import { deriveResearchSteps, RESEARCH_NODES, ResearchSteps } from "@/components/research/ResearchSteps";

describe("deriveResearchSteps", () => {
  it("marks completed, current and pending nodes while running", () => {
    const steps = deriveResearchSteps({
      status: "running",
      current_node: "vector_retrieval",
      completed_nodes: ["analyze_query", "assess_complexity", "decompose", "route_retrieval"],
      corrective_rounds: 0,
      strategies_used: ["vector"],
    });
    const byId = Object.fromEntries(steps.map((s) => [s.id, s.state]));
    expect(byId.analyze_query).toBe("done");
    expect(byId.vector_retrieval).toBe("current");
    expect(byId.synthesize_answer).toBe("pending");
    expect(steps).toHaveLength(RESEARCH_NODES.length);
  });

  it("marks branches that never ran as skipped once the session completed", () => {
    const steps = deriveResearchSteps({
      status: "completed",
      current_node: null,
      completed_nodes: ["analyze_query", "assess_complexity", "route_retrieval", "vector_retrieval", "collect_evidence", "check_missing_evidence", "verify_evidence", "synthesize_answer", "verify_citations"],
      corrective_rounds: 0,
      strategies_used: ["vector"],
    });
    const byId = Object.fromEntries(steps.map((s) => [s.id, s.state]));
    expect(byId.sql_retrieval).toBe("skipped");
    expect(byId.corrective_retrieval).toBe("skipped");
    expect(byId.verify_citations).toBe("done");
  });

  it("renders one list item per node", () => {
    const { container } = render(<ResearchSteps steps={deriveResearchSteps(null)} />);
    expect(container.querySelectorAll("li")).toHaveLength(RESEARCH_NODES.length);
  });
});
