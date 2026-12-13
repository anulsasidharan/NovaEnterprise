"use client";

import Link from "next/link";
import { useParams, useRouter } from "next/navigation";
import { api } from "@/lib/api";
import { useAsync } from "@/lib/hooks";
import { formatDay, severityTone, titleCase } from "@/lib/format";
import { Badge, Card, EmptyState, ErrorState, PageHeader, Skeleton } from "@/components/ui";

const STATUS_TONE = { accepted: "success", proposed: "warning", superseded: "neutral" } as const;

export default function DecisionDetailPage() {
  const { id } = useParams<{ id: string }>();
  const router = useRouter();
  const { data, loading, error, refresh } = useAsync(() => api.domain.decision(id), [id]);

  if (error && !data) return <><PageHeader title="Decision" breadcrumb={<Link href="/decisions">← Decisions</Link>} /><ErrorState message={error} onRetry={refresh} /></>;
  if (loading && !data) return <><PageHeader title="Decision" breadcrumb={<Link href="/decisions">← Decisions</Link>} /><Skeleton className="h-64" /></>;
  if (!data) return null;

  return (
    <>
      <PageHeader
        title={<span><span className="mr-2 font-mono text-base text-slate-400">{data.decision_number}</span>{data.title}</span>}
        breadcrumb={<Link href="/decisions" className="hover:text-accent-600">← Decisions</Link>}
        description={
          <span className="mt-2 flex flex-wrap items-center gap-2">
            <Badge tone={STATUS_TONE[data.status] ?? "neutral"}>{titleCase(data.status)}</Badge>
            <span className="text-xs text-slate-500">Decided {formatDay(data.decided_at)}</span>
          </span>
        }
        actions={<Link href={`/knowledge-graph?focus=${encodeURIComponent(data.id)}`} className="inline-flex h-9 items-center rounded-lg bg-white px-4 text-sm font-medium text-slate-700 shadow-sm ring-1 ring-inset ring-slate-300 hover:bg-slate-50">View in graph</Link>}
      />
      <div className="grid gap-6 lg:grid-cols-3">
        <div className="space-y-6 lg:col-span-2">
          <Card title="Summary"><p className="text-sm leading-6 text-slate-800">{data.summary}</p></Card>
          <Card title="Rationale"><p className="whitespace-pre-wrap text-sm leading-6 text-slate-800">{data.rationale}</p></Card>
          {data.document && (
            <Card title="Source document">
              <Link href="/documents" className="text-sm font-medium text-accent-700 hover:underline">{data.document.title}</Link>
              <p className="text-xs text-slate-500">{titleCase(data.document.doc_type)} · {data.document.source}</p>
            </Card>
          )}
        </div>
        <div className="space-y-6">
          <Card title="Addresses incidents" description="(Decision)-[:ADDRESSES]->(Incident)">
            {data.incidents.length === 0 ? <EmptyState title="No linked incidents" className="py-6" /> : (
              <ul className="space-y-2">
                {data.incidents.map((i) => (
                  <li key={i.id} className="cursor-pointer rounded-lg px-2 py-1.5 hover:bg-slate-50" onClick={() => router.push(`/incidents/${i.id}`)}>
                    <div className="flex items-center justify-between gap-2">
                      <span className="text-sm font-medium text-slate-900">{i.incident_number}</span>
                      <Badge tone={severityTone(i.severity)} size="xs">{i.severity.toUpperCase()}</Badge>
                    </div>
                    <p className="line-clamp-1 text-xs text-slate-600">{i.title}</p>
                  </li>
                ))}
              </ul>
            )}
          </Card>
          <Card title="Changes services" description="(Decision)-[:AFFECTS]->(Service)">
            {data.services.length === 0 ? <EmptyState title="No linked services" className="py-6" /> : (
              <ul className="space-y-1.5 text-sm">
                {data.services.map((s) => (
                  <li key={s.id} className="flex items-center justify-between">
                    <span className="text-slate-800">{s.name}</span>
                    <Badge size="xs">{titleCase(s.tier)}</Badge>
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
