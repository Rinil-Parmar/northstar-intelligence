"use client";

import { useQuery } from "@tanstack/react-query";
import Link from "next/link";
import type { ReactNode } from "react";

import { DashboardHeader } from "@/components/DashboardHeader";
import { Skeleton, SkeletonLines } from "@/components/Skeleton";
import { BudgetWarning } from "@/components/TokenBudget";
import { agentName, changeText } from "@/lib/agents";
import { queries } from "@/lib/queries";
import type { Approval } from "@/lib/types";
import { useLive } from "@/lib/use-live";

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
  up,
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
  up: boolean | undefined; // undefined until the first check
  status: string;
  stats: { value: ReactNode; label: string }[];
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
        <div className={`flex items-center gap-1.5 text-[11px] font-medium ${up === undefined ? "text-slate-500" : up ? "text-emerald-700" : "text-red-600"}`}>
          <span className={`h-1.5 w-1.5 rounded-full ${up === undefined ? "bg-slate-300" : up ? "bg-emerald-600" : "bg-red-600"}`} />
          {up === undefined ? "Checking" : up ? status : "Offline"}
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
        <div className="mt-0.5 text-[11px] text-slate-500">{meta}</div>
      </div>
      <div className={`flex-shrink-0 rounded px-2 py-0.5 text-[11px] font-semibold ${tagClass}`}>{tag}</div>
    </div>
  );
}

function StatTile({ label, value, note, noteClass }: { label: string; value: ReactNode; note: string; noteClass: string }) {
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

export function Dashboard({ user, isCompliance }: { user: { name: string; email: string }; isCompliance: boolean }) {
  const healthQ = useQuery(queries.health());
  const catalogQ = useQuery(queries.catalog());
  const metricsQ = useQuery(queries.metrics());
  const guardrailsQ = useLive(queries.guardrails());
  const registryQ = useQuery(queries.registry());
  const notebooksQ = useQuery(queries.notebooks());
  const reviewsQ = useLive(queries.reviews());
  const pagesQ = useLive(queries.pageReviews());
  const changesQ = useLive({ ...queries.changes(), enabled: isCompliance });

  // A failed check means our own web server did not answer, so nothing behind it can be reached.
  const health = healthQ.data ?? (healthQ.isError ? { harbour: false, lighthouse: false, navigator: false } : undefined);
  const stats = catalogQ.data?.stats;
  const metrics = metricsQ.data;
  const guardrails = guardrailsQ.data?.guardrails;
  const by = metrics?.by_decision;
  const quality = stats?.quality_score;
  // A shape until the first answer arrives, then the number, or a hyphen when the service did not answer.
  const show = (q: { isPending: boolean }, value: number | null | undefined, unit = ""): ReactNode =>
    q.isPending ? <Skeleton className="h-7 w-12" /> : value == null ? "-" : `${value}${unit}`;

  const datasets = show(catalogQ, stats?.documents);
  const requests = show(metricsQ, metrics?.total_requests);
  const blocked = show(metricsQ, by && (by.block ?? 0) + (by.quarantine ?? 0) + (by.halt ?? 0) + (by.budget ?? 0));
  const notebooks = notebooksQ.data ?? [];
  const recentNotebooks = notebooks.slice(0, 4);

  // Only what this person can decide: never their own runs or their own change requests.
  const pending: Approval[] = [
    ...(changesQ.data?.changes ?? [])
      .filter((c) => !c.mine)
      .map((c) => ({
        id: c.id,
        title: changeText(c, guardrails),
        note: `${c.kind === "review" ? "Written" : "Control change asked"} by ${c.proposed_by}`,
        href: c.kind === "review" ? "/lighthouse/evidence" : "/lighthouse",
      })),
    ...(reviewsQ.data?.runs ?? []).map((r) => ({
      id: r.id,
      title: r.question || agentName(r.agent_key),
      note: `${agentName(r.agent_key)} run started by ${r.owner}`,
      href: `/navigator/agents?run=${r.id}`,
    })),
    ...(pagesQ.data?.pages ?? []).map((p) => ({
      id: p.id,
      title: p.title,
      note: `Page written by ${p.owner}`,
      href: `/navigator/pages/${p.id}?version=${p.version}`,
    })),
  ];
  const approvalsLoading = reviewsQ.isPending || pagesQ.isPending || (isCompliance && changesQ.isPending);
  const approvalsFailed = reviewsQ.isError || pagesQ.isError || changesQ.isError;

  const firstName = user.name.split(/\s+/)[0];
  const updatedAt = Math.max(catalogQ.dataUpdatedAt, metricsQ.dataUpdatedAt);

  return (
    <>
      <DashboardHeader
        user={user}
        notebooks={notebooks}
        datasets={catalogQ.data?.datasets ?? []}
        models={registryQ.data?.models ?? []}
        pending={pending}
        noneWaiting={
          approvalsFailed ? "Could not check every approval." : approvalsLoading ? "Checking..." : "You are all caught up."
        }
      />

      {/* Content */}
      <div className="flex flex-1 flex-col gap-6 p-8">
        <div>
          <h1 className="font-display text-[26px] font-bold text-slate-900">
            Welcome back{firstName ? `, ${firstName}` : ""}
          </h1>
          <p className="mt-1 text-sm text-slate-500">Platform overview{updatedAt > 0 && ` · as of ${new Date(updatedAt).toLocaleTimeString([], { hour: "2-digit", minute: "2-digit" })}`}</p>
        </div>

        <BudgetWarning metrics={metrics} />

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
            up={health?.navigator}
            status="Active"
            stats={[
              { value: requests, label: "Requests routed" },
              { value: datasets, label: "Datasets available" },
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
            up={health?.harbour}
            status="Healthy"
            stats={[
              { value: datasets, label: "Datasets" },
              { value: show(catalogQ, quality, "%"), label: "Quality score" },
            ]}
            linkColor="#0F766E"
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
            up={health?.lighthouse}
            status="Secure"
            stats={[
              { value: show(guardrailsQ, guardrails?.length), label: "Guardrails" },
              { value: blocked, label: "Blocked" },
            ]}
            linkColor="#B45309"
            linkLabel="Control panel"
          />
        </div>

        {/* Approvals waiting for you */}
        <div className="flex flex-col gap-4 rounded-lg border border-slate-200 bg-white p-6">
          <div className="flex items-center justify-between">
            <h2 className="flex items-center gap-2 text-[15px] font-semibold text-slate-900">
              Approvals waiting for you
              {pending.length > 0 && (
                <span className="rounded-full bg-red-600 px-2 py-0.5 text-[11px] font-bold text-white">{pending.length}</span>
              )}
            </h2>
          </div>
          {approvalsFailed && (
            <p role="alert" className="py-1 text-[13px] text-red-600">
              Could not check every approval. Something may be waiting for you.
            </p>
          )}
          {approvalsLoading ? (
            <SkeletonLines rows={1} label="Checking for approvals" />
          ) : pending.length === 0 ? (
            !approvalsFailed && <p className="py-1 text-[13px] text-slate-500">Nothing is waiting for you. You are all caught up.</p>
          ) : (
            <div className="flex flex-col">
              {pending.slice(0, 5).map((r, i) => (
                <Link
                  key={r.id}
                  href={r.href}
                  className={`flex items-center gap-3 py-3 ${i === Math.min(pending.length, 5) - 1 ? "" : "border-b border-slate-100"}`}
                >
                  <div className="flex h-8 w-8 flex-shrink-0 items-center justify-center rounded-md bg-amber-50">
                    <svg width="14" height="14" viewBox="0 0 14 14" fill="none" stroke="#D97706" strokeWidth="1.5" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">
                      <path d="M7 4v3l2 1" />
                      <circle cx="7" cy="7" r="5.5" />
                    </svg>
                  </div>
                  <div className="min-w-0 flex-1">
                    <div className="truncate text-[13px] font-medium text-slate-900">{r.title}</div>
                    <div className="mt-0.5 text-[11px] text-amber-700">{r.note}</div>
                  </div>
                  <span className="flex-shrink-0 text-slate-300">{Arrow}</span>
                </Link>
              ))}
            </div>
          )}
        </div>

        {/* Bottom row */}
        <div className="grid grid-cols-[repeat(auto-fit,minmax(min(380px,100%),1fr))] gap-4">
          {/* Recent notebooks */}
          <div className="flex flex-col gap-4 rounded-lg border border-slate-200 bg-white p-6">
            <div className="flex items-center justify-between">
              <h2 className="text-[15px] font-semibold text-slate-900">Recent Notebooks</h2>
              <Link href="/navigator" className="text-xs font-medium text-blue-600">
                View all
              </Link>
            </div>
            <div className="flex flex-col">
              {notebooksQ.isPending ? (
                <SkeletonLines rows={3} label="Loading notebooks" />
              ) : notebooksQ.isError && !notebooksQ.data ? (
                <p className="py-3 text-[13px] text-red-600">Could not load your notebooks.</p>
              ) : recentNotebooks.length === 0 ? (
                <p className="py-3 text-[13px] text-slate-500">No notebooks yet. Open Navigator to start one.</p>
              ) : (
                recentNotebooks.map((n, i) => (
                  <Link key={n.id} href={`/navigator?nb=${n.id}`} className="-mx-2 rounded-md px-2 hover:bg-slate-50">
                    <NotebookRow
                      title={n.title}
                      meta={`${n.message_count} ${n.message_count === 1 ? "message" : "messages"} · ${fmtWhen(n.updated_at)}`}
                      tag="Notebook"
                      tagClass="bg-blue-100 text-blue-700"
                      iconBg="bg-blue-50"
                      icon={lineIcon("#2563EB")}
                      last={i === recentNotebooks.length - 1}
                    />
                  </Link>
                ))
              )}
            </div>
          </div>

          {/* System health */}
          <div className="flex flex-col gap-4 rounded-lg border border-slate-200 bg-white p-6">
            <h2 className="text-[15px] font-semibold text-slate-900">System Health</h2>
            <div className="grid grid-cols-[repeat(auto-fit,minmax(min(140px,100%),1fr))] gap-3">
              <StatTile label="Datasets" value={datasets} note="trusted catalog" noteClass="text-slate-500" />
              <StatTile label="Chunks Indexed" value={show(catalogQ, stats?.chunks)} note="retrievable" noteClass="text-slate-500" />
              <StatTile label="Requests" value={requests} note="routed via Lighthouse" noteClass="text-slate-500" />
              <StatTile label="PII Vaulted" value={show(catalogQ, stats?.pii_tokens)} note="reversible tokens" noteClass="text-emerald-700" />
            </div>
            <div className="mt-1 flex items-center gap-2 rounded-md bg-slate-100 px-3 py-2.5">
              <svg width="14" height="14" viewBox="0 0 14 14" fill="none" stroke="#64748B" strokeWidth="1.5" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">
                <path d="M7 1l5 2v4c0 3-2 5-5 6-3-1-5-3-5-6V3l5-2z" />
              </svg>
              <span className="text-[11px] text-slate-600">{guardrails?.length ?? "-"} guardrails active</span>
              <div className="flex-1" />
              <span className="text-[11px] text-slate-600">Immutable audit log (OSFI E-23)</span>
            </div>
          </div>
        </div>
      </div>
    </>
  );
}
