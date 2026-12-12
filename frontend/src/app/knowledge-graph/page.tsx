"use client";
import { useState, useEffect } from "react";
import { getCustomers, getIncidents } from "@/lib/api";
import type { Customer, Incident } from "@/lib/api";
import { getToken } from "@/lib/auth";

export default function KnowledgeGraphPage() {
  const [customers, setCustomers] = useState<Customer[]>([]);
  const [incidents, setIncidents] = useState<Incident[]>([]);

  useEffect(() => {
    const token = getToken();
    if (!token) {
      window.location.href = "/login";
      return;
    }
    Promise.all([getCustomers(token), getIncidents(token)]).then(([c, i]) => {
      setCustomers(c);
      setIncidents(i);
    });
  }, []);

  return (
    <div>
      <h1 className="text-2xl font-bold mb-6">Knowledge Graph</h1>
      <div className="grid grid-cols-1 gap-6 md:grid-cols-2">
        <div className="bg-white rounded-xl shadow p-6">
          <h2 className="text-lg font-semibold mb-3">Customers ({customers.length})</h2>
          <div className="space-y-2">
            {customers.slice(0, 10).map((c) => (
              <div
                key={c.id}
                className="flex justify-between text-sm py-1 border-b border-gray-100"
              >
                <span>{c.name}</span>
                <span className="text-gray-400 capitalize">{c.tier}</span>
              </div>
            ))}
          </div>
        </div>
        <div className="bg-white rounded-xl shadow p-6">
          <h2 className="text-lg font-semibold mb-3">Incidents ({incidents.length})</h2>
          <div className="space-y-2">
            {incidents.slice(0, 10).map((inc) => (
              <div
                key={inc.id}
                className="flex justify-between text-sm py-1 border-b border-gray-100"
              >
                <span className="truncate">{inc.title}</span>
                <span
                  className={`ml-2 text-xs font-medium ${
                    inc.severity === "critical" ? "text-red-500" : "text-orange-500"
                  }`}
                >
                  {inc.severity}
                </span>
              </div>
            ))}
          </div>
        </div>
      </div>
    </div>
  );
}
