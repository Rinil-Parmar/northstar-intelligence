"use client";

import { useQueryClient } from "@tanstack/react-query";
import Link from "next/link";
import { useRouter } from "next/navigation";
import { type ReactNode, useState } from "react";

import { FigureDialog, LimitDialog, type Source } from "@/components/credit/dialogs";
import { MEMO_STEPS, MemoDialog, useMemoDraft } from "@/components/credit/memo";
import { Questions } from "@/components/credit/Questions";
import { ReadFailed, Reading } from "@/components/credit/Reading";
import { day, dollars, limitText, OutcomeTag, ReviewStatus, TrendTag } from "@/components/credit/words";
import { DocumentModal } from "@/components/DocumentModal";
import { Modal } from "@/components/Modal";
import { BUTTON, when } from "@/components/pages/status";
import { SkeletonLines } from "@/components/Skeleton";
import { useToast } from "@/components/Toast";
import { ApiError, queries } from "@/lib/queries";
import type { CreditEvent, CreditReview } from "@/lib/types";
import { useLive } from "@/lib/use-live";

export type Act = (method: "POST" | "PUT" | "DELETE", step: string, body?: object, done?: string) => Promise<boolean>;

type Open =
  | { is: "figure"; key: string; year: number }
  | { is: "limit"; id: number | null }
  | { is: "source"; source: Source }
  | { is: "confirm" | "reopen" | "delete" | "again" | "memo" };

export function ReviewScreen({ id }: { id: string }) {
  const { toast } = useToast();
  const router = useRouter();
  const qc = useQueryClient();
  const { data: review, isError, error } = useLive(queries.creditReview(id));
  const [busy, setBusy] = useState<string | null>(null);
  const [open, setOpen] = useState<Open | null>(null);
  const [failed, setFailed] = useState<string | null>(null); // why the last reading did not work
  const memo = useMemoDraft(id);
  const close = () => setOpen(null);

  const act: Act = async (method, step, body = {}, done) => {
    setBusy(step || "delete");
    setFailed(null);
    const fail = (reason: string) => (step === "read" ? setFailed(reason) : toast("error", reason));
    try {
      const url = `/api/credit-reviews/${encodeURIComponent(id)}${step && `/${step}`}`;
      const r = await fetch(url, { method, headers: { "content-type": "application/json" }, body: method === "DELETE" ? undefined : JSON.stringify(body) });
      const data = await r.json().catch(() => ({}));
      if (!r.ok) fail(data?.detail?.reasons?.[0] ?? "That did not work. Try again.");
      else if (done) toast("success", done);
      void qc.invalidateQueries({ queryKey: ["credit-reviews"] });
      if (r.ok && method === "DELETE") router.push("/navigator/credit-reviews");
      else if (r.ok || r.status === 409) await qc.invalidateQueries({ queryKey: ["credit-review", id] });
      return r.ok;
    } catch {
      fail("Could not reach the server. Try again.");
      return false;
    } finally {
      setBusy(null);
    }
  };

  if (isError) {
    return (
      <div role="alert" className="m-auto max-w-md px-6 text-center">
        <p className="text-sm leading-6 text-slate-700">
          {(error instanceof ApiError && error.reason) || "This review could not be opened. Try again in a moment."}
        </p>
        <Link href="/navigator/credit-reviews" className="mt-3 inline-block text-[13px] font-medium">
          Back to all reviews
        </Link>
      </div>
    );
  }
  if (!review) {
    return (
      <div className="mx-auto w-full max-w-5xl p-10">
        <SkeletonLines rows={8} className="h-8" label="Opening the review" />
      </div>
    );
  }

  const editable = review.mine && review.status === "checking";
  const signedOnce = review.history.some((e) => e.event === "confirmed");
  const reading = busy === "read";
  const docs = [...new Set([...review.statement_docs, ...review.terms_docs])];
  const read = () => act("POST", "read", {}, "The documents were read. Check the figures.");

  return (
    <>
      <div className="flex flex-shrink-0 flex-wrap items-center gap-3 border-b border-slate-200 bg-white px-6 py-2.5">
        <Link href="/navigator/credit-reviews" className="text-[13px] font-medium">
          All reviews
        </Link>
        <span aria-hidden="true" className="h-4 w-px bg-slate-200" />
        <h2 className="min-w-0 truncate text-[14px] font-semibold text-slate-900">{review.borrower}</h2>
        <ReviewStatus status={review.status} />
        <div className="ml-auto flex flex-wrap items-center gap-2">
          {review.mine && review.status !== "confirmed" && !signedOnce && (
            <button onClick={() => setOpen({ is: "delete" })} disabled={!!busy} className={BUTTON.plain}>
              Delete
            </button>
          )}
          {editable && (
            <>
              <button onClick={() => setOpen({ is: "again" })} disabled={!!busy} className={BUTTON.plain}>
                {reading ? "Reading..." : "Read again"}
              </button>
              <button onClick={() => setOpen({ is: "confirm" })} disabled={!!busy || review.open > 0} className={BUTTON.main}>
                Confirm figures
              </button>
            </>
          )}
          {review.mine && review.status === "confirmed" && (
            <button onClick={() => setOpen({ is: "reopen" })} disabled={!!busy || !!memo.drafting} className={BUTTON.plain}>
              Reopen
            </button>
          )}
          {review.memo ? (
            <Link href={`/navigator/pages/${review.memo.page_id}`} className={review.status === "confirmed" ? BUTTON.main : BUTTON.plain} style={review.status === "confirmed" ? { color: "white" } : undefined}>
              Open the memo
            </Link>
          ) : (
            review.mine &&
            review.status === "confirmed" && (
              <button onClick={() => setOpen({ is: "memo" })} disabled={!!busy || !!memo.drafting} className={BUTTON.main}>
                {memo.drafting ? "Drafting..." : "Draft the memo"}
              </button>
            )
          )}
        </div>
      </div>

      <div className="flex-1 overflow-y-auto">
        <div className="mx-auto grid w-full max-w-6xl gap-6 px-6 py-6 xl:grid-cols-[minmax(0,1fr)_260px]">
          <div className="flex min-w-0 flex-col gap-6">
            {failed && <ReadFailed reason={failed} />}
            {memo.failed && <ReadFailed reason={memo.failed} what="The memo was not drafted." />}
            {reading || memo.drafting ? (
              <div className="rounded-lg border border-slate-200 bg-white p-6">
                {memo.drafting ? <Reading docs={memo.drafting} steps={MEMO_STEPS} /> : <Reading docs={docs} />}
              </div>
            ) : review.status === "new" ? (
              <div className="rounded-lg border border-slate-200 bg-white px-6 py-12 text-center">
                <p className="mx-auto max-w-md text-[13px] leading-5 text-slate-600">
                  {review.mine
                    ? "The documents have not been read yet."
                    : "The documents of this review have not been read yet."}
                </p>
                {review.mine && (
                  <button onClick={read} disabled={!!busy} className={`mt-4 ${BUTTON.main}`}>
                    Read the documents
                  </button>
                )}
              </div>
            ) : (
              <>
                <Notices review={review} editable={editable} />
                <Limits review={review} editable={editable} onOpen={setOpen} />
                <Ratios review={review} />
                {review.status === "confirmed" && <Questions review={review} busy={busy} act={act} onSource={(source) => setOpen({ is: "source", source })} />}
                <Figures review={review} editable={editable} onOpen={setOpen} />
              </>
            )}
          </div>
          <aside aria-label="About this review" className="flex flex-col gap-6 text-[13px]">
            {review.status === "confirmed" && (
              <section>
                <h3 className="mb-2 font-semibold text-slate-900">Next review</h3>
                <p className="text-slate-700">{review.next_due ? day(review.next_due) : "Not set. It is asked for when the figures are confirmed."}</p>
              </section>
            )}
            <Documents review={review} onOpen={(doc) => setOpen({ is: "source", source: { doc } })} />
            <History events={review.history} />
          </aside>
        </div>
      </div>

      {open?.is === "source" && (
        <DocumentModal docId={open.source.doc} passage={open.source.passage} mark="where this was found" onClose={close} />
      )}
      {open?.is === "figure" && <FigureDialog review={review} figureKey={open.key} year={open.year} editable={editable} act={act} busy={!!busy} onClose={close} />}
      {open?.is === "limit" && <LimitDialog review={review} id={open.id} editable={editable} act={act} busy={!!busy} onClose={close} />}
      {open?.is === "memo" && (
        <MemoDialog
          docs={docs}
          onClose={close}
          onDraft={async (extra) => {
            close();
            const pageId = await memo.draft(docs, extra);
            if (pageId) router.push(`/navigator/pages/${pageId}`);
          }}
        />
      )}
      {open?.is === "confirm" && (
        <NoteDialog
          title="Confirm these figures?"
          text="You are saying the figures and limits are right. The review is locked with its results, and your name goes on the record. This does not approve or decline a loan."
          warnings={review.concerns}
          label={review.concerns.length ? "Why is it right even so?" : "Note (optional)"}
          needed={review.concerns.length > 0}
          button="Confirm"
          nextReview
          onSend={(note, next_due) => act("POST", "confirm", { revision: review.revision, note, next_due }, "Confirmed.")}
          onClose={close}
        />
      )}
      {open?.is === "reopen" && (
        <NoteDialog
          title="Open this review again?"
          text="The figures can be changed again, and the review has to be confirmed again. The earlier confirmation stays in the history."
          label="Why?"
          needed
          button="Reopen"
          onSend={(note) => act("POST", "reopen", { note }, "The review is open again.")}
          onClose={close}
        />
      )}
      {(open?.is === "delete" || open?.is === "again") && (
        <Modal
          title={open.is === "delete" ? "Delete this review?" : "Read the documents again?"}
          tone={open.is === "delete" ? "danger" : "default"}
          onClose={close}
          footer={
            <>
              <button onClick={close} className={BUTTON.plain}>
                Cancel
              </button>
              <button
                onClick={() => {
                  close();
                  void (open.is === "delete" ? act("DELETE", "", {}, "Review deleted.") : read());
                }}
                className={open.is === "delete" ? BUTTON.danger : BUTTON.main}
              >
                {open.is === "delete" ? "Delete review" : "Read again"}
              </button>
            </>
          }
        >
          {open.is === "delete"
            ? "The figures and your corrections are lost. The documents stay as they are."
            : "The AI starts over, and the corrections you made here are replaced."}
        </Modal>
      )}
    </>
  );
}

function Notices({ review, editable }: { review: CreditReview; editable: boolean }) {
  return (
    <>
      {review.open > 0 && (
        <div className="rounded-lg border border-amber-200 bg-amber-50 px-4 py-3 text-[13px] leading-5 text-amber-900">
          <b className="font-semibold">
            {review.open} {review.open === 1 ? "number needs" : "numbers need"} a look.
          </b>{" "}
          {editable ? "Open each one marked in yellow, then accept, change or remove it." : `${review.owner} still has to settle them.`} Until then they are left out of the results.
        </div>
      )}
      {review.concerns.length > 0 && (
        <div className="rounded-lg border border-red-200 bg-red-50 px-4 py-3 text-[13px] leading-5 text-red-800">
          <b className="font-semibold">Check before relying on this</b>
          <ul className="mt-1 list-disc pl-5">
            {review.concerns.map((c) => (
              <li key={c}>{c}</li>
            ))}
          </ul>
        </div>
      )}
    </>
  );
}

function Section({ title, note, action, children }: { title: string; note?: string; action?: ReactNode; children: ReactNode }) {
  return (
    <section className="overflow-hidden rounded-lg border border-slate-200 bg-white">
      <div className="flex flex-wrap items-baseline justify-between gap-x-4 gap-y-1 border-b border-slate-100 px-5 py-3">
        <h3 className="text-[14px] font-semibold text-slate-900">{title}</h3>
        {action ?? (note && <span className="text-[12px] text-slate-500">{note}</span>)}
      </div>
      <div className="overflow-x-auto">{children}</div>
    </section>
  );
}

const HEAD = "px-5 py-2 text-left text-[12px] font-medium text-slate-500";
const CELL = "px-5 py-3 align-top text-[13px]";
const LINK = "rounded text-left font-medium text-blue-700 hover:text-blue-900 focus-visible:ring-2 focus-visible:ring-blue-500";

type Opener = (open: Open) => void;

function Limits({ review, editable, onOpen }: { review: CreditReview; editable: boolean; onOpen: Opener }) {
  const results = new Map(review.results.limits.map((x) => [x.id, x]));
  const room = new Map(review.trends.room.map((x) => [x.id, x.percent]));
  return (
    <Section
      title={`Loan limits, checked on fiscal ${review.years[0]}`}
      action={
        editable && (
          <button onClick={() => onOpen({ is: "limit", id: null })} className={`text-[13px] ${LINK}`}>
            Add a limit
          </button>
        )
      }
    >
      {review.limits.length === 0 ? (
        <p className="px-5 py-6 text-[13px] text-slate-600">No limits yet, so there is nothing to check the ratios against.</p>
      ) : (
        <table className="w-full min-w-[540px]">
          <thead>
            <tr>
              <th className={HEAD}>Limit</th>
              <th className={HEAD}>Allowed</th>
              <th className={`${HEAD} text-right`}>Actual</th>
              <th className={HEAD}>Result</th>
            </tr>
          </thead>
          <tbody className="divide-y divide-slate-100 border-t border-slate-100">
            {review.limits.map((x) => {
              const result = results.get(x.id);
              return (
                <tr key={x.id} className={x.state === "unsure" ? "bg-amber-50/60" : undefined}>
                  <td className={CELL}>
                    <button onClick={() => onOpen({ is: "limit", id: x.id })} className={LINK}>
                      {x.name}
                    </button>
                    {x.condition && <div className="mt-0.5 text-[12px] text-slate-600">{x.condition}</div>}
                  </td>
                  <td className={`${CELL} text-slate-700`}>{limitText(x)}</td>
                  <td className={`${CELL} text-right font-medium tabular-nums text-slate-900`}>{result?.actual ?? ""}</td>
                  <td className={CELL}>
                    {result && <OutcomeTag outcome={result.outcome} />}
                    {room.has(x.id) && (
                      <div className="mt-1 max-w-56 text-[12px] leading-4 text-slate-600">
                        {room.get(x.id) ? `EBITDA can fall ${room.get(x.id)}% before this breaks.` : "Almost any fall in EBITDA breaks this."}
                      </div>
                    )}
                    {(result?.why ?? x.why) && <div className="mt-1 max-w-56 text-[12px] leading-4 text-slate-600">{result?.why ?? x.why}</div>}
                  </td>
                </tr>
              );
            })}
          </tbody>
        </table>
      )}
    </Section>
  );
}

function YearHeads({ years }: { years: number[] }) {
  return years.map((y) => (
    <th key={y} className={`${HEAD} w-32 text-right`}>
      {y}
    </th>
  ));
}

function Ratios({ review }: { review: CreditReview }) {
  const years = review.results.years;
  const ways = review.trends.ratios;
  const two = years.length > 1;
  return (
    <Section title="Ratios" note="Worked out by formula, not by the AI">
      <table className="w-full min-w-[460px]">
        <thead>
          <tr>
            <th className={HEAD}>Ratio</th>
            <YearHeads years={years.map((y) => y.year)} />
            {two && <th className={`${HEAD} w-32`}>Since {years[1].year}</th>}
          </tr>
        </thead>
        <tbody className="divide-y divide-slate-100 border-t border-slate-100">
          <tr>
            <td className={CELL}>
              <div className="font-medium text-slate-900">EBITDA, in dollars</div>
              <div className="text-[12px] text-slate-500">{review.ebitda_formula}</div>
            </td>
            {years.map((y) => (
              <Value key={y.year} value={y.ebitda && dollars(y.ebitda)} why={y.ebitda_why} />
            ))}
            {two && <td />}
          </tr>
          {Object.entries(review.metrics).map(([key, m]) => (
            <tr key={key}>
              <td className={CELL}>
                <div className="font-medium text-slate-900">{m.label}</div>
                <div className="text-[12px] text-slate-500">{m.formula}</div>
              </td>
              {years.map((y) => (
                <Value key={y.year} value={y.ratios[key]?.value} why={y.ratios[key]?.why} />
              ))}
              {two && <td className={CELL}>{ways[key] && <TrendTag way={ways[key]} />}</td>}
            </tr>
          ))}
        </tbody>
      </table>
    </Section>
  );
}

function Value({ value, why }: { value?: string | null; why?: string | null }) {
  return (
    <td className={`${CELL} text-right tabular-nums`}>
      {value && <div className="font-medium text-slate-900">{value}</div>}
      {why && <div className="text-[12px] leading-4 text-slate-600">{why}</div>}
    </td>
  );
}

function Figures({ review, editable, onOpen }: { review: CreditReview; editable: boolean; onOpen: Opener }) {
  const at = new Map(review.figures.map((f) => [`${f.key} ${f.year}`, f]));
  return (
    <Section title="Figures, in dollars" note="Open a number to see where it came from">
      <table className="w-full min-w-[460px]">
        <thead>
          <tr>
            <th className={HEAD}>Line</th>
            <YearHeads years={review.years} />
          </tr>
        </thead>
        <tbody className="divide-y divide-slate-100 border-t border-slate-100">
          {Object.entries(review.names).map(([key, name]) => (
            <tr key={key}>
              <td className="px-5 py-2 text-[13px] text-slate-800">{name}</td>
              {review.years.map((year) => {
                const f = at.get(`${key} ${year}`);
                const unsure = f?.state === "unsure";
                return (
                  <td key={year} className={`px-5 py-2 text-right text-[13px] tabular-nums ${unsure ? "bg-amber-100/70" : ""}`}>
                    {f || editable ? (
                      <button
                        onClick={() => onOpen({ is: "figure", key, year })}
                        aria-label={`${name} ${year}: ${f ? dollars(f.value) : "add"}${unsure ? ", needs a look" : ""}`}
                        className={LINK}
                      >
                        {f ? dollars(f.value) : "Add"}
                      </button>
                    ) : (
                      <span className="text-slate-500">Not given</span>
                    )}
                    {f?.state === "entered" && <div className="text-[11px] text-slate-500">typed in</div>}
                  </td>
                );
              })}
            </tr>
          ))}
        </tbody>
      </table>
      <ul className="flex flex-col gap-1 border-t border-slate-100 px-5 py-3 text-[12px] leading-5">
        {review.results.years.flatMap((y) =>
          y.checks.map((c) => (
            <li key={`${y.year} ${c.text}`} className={c.ok ? "text-slate-600" : "font-medium text-red-700"}>
              {y.year}: {c.ok ? "adds up" : "does not add up"}. {c.text}
            </li>
          )),
        )}
      </ul>
    </Section>
  );
}

function Documents({ review, onOpen }: { review: CreditReview; onOpen: (doc: string) => void }) {
  const read = new Map(review.documents.map((d) => [d.doc_id, d]));
  const group = (title: string, docs: string[]) =>
    docs.length > 0 && (
      <div>
        <h3 className="mb-2 font-semibold text-slate-900">{title}</h3>
        <ul className="flex flex-col gap-1.5">
          {docs.map((d) => {
            const r = read.get(d);
            return (
              <li key={d}>
                <button onClick={() => onOpen(d)} className="w-full rounded-md border border-slate-200 bg-white px-3 py-2 text-left hover:bg-slate-50 focus-visible:ring-2 focus-visible:ring-blue-500">
                  <span className="block truncate text-slate-800">{d}</span>
                  {r && <span className="text-[12px] text-slate-500">{r.read < r.total ? `${r.read} of ${r.total} passages read` : "Read in full"}</span>}
                </button>
              </li>
            );
          })}
        </ul>
      </div>
    );
  return (
    <>
      {group("Financial statements", review.statement_docs)}
      {group("Loan terms", review.terms_docs)}
    </>
  );
}

const EVENTS: Record<CreditEvent["event"], string> = {
  started: "Started",
  read: "Read by the AI",
  changed: "Changed",
  confirmed: "Confirmed",
  reopened: "Reopened",
  questions: "Questions suggested",
  deleted: "Deleted",
};
const SHOWN = 6;

function History({ events }: { events: CreditEvent[] }) {
  const [all, setAll] = useState(false);
  const newest = [...events].reverse();
  return (
    <section>
      <h3 className="mb-2 font-semibold text-slate-900">History</h3>
      <ol className="flex flex-col gap-3">
        {(all ? newest : newest.slice(0, SHOWN)).map((e, i) => (
          <li key={events.length - i} className="border-l-2 border-slate-200 pl-3 leading-5">
            <div className="font-medium text-slate-800">{EVENTS[e.event]}</div>
            <div className="break-words text-[12px] text-slate-500">
              {e.actor}, {when(e.at)}
            </div>
            {e.note && <div className="mt-0.5 break-words text-slate-700">{e.note}</div>}
          </li>
        ))}
      </ol>
      {events.length > SHOWN && (
        <button onClick={() => setAll(!all)} className={`mt-3 ${LINK}`}>
          {all ? "Show fewer" : `Show all ${events.length}`}
        </button>
      )}
    </section>
  );
}

/** The day this many years and days from now, the way a date field wants it. */
function ahead(years: number, days = 0): string {
  const d = new Date();
  const then = new Date(d.getFullYear() + years, d.getMonth(), d.getDate() + days);
  return [then.getFullYear(), then.getMonth() + 1, then.getDate()].map((n) => String(n).padStart(2, "0")).join("-");
}

function NoteDialog({ title, text, warnings = [], label, needed, nextReview = false, button, onSend, onClose }: {
  title: string;
  text: string;
  warnings?: string[];
  label: string;
  needed: boolean;
  nextReview?: boolean; // also ask when to look at this borrower again
  button: string;
  onSend: (note: string, nextDue: string) => Promise<boolean>;
  onClose: () => void;
}) {
  const [note, setNote] = useState("");
  const [due, setDue] = useState(() => ahead(1));
  const [sending, setSending] = useState(false);
  return (
    <Modal
      title={title}
      onClose={onClose}
      footer={
        <>
          <button onClick={onClose} className={BUTTON.plain}>
            Cancel
          </button>
          <button
            disabled={sending || (needed && !note.trim()) || (nextReview && !due)}
            onClick={async () => {
              setSending(true);
              await onSend(note, due);
              onClose();
            }}
            className={BUTTON.main}
          >
            {button}
          </button>
        </>
      }
    >
      <p>{text}</p>
      {warnings.length > 0 && (
        <ul className="mt-3 list-disc rounded-md bg-red-50 py-2 pl-8 pr-3 text-red-800">
          {warnings.map((w) => (
            <li key={w}>{w}</li>
          ))}
        </ul>
      )}
      {nextReview && (
        <>
          <label htmlFor="credit-due" className="mb-1 mt-4 block font-medium text-slate-900">
            Review this borrower again by
          </label>
          <input
            id="credit-due"
            type="date"
            value={due}
            min={ahead(0, 1)}
            max={ahead(3, -1)}
            onChange={(e) => setDue(e.target.value)}
            className="rounded-md border border-slate-300 px-3 py-2 text-[13px] text-slate-900 outline-none focus-visible:ring-2 focus-visible:ring-blue-500"
          />
        </>
      )}
      <label htmlFor="credit-note" className="mb-1 mt-4 block font-medium text-slate-900">
        {label}
      </label>
      <textarea
        id="credit-note"
        autoFocus
        rows={3}
        maxLength={1000}
        value={note}
        onChange={(e) => setNote(e.target.value)}
        className="w-full rounded-md border border-slate-300 px-3 py-2 text-[13px] text-slate-900 outline-none focus-visible:ring-2 focus-visible:ring-blue-500"
      />
    </Modal>
  );
}
