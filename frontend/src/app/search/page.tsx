"use client";
import { useState, useEffect, useCallback } from "react";
import { createResearchSession, listSessions, ResearchSession } from "@/lib/api";
import { getToken } from "@/lib/auth";
import Link from "next/link";

export default function SearchPage() {
  const [question, setQuestion] = useState("");
  const [sessions, setSessions] = useState<ResearchSession[]>([]);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState("");

  const fetchSessions = useCallback(async () => {
    const token = getToken();
    if (!token) return;
    try {
      const items = await listSessions(token);
      setSessions(items);
    } catch {}
  }, []);

  useEffect(() => {
    fetchSessions();
  }, [fetchSessions]);

  async function handleSubmit(e: React.FormEvent) {
    e.preventDefault();
    if (!question.trim()) return;
    const token = getToken();
    if (!token) {
      window.location.href = "/login";
      return;
    }
    setLoading(true);
    setError("");
    try {
      const { session_id } = await createResearchSession(token, question);
      window.location.href = `/research/${session_id}`;
    } catch (err) {
      setError(`Failed to start research: ${err}`);
      setLoading(false);
    }
  }

  const statusColor = (s: string) =>
    s === "completed"
      ? "text-green-600"
      : s === "failed"
      ? "text-red-600"
      : s === "running"
      ? "text-blue-600"
      : "text-gray-500";

  return (
    <div>
      <h1 className="text-2xl font-bold mb-4">Research Search</h1>
      <form onSubmit={handleSubmit} className="bg-white rounded-xl shadow p-6 mb-8">
        <textarea
          value={question}
          onChange={(e) => setQuestion(e.target.value)}
          placeholder="Ask a question about your enterprise data..."
          className="w-full h-28 p-3 border rounded-lg resize-none text-sm focus:ring-2 focus:ring-indigo-300 outline-none"
          minLength={5}
          maxLength={2000}
        />
        {error && <p className="text-red-600 text-sm mt-2">{error}</p>}
        <button
          type="submit"
          disabled={loading || question.length < 5}
          className="mt-3 bg-indigo-600 text-white px-6 py-2 rounded-lg hover:bg-indigo-700 disabled:opacity-50"
        >
          {loading ? "Starting…" : "Start Research"}
        </button>
      </form>

      <h2 className="text-lg font-semibold mb-3">Recent Sessions</h2>
      {sessions.length === 0 ? (
        <p className="text-gray-500 text-sm">No sessions yet.</p>
      ) : (
        <div className="space-y-2">
          {sessions.map((s) => (
            <Link
              key={s.id}
              href={`/research/${s.id}`}
              className="block bg-white rounded-lg shadow-sm p-4 hover:shadow-md transition"
            >
              <div className="flex justify-between items-center">
                <p className="text-sm font-medium truncate max-w-lg">{s.question}</p>
                <span className={`text-xs font-semibold ${statusColor(s.status)}`}>{s.status}</span>
              </div>
              <p className="text-xs text-gray-400 mt-1">{new Date(s.created_at).toLocaleString()}</p>
            </Link>
          ))}
        </div>
      )}
    </div>
  );
}
