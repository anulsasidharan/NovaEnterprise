"use client";

import { useRouter } from "next/navigation";
import { useState } from "react";
import { api } from "@/lib/api";
import { useAsync } from "@/lib/hooks";
import type { Decision } from "@/lib/types";
import { formatDay, titleCase } from "@/lib/format";
import { Badge, Card, EmptyState, ErrorState, PageHeader, Select, SkeletonRows, Table } from "@/components/ui";
import type { Column } from "@/components/ui";

const STATUS_TONE = { accepted: "success", proposed: "warning", superseded: "neutral" } as const;

export default function DecisionsPage() {
  const router = useRouter();
  const [status, setStatus] = useState("");
  const teams = useAsync(() => api.domain.teams());
  const { data, loading, error, refresh } = useAsync(() => api.domain.decisions(status), [status]);
  const teamName = (id: string) => teams.data?.find((t) => t.id === id)?.name ?? "—";

  const columns: Column<Decision>[] = [
    { key: "n", header: "ADR", render: (d) => <span className="font-mono text-xs text-slate-600">{d.decision_number}</span> },
    { key: "t", header: "Decision", render: (d) => <div><p className="font-medium text-slate-900">{d.title}</p><p className="line-clamp-1 text-xs text-slate-500">{d.summary}</p></div> },
    { key: "status", header: "Status", render: (d) => <Badge tone={STATUS_TONE[d.status] ?? "neutral"} size="xs">{titleCase(d.status)}</Badge> },
    { key: "team", header: "Owner team", render: (d) => teamName(d.owner_team_id) },
    { key: "date", header: "Decided", render: (d) => <span className="whitespace-nowrap text-slate-500">{formatDay(d.decided_at)}</span> },
  ];

  return (
    <>
      <PageHeader title="Decisions" description="Architectural decision records. The graph links each decision to the incidents it addresses and the services it changes." />
      <Card padded={false}>
        <div className="border-b border-slate-100 p-4">
          <Select value={status} onChange={(e) => setStatus(e.target.value)} className="sm:w-48">
            <option value="">All statuses</option>
            <option value="proposed">Proposed</option>
            <option value="accepted">Accepted</option>
            <option value="superseded">Superseded</option>
          </Select>
        </div>
        {error && !data && <div className="p-4"><ErrorState message={error} onRetry={refresh} /></div>}
        {loading && !data ? <SkeletonRows rows={8} /> : <Table columns={columns} rows={data ?? []} rowKey={(d) => d.id} onRowClick={(d) => router.push(`/decisions/${d.id}`)} emptyState={<EmptyState title="No decisions" />} />}
      </Card>
    </>
  );
}
