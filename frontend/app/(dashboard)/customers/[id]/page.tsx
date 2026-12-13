"use client";

import Link from "next/link";
import { useParams, useRouter } from "next/navigation";
import { api } from "@/lib/api";
import { useAsync } from "@/lib/hooks";
import type { Incident, Service } from "@/lib/types";
import { formatCurrency, formatDay, formatRelative, severityTone, titleCase } from "@/lib/format";
import { Badge, Card, EmptyState, ErrorState, PageHeader, Skeleton, SkeletonRows, StatCard, Table } from "@/components/ui";
import type { Column } from "@/components/ui";

export default function CustomerDetailPage() {
  const { id } = useParams<{ id: string }>();
  const router = useRouter();
  const { data, loading, error, refresh } = useAsync(() => api.domain.customer(id), [id]);

  const serviceCols: Column<Service>[] = [
    { key: "name", header: "Service", render: (s) => <span className="font-medium text-slate-900">{s.name}</span> },
    { key: "tier", header: "Tier", render: (s) => <Badge tone={s.tier === "critical" ? "danger" : s.tier === "important" ? "warning" : "neutral"} size="xs">{titleCase(s.tier)}</Badge> },
    { key: "desc", header: "Description", render: (s) => <span className="line-clamp-1 text-slate-600">{s.description}</span> },
    { key: "status", header: "Status", render: (s) => s.status },
  ];
  const incidentCols: Column<Incident>[] = [
    { key: "n", header: "Incident", render: (i) => <span className="font-mono text-xs">{i.incident_number}</span> },
    { key: "t", header: "Title", render: (i) => <span className="line-clamp-1">{i.title}</span> },
    { key: "s", header: "Severity", render: (i) => <Badge tone={severityTone(i.severity)} size="xs">{i.severity.toUpperCase()}</Badge> },
    { key: "d", header: "Started", render: (i) => <span className="text-slate-500">{formatRelative(i.started_at)}</span> },
  ];

  if (error && !data) return <><PageHeader title="Customer" breadcrumb={<Link href="/customers">← Customers</Link>} /><ErrorState message={error} onRetry={refresh} /></>;
  if (loading && !data) return <><PageHeader title="Customer" breadcrumb={<Link href="/customers">← Customers</Link>} /><Skeleton className="h-64" /></>;
  if (!data) return null;

  return (
    <>
      <PageHeader
        title={data.name}
        breadcrumb={<Link href="/customers" className="hover:text-accent-600">← Customers</Link>}
        description={`${data.industry} · ${data.region} · ${titleCase(data.tier)} · customer since ${formatDay(data.since)}`}
        actions={<Link href={`/knowledge-graph?focus=${encodeURIComponent(data.id)}`} className="inline-flex h-9 items-center rounded-lg bg-white px-4 text-sm font-medium text-slate-700 shadow-sm ring-1 ring-inset ring-slate-300 hover:bg-slate-50">View in graph</Link>}
      />
      <div className="grid gap-4 sm:grid-cols-2 xl:grid-cols-4">
        <StatCard label="ARR" value={formatCurrency(data.arr)} tone="accent" />
        <StatCard label="Services used" value={data.services.length} />
        <StatCard label="Incidents impacted" value={data.incidents.length} tone={data.incidents.length ? "warning" : "neutral"} />
        <StatCard label="Open tickets" value={data.tickets.filter((t) => t.status !== "closed" && t.status !== "resolved").length} />
      </div>
      <div className="mt-6 grid gap-6 lg:grid-cols-2">
        <Card title="Services" description="(Customer)-[:USES]->(Service)" padded={false}>
          <Table columns={serviceCols} rows={data.services} rowKey={(s) => s.id} emptyState={<EmptyState title="No services" />} dense />
        </Card>
        <Card title="Incidents" description="(Incident)-[:IMPACTED]->(Customer)" padded={false}>
          <Table columns={incidentCols} rows={data.incidents} rowKey={(i) => i.id} onRowClick={(i) => router.push(`/incidents/${i.id}`)} emptyState={<EmptyState title="No incidents" />} dense />
        </Card>
        <Card title="Tickets" padded={false}>
          {data.tickets.length === 0 ? <div className="p-4"><EmptyState title="No tickets" /></div> : (
            <ul className="divide-y divide-slate-100">
              {data.tickets.map((t) => (
                <li key={t.id} className="flex items-center justify-between px-4 py-2.5 text-sm">
                  <span><span className="mr-2 font-mono text-xs text-slate-400">{t.ticket_number}</span>{t.subject}</span>
                  <Badge size="xs">{titleCase(t.status)}</Badge>
                </li>
              ))}
            </ul>
          )}
        </Card>
        <Card title="Related documents" padded={false}>
          {data.documents.length === 0 ? <div className="p-4"><EmptyState title="No documents mention this customer" /></div> : (
            <ul className="divide-y divide-slate-100">
              {data.documents.map((d) => (
                <li key={d.id} className="flex items-center justify-between px-4 py-2.5 text-sm">
                  <Link href="/documents" className="text-slate-800 hover:text-accent-600">{d.title}</Link>
                  <Badge size="xs">{titleCase(d.doc_type)}</Badge>
                </li>
              ))}
            </ul>
          )}
        </Card>
      </div>
      {loading && <SkeletonRows rows={1} />}
    </>
  );
}
