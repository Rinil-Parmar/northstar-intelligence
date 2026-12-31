"use client";

import { useQueryClient } from "@tanstack/react-query";
import Link from "next/link";
import { useState } from "react";

import { DocumentPicker } from "@/components/notebook/DocumentPicker";
import { BUTTON } from "@/components/pages/status";
import { Modal } from "@/components/Modal";
import { useToast } from "@/components/Toast";
import { refreshPages } from "@/lib/queries";
import type { MemoFacts } from "@/lib/types";

export const MEMO_STEPS = [
  { who: "The AI", does: "writes about the business, the year, the security and the risks." },
  { who: "The system", does: "puts in your confirmed figures and leaves out every sentence it cannot trace to a source." },
  { who: "You", does: "read it, then write the recommendation." },
];

/** Ask for a draft. While it is being written `drafting` has the documents it is written from. */
export function useMemoDraft(reviewId: string) {
  const { toast } = useToast();
  const qc = useQueryClient();
  const [drafting, setDrafting] = useState<string[] | null>(null);
  const [failed, setFailed] = useState<string | null>(null);

  async function draft(docs: string[], extra: string[]): Promise<string | null> {
    setDrafting([...new Set([...docs, ...extra])]);
    setFailed(null);
    try {
      const r = await fetch(`/api/credit-reviews/${encodeURIComponent(reviewId)}/memo`, {
        method: "POST",
        headers: { "content-type": "application/json" },
        body: JSON.stringify({ doc_ids: extra }),
      });
      const data = await r.json().catch(() => ({}));
      if (!r.ok) {
        setFailed(data?.detail?.reasons?.[0] ?? "That did not work. Try again.");
        return null;
      }
      const left = data.removed === 1 ? "1 sentence was" : `${data.removed} sentences were`;
      toast("success", data.removed ? `The draft is ready. ${left} left out by the checks.` : "The draft is ready.");
      void refreshPages(qc);
      void qc.invalidateQueries({ queryKey: ["credit-review", reviewId] });
      return data.page_id;
    } catch {
      setFailed("Could not reach the server. Try again.");
      return null;
    } finally {
      setDrafting(null);
    }
  }
  return { drafting, failed, draft };
}

const MOST_EXTRA = 5;

/** Asks which other documents to read, and says what happens to a draft that is already there. */
export function MemoDialog({ docs, extraDocs = [], again = false, onDraft, onClose }: {
  docs: string[]; // the ones the review was made from
  extraDocs?: string[];
  again?: boolean;
  onDraft: (extra: string[]) => void;
  onClose: () => void;
}) {
  const [extra, setExtra] = useState(extraDocs);
  const [picking, setPicking] = useState(false);
  if (picking) {
    return (
      <DocumentPicker
        chosen={extra}
        subtitle="The memo will be open only to people who can read all of these"
        nullLabel="No other documents"
        most={MOST_EXTRA}
        onClose={() => setPicking(false)}
        onSave={(ids) => {
          setExtra((ids ?? []).filter((d) => !docs.includes(d)));
          setPicking(false);
        }}
      />
    );
  }
  return (
    <Modal
      title={again ? "Draft the memo again?" : "Draft the credit memo?"}
      onClose={onClose}
      footer={
        <>
          <button onClick={onClose} className={BUTTON.plain}>
            Cancel
          </button>
          <button onClick={() => onDraft(extra)} className={BUTTON.main}>
            {again ? "Draft again" : "Draft the memo"}
          </button>
        </>
      }
    >
      <p>
        {again
          ? "The tables and the AI's text are replaced. What you wrote under the recommendation and the broken limits stays, so read it again: the figures may have changed."
          : "The AI writes a first draft from these documents, and code puts in the figures you confirmed. The recommendation is left for you."}
      </p>
      <ul className="mt-4 flex flex-col gap-1.5">
        {[...docs, ...extra].map((d) => (
          <li key={d} className="truncate rounded-md border border-slate-200 px-3 py-2 text-slate-800">
            {d}
          </li>
        ))}
      </ul>
      <button onClick={() => setPicking(true)} className="mt-3 rounded font-medium text-blue-700 hover:text-blue-900 focus-visible:ring-2 focus-visible:ring-blue-500">
        {extra.length ? "Change the other documents" : "Add other documents"}
      </button>
      <p className="mt-1 text-slate-600">For example a company profile or an appraisal. Without one, the memo can say little about the business.</p>
    </Modal>
  );
}

/** What the reader should know before trusting the memo. */
export function MemoWarnings({ memo }: { memo: MemoFacts }) {
  if (!memo.summary_changed && memo.unknown_numbers.length === 0) return null;
  return (
    <div className="mb-4 rounded-lg border border-amber-200 bg-amber-50 px-4 py-3 text-[13px] leading-5 text-amber-900">
      <b className="font-semibold">Typed in by hand, so check it</b>
      <ul className="mt-1 list-disc pl-5">
        {memo.summary_changed && <li>The summary or one of its tables is not what the confirmed review says.</li>}
        {memo.unknown_numbers.map((n, i) => (
          <li key={i}>
            <b className="font-semibold">{n.number}</b> is not in the review or its documents: &ldquo;{n.around}&rdquo;
          </li>
        ))}
      </ul>
    </div>
  );
}

export function ReviewLink({ id, children }: { id: string; children: string }) {
  return (
    <Link href={`/navigator/credit-reviews/${encodeURIComponent(id)}`} className="font-medium">
      {children}
    </Link>
  );
}
