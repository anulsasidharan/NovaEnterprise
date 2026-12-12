import type { Metadata } from "next";
import "./globals.css";

export const metadata: Metadata = {
  title: "NovaEnterprise Research",
  description: "Enterprise Knowledge & Decision Intelligence",
};

export default function RootLayout({ children }: { children: React.ReactNode }) {
  return (
    <html lang="en">
      <body className="min-h-screen bg-gray-50 text-gray-900">
        <nav className="bg-indigo-700 text-white px-6 py-3 flex items-center gap-6 shadow">
          <span className="font-bold text-lg">NovaEnterprise</span>
          <a href="/search" className="hover:text-indigo-200 text-sm">Search</a>
          <a href="/knowledge-graph" className="hover:text-indigo-200 text-sm">Knowledge Graph</a>
          <a href="/documents" className="hover:text-indigo-200 text-sm">Documents</a>
        </nav>
        <main className="max-w-5xl mx-auto px-4 py-8">{children}</main>
      </body>
    </html>
  );
}
