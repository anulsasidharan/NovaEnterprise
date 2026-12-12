# Phase 12 — Document Management and Approval Gate: Plain-English Explanation

> **Audience:** Interview boards and recruiters with no technical background.
> **Goal:** Explain what was built in Phase 12 and *why* it matters.

---

## Where We Left Off

After Phase 11, the platform could answer research questions by pulling information from documents, databases, and a knowledge graph. But there was no way to:
- **Add new documents** to the system
- **Remove documents** that are outdated or incorrect
- **Control who can do what** with the document library

Phase 12 adds the entire document management layer — the front door and the security gate for the document library.

---

## The Big Idea: A Document Library with a Two-Key Lock

Imagine a university library:
- **Anyone** can browse the shelves (viewer role)
- **Librarians** (analysts) can add new books and request that old ones be removed
- **Head librarians** (admins) are the only ones who can actually *authorise* a book removal

The system works this way on purpose. If a single librarian could quietly remove books without oversight, important records could disappear by mistake or be tampered with. The two-key lock means nothing gets destroyed without at least two people agreeing.

This is CLAUDE.md invariant 10: **No autonomous destructive actions.** Every delete goes through an approval gate.

---

## The Three Things Phase 12 Builds

### 1. The Upload Door (P12-1)

An analyst can upload a document through a web form. Before the file is accepted, two security checks run automatically:

**Check 1 — What type of file is this?**
Only these formats are allowed: `.md` (Markdown), `.txt` (plain text), `.pdf` (PDF). An `.exe`, `.zip`, `.docx`, or any other format is refused at the door with an error message.

**Check 2 — How big is this file?**
Nothing larger than 5 MB can enter. This prevents someone from accidentally (or deliberately) flooding the system with gigantic files.

**Simple analogy:** A nightclub bouncer who checks both your ID type and whether you're on the VIP list before letting you in. Extensions and size are the two checks.

If both checks pass, the document is stored and indexed — ready to be searched in future research questions.

---

### 2. The Approval Gate (P12-2 and P12-3)

This is the most important piece. Here is exactly what happens when someone wants to delete a document:

```
Step 1: Analyst requests deletion
        → System records this as a "pending" approval request
        → Returns 202 Accepted (meaning: "I got your request, I'll handle it later")

Step 2: Admin reviews the pending request
        → Option A: Admin approves → document is deleted
        → Option B: Admin rejects → document stays; nothing happens
```

The document is never deleted in Step 1. It enters a waiting room. Only when an admin explicitly approves the request does the deletion happen.

**Why 202 instead of 200?** HTTP status 200 means "done". HTTP status 202 means "acknowledged, but not yet done". The distinction is intentional — the deletion hasn't happened yet, so returning 200 would be a lie.

**Why not let analysts delete directly?** Because documents feed the entire research system. If an analyst accidentally deletes a postmortem document, the system can no longer answer questions about that incident. The approval gate is the safety net.

---

## The Three Roles and What They Can Do

| Action | Viewer | Analyst | Admin |
|--------|--------|---------|-------|
| Browse document list | ✅ | ✅ | ✅ |
| Check approval status | ✅ | ✅ | ✅ |
| Upload a document | ❌ | ✅ | ✅ |
| Request document deletion | ❌ | ✅ | ✅ |
| Approve/reject deletion | ❌ | ❌ | ✅ |

A viewer who tries to upload gets a 403 Forbidden response. An analyst who tries to approve a deletion also gets 403. These access controls are enforced by the security layer built in Phase 3 — no special logic is needed in the document routes.

---

## The Complete Request Flow (Simple Visualisation)

**Uploading a document:**
```
Analyst → POST /documents/upload → Check extension → Check size → Store → 201 Created
                                       ↓                  ↓
                                    .exe? → 422       > 5 MB? → 413
```

**Requesting deletion:**
```
Analyst → DELETE /documents/{id} → Create pending approval → 202 Accepted
```

**Admin approves:**
```
Admin → POST /documents/requests/{id}/approve → Execute delete → 200 OK
```

**Admin rejects:**
```
Admin → POST /documents/requests/{id}/reject → Mark rejected (no delete) → 200 OK
```

---

## What the Tests Check

Phase 12 added 12 automated tests in `tests/api/test_documents.py`:
1. Upload a valid `.md` file — succeeds with 201
2. Upload a `.exe` file — rejected with 422
3. Upload a file over 5 MB — rejected with 413
4. Viewer tries to upload — rejected with 403
5. Viewer can list documents — succeeds with 200
6. Analyst requests delete — returns 202 with pending status
7. Admin approves a delete request — succeeds, document removed
8. Admin rejects a delete request — succeeds, document preserved
9. Viewer tries to delete — rejected with 403
10. Approval service unit test — create and decide in isolation
11. Approval service pending list — only pending requests listed
12. Delete non-existent document — 404 error

**All 12 tests run offline** — no network, no cloud storage, no API keys.

---

## Why This Matters for the Business

| Scenario | Without Phase 12 | With Phase 12 |
|---------|------------------|---------------|
| Analyst uploads competitor report | No way to add new documents | 201 Created — immediately searchable |
| Junior analyst accidentally deletes postmortem | Permanent data loss | Approval gate catches it — admin can reject |
| Attacker uploads malicious script | No defence | .exe refused at the door (422) |
| Someone uploads 500 MB file | Server overwhelmed | 413 — rejected before storage |

---

## The One-Sentence Summary

> Phase 12 gives analysts the ability to upload documents (with strict file-type and size checks) and request deletions — but deletions go into an approval waiting room where only an admin's explicit sign-off causes the document to actually be removed.

**Status:** Completed ✅
