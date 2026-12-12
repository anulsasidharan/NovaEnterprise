"use client";
import { useState } from "react";
import { getDemoToken } from "@/lib/api";

export default function LoginPage() {
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState("");

  async function handleLogin(role: "viewer" | "analyst" | "admin") {
    setLoading(true);
    setError("");
    try {
      const { access_token } = await getDemoToken(role);
      localStorage.setItem("nova_token", access_token);
      localStorage.setItem("nova_role", role);
      window.location.href = "/search";
    } catch (e) {
      setError(`Login failed: ${e}`);
    } finally {
      setLoading(false);
    }
  }

  return (
    <div className="max-w-md mx-auto mt-16 bg-white rounded-xl shadow p-8">
      <h1 className="text-2xl font-bold text-indigo-700 mb-2">Sign In</h1>
      <p className="text-gray-500 mb-6 text-sm">Select a demo role to continue.</p>
      {error && <p className="text-red-600 text-sm mb-4">{error}</p>}
      <div className="space-y-3">
        {(["analyst", "viewer", "admin"] as const).map((role) => (
          <button
            key={role}
            onClick={() => handleLogin(role)}
            disabled={loading}
            className="w-full py-2.5 px-4 rounded-lg border border-indigo-200 hover:bg-indigo-50 capitalize font-medium text-indigo-700 disabled:opacity-50"
          >
            Login as {role}
          </button>
        ))}
      </div>
    </div>
  );
}
