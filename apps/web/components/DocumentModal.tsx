"use client";

import Link from "next/link";
import { useCallback, useEffect, useState } from "react";

import type { DocumentDetail } from "@/lib/types";

const ENTITY_LABELS: Record<string, string> = {
  CA_SIN: "Canadian SIN",
  CREDIT_CARD: "Credit card",
  CA_BANK_ACCOUNT: "Bank account",
  EMAIL_ADDRESS: "Email",
  PHONE_NUMBER: "Phone",
  PERSON: "Person",
  IBAN_CODE: "IBAN",
};

const MIN_REASON = 5; // Harbour enforces the same minimum

function entityLabel(kind: string): string {
  return ENTITY_LABELS[kind] ?? kind.replaceAll("_", " ").toLowerCase();
}

export function DocumentModal({
  docId,
  passage,
  mark = "used in the answer",
  askable = false,
  onClose,
}: {
  docId: string;
  passage?: number; // open at this passage and mark it
  mark?: string; // what the marked passage is
  askable?: boolean; // offer to start a notebook on this document
  onClose: () => void;
}) {
  const [doc, setDoc] = useState<DocumentDetail | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [revealed, setRevealed] = useState<Record<string, string>>({});
  const [revealing, setRevealing] = useState<string | null>(null);
  const [reason, setReason] = useState("");
  const hasReason = reason.trim().length >= MIN_REASON;

  useEffect(() => {
    let active = true;
    setLoading(true);
    setError(null);
    fetch(`/api/document/${encodeURIComponent(docId)}`, { cache: "no-store" })
      .then(async (r) => {
        const data = await r.json().catch(() => ({}));
        if (!active) return;
        if (!r.ok) setError(data?.detail ?? `Could not load document (${r.status})`);
        else setDoc(data as DocumentDetail);
      })
      .catch(() => {
        if (active) setError("Harbour is unreachable.");
      })
      .finally(() => {
        if (active) setLoading(false);
      });
    return () => {
      active = false;
    };
  }, [docId]);

  const reveal = useCallback(
    async (token: string) => {
      setRevealing(token);
      try {
        const r = await fetch("/api/detokenize", {
          method: "POST",
          headers: { "content-type": "application/json" },
          body: JSON.stringify({ doc_id: docId, token, reason }),
        });
        const data = await r.json().catch(() => ({}));
        if (r.ok && typeof data.value === "string") {
          setRevealed((m) => ({ ...m, [token]: data.value }));
        } else {
          setRevealed((m) => ({ ...m, [token]: r.status === 403 ? "__denied__" : "__error__" }));
        }
      } catch {
        setRevealed((m) => ({ ...m, [token]: "__error__" }));
      } finally {
        setRevealing(null);
      }
    },
    [docId, reason],
  );

  useEffect(() => {
    const onKey = (e: KeyboardEvent) => {
      if (e.key === "Escape") onClose();
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [onClose]);

  return (
    // eslint-disable-next-line jsx-a11y/no-static-element-interactions, jsx-a11y/click-events-have-key-events
    <div className="fixed inset-0 z-50 flex items-center justify-center bg-slate-900/40 p-4" onClick={onClose}>
      <div
        role="dialog"
        aria-modal="true"
        aria-label={`Document ${docId}`}
        className="flex max-h-[85vh] w-full max-w-2xl flex-col overflow-hidden rounded-xl bg-white shadow-xl"
        onClick={(e) => e.stopPropagation()}
      >
        <div className="flex items-start justify-between border-b border-slate-100 px-5 py-4">
          <div className="min-w-0">
            <div className="truncate font-mono text-[15px] font-semibold text-slate-900">{docId}</div>
            <div className="mt-0.5 text-[11px] text-slate-400">Governed document view · PII stays vaulted</div>
          </div>
          <div className="ml-3 flex flex-shrink-0 items-center gap-3">
            {askable && doc && (
              <Link
                href={`/navigator?doc=${encodeURIComponent(docId)}`}
                className="rounded-md border border-slate-200 px-3 py-1.5 text-[12px] font-medium hover:bg-slate-50"
              >
                Ask about this document
              </Link>
            )}
            <button onClick={onClose} aria-label="Close" className="text-slate-500 hover:text-slate-700">
              ✕
            </button>
          </div>
        </div>

        <div className="flex-1 overflow-y-auto px-5 py-4">
          {loading && <p className="text-[13px] text-slate-400">Loading document…</p>}
          {error && <p className="text-[13px] text-red-600">{error}</p>}
          {doc && (
            <div className="flex flex-col gap-5">
              <div className="flex flex-wrap items-center gap-x-6 gap-y-2 text-[12px]">
                <div>
                  <span className="text-slate-400">Entitlements </span>
                  <span className="text-slate-700">{doc.entitlements.join(", ") || "none"}</span>
                </div>
                <div>
                  <span className="text-slate-400">Passages </span>
                  <span className="text-slate-700">{doc.chunks.length}</span>
                </div>
                <div>
                  <span className="text-slate-400">PII vaulted </span>
                  <span className="text-slate-700">{doc.pii.length}</span>
                </div>
              </div>

              <div>
                <div className="mb-2 text-[11px] font-semibold uppercase tracking-[0.5px] text-slate-400">
                  PII vault · encrypted at rest
                </div>
                {doc.pii.length === 0 ? (
                  <p className="text-[12px] text-slate-400">No PII was detected in this document.</p>
                ) : (
                  <>
                  <label htmlFor="reveal-reason" className="mb-1 block text-[12px] text-slate-600">
                    Why do you need to see these values?
                  </label>
                  <input
                    id="reveal-reason"
                    value={reason}
                    onChange={(e) => setReason(e.target.value)}
                    maxLength={300}
                    placeholder="For example: confirming a client's identity for a loan file"
                    className="mb-2 w-full rounded-md border border-slate-200 px-3 py-2 text-[13px] text-slate-900 outline-none focus-visible:ring-2 focus-visible:ring-teal-500"
                  />
                  <div className="divide-y divide-slate-100 rounded-lg border border-slate-200">
                    {doc.pii.map((p) => {
                      const state = revealed[p.token];
                      return (
                        <div key={p.token} className="flex items-center justify-between gap-3 px-3 py-2">
                          <div className="min-w-0">
                            <span className="rounded bg-teal-50 px-1.5 py-0.5 text-[10px] font-medium text-teal-700">
                              {entityLabel(p.entity_type)}
                            </span>
                            <span className="ml-2 break-all font-mono text-[11px] text-slate-400">{p.token}</span>
                            {p.last4 && <span className="ml-2 text-[11px] text-slate-400">····{p.last4}</span>}
                          </div>
                          <div className="flex flex-shrink-0 items-center gap-2">
                            {state === undefined ? (
                              <button
                                onClick={() => reveal(p.token)}
                                disabled={!hasReason || revealing === p.token}
                                title={hasReason ? undefined : "Enter a reason first"}
                                className="rounded border border-slate-200 px-2.5 py-1 text-[11px] font-medium text-slate-600 hover:bg-slate-50 disabled:opacity-50"
                              >
                                {revealing === p.token ? "Revealing…" : "Reveal"}
                              </button>
                            ) : state === "__denied__" ? (
                              <span className="text-[11px] font-medium text-amber-600">Not entitled</span>
                            ) : state === "__error__" ? (
                              <span className="text-[11px] text-red-600">Unavailable</span>
                            ) : (
                              <span className="font-mono text-[12px] font-semibold text-slate-900">{state}</span>
                            )}
                          </div>
                        </div>
                      );
                    })}
                  </div>
                  </>
                )}
                <p className="mt-1.5 text-[11px] text-slate-400">
                  A value is shown only if your roles cover this document. Your name and reason are recorded each time.
                </p>
              </div>

              <div>
                <div className="mb-2 text-[11px] font-semibold uppercase tracking-[0.5px] text-slate-400">
                  Masked content · what the index stores
                </div>
                <div className="flex flex-col gap-2">
                  {doc.chunks.map((c) => (
                    <div
                      key={c.chunk_index}
                      ref={c.chunk_index === passage ? (el) => el?.scrollIntoView({ block: "center" }) : undefined}
                      className={`rounded-lg border p-3 ${
                        c.chunk_index === passage ? "border-blue-300 bg-blue-50 ring-2 ring-blue-200" : "border-slate-200 bg-slate-50"
                      }`}
                    >
                      <div className="mb-1 text-[11px] text-slate-500">
                        Passage {c.chunk_index + 1}
                        {c.chunk_index === passage && <span className="font-semibold text-blue-700"> · {mark}</span>}
                      </div>
                      <p className="whitespace-pre-wrap text-[12px] leading-relaxed text-slate-700">{c.content}</p>
                    </div>
                  ))}
                </div>
              </div>
            </div>
          )}
        </div>
      </div>
    </div>
  );
}
