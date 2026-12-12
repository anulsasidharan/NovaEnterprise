# Phase 13 — Frontend Research Console: Plain-English Explanation

> **Audience:** Interview boards and recruiters with no technical background.
> **Goal:** Explain what was built in Phase 13 and *why* it matters.

---

## Where We Left Off

After Phase 12, the platform had a fully working backend:
- A powerful research engine that answers complex questions
- A document upload and approval system
- A secure API with role-based access

But there was no website, no screen, no buttons — nothing a human could actually *look at* or *click on*. Phase 13 builds the **face of the product**: the web interface that analysts, viewers, and admins use every day.

---

## The Big Idea: A Shop Window for the Research Engine

Imagine a world-class research engine running in the background — but locked inside a room with no door. Phase 13 builds **the door** (and the reception desk, and the display cases).

The technology chosen is **Next.js 15** — a modern web framework used by some of the largest companies in the world (Netflix, TikTok, OpenAI) to build fast, reliable web applications.

---

## The 5 Sub-Tasks (What Got Built)

### P13-1: The App Shell and Navigation Bar

**What is an "app shell"?** Think of it as the outer frame of a building — the walls, the lobby, the signs that say "Research" and "Documents". Every page in the application lives inside this frame.

**What was built:**
- A navigation bar at the top of every page (like a restaurant menu board that's always visible)
- The overall visual style (colours, fonts, spacing) using **Tailwind CSS** — a tool that makes the website look professional with very little custom code
- Configuration files that tell the web server how to behave
- The connection between the website (running on port 3001) and the backend API (running on port 8001) via a **rewrite proxy** — think of this as a "switchboard operator" that secretly forwards website requests to the right server

---

### P13-2: The Typed API Client

**What problem does this solve?** The website needs to talk to the backend constantly — to start research, check status, list documents, etc. Without a client library, every developer would write these network calls differently, making bugs more likely.

**What was built:** A single file (`src/lib/api.ts`) that acts as a **translator layer** between the browser and the backend. Every possible action — login, start research, check results, upload documents — has its own clearly named function.

**Simple analogy:** Instead of every sales rep making their own way to call the warehouse, the company installs a single phone with labelled speed-dial buttons. Everyone uses the same phone, the same buttons, in the same way. That's the API client.

**TypeScript benefit:** Every piece of data has a defined "shape" (called an interface). If a developer tries to pass the wrong type of data, the computer itself catches the error *before* the code even runs. This is like having a spell-checker that also checks logic.

---

### P13-3: Login Page and Role-Aware Layout

**What is role-aware UI?** Different users of the system have different permissions. An **analyst** can upload documents and start research. A **viewer** can only read results. An **admin** can approve deletions.

The UI adapts to who is logged in:
- Upload buttons are **invisible** to viewers (not just greyed out — completely hidden)
- "Request Delete" buttons only appear for analysts and admins
- The same navigation bar is shown to everyone, but only relevant actions appear

**How login works (simplified):**
1. User clicks "Login as Analyst"
2. The browser asks the backend: "Give me an analyst token"
3. The backend returns a **JWT** (a digitally signed badge, like a hotel key card)
4. The browser stores this badge in **localStorage** (a small storage area in the browser)
5. Every future request automatically includes this badge, so the backend knows who is asking

---

### P13-4: Search Page and Research Session Detail

**The Search Page** is the heart of the application — where analysts type their questions and see their history.

**How the question submission works:**
1. Analyst types: *"Which customers were impacted by the Payments API last quarter?"*
2. Clicks "Start Research"
3. The browser sends the question to the backend
4. The backend immediately says "OK, I've started — here's your session ID" (202 Accepted)
5. The browser redirects to the session detail page

**The Research Detail Page** shows the live progress of research using **polling** — a technique where the browser automatically checks for updates every 2 seconds (like a nurse who checks on a patient every 2 minutes to see if they've improved).

The page shows:
- The question that was asked
- Current status (pending → running → completed)
- How many sub-questions were created
- How many evidence items were found
- Which retrieval strategies were used (SQL, graph, vector)
- The final cited answer
- The list of workflow steps (like a delivery tracking screen)

When research finishes, polling stops automatically — no wasted network calls.

---

### P13-5: Knowledge Graph Browser and Documents Management

**Knowledge Graph Page:** Shows a visual summary of the entities in the system — customers by tier, incidents by severity. This gives analysts a quick "who's who" before diving into detailed research.

**Documents Page:** A management screen for the document library. Analysts can:
- See all uploaded documents and their status (indexed / processing)
- Upload new documents (drag-and-drop style file input)
- Request deletion of documents (which goes through the admin approval gate built in Phase 12)

The upload form enforces the same rules as the backend:
- Only `.md`, `.txt`, and `.pdf` files accepted
- Files shown clearly with size and date

---

## How the Pages Connect (The Journey of a Request)

```
Analyst types question in browser (port 3001)
        │
        ▼
Next.js rewrite proxy (invisible to user)
"You said /api/v1/research — I'll forward that to :8001"
        │
        ▼
FastAPI backend (port 8001)
"Request accepted. Session ID: abc-123. Polling contract: check every 2s."
        │
        ▼
Browser receives session_id, navigates to /research/abc-123
        │
        ▼
Browser polls GET /research/abc-123 every 2 seconds
        │
LangGraph workflow runs in background...
        │
        ▼
Backend sets status = "completed", answer = "..."
        │
        ▼
Browser receives "completed" → stops polling → displays answer
```

---

## What This Means for the Business

| Scenario | Without Phase 13 | With Phase 13 |
|---------|-----------------|---------------|
| Analyst wants to ask a question | Must use curl/Postman (developer tool) | Clicks in a browser |
| Manager wants to check last research | Must query the database directly | Sees a list of sessions with statuses |
| Viewer accidentally tries to upload | No protection | Upload UI doesn't appear at all |
| Research takes 10 seconds | Analyst stares at a blank screen | Live "in progress" animation + automatic update |

---

## The Technology Choices Explained Simply

| Technology | What it is | Why it was chosen |
|-----------|-----------|------------------|
| Next.js 15 | A framework for building websites | Industry standard; App Router gives clean page routing |
| TypeScript | JavaScript with type safety | Catches bugs before they reach users |
| Tailwind CSS | A styling system | Fast to write, consistent look, no custom CSS files needed |
| App Router | Next.js way of organising pages | Each URL = one file, easy to understand and maintain |
| Rewrite proxy | URL forwarding built into Next.js | Avoids CORS errors; keeps the API URL simple for the browser |
| localStorage | In-browser storage | Simple token storage for the demo; sufficient for this scale |
| setInterval | JavaScript timer | Drives the 2-second polling loop for research status |

---

## The Test Strategy

Phase 13 frontend pages are tested by visual inspection (run `npm run dev`, open the browser) and by confirming:
- Login as each role and verify the correct UI elements appear/disappear
- Submit the canonical question and watch all 11 workflow steps appear
- Upload a `.pdf` and confirm the documents table updates
- Try to request a delete as a viewer — the button should not appear

TypeScript type-checking (`npm run type-check`) ensures no type errors across all pages and the API client.

---

## The One-Sentence Summary

> Phase 13 builds the web interface that turns the backend research engine into a usable product: a Next.js 15 application with login, a research search page that polls for live results, a knowledge graph browser, and a document management page — all role-aware, all connected to the FastAPI backend through a typed API client and a rewrite proxy.

**Status:** Completed ✅
