import type { ReactNode } from "react";

/** Simple label/value list used on settings and detail cards. */
export function KeyValue({ items }: { items: { label: string; value: ReactNode }[] }) {
  return (
    <dl className="divide-y divide-slate-100 text-sm">
      {items.map((it) => (
        <div key={it.label} className="flex items-center justify-between gap-4 py-2">
          <dt className="text-slate-500">{it.label}</dt>
          <dd className="text-right font-medium text-slate-800">{it.value}</dd>
        </div>
      ))}
    </dl>
  );
}
