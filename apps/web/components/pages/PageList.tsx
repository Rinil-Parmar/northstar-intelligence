"use client";

import { useQuery, useQueryClient } from "@tanstack/react-query";
import Link from "next/link";
import { useRouter } from "next/navigation";
import { useDeferredValue, useState } from "react";

import { Pager } from "@/components/Pager";
import { BUTTON, StatusTag, when } from "@/components/pages/status";
import { SkeletonLines } from "@/components/Skeleton";
import { useToast } from "@/components/Toast";
import { queries, reasonOf, refreshPages } from "@/lib/queries";
import type { PageListView, PageSummary } from "@/lib/types";
import { useLive } from "@/lib/use-live";

const VIEWS: { key: PageListView; label: string; empty: string }[] = [
  { key: "mine", label: "My pages", empty: "You have not written a page yet. Start one, and it saves as you type." },
  { key: "review", label: "To review", empty: "Nothing is waiting for you. Pages show up here when a colleague asks for approval and you can read all of their sources." },
  { key: "approved", label: "Approved", empty: "No approved pages yet that you have access to." },
];

function detail(p: PageSummary, view: PageListView): string {
  const sources = p.doc_ids.length === 0 ? "no source documents" : p.doc_ids.length === 1 ? p.doc_ids[0] : `${p.doc_ids.length} source documents`;
  const who = p.mine ? "You" : p.owner;
  if (view === "review") return `${who} · asked ${when(p.at)} · ${sources}`;
  if (view === "approved") return `${who} · approved by ${p.decided_by} on ${when(p.at)} · ${sources}`;
  return `Version ${p.version} · ${when(p.at)} · ${sources}`;
}

export function PageList() {
  const { toast } = useToast();
  const router = useRouter();
  const qc = useQueryClient();
  const [view, setView] = useState<PageListView>("mine");
  const [page, setPage] = useState(1);
  const [search, setSearch] = useState("");
  const [creating, setCreating] = useState(false);
  const { data, isPending, isError, error } = useQuery(queries.pages(view, page, useDeferredValue(search.trim())));
  const waiting = useLive(queries.pageReviews()).data?.total ?? 0;
  const now = VIEWS.find((v) => v.key === view) ?? VIEWS[0];

  async function create() {
    setCreating(true);
    try {
      const r = await fetch("/api/pages", { method: "POST" });
      if (!r.ok) throw new Error(await reasonOf(r));
      const { id } = await r.json();
      void refreshPages(qc);
      router.push(`/navigator/pages/${id}`);
    } catch (e) {
      toast("error", (e instanceof Error && e.message) || "Could not start a page.");
      setCreating(false);
    }
  }

  return (
    <div className="flex-1 overflow-y-auto bg-slate-50">
      <div className="mx-auto w-full max-w-4xl px-6 py-8">
        <div className="flex flex-wrap items-end justify-between gap-4">
          <div className="max-w-xl">
            <h2 className="font-display text-xl font-semibold text-slate-900">Pages</h2>
            <p className="mt-1 text-[13px] leading-5 text-slate-600">
              Write a document from your sources and have a colleague approve it. Everyone sees exactly the text that was approved.
            </p>
          </div>
          <button onClick={create} disabled={creating} className={BUTTON.main}>
            {creating ? "Starting..." : "New page"}
          </button>
        </div>

        <div className="mt-6 flex flex-wrap items-center justify-between gap-3">
          <div role="group" aria-label="Which pages" className="flex rounded-lg border border-slate-200 bg-white p-0.5">
            {VIEWS.map((v) => (
              <button
                key={v.key}
                aria-pressed={view === v.key}
                onClick={() => {
                  setView(v.key);
                  setPage(1);
                }}
                className={`flex items-center gap-1.5 rounded-md px-3 py-1.5 text-[13px] font-medium focus-visible:ring-2 focus-visible:ring-blue-500 ${
                  view === v.key ? "bg-slate-900 text-white" : "text-slate-600 hover:text-slate-900"
                }`}
              >
                {v.label}
                {v.key === "review" && waiting > 0 && (
                  <span className="rounded-full bg-amber-100 px-1.5 text-[11px] font-semibold text-amber-900">{waiting}</span>
                )}
              </button>
            ))}
          </div>
          <input
            type="search"
            aria-label="Search pages by title"
            placeholder="Search by title..."
            value={search}
            onChange={(e) => {
              setSearch(e.target.value);
              setPage(1);
            }}
            className="w-60 rounded-md border border-slate-300 bg-white px-3 py-2 text-[13px] text-slate-900 outline-none focus-visible:ring-2 focus-visible:ring-blue-500"
          />
        </div>

        <div className="mt-3 overflow-hidden rounded-lg border border-slate-200 bg-white">
          {isPending ? (
            <div className="p-4">
              <SkeletonLines rows={5} className="h-12" label="Loading pages" />
            </div>
          ) : isError ? (
            <p role="alert" className="p-6 text-[13px] text-red-700">
              {("reason" in error && String(error.reason ?? "")) || "Could not load the pages. Is the Navigator service running?"}
            </p>
          ) : data.pages.length === 0 ? (
            <p className="px-6 py-12 text-center text-[13px] leading-5 text-slate-600">
              {search.trim() ? "No page here has that in its title." : now.empty}
            </p>
          ) : (
            <ul className="divide-y divide-slate-100">
              {data.pages.map((p) => (
                <li key={p.id}>
                  <Link
                    href={`/navigator/pages/${p.id}${view === "mine" ? "" : `?version=${p.version}`}`}
                    className="flex items-center gap-4 px-5 py-3.5 hover:bg-slate-50 focus-visible:outline-2 focus-visible:-outline-offset-2 focus-visible:outline-blue-500"
                  >
                    <span className="min-w-0 flex-1">
                      <span className="block truncate text-[14px] font-medium text-slate-900">{p.title}</span>
                      <span className="mt-0.5 block truncate text-[12px] text-slate-500">{detail(p, view)}</span>
                    </span>
                    <StatusTag status={p.status} returned={p.returned} />
                  </Link>
                </li>
              ))}
            </ul>
          )}
        </div>
        {data && <Pager label="Pages" page={page} total={data.total} onPage={setPage} />}
      </div>
    </div>
  );
}
