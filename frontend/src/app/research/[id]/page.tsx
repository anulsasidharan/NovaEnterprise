"use client";
import { useState, useEffect, useRef } from "react";
import { use } from "react";
import { getResearchSession, getSessionEvents, ResearchSession, WorkflowEvent } from "@/lib/api";
import { getToken } from "@/lib/auth";

export default function ResearchDetailPage({ params }: { params: Promise<{ id: string }> }) {
  const { id } = use(params);
  const [session, setSession] = useState<ResearchSession | null>(null);
  const [events, setEvents] = useState<WorkflowEvent[]>([]);
  const [loading, setLoading] = useState(true);
  const intervalRef = useRef<ReturnType<typeof setInterval> | null>(null);

  useEffect(() => {
    const token = getToken();
    if (!token) {
      window.location.href = "/login";
      return;
    }

    async function poll() {
      const s = await getResearchSession(token!, id);
      setSession(s);
      if (s.status !== "pending" && s.status !== "running") {
        const evts = await getSessionEvents(token!, id);
        setEvents(evts);
        if (intervalRef.current) clearInterval(intervalRef.current);
      }
      setLoading(false);
    }

    poll();
    intervalRef.current = setInterval(poll, 2000);
    return () => {
      if (intervalRef.current) clearInterval(intervalRef.current);
    };
  }, [id]);

  if (loading) return <div className="py-16 text-center text-gray-500">Loading research session…</div>;
  if (!session) return <div className="py-16 text-center text-red-500">Session not found.</div>;

  return (
    <div>
      <h1 className="text-xl font-bold mb-2">Research Session</h1>
      <p className="text-gray-500 text-sm mb-4 font-mono">{session.id}</p>

      <div className="bg-white rounded-xl shadow p-6 mb-6">
        <p className="text-sm font-medium text-gray-700 mb-1">Question</p>
        <p className="text-gray-900">{session.question}</p>
      </div>

      <div className="grid grid-cols-2 gap-4 mb-6 sm:grid-cols-4">
        {[
          { label: "Status", value: session.status },
          { label: "Sub-questions", value: session.sub_question_count },
          { label: "Evidence", value: session.evidence_count },
          { label: "Strategies", value: (session.strategies_used || []).join(", ") || "—" },
        ].map(({ label, value }) => (
          <div key={label} className="bg-white rounded-lg shadow p-3 text-center">
            <p className="text-xs text-gray-500">{label}</p>
            <p className="font-semibold mt-1 text-sm">{value}</p>
          </div>
        ))}
      </div>

      {session.status === "pending" || session.status === "running" ? (
        <div className="bg-blue-50 rounded-xl p-6 text-center">
          <div className="animate-pulse text-blue-600 font-semibold">Research in progress…</div>
          <p className="text-xs text-gray-500 mt-1">Polling every 2 seconds</p>
        </div>
      ) : (
        <>
          {session.answer && (
            <div className="bg-white rounded-xl shadow p-6 mb-6">
              <h2 className="text-lg font-semibold mb-3">Answer</h2>
              <p className="text-sm text-gray-800 whitespace-pre-line leading-relaxed">{session.answer}</p>
            </div>
          )}

          {events.length > 0 && (
            <div className="bg-white rounded-xl shadow p-6">
              <h2 className="text-lg font-semibold mb-3">Workflow Events</h2>
              <div className="space-y-2">
                {events.map((ev) => (
                  <div
                    key={ev.id}
                    className={`flex items-center justify-between p-2 rounded text-sm ${
                      ev.error ? "bg-red-50" : "bg-gray-50"
                    }`}
                  >
                    <span className="font-medium">{ev.node_name}</span>
                    <span className="text-gray-400">
                      {ev.duration_ms != null ? `${ev.duration_ms}ms` : "—"}
                    </span>
                    {ev.error && <span className="text-red-600 text-xs">{ev.error}</span>}
                  </div>
                ))}
              </div>
            </div>
          )}
        </>
      )}
    </div>
  );
}
