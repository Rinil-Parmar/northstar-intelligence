"use client";

import type { Source } from "@/components/credit/dialogs";
import type { Act } from "@/components/credit/ReviewScreen";
import { BUTTON } from "@/components/pages/status";
import type { CreditQuestion, CreditReview } from "@/lib/types";

const LINK = "rounded text-left font-medium text-blue-700 hover:text-blue-900 focus-visible:ring-2 focus-visible:ring-blue-500";

interface Shared {
  act: Act;
  onSource: (source: Source) => void;
}

/** What to ask the borrower. The AI suggests it from the confirmed figures, and the lender decides. */
export function Questions({ review, busy, act, onSource }: Shared & { review: CreditReview; busy: string | null }) {
  const asking = busy === "questions";
  const some = review.questions.length > 0;
  if (!review.mine && !some) return null;
  return (
    <section className="rounded-lg border border-slate-200 bg-white">
      <div className="flex flex-wrap items-center justify-between gap-x-4 gap-y-2 border-b border-slate-100 px-5 py-3">
        <div>
          <h3 className="text-[14px] font-semibold text-slate-900">Questions for the borrower</h3>
          <p className="text-[12px] text-slate-500">Suggested by the AI. You decide what to ask.</p>
        </div>
        {review.mine && (
          <button onClick={() => act("POST", "questions")} disabled={!!busy} className={BUTTON.plain}>
            {asking ? "Thinking..." : some ? "Suggest again" : "Suggest questions"}
          </button>
        )}
      </div>
      {asking ? (
        <p role="status" className="animate-pulse px-5 py-6 text-[13px] text-slate-600 motion-reduce:animate-none">
          Reading the figures and the documents. This usually takes under half a minute.
        </p>
      ) : some ? (
        <ol className="divide-y divide-slate-100">
          {review.questions.map((q) => (
            <Item key={q.id} q={q} mine={review.mine} busy={!!busy} act={act} onSource={onSource} />
          ))}
        </ol>
      ) : (
        <p className="px-5 py-6 text-[13px] leading-5 text-slate-600">
          Get up to 6 questions about what got worse, which limits are at risk and what the documents leave open. Each one shows what it is based on.
        </p>
      )}
    </section>
  );
}

function Item({ q, mine, busy, act, onSource }: Shared & { q: CreditQuestion; mine: boolean; busy: boolean }) {
  const mark = (useful: boolean) => act("PUT", `questions/${q.id}`, { useful: q.useful === useful ? null : useful });
  return (
    <li className="px-5 py-4 text-[13px] leading-5">
      <p className="font-medium text-slate-900">{q.question}</p>
      <p className="mt-1 text-slate-700">{q.why}</p>
      <div className="mt-2 text-[12px] text-slate-600">
        Based on
        <ul className="mt-0.5 list-disc pl-5">
          {q.facts.map((f) => (
            <li key={f}>{f}</li>
          ))}
          {q.sources.map(([doc, passage]) => (
            <li key={`${doc} ${passage}`}>
              <button onClick={() => onSource({ doc, passage })} className={`align-top [overflow-wrap:anywhere] ${LINK}`}>
                {doc}, passage {passage + 1}
              </button>
            </li>
          ))}
        </ul>
      </div>
      {mine ? (
        <div role="group" aria-label="Was this question useful?" className="mt-3 flex gap-2">
          {[true, false].map((useful) => (
            <button
              key={String(useful)}
              onClick={() => mark(useful)}
              disabled={busy}
              aria-pressed={q.useful === useful}
              className={`rounded-md border px-2.5 py-1 text-[12px] font-medium focus-visible:ring-2 focus-visible:ring-blue-500 disabled:opacity-60 ${
                q.useful === useful ? "border-slate-900 bg-slate-900 text-white" : "border-slate-300 bg-white text-slate-700 hover:bg-slate-50"
              }`}
            >
              {useful ? "Useful" : "Not useful"}
            </button>
          ))}
        </div>
      ) : (
        q.useful !== null && <p className="mt-2 text-[12px] text-slate-500">{q.useful ? "Marked useful" : "Marked not useful"}</p>
      )}
    </li>
  );
}
