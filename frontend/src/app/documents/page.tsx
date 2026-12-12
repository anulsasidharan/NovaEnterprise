"use client";
import { useState, useEffect } from "react";
import { listDocuments, requestDocumentDelete, Document } from "@/lib/api";
import { getToken, getRole } from "@/lib/auth";

export default function DocumentsPage() {
  const [documents, setDocuments] = useState<Document[]>([]);
  const [uploading, setUploading] = useState(false);
  const [message, setMessage] = useState("");
  const role = typeof window !== "undefined" ? getRole() : null;

  async function fetchDocs() {
    const token = getToken();
    if (!token) {
      window.location.href = "/login";
      return;
    }
    const docs = await listDocuments(token);
    setDocuments(docs);
  }

  useEffect(() => {
    fetchDocs();
  // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  async function handleUpload(e: React.ChangeEvent<HTMLInputElement>) {
    const file = e.target.files?.[0];
    if (!file) return;
    const token = getToken();
    if (!token) return;
    setUploading(true);
    setMessage("");
    try {
      const form = new FormData();
      form.append("file", file);
      const r = await fetch("/api/v1/documents/upload", {
        method: "POST",
        headers: { Authorization: `Bearer ${token}` },
        body: form,
      });
      if (r.ok) {
        setMessage("Document uploaded successfully!");
        await fetchDocs();
      } else {
        const err = await r.json();
        setMessage(`Upload failed: ${err.detail}`);
      }
    } finally {
      setUploading(false);
    }
  }

  async function handleDelete(docId: string) {
    const token = getToken();
    if (!token) return;
    try {
      await requestDocumentDelete(token, docId);
      setMessage("Delete request submitted for admin approval.");
    } catch (err) {
      setMessage(`Delete request failed: ${err}`);
    }
  }

  return (
    <div>
      <h1 className="text-2xl font-bold mb-4">Documents</h1>
      {(role === "analyst" || role === "admin") && (
        <div className="bg-white rounded-xl shadow p-6 mb-6">
          <h2 className="text-lg font-semibold mb-2">Upload Document</h2>
          <p className="text-sm text-gray-500 mb-3">Allowed: .md, .txt, .pdf · Max 5 MB</p>
          <input
            type="file"
            accept=".md,.txt,.pdf"
            onChange={handleUpload}
            disabled={uploading}
            className="text-sm"
          />
          {uploading && <p className="text-blue-600 text-sm mt-2">Uploading…</p>}
          {message && <p className="text-sm mt-2 text-green-700">{message}</p>}
        </div>
      )}

      <div className="bg-white rounded-xl shadow overflow-hidden">
        <table className="w-full text-sm">
          <thead className="bg-gray-50 text-gray-600">
            <tr>
              <th className="px-4 py-3 text-left">Filename</th>
              <th className="px-4 py-3 text-left">Size</th>
              <th className="px-4 py-3 text-left">Status</th>
              <th className="px-4 py-3 text-left">Uploaded</th>
              {(role === "analyst" || role === "admin") && (
                <th className="px-4 py-3 text-left">Actions</th>
              )}
            </tr>
          </thead>
          <tbody>
            {documents.length === 0 ? (
              <tr>
                <td colSpan={5} className="px-4 py-8 text-center text-gray-400">
                  No documents yet.
                </td>
              </tr>
            ) : (
              documents.map((doc) => (
                <tr key={doc.id} className="border-t border-gray-100 hover:bg-gray-50">
                  <td className="px-4 py-3 font-medium">{doc.filename}</td>
                  <td className="px-4 py-3 text-gray-500">
                    {(doc.size_bytes / 1024).toFixed(1)} KB
                  </td>
                  <td className="px-4 py-3">
                    <span
                      className={`px-2 py-0.5 rounded text-xs font-medium ${
                        doc.status === "indexed"
                          ? "bg-green-100 text-green-700"
                          : "bg-gray-100 text-gray-600"
                      }`}
                    >
                      {doc.status}
                    </span>
                  </td>
                  <td className="px-4 py-3 text-gray-400">
                    {new Date(doc.uploaded_at).toLocaleDateString()}
                  </td>
                  {(role === "analyst" || role === "admin") && (
                    <td className="px-4 py-3">
                      <button
                        onClick={() => handleDelete(doc.id)}
                        className="text-red-600 hover:text-red-800 text-xs font-medium"
                      >
                        Request Delete
                      </button>
                    </td>
                  )}
                </tr>
              ))
            )}
          </tbody>
        </table>
      </div>
    </div>
  );
}
