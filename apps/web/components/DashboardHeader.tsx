"use client";

import { useQueryClient } from "@tanstack/react-query";
import Link from "next/link";
import { useRouter } from "next/navigation";
import { useCallback, useEffect, useMemo, useRef, useState } from "react";

import { useToast } from "@/components/Toast";
import { useWorkspace } from "@/lib/answer";
import { queries } from "@/lib/queries";
import type { Approval, Dataset, ModelInfo, NotebookSummary } from "@/lib/types";

function initials(name: string): string {
  return (
    name
      .split(/\s+/)
      .filter(Boolean)
      .slice(0, 2)
      .map((p) => p[0]?.toUpperCase() ?? "")
      .join("") || "NS"
  );
}

type Hit = { kind: "Notebook" | "Dataset" | "Model"; label: string; href: string };

// A real, scoped search: the dashboard already holds the user's notebooks, the catalog datasets and the
// model registry, so we filter those in place and link each hit to where it lives. No fake results.
function search(q: string, notebooks: NotebookSummary[], datasets: Dataset[], models: ModelInfo[]): Hit[] {
  const needle = q.trim().toLowerCase();
  if (!needle) return [];
  const hits: Hit[] = [];
  for (const n of notebooks) {
    if (n.title.toLowerCase().includes(needle)) hits.push({ kind: "Notebook", label: n.title, href: `/navigator?nb=${n.id}` });
  }
  for (const d of datasets) {
    if (d.doc_id.toLowerCase().includes(needle)) hits.push({ kind: "Dataset", label: d.doc_id, href: "/harbour" });
  }
  for (const m of models) {
    if (m.model_id.toLowerCase().includes(needle)) hits.push({ kind: "Model", label: m.model_id, href: "/lighthouse" });
  }
  return hits.slice(0, 8);
}

const KIND_CLASS: Record<Hit["kind"], string> = {
  Notebook: "bg-blue-100 text-blue-700",
  Dataset: "bg-teal-100 text-teal-700",
  Model: "bg-amber-100 text-amber-700",
};

export function DashboardHeader({
  user,
  notebooks,
  datasets,
  models,
  pending,
  noneWaiting,
}: {
  user: { name: string; email: string };
  notebooks: NotebookSummary[];
  datasets: Dataset[];
  models: ModelInfo[];
  pending: Approval[];
  noneWaiting: string; // what to say when the list is empty, which is not always "nothing is waiting"
}) {
  const router = useRouter();
  const qc = useQueryClient();
  const { toast } = useToast();
  const [query, setQuery] = useState("");
  const [searchOpen, setSearchOpen] = useState(false);
  const [bellOpen, setBellOpen] = useState(false);
  const [creating, setCreating] = useState(false);
  const searchRef = useRef<HTMLDivElement>(null);
  const bellRef = useRef<HTMLDivElement>(null);

  const hits = useMemo(() => search(query, notebooks, datasets, models), [query, notebooks, datasets, models]);

  // Close either popover on an outside click or Escape.
  useEffect(() => {
    function onDown(e: MouseEvent) {
      if (searchRef.current && !searchRef.current.contains(e.target as Node)) setSearchOpen(false);
      if (bellRef.current && !bellRef.current.contains(e.target as Node)) setBellOpen(false);
    }
    function onKey(e: KeyboardEvent) {
      if (e.key === "Escape") {
        setSearchOpen(false);
        setBellOpen(false);
      }
    }
    document.addEventListener("mousedown", onDown);
    document.addEventListener("keydown", onKey);
    return () => {
      document.removeEventListener("mousedown", onDown);
      document.removeEventListener("keydown", onKey);
    };
  }, []);

  const go = useCallback(
    (href: string) => {
      setSearchOpen(false);
      setBellOpen(false);
      router.push(href);
    },
    [router],
  );

  async function newNotebook() {
    if (creating) return;
    setCreating(true);
    try {
      const r = await fetch("/api/notebooks", {
        method: "POST",
        headers: { "content-type": "application/json" },
        body: JSON.stringify({ title: "Untitled notebook" }),
      });
      if (!r.ok) {
        toast("error", "Could not create a notebook. Is the stack running?");
        return;
      }
      const nb = (await r.json()) as NotebookSummary;
      await qc.invalidateQueries({ queryKey: queries.notebooks().queryKey });
      useWorkspace.setState({ activeId: nb.id });
      router.push(`/navigator?nb=${nb.id}`);
    } catch {
      toast("error", "Could not reach the Navigator service.");
    } finally {
      setCreating(false);
    }
  }

  return (
    <header className="flex items-center gap-4 border-b border-slate-200 bg-white px-8 py-3.5">
      {/* Global search */}
      <div ref={searchRef} className="relative w-full max-w-[480px]">
        <label htmlFor="global-search" className="sr-only">
          Search
        </label>
        <input
          id="global-search"
          type="text"
          autoComplete="off"
          value={query}
          onChange={(e) => {
            setQuery(e.target.value);
            setSearchOpen(true);
          }}
          onFocus={() => setSearchOpen(true)}
          onKeyDown={(e) => {
            if (e.key === "Enter" && hits[0]) go(hits[0].href);
          }}
          placeholder="Search notebooks, data, models..."
          className="w-full rounded-lg border border-slate-200 bg-slate-50 py-2.5 pl-10 pr-4 text-[13px] text-slate-900 outline-none focus-visible:ring-2 focus-visible:ring-blue-500"
        />
        <svg className="pointer-events-none absolute left-3.5 top-1/2 -translate-y-1/2" width="16" height="16" viewBox="0 0 16 16" fill="none" stroke="#94A3B8" strokeWidth="1.5" strokeLinecap="round" aria-hidden="true">
          <circle cx="6.5" cy="6.5" r="4.5" />
          <path d="M10 10l4 4" />
        </svg>
        {searchOpen && query.trim() && (
          <div className="absolute left-0 right-0 top-[calc(100%+6px)] z-40 overflow-hidden rounded-lg border border-slate-200 bg-white shadow-lg">
            {hits.length === 0 ? (
              <div className="px-4 py-3 text-[13px] text-slate-500">No matches for &ldquo;{query.trim()}&rdquo;.</div>
            ) : (
              hits.map((h) => (
                <button
                  key={`${h.kind}-${h.label}-${h.href}`}
                  onClick={() => go(h.href)}
                  className="flex w-full items-center gap-2.5 px-4 py-2.5 text-left hover:bg-slate-50"
                >
                  <span className={`flex-shrink-0 rounded px-1.5 py-0.5 text-[11px] font-semibold ${KIND_CLASS[h.kind]}`}>{h.kind}</span>
                  <span className="min-w-0 flex-1 truncate text-[13px] text-slate-700">{h.label}</span>
                </button>
              ))
            )}
          </div>
        )}
      </div>

      <div className="flex-1" />

      {/* Approvals bell */}
      <div ref={bellRef} className="relative">
        <button
          aria-label={pending.length > 0 ? `${pending.length} approvals waiting` : `Approvals. ${noneWaiting}`}
          onClick={() => setBellOpen((o) => !o)}
          className="relative flex h-9 w-9 items-center justify-center rounded-lg border border-slate-200 bg-white hover:bg-slate-50"
        >
          <svg width="16" height="16" viewBox="0 0 16 16" fill="none" stroke="#64748B" strokeWidth="1.5" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">
            <path d="M12 5.5a4 4 0 00-8 0c0 4.5-2 6-2 6h12s-2-1.5-2-6" />
            <path d="M9.15 13.5a1.33 1.33 0 01-2.3 0" />
          </svg>
          {pending.length > 0 && (
            <span className="absolute -right-1 -top-1 flex h-4 min-w-4 items-center justify-center rounded-full bg-red-600 px-1 text-[11px] font-bold text-white">
              {pending.length > 9 ? "9+" : pending.length}
            </span>
          )}
        </button>
        {bellOpen && (
          <div className="absolute right-0 top-[calc(100%+6px)] z-40 w-80 overflow-hidden rounded-lg border border-slate-200 bg-white shadow-lg">
            <div className="border-b border-slate-100 px-4 py-2.5 text-[11px] font-semibold uppercase tracking-[0.4px] text-slate-500">
              Approvals waiting for you
            </div>
            {pending.length === 0 ? (
              <div className="px-4 py-3 text-[13px] text-slate-500">{noneWaiting}</div>
            ) : (
              pending.slice(0, 5).map((r) => (
                <button
                  key={r.id}
                  onClick={() => go(r.href)}
                  className="flex w-full flex-col items-start gap-0.5 px-4 py-2.5 text-left hover:bg-slate-50"
                >
                  <span className="max-w-full truncate text-[13px] font-medium text-slate-800">{r.title}</span>
                  <span className="max-w-full truncate text-[11px] text-amber-700">{r.note}</span>
                </button>
              ))
            )}
          </div>
        )}
      </div>

      {/* New notebook */}
      <button
        onClick={newNotebook}
        disabled={creating}
        className="rounded-md bg-blue-600 px-[18px] py-2 text-[13px] font-medium text-white hover:bg-blue-800 disabled:opacity-50"
      >
        {creating ? "Creating..." : "New Notebook"}
      </button>

      {/* Signed-in user */}
      <div
        title={`${user.name} (${user.email})`}
        className="flex h-8 w-8 flex-shrink-0 items-center justify-center rounded-md bg-blue-600 text-xs font-semibold text-white"
      >
        {initials(user.name)}
      </div>
    </header>
  );
}
