"use client";

import { type ReactNode, useCallback, useEffect, useState } from "react";

import { DocumentModal } from "@/components/DocumentModal";
import { PAGE_SIZE, Pager } from "@/components/Pager";
import { useToast } from "@/components/Toast";
import { ENTITLEMENTS } from "@/lib/entitlements";
import type { CatalogResponse, Dataset, IngestResult, SearchResponse } from "@/lib/types";

function slugify(value: string): string {
  return value.toLowerCase().replace(/[^a-z0-9]+/g, "_").replace(/^_+|_+$/g, "").slice(0, 40) || "document";
}

// Wrap query terms in the result text so the reader sees why a chunk matched. Plain substring scan,
// no dynamic RegExp (keeps it off the ReDoS path and cheaper than compiling a pattern per render).
function highlightTerms(text: string, query: string): ReactNode {
  const terms = query
    .trim()
    .toLowerCase()
    .split(/\s+/)
    .filter((t) => t.length >= 2);
  if (terms.length === 0) return text;

  const lower = text.toLowerCase();
  const out: ReactNode[] = [];
  let pos = 0;
  let key = 0;
  while (pos < text.length) {
    let hitIdx = -1;
    let hitLen = 0;
    for (const t of terms) {
      const idx = lower.indexOf(t, pos);
      if (idx !== -1 && (hitIdx === -1 || idx < hitIdx)) {
        hitIdx = idx;
        hitLen = t.length;
      }
    }
    if (hitIdx === -1) {
      out.push(<span key={key++}>{text.slice(pos)}</span>);
      break;
    }
    if (hitIdx > pos) out.push(<span key={key++}>{text.slice(pos, hitIdx)}</span>);
    out.push(
      <mark key={key++} className="rounded bg-amber-100 px-0.5 text-slate-900">
        {text.slice(hitIdx, hitIdx + hitLen)}
      </mark>,
    );
    pos = hitIdx + hitLen;
  }
  return out;
}

const LINEAGE = [
  { label: "Source", node: "Core Banking DB", tint: "bg-slate-50 border-slate-200", labelColor: "text-slate-400" },
  { label: "Ingestion", node: "Quality Gates", tint: "bg-slate-50 border-slate-200", labelColor: "text-slate-400" },
  { label: "PII Vault", node: "Presidio + SIN", tint: "bg-teal-50 border-teal-200", labelColor: "text-teal-600" },
  { label: "Index", node: "pgvector + ts_rank", tint: "bg-slate-50 border-slate-200", labelColor: "text-slate-400" },
  { label: "Consumer", node: "Navigator RBAC", tint: "bg-blue-50 border-blue-200", labelColor: "text-blue-600" },
];

function fmtDate(iso: string | null): string {
  if (!iso) return "-";
  const d = new Date(iso);
  return Number.isNaN(d.getTime()) ? "-" : d.toLocaleDateString([], { month: "short", day: "numeric" });
}

function StatTile({ label, value }: { label: string; value: string }) {
  return (
    <div className="min-w-[140px] flex-1 rounded-lg bg-teal-50 px-4 py-3.5">
      <div className="text-[11px] font-medium uppercase tracking-[0.5px] text-teal-600">{label}</div>
      <div className="mt-1 font-display text-2xl font-bold text-slate-900">{value}</div>
    </div>
  );
}

export function HarbourCatalog({ userRoles }: { userRoles: string[] }) {
  const roleLabel = userRoles.length === 0 ? "no entitlements" : userRoles.length > 4 ? `${userRoles.length} entitlements` : userRoles.join(", ");
  const [query, setQuery] = useState("");
  const [loading, setLoading] = useState(false);
  const [result, setResult] = useState<SearchResponse | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [catalog, setCatalog] = useState<CatalogResponse | null>(null);
  const [ingestOpen, setIngestOpen] = useState(false);
  const [filter, setFilter] = useState("All");
  const [openDoc, setOpenDoc] = useState<string | null>(null);
  const [searchedQuery, setSearchedQuery] = useState("");
  const [page, setPage] = useState(1);
  const [refresh, setRefresh] = useState(0);
  const { toast } = useToast();

  // One page of the catalog. The tag filter runs on the server, so it covers every dataset and not just
  // the rows on screen. A superseded response is dropped, so fast clicks cannot show a stale page.
  useEffect(() => {
    let alive = true;
    const qs = new URLSearchParams({ limit: String(PAGE_SIZE), offset: String((page - 1) * PAGE_SIZE) });
    if (filter !== "All") qs.set("tag", filter);
    (async () => {
      try {
        const r = await fetch(`/api/catalog?${qs}`, { cache: "no-store" });
        const body = r.ok ? ((await r.json()) as CatalogResponse) : null;
        if (alive && body) setCatalog(body);
      } catch {
        /* leave catalog as-is: the UI shows an offline fallback */
      }
    })();
    return () => {
      alive = false;
    };
  }, [page, filter, refresh]);

  // A new document sorts first, so go back to page 1 to show it.
  const showNewest = useCallback(() => {
    setFilter("All");
    setPage(1);
    setRefresh((n) => n + 1);
  }, []);

  async function search() {
    const q = query.trim();
    if (!q || loading) return;
    setLoading(true);
    setError(null);
    try {
      const r = await fetch("/api/search", {
        method: "POST",
        headers: { "content-type": "application/json" },
        body: JSON.stringify({ query: q, top_k: 5 }),
      });
      const data = await r.json();
      if (!r.ok) {
        setError(`Request failed (${r.status})`);
        toast("error", r.status === 401 ? "Your session expired. Please sign in again." : `Search failed (${r.status}).`);
      } else {
        const res = data as SearchResponse;
        setResult(res);
        setSearchedQuery(q);
        const n = res.hits?.length ?? 0;
        toast("success", `Found ${n} result${n === 1 ? "" : "s"} for "${q}".`);
      }
    } catch {
      setError("Could not reach the Harbour service. Is the local stack running?");
      toast("error", "Could not reach the Harbour service.");
    } finally {
      setLoading(false);
    }
  }

  const stats = catalog?.stats ?? null;
  const datasets: Dataset[] = catalog?.datasets ?? [];
  const total = catalog?.pagination?.total ?? datasets.length;
  const filterOptions = ["All", ...(catalog?.tags ?? [])];
  const topScore = result && result.hits.length > 0 ? Math.max(...result.hits.map((h) => h.score)) || 1 : 1;
  const fmt = (n: number | null | undefined) => (n === null || n === undefined ? "-" : String(n));

  const th = "sticky top-0 bg-[#FAFBFC] border-b border-slate-200 px-3.5 py-3 text-left text-[10px] font-semibold uppercase tracking-[0.5px] text-slate-400";

  return (
    <div className="flex min-h-screen flex-col">
      {/* Header */}
      <header className="flex flex-wrap items-center gap-3 border-b border-slate-200 bg-white px-6 py-3">
        <h1 className="font-display text-base font-semibold text-slate-900">Harbour</h1>
        <div className="h-5 w-px bg-slate-200" />
        <span className="text-[13px] text-slate-500">Data Catalog</span>
        <div className="flex-1" />
        <span
          title="Your entitlements come from your signed-in account and are enforced on the server."
          className="rounded-md border border-slate-200 bg-slate-50 px-2.5 py-1.5 text-[11px] font-medium text-slate-600"
        >
          Entitlements: <span className="text-slate-900">{roleLabel}</span>
        </span>
        <div className="relative w-[300px]">
          <label htmlFor="catalog-search" className="sr-only">
            Search catalog
          </label>
          <input
            id="catalog-search"
            type="text"
            value={query}
            onChange={(e) => setQuery(e.target.value)}
            onKeyDown={(e) => {
              if (e.key === "Enter") search();
            }}
            placeholder="Search datasets, tables, pipelines..."
            className="w-full rounded-md border border-slate-200 bg-slate-50 py-2 pl-8 pr-3 text-xs text-slate-900 outline-none focus-visible:ring-2 focus-visible:ring-teal-500"
          />
          <svg className="pointer-events-none absolute left-2.5 top-1/2 -translate-y-1/2" width="14" height="14" viewBox="0 0 14 14" fill="none" stroke="#94A3B8" strokeWidth="1.5" strokeLinecap="round" aria-hidden="true">
            <circle cx="6" cy="6" r="4" />
            <path d="M9 9l3 3" />
          </svg>
        </div>
        <button
          onClick={() => setIngestOpen(true)}
          className="flex items-center gap-1.5 rounded-md bg-teal-600 px-3.5 py-2 text-xs font-medium text-white hover:bg-teal-700 focus-visible:ring-2 focus-visible:ring-teal-500"
        >
          <svg width="14" height="14" viewBox="0 0 14 14" fill="none" stroke="currentColor" strokeWidth="1.5" strokeLinecap="round" aria-hidden="true">
            <path d="M7 3v8M3 7h8" />
          </svg>
          Ingest Dataset
        </button>
      </header>

      {/* Stats (live) */}
      <div className="flex flex-wrap gap-4 border-b border-slate-200 bg-white px-6 py-5">
        <StatTile label="Datasets" value={fmt(stats?.documents)} />
        <StatTile label="Quality Score" value={stats?.quality_score == null ? "-" : `${stats.quality_score}%`} />
        <StatTile label="PII Vaulted" value={fmt(stats?.pii_tokens)} />
        <StatTile label="Chunks Indexed" value={fmt(stats?.chunks)} />
      </div>

      {/* Filters */}
      <div className="flex flex-wrap items-center gap-2 border-b border-slate-200 bg-white px-6 py-3.5">
        <span className="text-xs font-medium text-slate-500">Filter:</span>
        {filterOptions.map((f) => (
          <button
            key={f}
            onClick={() => {
              setFilter(f);
              setPage(1);
            }}
            aria-pressed={filter === f}
            className={`rounded px-3 py-1.5 text-[11px] font-medium ${
              filter === f ? "bg-teal-600 text-white" : "bg-slate-100 text-slate-600 hover:bg-slate-200"
            }`}
          >
            {f}
          </button>
        ))}
        <div className="flex-1" />
        <span className="text-[11px] text-slate-400">
          {catalog
            ? `${total} dataset${total === 1 ? "" : "s"}${filter === "All" ? "" : ` · ${filter}`}`
            : "catalog offline"}
        </span>
      </div>

      <div className="flex-1 px-6 pb-6">
        {/* Live retrieval results */}
        {(result || error || loading) && (
          <div className="mt-5 rounded-lg border border-slate-200 bg-white p-5">
            <div className="mb-3 flex items-center gap-2">
              <div className="font-display text-sm font-semibold text-slate-900">Retrieval results</div>
              <span className="rounded bg-blue-100 px-2 py-0.5 text-[10px] font-semibold text-blue-700">live · as {roleLabel}</span>
              <div className="flex-1" />
              {(result || error) && !loading && (
                <button
                  onClick={() => {
                    setResult(null);
                    setError(null);
                  }}
                  className="rounded border border-slate-200 px-2.5 py-1 text-[11px] font-medium text-slate-500 hover:bg-slate-50"
                >
                  Clear
                </button>
              )}
            </div>
            {loading && <p className="text-[13px] text-slate-500">Searching the trusted index...</p>}
            {error && <p className="text-[13px] text-red-600">{error}</p>}
            {result && result.hits.length === 0 && (
              <p className="text-[13px] text-slate-500">No chunks you are entitled to see match that query.</p>
            )}
            {result && result.hits.length > 0 && (
              <div className="divide-y divide-slate-100">
                {result.hits.map((h, i) => (
                  <div key={`${h.doc_id}-${h.chunk_index}`} className="py-3">
                    <div className="mb-1.5 flex items-center justify-between gap-3 text-[11px]">
                      <button
                        onClick={() => setOpenDoc(h.doc_id)}
                        title="Open this document"
                        className="truncate font-mono text-teal-600 hover:underline"
                      >
                        {h.doc_id} #chunk{h.chunk_index}
                      </button>
                      <div className="flex flex-shrink-0 items-center gap-2">
                        <span className="rounded bg-slate-100 px-1.5 py-0.5 font-semibold text-slate-500">#{i + 1}</span>
                        <div
                          className="h-1.5 w-20 overflow-hidden rounded-full bg-slate-100"
                          title={`relevance score ${h.score.toFixed(4)}`}
                        >
                          <div
                            className="h-full rounded-full bg-teal-500"
                            style={{ width: `${Math.max(6, (h.score / topScore) * 100)}%` }}
                          />
                        </div>
                      </div>
                    </div>
                    <p className="text-[13px] leading-relaxed text-slate-800">{highlightTerms(h.content, searchedQuery)}</p>
                  </div>
                ))}
              </div>
            )}
          </div>
        )}

        {/* Catalog table (live) */}
        <table className="mt-5 w-full border-separate border-spacing-0 text-[13px]">
          <thead>
            <tr>
              <th className={th}>Dataset</th>
              <th className={th}>Chunks</th>
              <th className={th}>PII</th>
              <th className={th}>Entitlements (RBAC)</th>
              <th className={th}>Ingested</th>
            </tr>
          </thead>
          <tbody>
            {datasets.map((d) => (
              <tr key={d.doc_id} className="hover:bg-slate-50">
                <td className="border-b border-slate-100 p-3.5">
                  <button
                    onClick={() => setOpenDoc(d.doc_id)}
                    title="Open document"
                    className="font-mono font-semibold text-slate-900 hover:text-teal-700 hover:underline"
                  >
                    {d.doc_id}
                  </button>
                </td>
                <td className="border-b border-slate-100 p-3.5 tabular-nums text-slate-700">{d.chunks}</td>
                <td className="border-b border-slate-100 p-3.5">
                  <span className="rounded bg-green-50 px-2 py-0.5 text-[11px] font-medium text-emerald-600">Masked</span>
                </td>
                <td className="border-b border-slate-100 p-3.5">
                  <div className="flex flex-wrap gap-1">
                    {d.entitlements.length === 0 ? (
                      <span className="text-[11px] text-slate-400">none</span>
                    ) : (
                      d.entitlements.map((e) => (
                        <span key={e} className="rounded bg-slate-100 px-2 py-0.5 text-[11px] font-medium text-slate-600">
                          {e}
                        </span>
                      ))
                    )}
                  </div>
                </td>
                <td className="border-b border-slate-100 p-3.5 text-[11px] text-slate-500">{fmtDate(d.created_at)}</td>
              </tr>
            ))}
            {datasets.length === 0 && (
              <tr>
                <td colSpan={5} className="border-b border-slate-100 p-8 text-center text-[13px] text-slate-400">
                  {!catalog
                    ? "Catalog unavailable. Is the Harbour service running?"
                    : filter === "All"
                      ? "No datasets ingested yet. Ingest a document through Harbour to populate the catalog."
                      : `No datasets tagged "${filter}".`}
                </td>
              </tr>
            )}
          </tbody>
        </table>

        <Pager label="Catalog" page={page} total={total} onPage={setPage} />

        {/* Lineage (illustrative) */}
        <div className="mt-6 rounded-lg border border-slate-200 bg-white p-5">
          <div className="mb-4 flex items-center justify-between">
            <div>
              <div className="font-display text-[15px] font-semibold text-slate-900">Data Lineage</div>
              <div className="mt-0.5 text-xs text-slate-500">illustrative: ingest to retrieval, every chunk traceable by (doc_id, chunk_index)</div>
            </div>
            <div className="flex gap-1.5">
              <div
                className="rounded bg-teal-50 px-2.5 py-1 text-[11px] font-medium text-teal-600"
                title="Postgres full-text (ts_rank) fused with pgvector cosine search by Reciprocal Rank Fusion"
              >
                Hybrid retrieval
              </div>
              <div className="rounded bg-teal-50 px-2.5 py-1 text-[11px] font-medium text-teal-600">Vector Embedded</div>
            </div>
          </div>
          <div className="flex items-center overflow-x-auto py-3">
            {LINEAGE.map((n, i) => (
              <div key={n.label} className="flex items-center">
                <div className={`whitespace-nowrap rounded-md border px-4 py-2.5 ${n.tint}`}>
                  <div className={`text-[11px] font-medium ${n.labelColor}`}>{n.label}</div>
                  <div className="mt-0.5 text-xs font-semibold text-slate-900">{n.node}</div>
                </div>
                {i < LINEAGE.length - 1 && <div className="h-px w-8 flex-shrink-0 bg-slate-300" />}
              </div>
            ))}
          </div>
          <div className="mt-3 flex items-center gap-2 rounded bg-slate-50 px-3 py-2">
            <span className="text-[11px] font-medium text-slate-400">lineage key:</span>
            <span className="font-mono text-[11px] text-slate-600">(doc_id, chunk_index)</span>
          </div>
        </div>
      </div>

      {ingestOpen && <IngestModal userRoles={userRoles} onClose={() => setIngestOpen(false)} onIngested={showNewest} />}
      {openDoc && <DocumentModal docId={openDoc} onClose={() => setOpenDoc(null)} />}
    </div>
  );
}

function IngestModal({
  userRoles,
  onClose,
  onIngested,
}: {
  userRoles: string[];
  onClose: () => void;
  onIngested: () => void;
}) {
  const { toast } = useToast();
  const [source, setSource] = useState("");
  const [content, setContent] = useState("");
  const [mode, setMode] = useState<"text" | "file">("text");
  const [file, setFile] = useState<File | null>(null);
  const [roles, setRoles] = useState<string[]>(userRoles.slice(0, 1));
  const [submitting, setSubmitting] = useState(false);
  const [result, setResult] = useState<IngestResult | null>(null);
  const [error, setError] = useState<string | null>(null);
  // The system assigns the document id; the operator never types one. Derived from the file name
  // (upload) or the source (paste), with a stable random suffix so re-tagging the same source stays unique.
  const [idSuffix] = useState(() => Math.random().toString(36).slice(2, 6));

  function toggleRole(r: string) {
    setRoles((cur) => (cur.includes(r) ? cur.filter((x) => x !== r) : [...cur, r]));
  }

  const idBase = mode === "file" ? (file ? file.name.replace(/\.[^.]+$/, "") : "upload") : source.trim() || "document";
  const autoId = `${slugify(idBase)}-${idSuffix}`;
  const canSubmit = Boolean(roles.length > 0 && (mode === "text" ? content.trim() : file));

  async function submit() {
    if (!canSubmit || submitting) return;
    setSubmitting(true);
    setError(null);
    try {
      let r: Response;
      if (mode === "file" && file) {
        const fd = new FormData();
        fd.set("file", file, file.name);
        fd.set("id", autoId);
        fd.set("source", source.trim() || "file-upload");
        fd.set("entitlements", roles.join(","));
        r = await fetch("/api/ingest/file", { method: "POST", body: fd });
      } else {
        r = await fetch("/api/ingest", {
          method: "POST",
          headers: { "content-type": "application/json" },
          body: JSON.stringify({ id: autoId, source: source.trim() || "manual-entry", content, entitlements: roles }),
        });
      }
      const data = await r.json();
      if (!r.ok) {
        const reasons = data?.detail?.reasons as string[] | undefined;
        const msg = reasons?.join("; ") ?? `Ingest failed (${r.status})`;
        setError(msg);
        toast("error", `Ingestion rejected: ${msg}`);
      } else {
        setResult(data as IngestResult);
        toast("success", `Document "${autoId}" ingested into the catalog.`);
        onIngested();
      }
    } catch {
      setError("Could not reach the Harbour service. Is the local stack running?");
      toast("error", "Could not reach the Harbour service.");
    } finally {
      setSubmitting(false);
    }
  }

  const field = "w-full rounded-md border border-slate-200 bg-white px-3 py-2 text-[13px] text-slate-900 outline-none focus-visible:ring-2 focus-visible:ring-teal-500";

  return (
    <div className="fixed inset-0 z-50 flex items-start justify-center overflow-y-auto bg-slate-900/40 p-6" onClick={onClose}>
      <div
        role="dialog"
        aria-modal="true"
        aria-label="Ingest a dataset"
        className="mt-10 w-full max-w-[560px] rounded-lg border border-slate-200 bg-white p-6 shadow-xl"
        onClick={(e) => e.stopPropagation()}
      >
        <div className="mb-4 flex items-center justify-between">
          <h2 className="font-display text-[15px] font-semibold text-slate-900">Ingest a dataset</h2>
          <button onClick={onClose} aria-label="Close" className="rounded p-1 text-slate-400 hover:bg-slate-100 hover:text-slate-600">
            <svg width="16" height="16" viewBox="0 0 16 16" fill="none" stroke="currentColor" strokeWidth="1.5" strokeLinecap="round" aria-hidden="true">
              <path d="M4 4l8 8M12 4l-8 8" />
            </svg>
          </button>
        </div>

        {result ? (
          <div className="flex flex-col gap-3">
            <div className="rounded-md bg-green-50 px-3 py-2 text-[13px] font-medium text-emerald-700">
              Ingested and governed. {result.pii_redacted_count} PII value{result.pii_redacted_count === 1 ? "" : "s"} vaulted,{" "}
              {result.chunks_indexed} chunk{result.chunks_indexed === 1 ? "" : "s"} indexed.
            </div>
            {result.extraction && (
              <div className="text-[11px] text-slate-500">
                Extracted from a {result.extraction.kind.toUpperCase()} file · {result.extraction.pages} page
                {result.extraction.pages === 1 ? "" : "s"}
                {result.extraction.ocr_used ? " · OCR used" : ""}
              </div>
            )}
            {result.entities.length > 0 && (
              <div className="flex flex-wrap items-center gap-1.5 text-[11px]">
                <span className="text-slate-400">Entities masked:</span>
                {result.entities.map((e, i) => (
                  <span key={`${e}-${i}`} className="rounded bg-teal-50 px-2 py-0.5 font-medium text-teal-600">{e}</span>
                ))}
              </div>
            )}
            <div>
              <div className="mb-1 text-[10px] font-medium uppercase tracking-[0.5px] text-slate-400">Masked content (what the index stores)</div>
              <pre className="max-h-48 overflow-auto whitespace-pre-wrap rounded-md border border-slate-200 bg-slate-50 p-3 text-[12px] leading-relaxed text-slate-700">{result.masked_content}</pre>
            </div>
            <div className="flex items-center gap-2 rounded bg-slate-50 px-3 py-2">
              <span className="text-[11px] font-medium text-slate-400">trace_id:</span>
              <span className="break-all font-mono text-[11px] text-slate-600">{result.trace_id}</span>
            </div>
            <div className="flex justify-end">
              <button onClick={onClose} className="rounded-md bg-teal-600 px-4 py-2 text-[13px] font-medium text-white hover:bg-teal-700">Done</button>
            </div>
          </div>
        ) : (
          <div className="flex flex-col gap-3">
            <div className="flex gap-3">
              <div className="flex-1 min-w-0">
                <label className="mb-1 block text-[11px] font-medium text-slate-500">Document id (assigned by the system)</label>
                <div className="truncate rounded-md border border-slate-200 bg-slate-50 px-3 py-2 font-mono text-[12px] text-slate-500" title={autoId}>
                  {autoId}
                </div>
              </div>
              <div className="flex-1 min-w-0">
                <label htmlFor="ing-src" className="mb-1 block text-[11px] font-medium text-slate-500">Source / department</label>
                <input id="ing-src" value={source} onChange={(e) => setSource(e.target.value)} placeholder="commercial-lending" className={field} />
              </div>
            </div>
            <div>
              <div className="mb-2 inline-flex rounded-md border border-slate-200 p-0.5 text-[11px] font-medium">
                {(["text", "file"] as const).map((m) => (
                  <button
                    key={m}
                    type="button"
                    onClick={() => setMode(m)}
                    aria-pressed={mode === m}
                    className={`rounded px-3 py-1 ${mode === m ? "bg-teal-600 text-white" : "text-slate-500 hover:text-slate-700"}`}
                  >
                    {m === "text" ? "Paste text" : "Upload file"}
                  </button>
                ))}
              </div>
              {mode === "text" ? (
                <textarea id="ing-content" value={content} onChange={(e) => setContent(e.target.value)} rows={6} placeholder="Paste the document text. Any SIN, card or account numbers are detected and vaulted before indexing." className={`${field} resize-y font-mono`} />
              ) : (
                <div>
                  <input
                    id="ing-file"
                    type="file"
                    accept=".pdf,.docx,.txt,.md,application/pdf,text/plain,text/markdown"
                    onChange={(e) => setFile(e.target.files?.[0] ?? null)}
                    className="w-full rounded-md border border-slate-200 bg-white px-3 py-2 text-[12px] text-slate-700 file:mr-3 file:rounded file:border-0 file:bg-teal-50 file:px-3 file:py-1.5 file:text-[12px] file:font-medium file:text-teal-700 hover:file:bg-teal-100"
                  />
                  <p className="mt-1.5 text-[11px] text-slate-400">
                    PDF, DOCX, TXT or MD (max 5 MB). The file is parsed server-side, then any SIN, card or account numbers are detected and vaulted before indexing.
                  </p>
                  {file && (
                    <p className="mt-1 text-[11px] font-medium text-slate-600">
                      Selected: {file.name} ({Math.max(1, Math.round(file.size / 1024))} KB)
                    </p>
                  )}
                </div>
              )}
            </div>
            <div>
              <div className="mb-1.5 flex items-center justify-between">
                <span className="text-[11px] font-medium text-slate-500">Entitlements (RBAC) · who can retrieve this</span>
                <span className="text-[10px] text-slate-400">{roles.length} selected</span>
              </div>
              <div className="flex max-h-28 flex-wrap gap-1.5 overflow-y-auto rounded-md border border-slate-200 bg-slate-50 p-2">
                {ENTITLEMENTS.filter((r) => userRoles.includes(r)).map((r) => (
                  <button
                    key={r}
                    type="button"
                    onClick={() => toggleRole(r)}
                    aria-pressed={roles.includes(r)}
                    className={`rounded px-2.5 py-1 text-[11px] font-medium ${roles.includes(r) ? "bg-teal-600 text-white" : "bg-white text-slate-600 ring-1 ring-slate-200 hover:bg-slate-100"}`}
                  >
                    {r}
                  </button>
                ))}
              </div>
              <p className="mt-1 text-[11px] text-slate-400">You can share a document only with roles you hold.</p>
              {roles.length === 0 && <p className="mt-1 text-[11px] text-amber-600">Pick at least one entitlement.</p>}
            </div>
            {error && <p className="text-[12px] text-red-600">{error}</p>}
            <div className="flex justify-end gap-2">
              <button onClick={onClose} className="rounded-md border border-slate-200 px-4 py-2 text-[13px] font-medium text-slate-600 hover:bg-slate-100">Cancel</button>
              <button
                onClick={submit}
                disabled={submitting || !canSubmit}
                className="rounded-md bg-teal-600 px-4 py-2 text-[13px] font-medium text-white hover:bg-teal-700 disabled:opacity-40"
              >
                {submitting ? "Ingesting..." : "Ingest"}
              </button>
            </div>
          </div>
        )}
      </div>
    </div>
  );
}
