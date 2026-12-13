# 10 – Frontend: The Research UI and the Knowledge Graph

## What are we building?

A Next.js 15 App Router dashboard on port 3001: 18 routes, a hand-written UI kit, a research page that
makes the whole workflow inspectable, and an interactive knowledge graph drawn with plain SVG.

## Why?

This project's value is that you can *see* how the answer was produced. If the UI only showed the final
paragraph, the SQL, the Cypher, the evidence and the verification would all be invisible and students
would have to trust the backend logs.

## Which concept does it teach?

Rendering an asynchronous, multi-step AI process honestly: polling, per-step status, evidence with
provenance, citations that link to their source – and *not* exposing hidden reasoning.

---

## 1. Pages

| Route | What it shows |
|---|---|
| `/login` | demo login, roles admin / analyst / viewer |
| `/dashboard` | KPIs (documents, chunks, graph nodes/edges, sessions, open incidents, avg time), strategy-usage bars, recent sessions, event feed |
| `/search` | the question box, example chips, max sub-questions, strategy toggles; previous sessions |
| `/research/[id]` | **the research UI** – see below |
| `/documents` | list, type filter, upload modal, injection badge, detail drawer (content / chunks / entities), reindex, approval-gated delete |
| `/knowledge-graph` | force-directed SVG graph, label filters, search, node panel, expand, read-only Cypher tab |
| `/customers`, `/incidents`, `/decisions` (+ detail pages) | the enterprise records the graph refers to |
| `/agents` | agent cards, the workflow DAG, run statistics |
| `/audit` | audit log |
| `/settings` | runtime config, retrieval settings, dependency health, "My memory", approvals |

Stack: Next.js 15.5, React 19, TypeScript, Tailwind 3.4, no UI library. `next.config.ts` sets
`output: "standalone"` for a small Docker image; `app/api/health/route.ts` answers the container health
check.

## 2. The research page

`/research/[id]` polls `GET /api/v1/research/{id}` every 2 s while the session is running and renders,
top to bottom:

1. **Question header** – status, complexity, confidence.
2. **Analysis** – intent, entities, time range, whether relationships / aggregation are needed.
3. **Query decomposition** – each sub-question with its strategy badge and status.
4. **Retrieval plan** – which strategy was chosen for which sub-question and why.
5. **Agent execution** – a stepper over the 13 node ids (`components/research/ResearchSteps.tsx`),
   plus an expandable event log from `GET /research/{id}/events`.
6. **SQL queries** – the statement, the table list, a row preview and the duration.
7. **Graph paths** – `Node —REL→ Node` chains (`GraphPathChain.tsx`), clickable through to
   `/knowledge-graph?focus=<id>`.
8. **Vector evidence** and **merged evidence** – title, snippet, score, `source_type` badge.
9. **Evidence verification** – the claims table with supported ✓ / ✗ and the evidence ids.
10. **Answer** – rendered by `CitedText.tsx`, which turns `[n]` markers into links to citation *n*.
11. **Citation check**, **memory used** (four separate boxes), token usage / cost / duration, feedback stars.

What is *not* shown: model reasoning. Only decisions, queries, evidence, timings and errors – the same
rule as `16-observability.md`.

## 3. Citations

The contract (`docs/FRONTEND_ASSUMPTIONS.md` item 2): markers in `answer.text` are `[n]`, 1-based, and
resolve to `answer.citations[n-1]`, whose `label` is the string `"1"`, `"2"`, … The backend builds them
in `agents/specialists/synthesis_agent.py`:

```python
citations.append(
    {
        "id": f"cit-{idx}",
        "evidence_id": ev["id"],
        "label": str(idx),
        "source_type": ev["source_type"],
        "title": ev["title"],
        "locator": (ev.get("metadata") or {}).get("locator") or ev["id"],
    }
)
```

`verify_citations` then checks every marker resolves, so a citation link in the UI can never dangle.

## 4. The knowledge graph page

No graph library. `lib/useForceLayout.ts` is a ~100-line spring simulation: repulsion between all nodes,
attraction along edges, damping, and pinning while dragging. `components/graph/GraphCanvas.tsx` renders
nodes and edges as SVG with:

- colour per label (Customer, Service, Team, Employee, Incident, Decision, Project, Document)
- label filter checkboxes with counts
- node search (`GET /graph/search`)
- click → side panel with properties and neighbours (`GET /graph/node/{id}`) and an **Expand** button that
  adds the neighbours to the canvas
- `?focus=<id>` to arrive from a research result
- a **Cypher (read-only)** tab for analysts and admins calling `POST /graph/query`

Node display name is `properties.name | title | incident_number | decision_number`, else the id
(`docs/FRONTEND_ASSUMPTIONS.md` item 3).

## 5. Shared infrastructure

`lib/api.ts` – bearer token from `localStorage`, `NEXT_PUBLIC_API_URL`, reads `X-Request-ID`, normalises
errors, redirects to `/login` on 401, and surfaces "Backend unreachable at …" as a banner rather than a
crash. `lib/types.ts` mirrors `docs/API_CONTRACT.md`. `lib/hooks.ts` has `useAsync` / `usePolling` /
`useAction`.

## Files to open

- `frontend/app/(dashboard)/research/[id]/page.tsx`
- `frontend/components/research/ResearchSteps.tsx` – `RESEARCH_NODES` (must match `agents/state.py::NODE_ORDER`)
- `frontend/components/research/CitedText.tsx`
- `frontend/components/graph/GraphCanvas.tsx`, `frontend/lib/useForceLayout.ts`
- `frontend/lib/api.ts`, `frontend/lib/types.ts`
- `frontend/__tests__/` – 5 test files

## Command to run

```bash
cd frontend
npm install
npm run dev          # http://localhost:3001
npm run lint && npm run test && npm run build
```

## What students should observe

`npm run test` passes 14 tests across 5 files (StatusPill, api helpers, CitedText/splitCitations,
simulateForces, deriveResearchSteps). `npm run build` produces 18 routes with standalone output.

In the browser: log in as `analyst`, click the example chip on `/search`, and watch the stepper advance
through the node list while the SQL, Cypher and evidence cards fill in **before** the answer appears.
That ordering is the point – evidence first, answer last.

## Modification students can try

Add a "Copy as Markdown" button on `/research/[id]` that serialises the answer with its citations as a
footnote list. Then add an "Open in Neo4j Browser" link next to each Cypher block that copies the query to
the clipboard.

## Common errors

- Adding a graph node id to `RESEARCH_NODES` that the backend never emits → the step sits at "pending" forever.
- Forgetting the backend must expose `X-Request-ID` via `Access-Control-Expose-Headers`; without it the UI cannot show the request id.
- Running the frontend against a backend on a different origin without adding it to `CORS_ORIGINS`.
- `next lint` prints a Next 16 deprecation warning; it still passes.

## Production extension

Replace polling with server-sent events, add Supabase Auth for real sign-in, render the graph with WebGL
(`sigma.js`, `cosmograph`) once it exceeds a few hundred nodes, and add saved searches and shareable
session links.
