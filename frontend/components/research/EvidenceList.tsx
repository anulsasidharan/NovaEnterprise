"use client";

import { useState } from "react";
import type { Evidence } from "@/lib/types";
import { cn } from "@/lib/cn";
import { formatPercent, sourceTone, titleCase } from "@/lib/format";
import { Badge, EmptyState } from "@/components/ui";

export function EvidenceList({ items, emptyTitle = "No evidence", highlight }: { items: Evidence[]; emptyTitle?: string; highlight?: string | null }) {
  const [open, setOpen] = useState<string | null>(null);
  if (items.length === 0) return <EmptyState title={emptyTitle} className="py-6" />;
  return (
    <ul className="divide-y divide-slate-100">
      {items.map((ev, i) => {
        const expanded = open === ev.id;
        return (
          <li key={ev.id} id={`evidence-${ev.id}`} className={cn("py-2.5 transition", highlight === ev.id && "-mx-2 rounded-lg bg-accent-50 px-2")}>
            <button type="button" className="flex w-full items-start gap-3 text-left" onClick={() => setOpen(expanded ? null : ev.id)}>
              <span className="mt-0.5 w-5 shrink-0 text-xs tabular-nums text-slate-400">{i + 1}</span>
              <div className="min-w-0 flex-1">
                <div className="flex flex-wrap items-center gap-2">
                  <span className="text-sm font-medium text-slate-900">{ev.title}</span>
                  <Badge tone={sourceTone(ev.source_type)} size="xs">{titleCase(ev.source_type)}</Badge>
                  <span className="text-xs tabular-nums text-slate-400">score {formatPercent(ev.score)}</span>
                </div>
                <p className={cn("mt-0.5 text-xs text-slate-600", !expanded && "line-clamp-2")}>{ev.snippet}</p>
                {expanded && Object.keys(ev.metadata ?? {}).length > 0 && (
                  <dl className="mt-2 grid grid-cols-2 gap-x-4 gap-y-1 text-[11px] text-slate-500 sm:grid-cols-3">
                    {Object.entries(ev.metadata).slice(0, 9).map(([k, v]) => (
                      <div key={k} className="min-w-0">
                        <dt className="font-medium text-slate-600">{k}</dt>
                        <dd className="truncate">{typeof v === "object" ? JSON.stringify(v) : String(v)}</dd>
                      </div>
                    ))}
                  </dl>
                )}
              </div>
              <span className="text-xs text-slate-400">{expanded ? "−" : "+"}</span>
            </button>
          </li>
        );
      })}
    </ul>
  );
}
