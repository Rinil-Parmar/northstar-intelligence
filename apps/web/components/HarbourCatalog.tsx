"use client";

import { useState } from "react";

import { RoleSelect } from "@/components/RoleSelect";
import { useRole } from "@/lib/store";
import type { SearchResponse } from "@/lib/types";

type Domain = "Lending" | "Risk" | "Compliance" | "Market Data";

const DOMAIN_CLASS: Record<Domain, string> = {
  Lending: "bg-blue-50 text-blue-700",
  Risk: "bg-red-50 text-red-600",
  Compliance: "bg-orange-50 text-orange-700",
  "Market Data": "bg-violet-50 text-violet-600",
};

const DATASETS: {
  id: string;
  desc: string;
  domain: Domain;
  quality: number;
  pii: "Vaulted" | "N/A";
  rbac: string;
  updated: string;
}[] = [
  { id: "comm_lending_q4_2026", desc: "Commercial lending portfolio · 2.4M rows", domain: "Lending", quality: 98, pii: "Vaulted", rbac: "L3 — Analyst+", updated: "4h ago" },
  { id: "retail_mortgages_2026", desc: "Residential mortgage book · 8.1M rows", domain: "Lending", quality: 95, pii: "Vaulted", rbac: "L2 — Manager+", updated: "1d ago" },
  { id: "osfi_e23_model_registry", desc: "Regulatory model inventory · 342 rows", domain: "Compliance", quality: 100, pii: "N/A", rbac: "L1 — All Staff", updated: "3d ago" },
  { id: "fx_market_realtime", desc: "FX rates & derivatives · Streaming", domain: "Market Data", quality: 93, pii: "N/A", rbac: "L3 — Analyst+", updated: "Live" },
  { id: "aml_transactions_2026", desc: "AML screening results · 14.2M rows", domain: "Risk", quality: 97, pii: "Vaulted", rbac: "L4 — Compliance", updated: "12h ago" },
  { id: "credit_scores_bureau", desc: "Bureau scores & history · 5.6M rows", domain: "Risk", quality: 91, pii: "Vaulted", rbac: "L2 — Manager+", updated: "2d ago" },
];

const STATS = [
  { label: "Datasets", value: "1,247" },
  { label: "Quality Score", value: "96.2%" },
  { label: "PII Vaulted", value: "34.8K" },
  { label: "Pipelines Active", value: "89" },
];

const FILTERS = ["All", "Lending", "Risk", "Compliance", "Market Data"];

const LINEAGE = [
  { label: "Source", node: "Core Banking DB", tint: "bg-slate-50 border-slate-200", labelColor: "text-slate-400" },
  { label: "Ingestion", node: "Quality Gates", tint: "bg-slate-50 border-slate-200", labelColor: "text-slate-400" },
  { label: "PII Vault", node: "Presidio + SIN", tint: "bg-teal-50 border-teal-200", labelColor: "text-teal-600" },
  { label: "Catalog", node: "pgvector + BM25", tint: "bg-slate-50 border-slate-200", labelColor: "text-slate-400" },
  { label: "Consumer", node: "Navigator RBAC", tint: "bg-blue-50 border-blue-200", labelColor: "text-blue-600" },
];

function QualityBar({ q }: { q: number }) {
  const good = q >= 92;
  return (
    <div className="flex items-center gap-1.5">
      <div className="h-1 w-10 overflow-hidden rounded bg-slate-200">
        <div className={`h-full rounded ${good ? "bg-emerald-600" : "bg-amber-600"}`} style={{ width: `${q}%` }} />
      </div>
      <span className={`text-[11px] font-medium ${good ? "text-emerald-600" : "text-amber-600"}`}>{q}%</span>
    </div>
  );
}

export function HarbourCatalog() {
  const role = useRole((s) => s.role);
  const [query, setQuery] = useState("");
  const [loading, setLoading] = useState(false);
  const [result, setResult] = useState<SearchResponse | null>(null);
  const [error, setError] = useState<string | null>(null);

  async function search() {
    const q = query.trim();
    if (!q || loading) return;
    setLoading(true);
    setError(null);
    try {
      const r = await fetch("/api/search", {
        method: "POST",
        headers: { "content-type": "application/json" },
        body: JSON.stringify({ query: q, roles: [role], top_k: 5 }),
      });
      const data = await r.json();
      if (!r.ok) setError(`Request failed (${r.status})`);
      else setResult(data as SearchResponse);
    } catch {
      setError("Could not reach the Harbour service. Is the local stack running?");
    } finally {
      setLoading(false);
    }
  }

  const th = "sticky top-0 bg-[#FAFBFC] border-b border-slate-200 px-3.5 py-3 text-left text-[10px] font-semibold uppercase tracking-[0.5px] text-slate-400";

  return (
    <div className="flex min-h-screen flex-col">
      {/* Header */}
      <header className="flex flex-wrap items-center gap-3 border-b border-slate-200 bg-white px-6 py-3">
        <h1 className="font-display text-base font-semibold text-slate-900">Harbour</h1>
        <div className="h-5 w-px bg-slate-200" />
        <span className="text-[13px] text-slate-500">Data Catalog</span>
        <div className="flex-1" />
        <RoleSelect />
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
        <button className="flex items-center gap-1.5 rounded-md bg-teal-600 px-3.5 py-2 text-xs font-medium text-white hover:bg-teal-700">
          <svg width="14" height="14" viewBox="0 0 14 14" fill="none" stroke="currentColor" strokeWidth="1.5" strokeLinecap="round" aria-hidden="true">
            <path d="M7 3v8M3 7h8" />
          </svg>
          Ingest Dataset
        </button>
      </header>

      {/* Stats */}
      <div className="flex flex-wrap gap-4 border-b border-slate-200 bg-white px-6 py-5">
        {STATS.map((s) => (
          <div key={s.label} className="min-w-[140px] flex-1 rounded-lg bg-teal-50 px-4 py-3.5">
            <div className="text-[11px] font-medium uppercase tracking-[0.5px] text-teal-600">{s.label}</div>
            <div className="mt-1 font-display text-2xl font-bold text-slate-900">{s.value}</div>
          </div>
        ))}
      </div>

      {/* Filters */}
      <div className="flex flex-wrap items-center gap-2 border-b border-slate-200 bg-white px-6 py-3.5">
        <span className="text-xs font-medium text-slate-500">Filter:</span>
        {FILTERS.map((f, i) => (
          <button
            key={f}
            className={`rounded px-3 py-1.5 text-[11px] font-medium ${
              i === 0 ? "bg-teal-600 text-white" : "bg-slate-100 text-slate-600 hover:bg-slate-200"
            }`}
          >
            {f}
          </button>
        ))}
        <div className="flex-1" />
        <span className="text-[11px] text-slate-400">Showing 6 of 1,247</span>
      </div>

      <div className="flex-1 px-6 pb-6">
        {/* Live retrieval results */}
        {(result || error || loading) && (
          <div className="mt-5 rounded-lg border border-slate-200 bg-white p-5">
            <div className="mb-3 flex items-center gap-2">
              <div className="font-display text-sm font-semibold text-slate-900">Retrieval results</div>
              <span className="rounded bg-blue-100 px-2 py-0.5 text-[10px] font-semibold text-blue-700">live · as {role}</span>
            </div>
            {loading && <p className="text-[13px] text-slate-500">Searching the trusted index...</p>}
            {error && <p className="text-[13px] text-red-600">{error}</p>}
            {result && result.hits.length === 0 && (
              <p className="text-[13px] text-slate-500">No chunks you are entitled to see match that query.</p>
            )}
            {result && result.hits.length > 0 && (
              <div className="divide-y divide-slate-100">
                {result.hits.map((h) => (
                  <div key={`${h.doc_id}-${h.chunk_index}`} className="py-3">
                    <div className="mb-1 flex items-center justify-between text-[11px]">
                      <span className="font-mono text-teal-600">
                        {h.doc_id} #chunk{h.chunk_index}
                      </span>
                      <span className="text-slate-500">
                        score <span className="font-mono tabular-nums text-slate-900">{h.score.toFixed(4)}</span>
                      </span>
                    </div>
                    <p className="text-[13px] leading-relaxed text-slate-800">{h.content}</p>
                  </div>
                ))}
              </div>
            )}
          </div>
        )}

        {/* Catalog table */}
        <table className="mt-5 w-full border-separate border-spacing-0 text-[13px]">
          <thead>
            <tr>
              <th className={th}>Dataset</th>
              <th className={th}>Domain</th>
              <th className={th}>Quality</th>
              <th className={th}>PII</th>
              <th className={th}>RBAC</th>
              <th className={th}>Updated</th>
            </tr>
          </thead>
          <tbody>
            {DATASETS.map((d) => (
              <tr key={d.id} className="cursor-pointer hover:bg-slate-50">
                <td className="border-b border-slate-100 p-3.5">
                  <div className="font-semibold text-slate-900">{d.id}</div>
                  <div className="mt-0.5 text-[11px] text-slate-400">{d.desc}</div>
                </td>
                <td className="border-b border-slate-100 p-3.5">
                  <span className={`rounded px-2 py-0.5 text-[11px] font-medium ${DOMAIN_CLASS[d.domain]}`}>{d.domain}</span>
                </td>
                <td className="border-b border-slate-100 p-3.5">
                  <QualityBar q={d.quality} />
                </td>
                <td className="border-b border-slate-100 p-3.5">
                  <span className={`rounded px-2 py-0.5 text-[11px] font-medium ${d.pii === "Vaulted" ? "bg-green-50 text-emerald-600" : "bg-slate-100 text-slate-500"}`}>
                    {d.pii}
                  </span>
                </td>
                <td className="border-b border-slate-100 p-3.5 text-[11px] text-slate-600">{d.rbac}</td>
                <td className="border-b border-slate-100 p-3.5 text-[11px] text-slate-500">{d.updated}</td>
              </tr>
            ))}
          </tbody>
        </table>

        {/* Lineage */}
        <div className="mt-6 rounded-lg border border-slate-200 bg-white p-5">
          <div className="mb-4 flex items-center justify-between">
            <div>
              <div className="font-display text-[15px] font-semibold text-slate-900">Data Lineage</div>
              <div className="mt-0.5 text-xs text-slate-500">comm_lending_q4_2026</div>
            </div>
            <div className="flex gap-1.5">
              <div className="rounded bg-teal-50 px-2.5 py-1 text-[11px] font-medium text-teal-600">BM25 Indexed</div>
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
            <span className="text-[11px] font-medium text-slate-400">trace_id:</span>
            <span className="font-mono text-[11px] text-slate-600">ns-hrb-ingest-20261214-1430</span>
          </div>
        </div>
      </div>
    </div>
  );
}
