"use client";

import Link from "next/link";
import { useParams, useRouter } from "next/navigation";
import { api } from "@/lib/api";
import { useAsync } from "@/lib/hooks";
import { formatDate, formatDuration, severityTone, titleCase } from "@/lib/format";
import { Badge, Card, EmptyState, ErrorState, PageHeader, Skeleton, StatusPill } from "@/components/ui";

export default function IncidentDetailPage() {
  const { id } = useParams<{ id: string }>();
  const router = useRouter();
  const { data, loading, error, refresh } = useAsync(() => api.domain.incident(id), [id]);

  if (error && !data) return <><PageHeader title="Incident" breadcrumb={<Link href="/incidents">← Incidents</Link>} /><ErrorState message={error} onRetry={refresh} /></>;
  if (loading && !data) return <><PageHeader title="Incident" breadcrumb={<Link href="/incidents">← Incidents</Link>} /><Skeleton className="h-64" /></>;
  if (!data) return null;

  const duration = data.resolved_at ? new Date(data.resolved_at).getTime() - new Date(data.started_at).getTime() : null;

  return (
    <>
      <PageHeader
        title={<span><span className="mr-2 font-mono text-base text-slate-400">{data.incident_number}</span>{data.title}</span>}
        breadcrumb={<Link href="/incidents" className="hover:text-accent-600">← Incidents</Link>}
        description={
          <span className="mt-2 flex flex-wrap items-center gap-2">
            <Badge tone={severityTone(data.severity)}>{data.severity.toUpperCase()}</Badge>
            <StatusPill label={data.status} tone={data.status === "resolved" || data.status === "closed" ? "success" : "danger"} />
            <span className="text-xs text-slate-500">Started {formatDate(data.started_at)}{data.resolved_at && ` · resolved ${formatDate(data.resolved_at)} (${formatDuration(duration)})`}</span>
          </span>
        }
        actions={<Link href={`/knowledge-graph?focus=${encodeURIComponent(data.id)}`} className="inline-flex h-9 items-center rounded-lg bg-white px-4 text-sm font-medium text-slate-700 shadow-sm ring-1 ring-inset ring-slate-300 hover:bg-slate-50">View in graph</Link>}
      />

      <div className="grid gap-6 lg:grid-cols-3">
        <div className="space-y-6 lg:col-span-2">
          <Card title="Impact summary">
            <p className="text-sm leading-6 text-slate-800">{data.impact_summary}</p>
          </Card>
          <Card title="Root cause">
            <p className="text-sm leading-6 text-slate-800">{data.root_cause}</p>
          </Card>
          <Card title="Decisions taken" description="(Decision)-[:ADDRESSES]->(Incident)" padded={false}>
            {data.decisions.length === 0 ? <div className="p-4"><EmptyState title="No decisions recorded" description="No architectural decision references this incident yet." /></div> : (
              <ul className="divide-y divide-slate-100">
                {data.decisions.map((d) => (
                  <li key={d.id} className="cursor-pointer px-4 py-3 hover:bg-slate-50" onClick={() => router.push(`/decisions/${d.id}`)}>
                    <div className="flex items-center justify-between gap-3">
                      <p className="text-sm font-medium text-slate-900"><span className="mr-2 font-mono text-xs text-slate-400">{d.decision_number}</span>{d.title}</p>
                      <Badge tone={d.status === "accepted" ? "success" : d.status === "superseded" ? "neutral" : "warning"} size="xs">{titleCase(d.status)}</Badge>
                    </div>
                    <p className="mt-1 line-clamp-2 text-xs text-slate-600">{d.summary}</p>
                  </li>
                ))}
              </ul>
            )}
          </Card>
        </div>
        <div className="space-y-6">
          <Card title="Affected service" description="(Incident)-[:AFFECTED]->(Service)">
            {data.service ? (
              <div>
                <p className="font-medium text-slate-900">{data.service.name}</p>
                <p className="mt-1 text-xs text-slate-600">{data.service.description}</p>
                <Badge className="mt-2" tone={data.service.tier === "critical" ? "danger" : "neutral"} size="xs">{titleCase(data.service.tier)} tier</Badge>
              </div>
            ) : <p className="text-sm text-slate-400">Unknown</p>}
          </Card>
          <Card title="Owning team" description="(Service)-[:OWNED_BY]->(Team)">
            {data.owning_team ? (
              <div>
                <p className="font-medium text-slate-900">{data.owning_team.name}</p>
                <p className="text-xs text-slate-600">{data.owning_team.focus} · {data.owning_team.member_count} members</p>
              </div>
            ) : <p className="text-sm text-slate-400">Unknown</p>}
          </Card>
          <Card title={`Impacted customers (${data.impacted_customers.length})`} description="(Incident)-[:IMPACTED]->(Customer)">
            {data.impacted_customers.length === 0 ? <p className="text-sm text-slate-400">No customer impact recorded.</p> : (
              <ul className="space-y-1.5">
                {data.impacted_customers.map((c) => (
                  <li key={c.id}>
                    <Link href={`/customers/${c.id}`} className="flex items-center justify-between text-sm text-slate-800 hover:text-accent-600">
                      <span>{c.name}</span>
                      <Badge size="xs">{titleCase(c.tier)}</Badge>
                    </Link>
                  </li>
                ))}
              </ul>
            )}
          </Card>
        </div>
      </div>
    </>
  );
}
