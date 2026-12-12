# Phase 13 — Interview Q&A: Frontend Research Console

> All possible interview questions about Phase 13 (Frontend Research Console).

---

## Conceptual / Design Questions

**Q1: Why Next.js 15 App Router instead of a plain React app (Create React App / Vite)?**

A: Three reasons:
1. **File-based routing:** Each URL maps directly to a file in `src/app/`. `/search` = `src/app/search/page.tsx`. No separate router configuration.
2. **Built-in rewrite proxy:** `next.config.ts` can proxy `/api/*` to the backend without any extra middleware or CORS configuration. This is impossible in a plain Vite app without adding a custom dev server.
3. **React Server Components:** While Phase 13 uses `"use client"` throughout (for interactivity), the App Router is the foundation for adding server-side rendering or static generation in production.

---

**Q2: What is the rewrite proxy in `next.config.ts` and why is it used?**

A: The rewrite proxy forwards any request matching `/api/:path*` from the browser (port 3001) to the FastAPI backend (port 8001). The browser never knows about port 8001.

**Why not just call `http://localhost:8001` directly from the browser?**
Browsers enforce the **Same-Origin Policy** — JavaScript can only make requests to the same origin (host + port) as the page, unless the server explicitly allows cross-origin requests (CORS headers). Using the proxy avoids this entirely: the browser talks to `:3001` only. The proxy (a Node.js server-side process) talks to `:8001` from outside the browser's origin restrictions.

This also means the backend CORS configuration does not need to know about the frontend URL, which simplifies deployment.

---

**Q3: Why are JWT tokens stored in `localStorage` instead of `httpOnly` cookies?**

A: `localStorage` is used for the demo because:
- Simple to implement (`localStorage.setItem("nova_token", token)`)
- No server-side session management needed
- Works immediately in the demo without cookie domain configuration

**The production trade-off:** `localStorage` is accessible to JavaScript — a successful XSS attack on the page could steal the token. `httpOnly` cookies are immune to XSS (they cannot be read by JavaScript). For a production deployment, the token should be stored in an `httpOnly`, `SameSite=strict` cookie set by the backend. This is noted in the code and in the architecture as a known limitation of the demo implementation.

---

**Q4: What is "role-aware UI" and how is it implemented?**

A: Role-aware UI means the interface adapts based on the logged-in user's role. In Phase 13:
- **Analysts and admins** see the Upload Document section and "Request Delete" buttons in the Documents page.
- **Viewers** see neither.

**Implementation:** The role is stored in `localStorage` as `nova_role`. The `getRole()` function reads it. Components check the role before rendering restricted elements:
```typescript
{(role === "analyst" || role === "admin") && (
  <div> {/* Upload section */} </div>
)}
```
This is UI-level gating only — the backend enforces the same restrictions at the API level (a viewer calling `POST /documents/upload` gets a 403). The UI gating removes confusion; the backend gating ensures security.

---

**Q5: How does the 2-second polling loop work and why isn't WebSockets used?**

A: The polling loop uses `setInterval`:
```typescript
intervalRef.current = setInterval(poll, 2000);
```
Every 2 seconds, `poll()` calls `GET /research/{id}`. When the status is `completed` or `failed`, `clearInterval` stops the loop.

**Why not WebSockets?**
1. **Complexity:** WebSockets require a persistent connection, server-side push logic, and reconnection handling. For a demo application, this is unnecessary complexity.
2. **Scale:** Research sessions take 5–30 seconds. 2-second polling means at most 15 HTTP requests per session — negligible at this scale.
3. **Fit:** The 202-and-poll pattern was designed into the backend API contract (Phase 4) specifically to work with simple polling. Switching to WebSockets would require changing the backend as well.

For a high-scale production system with hundreds of concurrent users, Server-Sent Events (SSE) would be a better fit — single HTTP connection, server pushes updates, no long-polling overhead.

---

**Q6: What problem does the typed API client (`src/lib/api.ts`) solve?**

A: Without a centralised client, every page would have its own fetch logic:
- Inconsistent error handling
- No shared type definitions (what fields does a `ResearchSession` have?)
- If the backend changes a field name, every page needs updating separately

The API client solves this by:
1. **Single source of truth:** All backend calls are in one file
2. **TypeScript interfaces:** `ResearchSession`, `Document`, etc. are defined once and shared
3. **Contract enforcement:** If the backend renames a field, the TypeScript compiler shows a type error in every component that uses it — immediately, at build time

---

**Q7: What is the `"use client"` directive and why is it needed?**

A: Next.js 15 App Router defaults to **React Server Components** — code that runs on the server only, with no access to browser APIs (`useState`, `useEffect`, `localStorage`, event handlers).

`"use client"` marks a component as a **Client Component** — code that runs in the browser and can use all React hooks and browser APIs.

All the interactive pages in Phase 13 use `"use client"` because they need:
- `useState` for form input and state management
- `useEffect` for data fetching and polling
- `localStorage` for token storage
- Event handlers for button clicks and form submissions

---

**Q8: How does the research detail page stop polling when research is complete?**

A: The page stores the interval ID in a React `ref` (not state, to avoid re-renders):
```typescript
const intervalRef = useRef<ReturnType<typeof setInterval> | null>(null);
```
When `poll()` sees `status !== "pending" && status !== "running"`, it calls `clearInterval(intervalRef.current)`.
The `useEffect` cleanup function also calls `clearInterval` when the component unmounts (e.g., user navigates away), preventing the "update on unmounted component" React warning and wasted network calls.

---

**Q9: Why use `use(params)` in the research detail page instead of `useParams()`?**

A: In Next.js 15 App Router, dynamic route params (`[id]`) are passed as a **Promise** to the page component. `use(params)` is React 19's way to unwrap a Promise synchronously inside a component (without `await` and without `useEffect`). The older `useParams()` hook is from the Pages Router and doesn't work in App Router page components.

---

**Q10: How is CORS avoided in this architecture?**

A: CORS is a browser security mechanism that blocks cross-origin requests. In this architecture:
- The browser talks to Next.js at `localhost:3001` only
- Next.js's rewrite proxy (a Node.js server process) forwards requests to `localhost:8001`
- Since the proxy is not a browser, it is not subject to CORS restrictions

The backend (`localhost:8001`) only ever receives requests from the Node.js proxy server, which appears as a server-to-server call. No CORS headers are needed.

---

**Q11: What is Tailwind CSS and why was it chosen over writing custom CSS?**

A: Tailwind is a **utility-first CSS framework** — instead of writing class names like `.research-card` with custom CSS, you apply pre-built utility classes directly in the HTML:
```html
<div class="bg-white rounded-xl shadow p-6 mb-6">
```
Each class applies one specific CSS property: `bg-white` → `background-color: white`, `rounded-xl` → `border-radius: 12px`, etc.

**Why chosen:**
1. **Speed:** No context switching between CSS files and HTML files
2. **Consistency:** Every spacing, color and radius value comes from a shared design system defined in `tailwind.config.ts`
3. **No unused CSS:** Tailwind only includes classes actually used in the HTML (via the `content` config)
4. **Industry standard:** Tailwind is used by Linear, GitHub, and many others; interviewers recognise it

---

**Q12: How does the Documents page handle file upload without a full page refresh?**

A: The upload uses the browser's `FormData` API with a standard `fetch()` call:
```typescript
const form = new FormData();
form.append("file", file);
const r = await fetch("/api/v1/documents/upload", {
  method: "POST",
  headers: { Authorization: `Bearer ${token}` },
  body: form,
});
```
React state manages the `uploading` flag (shows "Uploading…" during the request) and the `message` state (shows success or error after). `fetchDocs()` is called after a successful upload to refresh the document table — no page reload needed.

---

**Q13: Why does the Knowledge Graph page import `getToken` from `auth.ts` while other pages do too — but the original code had an import conflict with `api.ts`?**

A: `getToken` is a client-side auth helper that reads from localStorage. It belongs in `auth.ts`, not in `api.ts` (which only defines typed HTTP calls). The original directive had a redundant import of `getToken` from `api.ts` (where it doesn't exist). The correct implementation imports all token/role helpers from `src/lib/auth.ts` only, keeping the two files clearly separated:
- `api.ts` = HTTP calls, TypeScript interfaces
- `auth.ts` = localStorage helpers, login/logout utilities

---

**Q14: What happens if the user opens the research detail page without being logged in?**

A: The `useEffect` in `research/[id]/page.tsx` runs on mount:
```typescript
const token = getToken();
if (!token) {
  window.location.href = "/login";
  return;
}
```
This is a client-side redirect — the user immediately bounces to `/login`. This is acceptable for a demo. A production implementation would add Next.js **middleware** (`middleware.ts`) that runs server-side before the page renders, preventing even a flash of the protected page.

---

**Q15: How does the frontend know which workflow steps completed and how long each took?**

A: After research completes, the detail page fetches `GET /research/{id}/events`. The backend returns a list of `WorkflowEvent` objects — one per LangGraph node — each with:
- `node_name` (e.g., `analyze_query`)
- `started_at` / `completed_at` timestamps
- `duration_ms` (pre-computed by the backend)
- `error` (if the node failed with graceful degradation)

The page renders these as a stack of rows, colour-coded red for errors. This is the "observability" layer made visible — analysts can see exactly which step took longest or failed, without needing to open server logs.

---

## Technical Deep-Dive Questions

**Q16: What is the difference between `useRef` and `useState` for the polling interval, and why does `useRef` win here?**

A: Both can hold a value across renders. The difference:
- `useState`: triggers a re-render when updated
- `useRef`: holds a mutable value that persists across renders **without** triggering a re-render

The polling interval ID only needs to be stored so it can be cleared later — it never needs to cause a UI update. Using `useState` for the interval ID would cause an unnecessary re-render every time `setInterval` runs. Using `useRef` avoids this entirely.

---

**Q17: What TypeScript features make the API client safer than plain JavaScript?**

A: Three key features:
1. **Interfaces:** `ResearchSession`, `WorkflowEvent`, etc. define exact shapes. TypeScript errors if a component tries to access a field that doesn't exist.
2. **Union types:** `status: "pending" | "running" | "completed" | "failed"` — TypeScript prevents any other string being assigned.
3. **Return type annotations:** `async function getResearchSession(...): Promise<ResearchSession>` — TypeScript verifies the function actually returns that type, and consumers get full type information from the return.

---

**Q18: How would you add server-side rendering (SSR) to the research list page for better SEO?**

A: Remove `"use client"` and convert the data fetch to `async` server component:
```typescript
// Server Component — no "use client"
export default async function SearchPage() {
  const token = cookies().get("nova_token")?.value;
  const sessions = token ? await listSessions(token) : [];
  return <SessionList sessions={sessions} />;
}
```
The `SessionList` sub-component would be a Client Component for interactivity (the question input). This is the "Islands Architecture" pattern — most of the page is server-rendered HTML, only the interactive parts are client JS. The rewrite proxy would still work; the difference is the fetch happens on the server (Node.js), not in the browser.
