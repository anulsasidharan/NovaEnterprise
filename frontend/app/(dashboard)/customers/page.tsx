"use client";

import { useRouter } from "next/navigation";
import { useState } from "react";
import { api } from "@/lib/api";
import { useAsync } from "@/lib/hooks";
import type { Customer } from "@/lib/types";
import { formatCurrency, formatDay, titleCase } from "@/lib/format";
import { Badge, Card, EmptyState, ErrorState, PageHeader, SearchInput, SkeletonRows, StatusPill, Table } from "@/components/ui";
import type { Column } from "@/components/ui";

const TIER_TONE = { enterprise: "accent", mid_market: "info", smb: "neutral" } as const;

export default function CustomersPage() {
  const router = useRouter();
  const [search, setSearch] = useState("");
  const { data, loading, error, refresh } = useAsync(() => api.domain.customers(search), [search]);

  const columns: Column<Customer>[] = [
    { key: "name", header: "Customer", render: (c) => <span className="font-medium text-slate-900">{c.name}</span> },
    { key: "industry", header: "Industry", render: (c) => c.industry },
    { key: "tier", header: "Tier", render: (c) => <Badge tone={TIER_TONE[c.tier] ?? "neutral"} size="xs">{titleCase(c.tier)}</Badge> },
    { key: "region", header: "Region", render: (c) => c.region },
    { key: "arr", header: "ARR", render: (c) => <span className="tabular-nums">{formatCurrency(c.arr)}</span>, align: "right" },
    { key: "status", header: "Status", render: (c) => <StatusPill label={c.status} tone={c.status === "active" ? "success" : c.status === "churned" ? "danger" : "warning"} /> },
    { key: "since", header: "Since", render: (c) => <span className="text-slate-500">{formatDay(c.since)}</span> },
  ];

  return (
    <>
      <PageHeader title="Customers" description="Accounts in the operational database. Each customer is also a node in the knowledge graph, linked to the services it uses." />
      <Card padded={false}>
        <div className="border-b border-slate-100 p-4">
          <SearchInput placeholder="Search customers…" value={search} onChange={(e) => setSearch(e.target.value)} className="sm:w-72" />
        </div>
        {error && !data && <div className="p-4"><ErrorState message={error} onRetry={refresh} /></div>}
        {loading && !data ? <SkeletonRows rows={8} /> : <Table columns={columns} rows={data ?? []} rowKey={(c) => c.id} onRowClick={(c) => router.push(`/customers/${c.id}`)} emptyState={<EmptyState title="No customers" />} />}
      </Card>
    </>
  );
}
