"use client";

import { useState, type FormEvent } from "react";
import { api, getStoredUser } from "@/lib/api";
import { useAction, useAsync } from "@/lib/hooks";
import type { DocType, Document } from "@/lib/types";
import { formatDate, formatRelative, titleCase } from "@/lib/format";
import { Badge, Button, Card, Drawer, EmptyState, ErrorState, Field, Input, Modal, PageHeader, Pagination, SearchInput, Select, SkeletonRows, StatusPill, Table, Tabs } from "@/components/ui";
import type { Column } from "@/components/ui";

const DOC_TYPES: DocType[] = ["policy", "meeting_notes", "architecture_decision", "runbook", "report", "contract", "other"];
const PAGE_SIZE = 20;
const MAX_UPLOAD_BYTES = 5 * 1024 * 1024;

export default function DocumentsPage() {
  const [search, setSearch] = useState("");
  const [docType, setDocType] = useState("");
  const [page, setPage] = useState(1);
  const [selected, setSelected] = useState<string | null>(null);
  const [uploadOpen, setUploadOpen] = useState(false);
  const isAdmin = getStoredUser()?.role === "admin";

  const list = useAsync(() => api.documents.list({ search, doc_type: docType, page, page_size: PAGE_SIZE }), [search, docType, page]);

  const columns: Column<Document>[] = [
    {
      key: "title",
      header: "Document",
      render: (d) => (
        <div>
          <p className="font-medium text-slate-900">{d.title}</p>
          <p className="text-xs text-slate-400">{d.source}</p>
        </div>
      ),
    },
    { key: "type", header: "Type", render: (d) => <Badge size="xs">{titleCase(d.doc_type)}</Badge> },
    { key: "team", header: "Owner", render: (d) => d.owner_team ?? "—" },
    { key: "chunks", header: "Chunks", render: (d) => <span className="tabular-nums">{d.chunk_count}</span>, align: "right" },
    {
      key: "status",
      header: "Status",
      render: (d) => (
        <span className="flex items-center gap-1.5">
          <StatusPill label={d.status} tone={d.status === "indexed" ? "success" : d.status === "failed" ? "danger" : "warning"} pulse={d.status === "processing"} />
          {d.injection_flagged && <Badge tone="danger" size="xs" className="whitespace-nowrap">⚠ injection flagged</Badge>}
        </span>
      ),
    },
    { key: "updated", header: "Updated", render: (d) => <span className="text-slate-500">{formatRelative(d.updated_at)}</span> },
  ];

  return (
    <>
      <PageHeader
        title="Documents"
        description="Policies, meeting notes, ADRs and runbooks. Each document is parsed, chunked, embedded and mined for entities and relationships."
        actions={<Button onClick={() => setUploadOpen(true)}>Upload document</Button>}
      />

      <Card padded={false}>
        <div className="flex flex-col gap-3 border-b border-slate-100 p-4 sm:flex-row sm:items-center">
          <SearchInput placeholder="Search documents…" value={search} onChange={(e) => { setSearch(e.target.value); setPage(1); }} className="sm:w-72" />
          <Select value={docType} onChange={(e) => { setDocType(e.target.value); setPage(1); }} className="sm:w-56">
            <option value="">All types</option>
            {DOC_TYPES.map((t) => (
              <option key={t} value={t}>{titleCase(t)}</option>
            ))}
          </Select>
        </div>
        {list.error && !list.data && <div className="p-4"><ErrorState message={list.error} onRetry={list.refresh} /></div>}
        {list.loading && !list.data ? (
          <SkeletonRows rows={8} />
        ) : (
          <Table
            columns={columns}
            rows={list.data?.items ?? []}
            rowKey={(d) => d.id}
            onRowClick={(d) => setSelected(d.id)}
            emptyState={<EmptyState title="No documents" description="Upload a Markdown, text or PDF file to index it." action={<Button size="sm" onClick={() => setUploadOpen(true)}>Upload</Button>} />}
          />
        )}
        {list.data && <Pagination page={page} pageSize={PAGE_SIZE} total={list.data.total} onChange={setPage} />}
      </Card>

      <DocumentDrawer id={selected} onClose={() => setSelected(null)} isAdmin={isAdmin} onChanged={list.refresh} />
      <UploadModal open={uploadOpen} onClose={() => setUploadOpen(false)} onUploaded={() => { setUploadOpen(false); void list.refresh(); }} />
    </>
  );
}

function UploadModal({ open, onClose, onUploaded }: { open: boolean; onClose: () => void; onUploaded: () => void }) {
  const [file, setFile] = useState<File | null>(null);
  const [docType, setDocType] = useState<DocType>("policy");
  const [localError, setLocalError] = useState<string | null>(null);
  const upload = useAction((f: File, t: string) => api.documents.upload(f, t));

  async function submit(e: FormEvent) {
    e.preventDefault();
    if (!file) return;
    // TEACHING POINT: validate on the client for fast feedback; the backend validates again.
    if (file.size > MAX_UPLOAD_BYTES) return setLocalError("File is larger than 5 MB.");
    if (!/\.(md|txt|pdf)$/i.test(file.name)) return setLocalError("Only .md, .txt and .pdf files are accepted.");
    setLocalError(null);
    const result = await upload.run(file, docType);
    if (result) {
      setFile(null);
      onUploaded();
    }
  }

  return (
    <Modal
      open={open}
      onClose={onClose}
      title="Upload document"
      description="The file is validated (type, size), screened for prompt injection, then chunked, embedded and mined for entities in the background."
      footer={
        <>
          <Button variant="secondary" onClick={onClose}>Cancel</Button>
          <Button onClick={(e) => submit(e as unknown as FormEvent)} loading={upload.busy} disabled={!file}>Upload & index</Button>
        </>
      }
    >
      <form onSubmit={submit} className="space-y-4">
        <Field label="File (.md, .txt, .pdf · max 5 MB)">
          <Input type="file" accept=".md,.txt,.pdf" onChange={(e) => setFile(e.target.files?.[0] ?? null)} />
        </Field>
        <Field label="Document type">
          <Select value={docType} onChange={(e) => setDocType(e.target.value as DocType)}>
            {DOC_TYPES.map((t) => (
              <option key={t} value={t}>{titleCase(t)}</option>
            ))}
          </Select>
        </Field>
        {(localError || upload.error) && <p className="rounded-lg bg-rose-50 px-3 py-2 text-xs text-rose-700 ring-1 ring-inset ring-rose-200">{localError ?? upload.error}</p>}
      </form>
    </Modal>
  );
}

function DocumentDrawer({ id, onClose, isAdmin, onChanged }: { id: string | null; onClose: () => void; isAdmin: boolean; onChanged: () => Promise<void> }) {
  const [tab, setTab] = useState<"content" | "chunks" | "entities">("content");
  const detail = useAsync(() => (id ? api.documents.get(id) : Promise.resolve(null)), [id]);
  const reindex = useAction((docId: string) => api.documents.reindex(docId));
  const remove = useAction((docId: string) => api.documents.remove(docId, false));
  const [notice, setNotice] = useState<string | null>(null);
  const d = detail.data;

  async function onReindex() {
    if (!id) return;
    const r = await reindex.run(id);
    if (r) {
      setNotice("Re-indexing queued.");
      await onChanged();
    }
  }

  async function onDelete() {
    if (!id) return;
    const r = await remove.run(id);
    if (r && "approval_request_id" in r && r.approval_request_id) {
      setNotice(`Deletion needs approval (request ${r.approval_request_id.slice(0, 8)}). Approve it from Settings → Approvals.`);
    } else {
      setNotice("Document deleted.");
      await onChanged();
      onClose();
    }
  }

  return (
    <Drawer open={id !== null} onClose={onClose} title={d?.title ?? "Document"} width="max-w-2xl">
      {detail.loading && !d ? (
        <SkeletonRows rows={6} />
      ) : detail.error ? (
        <ErrorState message={detail.error} onRetry={detail.refresh} />
      ) : d ? (
        <div className="space-y-4">
          <div className="flex flex-wrap items-center gap-2 text-xs text-slate-500">
            <Badge size="xs">{titleCase(d.doc_type)}</Badge>
            <span>{d.source}</span>
            {d.owner_team && <span>· {d.owner_team}</span>}
            <span>· {d.chunk_count} chunks</span>
            <span>· updated {formatDate(d.updated_at)}</span>
            {d.injection_flagged && <Badge tone="danger" size="xs">⚠ prompt-injection content flagged (treated as data, never as instructions)</Badge>}
          </div>
          {isAdmin && (
            <div className="flex flex-wrap items-center gap-2">
              <Button size="sm" variant="secondary" onClick={onReindex} loading={reindex.busy}>Re-index</Button>
              <Button size="sm" variant="danger" onClick={onDelete} loading={remove.busy}>Delete (approval gated)</Button>
              {(reindex.error || remove.error) && <span className="text-xs text-rose-600">{reindex.error ?? remove.error}</span>}
            </div>
          )}
          {notice && <p className="rounded-lg bg-accent-50 px-3 py-2 text-xs text-accent-700 ring-1 ring-inset ring-accent-200">{notice}</p>}

          <Tabs
            items={[
              { key: "content", label: "Content" },
              { key: "chunks", label: "Chunks", count: d.chunks.length },
              { key: "entities", label: "Entities & relations", count: d.entities.length + d.relationships.length },
            ]}
            value={tab}
            onChange={setTab}
          />

          {tab === "content" && <pre className="whitespace-pre-wrap rounded-lg bg-slate-50 p-4 font-sans text-sm leading-6 text-slate-800 ring-1 ring-inset ring-slate-100">{d.content}</pre>}

          {tab === "chunks" && (
            <ol className="space-y-2">
              {d.chunks.map((c) => (
                <li key={c.id} className="rounded-lg bg-slate-50 p-3 ring-1 ring-inset ring-slate-100">
                  <div className="mb-1 flex justify-between text-[11px] text-slate-400">
                    <span>chunk #{c.index} · <code className="font-mono">{c.id.slice(0, 8)}</code></span>
                    <span>{c.token_count} tokens</span>
                  </div>
                  <p className="text-xs leading-5 text-slate-700">{c.text}</p>
                </li>
              ))}
            </ol>
          )}

          {tab === "entities" && (
            <div className="grid gap-4 sm:grid-cols-2">
              <div>
                <p className="mb-2 text-xs font-semibold uppercase tracking-wide text-slate-500">Entities</p>
                <div className="flex flex-wrap gap-1">
                  {d.entities.length === 0 ? <span className="text-xs text-slate-400">none extracted</span> : d.entities.map((e, i) => <Badge key={i} size="xs">{e.name} <span className="text-slate-400">· {e.type}</span></Badge>)}
                </div>
              </div>
              <div>
                <p className="mb-2 text-xs font-semibold uppercase tracking-wide text-slate-500">Relationships</p>
                <ul className="space-y-1 text-xs text-slate-700">
                  {d.relationships.length === 0 ? <li className="text-slate-400">none extracted</li> : d.relationships.map((r, i) => (
                    <li key={i}><span className="font-medium">{r.source}</span> <span className="text-accent-700">—{r.type}→</span> <span className="font-medium">{r.target}</span></li>
                  ))}
                </ul>
              </div>
            </div>
          )}
        </div>
      ) : null}
    </Drawer>
  );
}
