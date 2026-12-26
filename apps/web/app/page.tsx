import Link from "next/link";
import type { ReactNode } from "react";

import { getSession } from "@/lib/auth";
import { PILLARS } from "@/lib/pillars";
import type { CatalogResponse, GuardrailsResponse, MetricsResponse, NotebookSummary } from "@/lib/types";

export const dynamic = "force-dynamic";

async function getJson<T>(url: string, headers?: Record<string, string>): Promise<T | null> {
  try {
    const r = await fetch(url, { cache: "no-store", headers });
    if (!r.ok) return null;
    return (await r.json()) as T;
  } catch {
    return null;
  }
}

// Plain hyphen, never a long dash, when a number is not available yet.
const fmt = (n: number | null | undefined): string => (n === null || n === undefined ? "-" : String(n));

function fmtWhen(iso: string | null): string {
  if (!iso) return "";
  const then = new Date(iso).getTime();
  if (Number.isNaN(then)) return "";
  const s = Math.max(0, Math.floor((Date.now() - then) / 1000));
  if (s < 60) return "just now";
  const m = Math.floor(s / 60);
  if (m < 60) return `${m}m ago`;
  const h = Math.floor(m / 60);
  if (h < 24) return `${h}h ago`;
  const d = Math.floor(h / 24);
  return d < 7 ? `${d}d ago` : new Date(iso).toLocaleDateString();
}

const Arrow = (
  <svg width="14" height="14" viewBox="0 0 14 14" fill="none" stroke="currentColor" strokeWidth="1.5" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">
    <path d="M5 3l4 4-4 4" />
  </svg>
);

function PillarCard({
  href,
  icon,
  iconBg,
  name,
  sub,
  status,
  stats,
  linkColor,
  linkLabel,
}: {
  href: string;
  icon: ReactNode;
  iconBg: string;
  name: string;
  sub: string;
  status: string;
  stats: { value: string; label: string }[];
  linkColor: string;
  linkLabel: string;
}) {
  return (
    <div className="flex flex-col gap-5 rounded-lg border border-slate-200 bg-white p-6">
      <div className="flex items-center justify-between">
        <div className="flex items-center gap-2.5">
          <div className={`flex h-9 w-9 flex-shrink-0 items-center justify-center rounded-lg ${iconBg}`}>{icon}</div>
          <div>
            <div className="text-[15px] font-semibold text-slate-900">{name}</div>
            <div className="text-xs text-slate-500">{sub}</div>
          </div>
        </div>
        <div className="flex items-center gap-1.5 text-[11px] font-medium text-emerald-600">
          <span className="h-1.5 w-1.5 rounded-full bg-emerald-600" />
          {status}
        </div>
      </div>
      <div className="flex gap-8">
        {stats.map((s) => (
          <div key={s.label}>
            <div className="font-display text-[28px] font-bold leading-none text-slate-900">{s.value}</div>
            <div className="mt-1 text-xs text-slate-500">{s.label}</div>
          </div>
        ))}
      </div>
      <Link href={href} className="flex items-center gap-1.5 text-[13px] font-medium" style={{ color: linkColor }}>
        {linkLabel}
        {Arrow}
      </Link>
    </div>
  );
}

function NotebookRow({
  title,
  meta,
  tag,
  tagClass,
  iconBg,
  icon,
  last,
}: {
  title: string;
  meta: string;
  tag: string;
  tagClass: string;
  iconBg: string;
  icon: ReactNode;
  last?: boolean;
}) {
  return (
    <div className={`flex items-center gap-3 py-3 ${last ? "" : "border-b border-slate-100"}`}>
      <div className={`flex h-8 w-8 flex-shrink-0 items-center justify-center rounded-md ${iconBg}`}>{icon}</div>
      <div className="min-w-0 flex-1">
        <div className="truncate text-[13px] font-medium text-slate-900">{title}</div>
        <div className="mt-0.5 text-[11px] text-slate-400">{meta}</div>
      </div>
      <div className={`flex-shrink-0 rounded px-2 py-0.5 text-[10px] font-semibold ${tagClass}`}>{tag}</div>
    </div>
  );
}

function StatTile({ label, value, note, noteClass }: { label: string; value: string; note: string; noteClass: string }) {
  return (
    <div className="flex flex-col gap-1 rounded-lg bg-slate-50 p-4">
      <div className="text-[11px] font-medium uppercase tracking-[0.5px] text-slate-500">{label}</div>
      <div className="font-display text-2xl font-bold leading-tight text-slate-900">{value}</div>
      <div className={`mt-0.5 text-[11px] ${noteClass}`}>{note}</div>
    </div>
  );
}

const lineIcon = (stroke: string) => (
  <svg width="14" height="14" viewBox="0 0 14 14" fill="none" stroke={stroke} strokeWidth="1.5" strokeLinecap="round" aria-hidden="true">
    <path d="M2 3h10M2 7h6M2 11h8" />
  </svg>
);

export default async function DashboardPage() {
  const [catalog, metrics, guardrails] = await Promise.all([
    getJson<CatalogResponse>(`${PILLARS.harbour}/catalog`),
    getJson<MetricsResponse>(`${PILLARS.lighthouse}/v1/metrics`),
    getJson<GuardrailsResponse>(`${PILLARS.lighthouse}/v1/guardrails`),
  ]);

  const datasets = catalog?.stats.documents ?? null;
  const chunks = catalog?.stats.chunks ?? null;
  const piiVault = catalog?.stats.pii_tokens ?? null;
  const quality = catalog?.stats.quality_score ?? null;
  const requests = metrics?.total_requests ?? null;
  const blocked = metrics
    ? (metrics.by_decision.block ?? 0) + (metrics.by_decision.quarantine ?? 0) + (metrics.by_decision.halt ?? 0)
    : null;
  const guardrailCount = guardrails?.guardrails.length ?? null;

  const session = await getSession();
  const notebooks = session
    ? (await getJson<NotebookSummary[]>(`${PILLARS.navigator}/v1/notebooks`, { "x-ns-user": session.email })) ?? []
    : [];
  const recentNotebooks = notebooks.slice(0, 4);

  return (
    <>
      {/* Top bar */}
      <header className="flex items-center gap-4 border-b border-slate-200 bg-white px-8 py-3.5">
        <div className="relative w-full max-w-[480px]">
          <label htmlFor="global-search" className="sr-only">
            Search
          </label>
          <input
            id="global-search"
            type="text"
            placeholder="Search notebooks, data, models..."
            className="w-full rounded-lg border border-slate-200 bg-slate-50 py-2.5 pl-10 pr-4 text-[13px] text-slate-900 outline-none focus-visible:ring-2 focus-visible:ring-blue-500"
          />
          <svg className="pointer-events-none absolute left-3.5 top-1/2 -translate-y-1/2" width="16" height="16" viewBox="0 0 16 16" fill="none" stroke="#94A3B8" strokeWidth="1.5" strokeLinecap="round" aria-hidden="true">
            <circle cx="6.5" cy="6.5" r="4.5" />
            <path d="M10 10l4 4" />
          </svg>
        </div>
        <div className="flex-1" />
        <button aria-label="Notifications" className="flex h-9 w-9 items-center justify-center rounded-lg border border-slate-200 bg-white">
          <svg width="16" height="16" viewBox="0 0 16 16" fill="none" stroke="#64748B" strokeWidth="1.5" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">
            <path d="M12 5.5a4 4 0 00-8 0c0 4.5-2 6-2 6h12s-2-1.5-2-6" />
            <path d="M9.15 13.5a1.33 1.33 0 01-2.3 0" />
          </svg>
        </button>
        <div className="flex h-8 w-8 items-center justify-center rounded-md bg-blue-600 text-xs font-semibold text-white">RP</div>
      </header>

      {/* Content */}
      <div className="flex flex-1 flex-col gap-6 p-8">
        <div className="flex flex-wrap items-end justify-between gap-3">
          <div>
            <h1 className="font-display text-[26px] font-bold text-slate-900">Welcome back</h1>
            <p className="mt-1 text-sm text-slate-500">Platform overview · Last updated 2 min ago</p>
          </div>
          <button className="rounded-md bg-blue-600 px-[18px] py-2.5 text-[13px] font-medium text-white hover:bg-blue-800">
            New Notebook
          </button>
        </div>

        {/* Pillar cards */}
        <div className="grid grid-cols-[repeat(auto-fit,minmax(min(300px,100%),1fr))] gap-4">
          <PillarCard
            href="/navigator"
            iconBg="bg-blue-50"
            icon={
              <svg width="18" height="18" viewBox="0 0 18 18" fill="none" stroke="#2563EB" strokeWidth="1.5" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">
                <path d="M3 4h12a1 1 0 011 1v7a1 1 0 01-1 1H6.5L3 16V5a1 1 0 011-1z" />
              </svg>
            }
            name="Navigator"
            sub="AI Workspace"
            status={metrics ? "Active" : "Offline"}
            stats={[
              { value: fmt(requests), label: "Requests routed" },
              { value: fmt(datasets), label: "Datasets available" },
            ]}
            linkColor="#2563EB"
            linkLabel="Open workspace"
          />
          <PillarCard
            href="/harbour"
            iconBg="bg-teal-50"
            icon={
              <svg width="18" height="18" viewBox="0 0 18 18" fill="none" stroke="#0D9488" strokeWidth="1.5" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">
                <ellipse cx="9" cy="4.5" rx="6" ry="2.5" />
                <path d="M3 4.5v9c0 1.38 2.69 2.5 6 2.5s6-1.12 6-2.5v-9" />
                <path d="M3 9c0 1.38 2.69 2.5 6 2.5s6-1.12 6-2.5" />
              </svg>
            }
            name="Harbour"
            sub="Data Foundation"
            status={catalog ? "Healthy" : "Offline"}
            stats={[
              { value: fmt(datasets), label: "Datasets" },
              { value: quality === null ? "-" : `${quality}%`, label: "Quality score" },
            ]}
            linkColor="#0D9488"
            linkLabel="View catalog"
          />
          <PillarCard
            href="/lighthouse"
            iconBg="bg-amber-50"
            icon={
              <svg width="18" height="18" viewBox="0 0 18 18" fill="none" stroke="#D97706" strokeWidth="1.5" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">
                <path d="M9 2l6 2.5v4.5c0 3.87-2.63 6.56-6 7.88C5.63 15.56 3 12.87 3 9V4.5L9 2z" />
              </svg>
            }
            name="Lighthouse"
            sub="Control Plane"
            status={metrics || guardrails ? "Secure" : "Offline"}
            stats={[
              { value: fmt(guardrailCount), label: "Guardrails" },
              { value: fmt(blocked), label: "Blocked" },
            ]}
            linkColor="#D97706"
            linkLabel="Control panel"
          />
        </div>

        {/* Bottom row */}
        <div className="grid grid-cols-[repeat(auto-fit,minmax(min(380px,100%),1fr))] gap-4">
          {/* Recent notebooks */}
          <div className="flex flex-col gap-4 rounded-lg border border-slate-200 bg-white p-6">
            <div className="flex items-center justify-between">
              <h2 className="text-[15px] font-semibold text-slate-900">Recent Notebooks</h2>
              <Link href="/navigator" className="text-xs font-medium">
                View all
              </Link>
            </div>
            <div className="flex flex-col">
              {recentNotebooks.length === 0 ? (
                <p className="py-3 text-[13px] text-slate-400">No notebooks yet. Open Navigator to start one.</p>
              ) : (
                recentNotebooks.map((n, i) => (
                  <NotebookRow
                    key={n.id}
                    title={n.title}
                    meta={`${n.message_count} ${n.message_count === 1 ? "message" : "messages"} · ${fmtWhen(n.updated_at)}`}
                    tag="Notebook"
                    tagClass="bg-blue-100 text-blue-700"
                    iconBg="bg-blue-50"
                    icon={lineIcon("#2563EB")}
                    last={i === recentNotebooks.length - 1}
                  />
                ))
              )}
            </div>
          </div>

          {/* System health */}
          <div className="flex flex-col gap-4 rounded-lg border border-slate-200 bg-white p-6">
            <h2 className="text-[15px] font-semibold text-slate-900">System Health</h2>
            <div className="grid grid-cols-[repeat(auto-fit,minmax(min(140px,100%),1fr))] gap-3">
              <StatTile label="Datasets" value={fmt(datasets)} note="trusted catalog" noteClass="text-slate-500" />
              <StatTile label="Chunks Indexed" value={fmt(chunks)} note="retrievable" noteClass="text-slate-500" />
              <StatTile label="Requests" value={fmt(requests)} note="routed via Lighthouse" noteClass="text-slate-500" />
              <StatTile label="PII Vaulted" value={fmt(piiVault)} note="reversible tokens" noteClass="text-emerald-600" />
            </div>
            <div className="mt-1 flex items-center gap-2 rounded-md bg-slate-100 px-3 py-2.5">
              <svg width="14" height="14" viewBox="0 0 14 14" fill="none" stroke="#64748B" strokeWidth="1.5" strokeLinecap="round" aria-hidden="true">
                <path d="M7 1v12M1 7h12" />
              </svg>
              <span className="font-mono text-[11px] text-slate-500">trace_id: ns-dash-live</span>
              <div className="flex-1" />
              <span className="text-[11px] text-slate-500">OSFI E-23 compliant</span>
            </div>
          </div>
        </div>
      </div>
    </>
  );
}
