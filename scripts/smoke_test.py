"""Post-deployment smoke test. Exit code 0 = healthy.

    BASE_URL=http://localhost:8001 python scripts/smoke_test.py
    BASE_URL=https://api.example.com FRONTEND_URL=https://app.example.com python scripts/smoke_test.py

Checks: backend health, readiness (db/redis/vector/graph/llm), demo login (or SMOKE_TOKEN), one complete
research run, graph overview, frontend homepage + /api/health when FRONTEND_URL is set.
"""

from __future__ import annotations

import os
import sys
import time

import httpx

BASE_URL = os.environ.get("BASE_URL", "http://localhost:8001").rstrip("/")
FRONTEND_URL = os.environ.get("FRONTEND_URL", "").rstrip("/")
API = f"{BASE_URL}/api/v1"
TIMEOUT = float(os.environ.get("SMOKE_TIMEOUT", "180"))
QUESTION = (
    "Which customers were impacted by the Payments API last quarter, what incidents occurred, "
    "which teams own those services, and what decisions were taken to prevent recurrence?"
)


def check(name: str, ok: bool, detail: str = "") -> bool:
    print(f"[{'PASS' if ok else 'FAIL'}] {name} {detail}")
    return ok


def main() -> int:
    results: list[bool] = []
    with httpx.Client(timeout=30) as client:
        r = client.get(f"{BASE_URL}/health")
        results.append(check("backend /health", r.status_code == 200, r.text[:120]))
        r = client.get(f"{BASE_URL}/health/ready")
        body = r.json() if r.status_code == 200 else {}
        results.append(
            check(
                "backend /health/ready",
                r.status_code == 200 and body.get("status") in ("ready", "degraded"),
                str(body.get("checks", {}))[:300],
            )
        )
        for dep in ("database", "redis", "vector_store", "graph_store", "llm"):
            results.append(
                check(f"dependency {dep}", body.get("checks", {}).get(dep, {}).get("status") == "ok")
            )

        token = os.environ.get("SMOKE_TOKEN")
        if not token:
            r = client.post(f"{API}/auth/demo-login", json={"role": "analyst"})
            results.append(check("demo login", r.status_code == 200))
            if r.status_code != 200:
                return 1
            token = r.json()["access_token"]
        headers = {"Authorization": f"Bearer {token}"}

        results.append(check("auth /me", client.get(f"{API}/auth/me", headers=headers).status_code == 200))
        r = client.get(f"{API}/graph/overview", headers=headers)
        results.append(check("graph overview", r.status_code == 200 and len(r.json()["nodes"]) > 10))
        r = client.get(f"{API}/documents?page_size=1", headers=headers)
        results.append(check("documents listed", r.status_code == 200 and r.json()["total"] > 0))

        r = client.post(f"{API}/research", headers=headers, json={"question": QUESTION})
        results.append(check("research started", r.status_code == 202))
        if r.status_code != 202:
            return 1
        session_id = r.json()["session_id"]
        deadline = time.time() + TIMEOUT
        status, session = "running", {}
        while time.time() < deadline:
            r = client.get(f"{API}/research/{session_id}", headers=headers)
            if r.status_code == 200:
                session = r.json()
                status = session["status"]
                if status in ("completed", "failed"):
                    break
            time.sleep(2)
        results.append(check("research completed", status == "completed", f"status={status}"))
        results.append(check("answer has citations", bool((session.get("answer") or {}).get("citations"))))
        results.append(
            check(
                "multiple strategies used",
                len(session.get("strategies_used") or []) >= 2,
                str(session.get("strategies_used")),
            )
        )

        if FRONTEND_URL:
            r = client.get(FRONTEND_URL, follow_redirects=True)
            results.append(check("frontend homepage", r.status_code == 200))
            r = client.get(f"{FRONTEND_URL}/api/health")
            results.append(check("frontend /api/health", r.status_code == 200))

    passed = sum(results)
    print(f"\n{passed}/{len(results)} checks passed")
    return 0 if all(results) else 1


if __name__ == "__main__":
    sys.exit(main())
