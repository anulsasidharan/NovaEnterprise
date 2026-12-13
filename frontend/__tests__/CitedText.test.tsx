import { fireEvent, render, screen } from "@testing-library/react";
import { CitedText, splitCitations } from "@/components/research/CitedText";
import type { Citation } from "@/lib/types";

const citations: Citation[] = [
  { id: "c1", evidence_id: "ev-1", label: "1", source_type: "document", title: "Retention policy", locator: "doc:retention#chunk2" },
  { id: "c2", evidence_id: "ev-2", label: "2", source_type: "graph", title: "Incident INC-2031", locator: "graph:Incident(INC-2031)" },
];

describe("splitCitations", () => {
  it("splits text into plain and citation segments", () => {
    const segs = splitCitations("Payments API had two incidents [1]. The Platform team owns it [2, 1].");
    expect(segs.filter((s) => s.type === "cite").map((s) => (s.type === "cite" ? s.index : -1))).toEqual([1, 2, 1]);
    expect(segs[0]).toEqual({ type: "text", value: "Payments API had two incidents " });
  });

  it("returns a single text segment when there are no markers", () => {
    expect(splitCitations("no citations here")).toEqual([{ type: "text", value: "no citations here" }]);
  });
});

describe("CitedText", () => {
  it("renders clickable markers that resolve to citations", () => {
    const onCite = vi.fn();
    render(<CitedText text="Fact one [1]. Fact two [2]. Unknown [9]." citations={citations} onCite={onCite} />);
    fireEvent.click(screen.getByTitle("Retention policy · doc:retention#chunk2"));
    expect(onCite).toHaveBeenCalledWith(citations[0], 1);
    expect(screen.getByTitle("Citation not found")).toBeInTheDocument();
  });
});
