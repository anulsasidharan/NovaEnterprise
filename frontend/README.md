# NovaEnterprise Intelligence – Frontend

Next.js 15 (App Router) + TypeScript + Tailwind CSS 3.4 dashboard for the
Enterprise Knowledge & Decision Intelligence Platform. Talks to the FastAPI backend
described in `../docs/API_CONTRACT.md`.

## Run

```bash
cp .env.example .env.local        # NEXT_PUBLIC_API_URL=http://localhost:8001
npm install
npm run dev                       # http://localhost:3001
```

Sign in at `/login` (demo mode issues a JWT from the backend; roles admin / analyst / viewer).

## Scripts

| Command             | Purpose                                    |
|---------------------|--------------------------------------------|
| `npm run dev`       | Dev server on port 3001                    |
| `npm run lint`      | ESLint (next/core-web-vitals + typescript) |
| `npm run test`      | Vitest + Testing Library                   |
| `npm run build`     | Production build (`output: standalone`)    |
| `npm run typecheck` | `tsc --noEmit`                             |

## Structure

```text
app/
├── layout.tsx                 root layout (Inter font, metadata)
├── login/page.tsx             demo login
├── api/health/route.ts        container health probe
└── (dashboard)/               sidebar + topbar shell (AppShell)
    ├── dashboard/             KPIs, strategy usage, recent sessions, events
    ├── search/                "Ask an enterprise question" + previous sessions
    ├── research/[id]/         inspectable research run (decomposition, SQL, graph paths,
    │                          evidence, verification, cited answer, memory, cost)
    ├── documents/             upload / list / detail drawer (chunks, entities, relations)
    ├── knowledge-graph/       interactive SVG force graph + read-only Cypher
    ├── customers/ incidents/ decisions/   domain browse pages (+ [id] detail)
    ├── agents/                agent cards, LangGraph diagram, strategy usage, runs
    ├── audit/                 audit log
    └── settings/              runtime config, retrieval settings, my memory, approvals
components/
├── ui/                        Card, Badge, Button, Table, EmptyState, Skeleton, StatusPill,
│                              PageHeader, Tabs, Modal/Drawer, Timeline, Field, KeyValue
├── layout/                    AppShell, nav, icons
├── research/                  ResearchSteps, CitedText, GraphPathChain, EvidenceList
└── graph/                     GraphCanvas (force layout), GraphDiagram (LangGraph DAG)
lib/
├── api.ts                     typed fetch client (bearer token, X-Request-ID, 401 → /login)
├── types.ts                   contract types
├── hooks.ts                   useAsync / usePolling / useAction
├── useForceLayout.ts          ~100-line force simulation (no chart library)
└── format.ts                  dates, money, tone mapping, node colours
```

## Teaching points

* **Inspectable, not chain-of-thought** – `/research/[id]` shows decisions, queries, evidence,
  verification and citations. It never renders hidden model reasoning.
* **Polling a background workflow** – the page polls `GET /research/{id}` every 2 s while the
  status is `running`; `deriveResearchSteps` turns state into a stepper and is unit-tested.
* **Graph RAG made visible** – `GraphPathChain` renders Neo4j paths as
  `(Customer) —USES→ (Service) ←AFFECTED— (Incident)`; clicking a node opens it in the
  knowledge graph (`?focus=<id>`), which expands neighbours on demand.
* **Security** – only the anon key and API URL are public; the service-role key never reaches
  the browser. Cypher is read-only and validated server-side.

## Docker

```bash
docker build --build-arg NEXT_PUBLIC_API_URL=https://api.example.com -t novaenterprise-frontend .
docker run -p 3001:3001 novaenterprise-frontend
```
