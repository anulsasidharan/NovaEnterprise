# Frontend → Backend assumptions (Project 2)

The frontend is finished. The backend MUST satisfy these in addition to `API_CONTRACT.md`.

1. LangGraph node ids (also used in `completed_nodes` / `current_node` and `GET /agents` graph):
   `analyze_query, assess_complexity, decompose, route_retrieval, vector_retrieval, sql_retrieval, graph_retrieval,
   collect_evidence, check_missing_evidence, corrective_retrieval, verify_evidence, synthesize_answer, verify_citations`.
   Nodes absent from `completed_nodes` on a terminal session are rendered as "skipped" (e.g. corrective_retrieval).
2. Citation markers inside `answer.text` are `[n]` (1-based) and resolve to `answer.citations[n-1]`
   (fallback: `citation.label == "n"`). So `Citation.label` should be `"1"`, `"2"`, …
3. Graph node display name = `properties.name | title | incident_number | decision_number`, else the id.
   Node ids are used verbatim in `GET /graph/node/{id}` (URL-encoded) and `?focus=<id>`.
4. `POST /approvals/{id}/approve|reject` returns the `ApprovalRequest` itself.
5. `DELETE /documents/{id}` without `confirm=true` → HTTP 202 with `{approval_request_id}`; with confirm as admin → 204.
6. `GET /research?page=&page_size=` → `{items, total, page, page_size}`.
7. CORS allow `http://localhost:3001`; `Access-Control-Expose-Headers: X-Request-ID`.
8. `POST /documents/upload` is multipart (`file`, `doc_type`).
