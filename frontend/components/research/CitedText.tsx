import type { ReactNode } from "react";
import type { Citation } from "@/lib/types";

export type CitedSegment = { type: "text"; value: string } | { type: "cite"; value: string; index: number };

/**
 * Split answer text into plain segments and citation markers such as `[1]` or `[2, 3]`.
 * Exported so it can be unit-tested without rendering.
 */
export function splitCitations(text: string): CitedSegment[] {
  const segments: CitedSegment[] = [];
  const re = /\[(\d+(?:\s*,\s*\d+)*)\]/g;
  let last = 0;
  let match: RegExpExecArray | null;
  while ((match = re.exec(text)) !== null) {
    if (match.index > last) segments.push({ type: "text", value: text.slice(last, match.index) });
    match[1]
      .split(",")
      .map((n) => Number(n.trim()))
      .filter((n) => !Number.isNaN(n))
      .forEach((n) => segments.push({ type: "cite", value: `[${n}]`, index: n }));
    last = match.index + match[0].length;
  }
  if (last < text.length) segments.push({ type: "text", value: text.slice(last) });
  return segments;
}

/** Render answer text with clickable citation markers that jump to the citation list. */
export function CitedText({ text, citations, onCite }: { text: string; citations: Citation[]; onCite?: (c: Citation | null, index: number) => void }) {
  const paragraphs = text.split(/\n{2,}/);
  return (
    <div className="space-y-3 text-sm leading-6 text-slate-800" data-testid="cited-text">
      {paragraphs.map((para, pi) => (
        <p key={pi}>
          {splitCitations(para).map((seg, i): ReactNode => {
            if (seg.type === "text") return <span key={i}>{seg.value}</span>;
            const citation = citations[seg.index - 1] ?? citations.find((c) => c.label === seg.value || c.label === String(seg.index)) ?? null;
            return (
              <button
                key={i}
                type="button"
                onClick={() => onCite?.(citation, seg.index)}
                title={citation ? `${citation.title} · ${citation.locator}` : "Citation not found"}
                className={
                  citation
                    ? "mx-0.5 inline-flex items-center rounded bg-accent-50 px-1 text-[11px] font-semibold text-accent-700 ring-1 ring-inset ring-accent-200 hover:bg-accent-100"
                    : "mx-0.5 inline-flex items-center rounded bg-rose-50 px-1 text-[11px] font-semibold text-rose-700 ring-1 ring-inset ring-rose-200"
                }
              >
                {seg.index}
              </button>
            );
          })}
        </p>
      ))}
    </div>
  );
}
