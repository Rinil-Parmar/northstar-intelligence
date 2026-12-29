"use client";

import { useMemo, useState } from "react";

import { SkeletonLines } from "@/components/Skeleton";
import type { NotebookSummary } from "@/lib/types";

const DAY = 86_400_000;

function fmtWhen(iso: string | null): string {
  if (!iso) return "";
  const then = new Date(iso).getTime();
  if (Number.isNaN(then)) return "";
  const m = Math.max(0, Math.floor((Date.now() - then) / 60_000));
  if (m < 1) return "just now";
  if (m < 60) return `${m}m ago`;
  if (m < 24 * 60) return `${Math.floor(m / 60)}h ago`;
  if (m < 7 * 24 * 60) return `${Math.floor(m / (24 * 60))}d ago`;
  return new Date(iso).toLocaleDateString();
}

function group(n: NotebookSummary): string {
  const then = new Date(n.updated_at ?? 0).getTime();
  const today = new Date().setHours(0, 0, 0, 0);
  return then >= today ? "Today" : then >= today - 7 * DAY ? "Last 7 days" : "Older";
}

export function NotebookList({
  notebooks,
  loading,
  activeId,
  onOpen,
  onNew,
}: {
  notebooks: NotebookSummary[] | undefined;
  loading: boolean;
  activeId: string | null;
  onOpen: (id: string) => void;
  onNew: () => void;
}) {
  const [search, setSearch] = useState("");
  // The list comes newest first, so each group is one unbroken run.
  const groups = useMemo(() => {
    const q = search.trim().toLowerCase();
    const out = new Map<string, NotebookSummary[]>();
    for (const n of notebooks ?? []) {
      if (!q || n.title.toLowerCase().includes(q)) out.set(group(n), [...(out.get(group(n)) ?? []), n]);
    }
    return [...out];
  }, [notebooks, search]);

  return (
    <aside aria-label="Notebooks" className="flex w-64 flex-shrink-0 flex-col border-r border-slate-200 bg-[#FAFBFC]">
      <div className="flex flex-col gap-2 p-3">
        <button
          onClick={onNew}
          className="flex items-center justify-center gap-1.5 rounded-lg bg-blue-600 py-2 text-[13px] font-semibold text-white hover:bg-blue-800 focus-visible:ring-2 focus-visible:ring-blue-500 focus-visible:ring-offset-2"
        >
          <svg width="14" height="14" viewBox="0 0 14 14" fill="none" stroke="#FFFFFF" strokeWidth="1.8" strokeLinecap="round" aria-hidden="true">
            <path d="M7 2.5v9M2.5 7h9" />
          </svg>
          New notebook
        </button>
        <div className="relative">
          <label htmlFor="nb-search" className="sr-only">
            Search notebooks
          </label>
          <input
            id="nb-search"
            value={search}
            onChange={(e) => setSearch(e.target.value)}
            placeholder="Search notebooks"
            className="w-full rounded-lg border border-slate-200 bg-white py-2 pl-8 pr-3 text-[13px] text-slate-900 outline-none placeholder:text-slate-500 focus-visible:ring-2 focus-visible:ring-blue-500"
          />
          <svg className="pointer-events-none absolute left-2.5 top-1/2 -translate-y-1/2" width="14" height="14" viewBox="0 0 14 14" fill="none" stroke="#64748B" strokeWidth="1.5" strokeLinecap="round" aria-hidden="true">
            <circle cx="6" cy="6" r="4" />
            <path d="M9 9l3 3" />
          </svg>
        </div>
      </div>
      <div className="flex min-h-0 flex-1 flex-col gap-4 overflow-y-auto px-2 pb-4">
        {loading ? (
          <div className="px-1">
            <SkeletonLines rows={5} label="Loading notebooks" />
          </div>
        ) : !notebooks ? (
          <p role="alert" className="px-2 text-[13px] text-red-700">
            Could not load your notebooks. Is the Navigator service running?
          </p>
        ) : groups.length === 0 ? (
          <p className="px-2 text-[13px] text-slate-500">
            {notebooks.length === 0 ? "No notebooks yet." : "No notebook has that in its title."}
          </p>
        ) : (
          groups.map(([name, items]) => (
            <section key={name} aria-label={name}>
              <h2 className="px-2 pb-1 text-[12px] font-medium text-slate-500">{name}</h2>
              <ul className="flex flex-col gap-0.5">
                {items.map((n) => {
                  const on = n.id === activeId;
                  const count = n.doc_ids?.length;
                  return (
                    <li key={n.id}>
                      <button
                        onClick={() => onOpen(n.id)}
                        aria-current={on ? "true" : undefined}
                        className={`w-full rounded-lg px-2.5 py-2 text-left focus-visible:ring-2 focus-visible:ring-blue-500 ${on ? "bg-blue-100/70" : "hover:bg-slate-100"}`}
                      >
                        <span className={`block truncate text-[13px] text-slate-900 ${on ? "font-semibold" : "font-medium"}`}>{n.title}</span>
                        <span className={`mt-0.5 block truncate text-[12px] ${on ? "text-slate-600" : "text-slate-500"}`}>
                          {fmtWhen(n.updated_at)}
                          {count ? ` · ${count} document${count === 1 ? "" : "s"}` : ""}
                        </span>
                      </button>
                    </li>
                  );
                })}
              </ul>
            </section>
          ))
        )}
      </div>
    </aside>
  );
}
