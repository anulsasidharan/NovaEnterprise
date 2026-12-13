"use client";

import { useRouter } from "next/navigation";
import { useState } from "react";
import { api } from "@/lib/api";
import { useAsync } from "@/lib/hooks";
import type { Incident, IncidentSeverity } from "@/lib/types";
import { formatDate, severityTone, titleCase } from "@/lib/format";
import { Badge, Card, EmptyState, ErrorState, PageHeader, Select, SkeletonRows, StatusPill, Table } from "@/components/ui";
import type { Column } from "@/components/ui";

const SEVERITIES: IncidentSeverity[] = ["sev1", "sev2", "sev3", "sev4"];

export default function IncidentsPage() {
  const router = useRouter();
  const [severity, setSeverity] = useState("");
  const [serviceId, setServiceId] = useState("");
  const services = useAsync(() => api.domain.services());
  const { data, loading, error, refresh } = useAsync(() => api.domain.incidents({ severity, service_id: serviceId }), [severity, serviceId]);
  const serviceName = (id: string) => services.data?.find((s) => s.id === id)?.name ?? id;

  const columns: Column<Incident>[] = [
    { key: "n", header: "Incident", render: (i) => <span className="font-mono text-xs text-slate-600">{i.incident_number}</span> },
    { key: "t", header: "Title", render: (i) => <span className="font-medium text-slate-900">{i.title}</span> },
    { key: "sev", header: "Severity", render: (i) => <Badge tone={severityTone(i.severity)} size="xs">{i.severity.toUpperCase()}</Badge> },
    { key: "svc", header: "Service", render: (i) => serviceName(i.service_id) },
    { key: "status", header: "Status", render: (i) => <StatusPill label={i.status} tone={i.status === "resolved" || i.status === "closed" ? "success" : "danger"} /> },
    { key: "start", header: "Started", render: (i) => <span className="whitespace-nowrap text-slate-500">{formatDate(i.started_at)}</span> },
  ];

  return (
    <>
      <PageHeader title="Incidents" description="Operational incidents linked to services, impacted customers, owning teams and follow-up decisions." />
      <Card padded={false}>
        <div className="flex flex-col gap-3 border-b border-slate-100 p-4 sm:flex-row">
          <Select value={severity} onChange={(e) => setSeverity(e.target.value)} className="sm:w-40">
            <option value="">All severities</option>
            {SEVERITIES.map((s) => (
              <option key={s} value={s}>{s.toUpperCase()}</option>
            ))}
          </Select>
          <Select value={serviceId} onChange={(e) => setServiceId(e.target.value)} className="sm:w-64">
            <option value="">All services</option>
            {(services.data ?? []).map((s) => (
              <option key={s.id} value={s.id}>{s.name}</option>
            ))}
          </Select>
        </div>
        {error && !data && <div className="p-4"><ErrorState message={error} onRetry={refresh} /></div>}
        {loading && !data ? <SkeletonRows rows={8} /> : <Table columns={columns} rows={data ?? []} rowKey={(i) => i.id} onRowClick={(i) => router.push(`/incidents/${i.id}`)} emptyState={<EmptyState title="No incidents match" description={titleCase(severity) || undefined} />} />}
      </Card>
    </>
  );
}
