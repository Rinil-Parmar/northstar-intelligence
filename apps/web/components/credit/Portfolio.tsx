"use client";

import { useQuery } from "@tanstack/react-query";
import Link from "next/link";
import { useDeferredValue, useState } from "react";

import { CreditTabs } from "@/components/credit/CreditTabs";
import { day, OutcomeTag } from "@/components/credit/words";
import { Pager } from "@/components/Pager";
import { StatusTag } from "@/components/pages/status";
import { SkeletonLines } from "@/components/Skeleton";
import { ApiError, queries } from "@/lib/queries";
import type { CreditBorrower, CreditPortfolioView, CreditWatch } from "@/lib/types";

const VIEWS: { key: CreditPortfolioView; label: string; tone: string; empty: string }[] = [
  { key: "all", label: "Borrowers", tone: "text-slate-900", empty: "No borrowers yet. They show up here once someone starts a credit review you can open." },
  { key: "breach", label: "Limit broken", tone: "text-red-700", empty: "No borrower has a broken limit." },
  { key: "watch", label: "Close or heading there", tone: "text-amber-800", empty: "No borrower is close to a limit or heading for one." },
  { key: "due", label: "Review due", tone: "text-amber-800", empty: "No review is overdue or due in the next 60 days." },
  { key: "memo", label: "Memo to approve", tone: "text-blue-700", empty: "No credit memo is waiting for approval." },
  { key: "open", label: "Not confirmed yet", tone: "text-slate-700", empty: "Every borrower has a confirmed review." },
];

export function Portfolio() {
  const [view, setView] = useState<CreditPortfolioView>("all");
  const [page, setPage] = useState(1);
  const [search, setSearch] = useState("");
  const { data, isPending, isError, error } = useQuery(queries.creditPortfolio(view, page, useDeferredValue(search.trim())));

  return (
    <div className="flex-1 overflow-y-auto bg-slate-50">
      <div className="mx-auto w-full max-w-5xl px-4 py-8 sm:px-6">
        <h2 className="font-display text-xl font-semibold text-slate-900">Portfolio</h2>
        <p className="mt-1 max-w-xl text-[13px] leading-5 text-slate-600">
          Every borrower you have access to, the ones to worry about first. It shows confirmed figures only.
        </p>

        <div className="mt-6 flex flex-wrap items-center justify-between gap-3">
          <CreditTabs />
          <input
            type="search"
            aria-label="Search by borrower"
            placeholder="Search by borrower..."
            value={search}
            onChange={(e) => {
              setSearch(e.target.value);
              setPage(1);
            }}
            className="w-60 rounded-md border border-slate-300 bg-white px-3 py-2 text-[13px] text-slate-900 outline-none focus-visible:ring-2 focus-visible:ring-blue-500"
          />
        </div>

        <div role="group" aria-label="Show only" className="mt-4 grid grid-cols-2 gap-2 sm:grid-cols-3 lg:grid-cols-6">
          {VIEWS.map((v) => (
            <button
              key={v.key}
              aria-pressed={view === v.key}
              onClick={() => {
                setView(v.key);
                setPage(1);
              }}
              className={`rounded-lg border bg-white px-3 py-2.5 text-left focus-visible:ring-2 focus-visible:ring-blue-500 ${
                view === v.key ? "border-slate-900 ring-1 ring-slate-900" : "border-slate-200 hover:border-slate-400"
              }`}
            >
              <span className={`block font-display text-xl font-bold tabular-nums ${data?.counts[v.key] ? v.tone : "text-slate-500"}`}>
                {data ? data.counts[v.key] : "-"}
              </span>
              <span className="mt-0.5 block text-[12px] leading-4 text-slate-600">{v.label}</span>
            </button>
          ))}
        </div>

        <div className="mt-3 overflow-hidden rounded-lg border border-slate-200 bg-white">
          {isPending ? (
            <div className="p-4">
              <SkeletonLines rows={5} className="h-16" label="Loading the portfolio" />
            </div>
          ) : isError ? (
            <p role="alert" className="p-6 text-[13px] text-red-700">
              {(error instanceof ApiError && error.reason) || "Could not load the portfolio. Is the Navigator service running?"}
            </p>
          ) : data.borrowers.length === 0 ? (
            <p className="px-6 py-12 text-center text-[13px] leading-5 text-slate-600">
              {search.trim() ? "No borrower you have access to matches that." : VIEWS.find((v) => v.key === view)?.empty}
            </p>
          ) : (
            <ul className="divide-y divide-slate-100">
              {data.borrowers.map((b) => (
                <Row key={b.review_id} b={b} />
              ))}
            </ul>
          )}
        </div>
        {data && <Pager label="Borrowers" page={page} total={data.total} onPage={setPage} />}
      </div>
    </div>
  );
}

function Row({ b }: { b: CreditBorrower }) {
  return (
    <li className="grid gap-x-6 gap-y-3 px-5 py-4 md:grid-cols-[minmax(0,1fr)_150px_130px]">
      <div className="min-w-0">
        <Link href={`/navigator/credit-reviews/${b.review_id}`} className="text-[14px] font-medium">
          {b.borrower}
        </Link>
        <p className="mt-0.5 truncate text-[12px] text-slate-500">
          {b.year ? `Fiscal ${b.year} · ` : ""}
          {b.owner}
          {b.in_progress && (
            <>
              {" · "}
              <Link href={`/navigator/credit-reviews/${b.in_progress}`}>newer review being worked on</Link>
            </>
          )}
        </p>
        <Findings b={b} />
      </div>
      <Cell label="Credit memo">
        {b.memo ? (
          <>
            <Link href={`/navigator/pages/${b.memo.page_id}`} aria-label={`Credit memo of ${b.borrower}`} className="rounded focus-visible:ring-2 focus-visible:ring-blue-500">
              <StatusTag status={b.memo.status} />
            </Link>
            {!b.memo.current && <span className="mt-1 block text-[12px] text-red-700">For older figures</span>}
          </>
        ) : (
          // A colleague's unsent draft is private, so this cannot say whether one was started.
          <span className="text-slate-500">Not sent yet</span>
        )}
      </Cell>
      <Cell label="Next review">
        {b.next_due ? (
          <>
            <span className={b.overdue ? "font-semibold text-red-700" : "text-slate-900"}>{day(b.next_due)}</span>
            {b.due_soon && <span className={`block text-[12px] ${b.overdue ? "text-red-700" : "text-amber-800"}`}>{b.overdue ? "Overdue" : "Due soon"}</span>}
          </>
        ) : (
          <span className="text-slate-500">Not set</span>
        )}
      </Cell>
    </li>
  );
}

function Cell({ label, children }: { label: string; children: React.ReactNode }) {
  return (
    <div className="text-[13px]">
      <div className="mb-1 text-[12px] text-slate-500">{label}</div>
      {children}
    </div>
  );
}

function Findings({ b }: { b: CreditBorrower }) {
  if (b.level === "open") return <p className="mt-2 text-[13px] text-slate-600">The figures are not confirmed yet, so there is nothing to show.</p>;
  if (b.level === "altered") {
    return <p className="mt-2 text-[13px] font-medium text-red-700">This review is no longer what was confirmed, so its results are not shown. Tell Compliance.</p>;
  }
  const rest = [b.unknown > 0 && `${b.unknown} could not be checked`, b.by_hand > 0 && `${b.by_hand} to check by hand`].filter(Boolean).join(", ");
  return (
    <>
      {b.watch.length > 0 ? (
        <ul className="mt-2.5 flex flex-col gap-2">
          {b.watch.map((x) => (
            <Watch key={x.id} x={x} />
          ))}
        </ul>
      ) : (
        b.unknown === 0 && <p className="mt-2 text-[13px] text-emerald-800">Within every limit we can check.</p>
      )}
      {b.better + b.worse > 0 && (
        <p className="mt-2 text-[12px] text-slate-600">
          Ratios next to the year before: {[b.worse > 0 && `${b.worse} worse`, b.better > 0 && `${b.better} better`].filter(Boolean).join(", ")}.
        </p>
      )}
      {rest && <p className="mt-2 text-[12px] text-slate-500">Limits: {rest}.</p>}
    </>
  );
}

function Watch({ x }: { x: CreditWatch }) {
  return (
    <li className="flex flex-wrap items-baseline gap-x-2 gap-y-1 text-[13px] leading-5 text-slate-700">
      {x.outcome === "pass" ? (
        <span className="rounded bg-amber-50 px-2 py-0.5 text-[11px] font-semibold text-amber-800">Heading for limit</span>
      ) : (
        <OutcomeTag outcome={x.outcome} />
      )}
      <span className="font-medium text-slate-900">{x.name}</span>
      <span className="tabular-nums">
        {x.actual ?? "no ratio"}, {x.kind === "min" ? "at least" : "at most"} {x.printed ?? x.value}
        {x.before && `. Last year ${x.before}`}
        {x.heading && ". Another year like this breaks it"}.
      </span>
      {x.actual === null && x.why && <span className="text-slate-600">{x.why}</span>}
    </li>
  );
}
