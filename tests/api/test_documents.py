"""Tests for Phase 12 — document management and approval gate."""
import io


def test_upload_document_success(client, analyst_token):
    content = b"# Test Document\n\nThis is test content."
    resp = client.post(
        "/api/v1/documents/upload",
        files={"file": ("test.md", io.BytesIO(content), "text/markdown")},
        headers={"Authorization": f"Bearer {analyst_token}"},
    )
    assert resp.status_code == 201
    data = resp.json()
    assert data["status"] == "indexed"
    assert data["filename"] == "test.md"
    assert data["size_bytes"] == len(content)


def test_upload_document_bad_extension(client, analyst_token):
    resp = client.post(
        "/api/v1/documents/upload",
        files={"file": ("test.exe", io.BytesIO(b"bad"), "application/octet-stream")},
        headers={"Authorization": f"Bearer {analyst_token}"},
    )
    assert resp.status_code == 422


def test_upload_document_too_large(client, analyst_token):
    big_content = b"x" * (6 * 1024 * 1024)  # 6 MB > 5 MB limit
    resp = client.post(
        "/api/v1/documents/upload",
        files={"file": ("big.md", io.BytesIO(big_content), "text/markdown")},
        headers={"Authorization": f"Bearer {analyst_token}"},
    )
    assert resp.status_code == 413


def test_upload_requires_analyst_role(client, viewer_token):
    resp = client.post(
        "/api/v1/documents/upload",
        files={"file": ("test.md", io.BytesIO(b"content"), "text/markdown")},
        headers={"Authorization": f"Bearer {viewer_token}"},
    )
    assert resp.status_code == 403


def test_list_documents(client, viewer_token, analyst_token):
    client.post(
        "/api/v1/documents/upload",
        files={"file": ("listtest.txt", io.BytesIO(b"hello"), "text/plain")},
        headers={"Authorization": f"Bearer {analyst_token}"},
    )
    resp = client.get(
        "/api/v1/documents",
        headers={"Authorization": f"Bearer {viewer_token}"},
    )
    assert resp.status_code == 200
    data = resp.json()
    assert "items" in data
    assert "total" in data
    assert data["total"] >= 1


def test_delete_document_requires_approval(client, analyst_token):
    upload_resp = client.post(
        "/api/v1/documents/upload",
        files={"file": ("todelete.md", io.BytesIO(b"# Delete me"), "text/markdown")},
        headers={"Authorization": f"Bearer {analyst_token}"},
    )
    doc_id = upload_resp.json()["document_id"]

    del_resp = client.delete(
        f"/api/v1/documents/{doc_id}",
        headers={"Authorization": f"Bearer {analyst_token}"},
    )
    assert del_resp.status_code == 202
    data = del_resp.json()
    assert data["status"] == "pending"
    assert "request_id" in data


def test_admin_can_approve_delete(client, analyst_token, admin_token):
    upload_resp = client.post(
        "/api/v1/documents/upload",
        files={"file": ("approve_me.md", io.BytesIO(b"# Approve"), "text/markdown")},
        headers={"Authorization": f"Bearer {analyst_token}"},
    )
    doc_id = upload_resp.json()["document_id"]

    del_resp = client.delete(
        f"/api/v1/documents/{doc_id}",
        headers={"Authorization": f"Bearer {analyst_token}"},
    )
    request_id = del_resp.json()["request_id"]

    approve_resp = client.post(
        f"/api/v1/documents/requests/{request_id}/approve",
        headers={"Authorization": f"Bearer {admin_token}"},
    )
    assert approve_resp.status_code == 200
    assert approve_resp.json()["status"] == "approved"


def test_admin_can_reject_delete(client, analyst_token, admin_token):
    upload_resp = client.post(
        "/api/v1/documents/upload",
        files={"file": ("reject_me.txt", io.BytesIO(b"keep me"), "text/plain")},
        headers={"Authorization": f"Bearer {analyst_token}"},
    )
    doc_id = upload_resp.json()["document_id"]

    del_resp = client.delete(
        f"/api/v1/documents/{doc_id}",
        headers={"Authorization": f"Bearer {analyst_token}"},
    )
    request_id = del_resp.json()["request_id"]

    reject_resp = client.post(
        f"/api/v1/documents/requests/{request_id}/reject",
        headers={"Authorization": f"Bearer {admin_token}"},
    )
    assert reject_resp.status_code == 200
    assert reject_resp.json()["status"] == "rejected"

    list_resp = client.get(
        "/api/v1/documents",
        headers={"Authorization": f"Bearer {admin_token}"},
    )
    ids = [d["id"] for d in list_resp.json()["items"]]
    assert doc_id in ids


def test_viewer_cannot_delete(client, viewer_token):
    resp = client.delete(
        "/api/v1/documents/fake-doc-id",
        headers={"Authorization": f"Bearer {viewer_token}"},
    )
    assert resp.status_code == 403


def test_approval_service_create_and_decide():
    from backend.app.services.approval_service import ApprovalAction, ApprovalService

    svc = ApprovalService()
    rid = svc.create_request(
        action=ApprovalAction.delete_document,
        resource_id="doc-123",
        requested_by="user-1",
    )
    assert rid
    result = svc.decide(rid, decision="approved", decided_by="admin-1")
    assert result is not None
    assert result["status"] == "approved"
    assert result["decided_by"] == "admin-1"


def test_approval_service_list_pending():
    from backend.app.services.approval_service import ApprovalAction, ApprovalService

    svc = ApprovalService()
    r1 = svc.create_request(ApprovalAction.delete_document, "doc-a", "u1")
    r2 = svc.create_request(ApprovalAction.delete_document, "doc-b", "u2")
    assert len(svc.list_pending()) == 2
    svc.decide(r1, "approved", "admin")
    assert len(svc.list_pending()) == 1


def test_delete_nonexistent_document_returns_404(client, analyst_token):
    resp = client.delete(
        "/api/v1/documents/does-not-exist",
        headers={"Authorization": f"Bearer {analyst_token}"},
    )
    assert resp.status_code == 404
