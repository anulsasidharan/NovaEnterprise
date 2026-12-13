import { simulateForces } from "@/lib/useForceLayout";

describe("simulateForces", () => {
  const nodes = [{ id: "a" }, { id: "b" }, { id: "c" }, { id: "d" }];
  const edges = [
    { source: "a", target: "b" },
    { source: "b", target: "c" },
  ];

  it("returns a position inside the canvas for every node", () => {
    const pos = simulateForces(nodes, edges, { width: 600, height: 400 });
    expect(pos.size).toBe(4);
    pos.forEach((p) => {
      expect(p.x).toBeGreaterThanOrEqual(0);
      expect(p.x).toBeLessThanOrEqual(600);
      expect(p.y).toBeGreaterThanOrEqual(0);
      expect(p.y).toBeLessThanOrEqual(400);
      expect(Number.isFinite(p.x) && Number.isFinite(p.y)).toBe(true);
    });
  });

  it("keeps linked nodes closer than unlinked ones", () => {
    const pos = simulateForces(nodes, edges, { width: 800, height: 600 });
    const d = (x: string, y: string) => Math.hypot(pos.get(x)!.x - pos.get(y)!.x, pos.get(x)!.y - pos.get(y)!.y);
    expect(d("a", "b")).toBeLessThan(d("a", "d"));
  });

  it("respects pinned positions", () => {
    const pinned = new Map([["a", { x: 100, y: 100 }]]);
    const pos = simulateForces(nodes, edges, { width: 800, height: 600 }, undefined, pinned);
    expect(pos.get("a")).toEqual({ x: 100, y: 100 });
  });
});
