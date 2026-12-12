# Phase 12 — Interview Q&A: Document Management and Approval Gate

> All possible interview questions about Phase 12 (Document Management and Approval Gate).

---

## Conceptual / Design Questions

**Q1: Why does document deletion require an approval gate instead of allowing direct deletion?**

A: CLAUDE.md invariant 10 states: *"The only mutations are document management. Destructive actions (document delete) go through the approval gate."* The design reason is that documents feed the entire research workflow. Deleting a postmortem or ADR document removes evidence that existing and future research sessions might need. An approval gate ensures at least two people (the requester and the approver) have considered the action before it executes. It is intentional separation of "requesting intent" from "authorising execution".

---

**Q2: What is the difference between HTTP 200 and 202, and why does the delete endpoint return 202?**

A: HTTP 200 (OK) means the request was processed and the action is complete. HTTP 202 (Accepted) means the server received the request and acknowledged it, but the action has not yet completed. The delete endpoint returns 202 because at the moment the response is sent, the document has *not* been deleted — it is in a pending approval state. Returning 200 would falsely imply the deletion happened. 202 sets the correct expectation: "I got your request; a human must still act."

---

**Q3: Why can't a viewer upload or delete documents?**

A: The RBAC (role-based access control) system built in Phase 3 enforces role boundaries at the route level. The `require_role("analyst", "admin")` guard on the upload and delete routes will return 403 Forbidden before the route handler runs if the caller's JWT contains a "viewer" role. The separation exists because viewers are read-only participants — they can consume research answers but cannot change the knowledge base the system searches.

---

**Q4: What happens if an admin is unavailable and no one can approve a delete request?**

A: The document stays in the system indefinitely in a "pending" state. This is a deliberate trade-off: availability of the approval path is sacrificed in favour of data integrity. The alternative (auto-approving after a timeout) would defeat the purpose of the gate. In a production system, you would add:
- An SLA alert: "pending approval requests older than 24 hours"
- Multiple admins so no single person is a bottleneck
- An "escalate" path that notifies a secondary approver

---

**Q5: Why validate by file extension rather than by MIME type or by actually parsing the file?**

A: Three reasons:
1. **MIME types can be spoofed** — a client can send `Content-Type: text/markdown` for any file.
2. **Parsing is expensive** — running a full PDF or Markdown parser on upload adds latency.
3. **Sufficient for the threat model** — the system ingests documents into an internal index; it does not execute them. Extension checking combined with size limiting covers the main risks (accidental wrong file, oversized upload).

For higher-assurance environments, you would add magic-byte sniffing (e.g., using Python `python-magic`) as a second layer.

---

**Q6: Why is the `ApprovalService` a plain Python singleton rather than a FastAPI `Depends()` dependency?**

A: Two reasons:
1. **Testability** — unit tests can instantiate `ApprovalService()` directly without spinning up a FastAPI app or any HTTP infrastructure. The 10 unit tests in `test_documents.py` for the approval service itself use this.
2. **Simplicity** — there is only one approval service instance needed per process. `@lru_cache(maxsize=1)` is the simplest correct singleton pattern in Python. Using `Depends()` would work but adds indirection without benefit for a singleton.

Production note: when `ApprovalService` is backed by a database, it becomes stateless (the state is in the DB), and `@lru_cache` is still correct because the DB connection pool handles concurrency.

---

**Q7: How would you scale the approval service to production?**

A: Three changes:
1. **Replace `_requests: dict` with an SQLAlchemy model** (`approval_requests` table in PostgreSQL) so state survives process restarts and is visible across multiple API replicas.
2. **Add an audit log** — every state transition (pending → approved/rejected) writes an immutable audit row with the actor's user_id, timestamp, and IP address.
3. **Add background notification** — when a new pending request is created, trigger an async task (Celery/SQS) to notify admins via email or Slack that a document deletion is awaiting their approval.

---

## Technical Questions

**Q8: What does the `_ALLOWED_EXTENSIONS` set contain and how is it checked?**

A: It contains `{".md", ".txt", ".pdf"}`. The check extracts the last token after the final `.` in the filename, lowercases it, and prepends a dot. `"document.PDF"` → `".pdf"` → passes. This is handled by `_get_ext()` in `documents.py`. If the file has no extension the result is an empty string, which is not in the allowed set → 422.

---

**Q9: How is the 5 MB file size limit enforced?**

A: The route handler calls `await file.read()` to load the entire file into memory, then checks `len(content) > max_bytes`. The limit comes from `settings.max_upload_mb * 1024 * 1024`. This approach is simple and works for small files. In production, you would use `UploadFile`'s streaming interface to avoid loading the whole file into memory before rejecting it — stream the bytes through a counter and abort early once the counter exceeds the limit.

---

**Q10: What is the `@lru_cache(maxsize=1)` pattern and why `maxsize=1`?**

A: `@lru_cache` from Python's `functools` memoises function results. `get_approval_service()` takes no arguments, so it only ever has one result. `maxsize=1` caches that one result and never evicts it. The first call constructs `ApprovalService()` and returns it; every subsequent call returns the same instance. This is a lightweight singleton pattern that requires no global variable and is thread-safe in CPython due to the GIL.

---

**Q11: What HTTP route pattern is used for approve/reject and why?**

A: `POST /api/v1/documents/requests/{request_id}/approve` and `.../reject`. These are sub-resource actions using POST rather than PATCH. PATCH would be more REST-pure (changing a resource's state), but POST on a named action URL (`/approve`, `/reject`) is clearer about intent and avoids the question "what JSON body do I send?" — the action is fully described in the URL. This is a common pragmatic choice for state-machine transitions.

---

**Q12: What would happen if two admins simultaneously approved and rejected the same request?**

A: In the current in-memory implementation, the `decide()` method checks `if req["status"] != "pending"` before changing state and returns the existing decision if the request is already decided. So the second call is a no-op — it returns the existing state without overwriting. In a SQL-backed production implementation, you would use an `UPDATE ... WHERE status = 'pending'` conditional update and check the affected rows count to detect and handle the race condition properly.

---

**Q13: How does the approval service know which document to delete after an approval?**

A: The `resource_id` stored in the approval request is the document's ID. When `approve_document_request()` runs, it calls `svc.decide()` which returns the full request dict. The route handler reads `result["resource_id"]` and uses it to pop the document from `_documents`. The `payload` field can optionally store additional metadata (like the filename for display purposes), but `resource_id` is the key used to execute the action.

---

**Q14: Why is `python-multipart` listed as a dependency?**

A: FastAPI uses Starlette under the hood. File uploads (`UploadFile`) require `multipart/form-data` parsing, which Starlette delegates to the `python-multipart` library. Without it, any route that uses `File(...)` raises an import error at runtime. It was added to `requirements.txt` in Phase 3 (middleware setup) in anticipation of Phase 12.

---

**Q15: Can a viewer check whether a document is pending deletion?**

A: Yes. `GET /api/v1/documents/{doc_id}/approval-status` is available to all roles including viewer. It returns counts of pending, approved, and rejected requests for that document. This is intentional — viewers need to know if a document they are relying on is about to be removed, so they can raise concerns before the admin approves.

---

**Q16: How would you add an audit trail for all document upload and delete events?**

A: The `AuditMiddleware` (Phase 3) already logs every mutating request (POST, DELETE, etc.) to a structured log. For a richer trail, you would:
1. Write a row to an `audit_events` table on every upload and on every approval state change.
2. Include: actor user_id, action, resource_id, timestamp, IP address, outcome.
3. Make the audit table append-only (no UPDATE or DELETE on audit rows) using a database trigger or application-level constraint.

---

**Q17: What is the significance of the `status` field in `DocumentOut` having the value `"indexed"`?**

A: "indexed" means the document has been stored and its content has been ingested into the vector index — it is immediately searchable in research queries. The status field is a lifecycle marker. Future statuses could include "pending_delete" (when a delete request exists but is not yet approved) or "deleted" (a soft-delete marker). Currently only "indexed" is used because the in-memory store doesn't persist deleted states.

---

## Scenario Questions

**Q18: An analyst uploads the wrong version of a contract (e.g., v1 instead of v2). Walk through the full corrective process.**

A:
1. Analyst realises the mistake.
2. Analyst sends `DELETE /api/v1/documents/{wrong_doc_id}` → receives 202 with `request_id`.
3. Analyst sends a message to an admin: "Please approve deletion of request {request_id}."
4. Admin reviews the approval request via `GET /api/v1/documents/{doc_id}/approval-status`.
5. Admin approves via `POST /api/v1/documents/requests/{request_id}/approve` → document removed.
6. Analyst uploads v2 via `POST /api/v1/documents/upload` → 201 Created.
7. Research sessions going forward use the corrected v2.

---

**Q19: A malicious user gets hold of an analyst's JWT and tries to delete all documents. What stops them?**

A: Three layers:
1. **Role check** — if the JWT is for a viewer, all upload and delete attempts are 403.
2. **Rate limit** — the Redis token bucket (Phase 3) limits DELETE requests to `RATE_LIMIT_PER_MINUTE` (default 120). Mass deletion attempts would hit this quickly.
3. **Approval gate** — even if the attacker submits 50 delete requests, they all sit in "pending" state. No document is actually deleted until an admin approves each one.

The weakest link is an attacker who also has access to an admin JWT. That is why audit logging, short JWT expiry, and multi-factor authentication are production requirements outside the scope of this phase.
