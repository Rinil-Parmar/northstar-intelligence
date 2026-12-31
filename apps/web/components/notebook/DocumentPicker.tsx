"use client";

import { useQuery } from "@tanstack/react-query";
import { useDeferredValue, useState } from "react";

import { Modal } from "@/components/Modal";
import { SkeletonLines } from "@/components/Skeleton";
import { queries } from "@/lib/queries";

const MOST = 20; // Harbour searches no more than this many chosen documents at once

export function scopeLabel(docIds: string[] | null): string {
  if (!docIds) return "All my documents";
  return docIds.length === 1 ? docIds[0] : `${docIds.length} documents`;
}

/** Choose documents by name. The button on the left saves null: every document for a notebook, none for a page. */
export function DocumentPicker({
  chosen,
  subtitle = "This notebook will answer only from the ones you pick",
  nullLabel = "Use all my documents",
  most = MOST,
  onSave,
  onClose,
}: {
  chosen: string[] | null;
  subtitle?: string;
  nullLabel?: string;
  most?: number;
  onSave: (docIds: string[] | null) => void;
  onClose: () => void;
}) {
  const [picked, setPicked] = useState<string[]>(chosen ?? []);
  const [search, setSearch] = useState("");
  const { data, isPending, isError } = useQuery(queries.documents(useDeferredValue(search.trim())));
  const full = picked.length >= most;
  const toggle = (id: string) => setPicked((p) => (p.includes(id) ? p.filter((x) => x !== id) : [...p, id]));

  return (
    <Modal
      title="Choose documents"
      subtitle={subtitle}
      onClose={onClose}
      footer={
        <>
          <button
            onClick={() => onSave(null)}
            className="mr-auto rounded-md px-3 py-2 text-[13px] font-medium text-blue-700 hover:bg-blue-50 focus-visible:ring-2 focus-visible:ring-blue-500"
          >
            {nullLabel}
          </button>
          <button onClick={onClose} className="rounded-md border border-slate-200 bg-white px-4 py-2 text-[13px] font-medium text-slate-700 hover:bg-slate-50">
            Cancel
          </button>
          <button
            onClick={() => onSave(picked)}
            disabled={picked.length === 0}
            className="rounded-md bg-blue-600 px-4 py-2 text-[13px] font-semibold text-white hover:bg-blue-800 disabled:opacity-40"
          >
            {picked.length ? `Use ${picked.length} document${picked.length === 1 ? "" : "s"}` : "Use these"}
          </button>
        </>
      }
    >
      <label htmlFor="doc-search" className="sr-only">
        Search documents by name
      </label>
      <input
        id="doc-search"
        autoFocus
        value={search}
        onChange={(e) => setSearch(e.target.value)}
        placeholder="Search by name..."
        className="w-full rounded-md border border-slate-300 px-3 py-2 text-[13px] text-slate-900 outline-none focus-visible:ring-2 focus-visible:ring-blue-500"
      />

      {picked.length > 0 && (
        <ul aria-label="Chosen documents" className="mt-3 flex flex-wrap gap-1.5">
          {picked.map((id) => (
            <li key={id} className="min-w-0 max-w-full">
              <button
                onClick={() => toggle(id)}
                aria-label={`Remove ${id}`}
                className="flex max-w-full items-center gap-1.5 rounded-full bg-blue-50 px-2.5 py-1 text-[12px] font-medium text-blue-800 hover:bg-blue-100"
              >
                <span className="truncate">{id}</span>
                <span aria-hidden="true">✕</span>
              </button>
            </li>
          ))}
        </ul>
      )}

      <div className="mt-3 h-72 overflow-y-auto rounded-lg border border-slate-200">
        {isPending ? (
          <div className="p-3">
            <SkeletonLines rows={6} className="h-9" label="Loading your documents" />
          </div>
        ) : isError ? (
          <p role="alert" className="p-4 text-[13px] text-red-700">Could not load your documents. Is the Harbour service running?</p>
        ) : data.documents.length === 0 ? (
          <p className="p-4 text-[13px] text-slate-600">
            {search.trim() ? "No document you can read has that in its name." : "There are no documents your roles can read yet."}
          </p>
        ) : (
          <ul className="divide-y divide-slate-100">
            {data.documents.map((d) => {
              const on = picked.includes(d.doc_id);
              return (
                <li key={d.doc_id}>
                  <label className={`flex items-center gap-3 px-3 py-2.5 ${on ? "bg-blue-50/60" : "hover:bg-slate-50"} ${full && !on ? "opacity-50" : "cursor-pointer"}`}>
                    <input
                      type="checkbox"
                      checked={on}
                      disabled={full && !on}
                      onChange={() => toggle(d.doc_id)}
                      className="h-4 w-4 flex-shrink-0 accent-blue-600"
                    />
                    <span className="min-w-0 flex-1">
                      <span className="block truncate text-[13px] font-medium text-slate-900">{d.doc_id}</span>
                      <span className="block truncate text-[12px] text-slate-500">
                        {d.passages} {d.passages === 1 ? "passage" : "passages"} · {d.entitlements.join(", ")}
                      </span>
                    </span>
                  </label>
                </li>
              );
            })}
          </ul>
        )}
      </div>
      <p aria-live="polite" className="mt-2 text-[12px] text-slate-500">
        {full
          ? `${most} is the most you can choose. Remove one to add another.`
          : data && data.total > data.documents.length
            ? `Showing the newest ${data.documents.length} of ${data.total}. Search to find the others.`
            : "Only documents your roles can read are listed."}
      </p>
    </Modal>
  );
}
