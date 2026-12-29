"use client";

import { useQuery, useQueryClient } from "@tanstack/react-query";
import Link from "next/link";
import { useRouter } from "next/navigation";
import { useDeferredValue, useState } from "react";

import { OUTCOME_ORDER, OutcomeTag, ReviewStatus } from "@/components/credit/words";
import { Modal } from "@/components/Modal";
import { DocumentPicker } from "@/components/notebook/DocumentPicker";
import { Pager } from "@/components/Pager";
import { BUTTON, when } from "@/components/pages/status";
import { SkeletonLines } from "@/components/Skeleton";
import { useToast } from "@/components/Toast";
import { ApiError, queries, reasonOf } from "@/lib/queries";

const LENDING = ["Commercial Lending", "Risk"]; // Navigator enforces the same rule
const MOST = 5;

export function ReviewList({ roles }: { roles: string[] }) {
  const [page, setPage] = useState(1);
  const [search, setSearch] = useState("");
  const [starting, setStarting] = useState(false);
  const { data, isPending, isError, error } = useQuery(queries.creditReviews(page, useDeferredValue(search.trim())));
  const canStart = roles.some((r) => LENDING.includes(r));

  return (
    <div className="flex-1 overflow-y-auto bg-slate-50">
      <div className="mx-auto w-full max-w-4xl px-6 py-8">
        <div className="flex flex-wrap items-end justify-between gap-4">
          <div className="max-w-xl">
            <h2 className="font-display text-xl font-semibold text-slate-900">Credit Review</h2>
            <p className="mt-1 text-[13px] leading-5 text-slate-600">
              Check a business borrower against its loan limits. The AI copies the figures and shows where each one came from, you confirm them, and the ratios are worked out by formula.
            </p>
          </div>
          {canStart && (
            <button onClick={() => setStarting(true)} className={BUTTON.main}>
              New review
            </button>
          )}
        </div>

        <div className="mt-6 flex justify-end">
          <input
            type="search"
            aria-label="Search reviews by borrower"
            placeholder="Search by borrower..."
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
              <SkeletonLines rows={5} className="h-12" label="Loading credit reviews" />
            </div>
          ) : isError ? (
            <p role="alert" className="p-6 text-[13px] text-red-700">
              {(error instanceof ApiError && error.reason) || "Could not load the reviews. Is the Navigator service running?"}
            </p>
          ) : data.reviews.length === 0 ? (
            <p className="px-6 py-12 text-center text-[13px] leading-5 text-slate-600">
              {search.trim()
                ? "No review you can open has that borrower."
                : canStart
                  ? "No reviews yet. Start one with a borrower's financial statements and its loan agreement."
                  : "There are no reviews you can open. Commercial Lending and Risk start them."}
            </p>
          ) : (
            <ul className="divide-y divide-slate-100">
              {data.reviews.map((r) => (
                <li key={r.id}>
                  <Link
                    href={`/navigator/credit-reviews/${r.id}`}
                    className="flex flex-wrap items-center gap-x-4 gap-y-2 px-5 py-3.5 hover:bg-slate-50 focus-visible:outline-2 focus-visible:-outline-offset-2 focus-visible:outline-blue-500"
                  >
                    <span className="min-w-0 flex-1 basis-60">
                      <span className="block truncate text-[14px] font-medium text-slate-900">{r.borrower}</span>
                      <span className="mt-0.5 block truncate text-[12px] text-slate-500">
                        {r.year && `Fiscal ${r.year} · `}
                        {r.mine ? "You" : r.owner} · {when(r.updated_at)}
                      </span>
                    </span>
                    <span className="flex flex-wrap items-center gap-1.5">
                      {OUTCOME_ORDER.filter((o) => r.limits[o] && o !== "pass").map((o) => (
                        <OutcomeTag key={o} outcome={o} count={r.limits[o]} />
                      ))}
                      <ReviewStatus status={r.status} />
                    </span>
                  </Link>
                </li>
              ))}
            </ul>
          )}
        </div>
        {data && <Pager label="Credit reviews" page={page} total={data.total} onPage={setPage} />}
      </div>
      {starting && <NewReview onClose={() => setStarting(false)} />}
    </div>
  );
}

type Kind = "statements" | "terms";

function NewReview({ onClose }: { onClose: () => void }) {
  const { toast } = useToast();
  const router = useRouter();
  const qc = useQueryClient();
  const [borrower, setBorrower] = useState("");
  const [docs, setDocs] = useState<Record<Kind, string[]>>({ statements: [], terms: [] });
  const [picking, setPicking] = useState<Kind | null>(null);
  const [step, setStep] = useState<"form" | "reading">("form");

  async function start() {
    setStep("reading");
    const send = (url: string, body: unknown) =>
      fetch(url, { method: "POST", headers: { "content-type": "application/json" }, body: JSON.stringify(body) });
    try {
      const made = await send("/api/credit-reviews", { borrower, statement_docs: docs.statements, terms_docs: docs.terms });
      if (!made.ok) throw new Error(await reasonOf(made));
      const { id } = await made.json();
      const read = await send(`/api/credit-reviews/${id}/read`, {}).catch(() => null);
      // The review exists either way, and its screen offers to read again.
      if (!read?.ok) toast("error", (read && (await reasonOf(read))) || "The documents could not be read. Try again.");
      void qc.invalidateQueries({ queryKey: ["credit-reviews"] });
      router.push(`/navigator/credit-reviews/${id}`);
    } catch (e) {
      toast("error", (e instanceof Error && e.message) || "Could not start the review.");
      setStep("form");
    }
  }

  if (picking) {
    return (
      <DocumentPicker
        chosen={docs[picking]}
        most={MOST}
        subtitle={picking === "statements" ? "The borrower's financial statements" : "The loan agreement, and your lending policy if it sets limits"}
        nullLabel="None"
        onSave={(ids) => {
          setDocs({ ...docs, [picking]: ids ?? [] });
          setPicking(null);
        }}
        onClose={() => setPicking(null)}
      />
    );
  }
  const reading = step === "reading";
  return (
    <Modal
      title="New credit review"
      onClose={reading ? () => {} : onClose}
      footer={
        <>
          <button onClick={onClose} disabled={reading} className={BUTTON.plain}>
            Cancel
          </button>
          <button onClick={start} disabled={reading || !borrower.trim() || docs.statements.length === 0} className={BUTTON.main}>
            {reading ? "Reading the documents..." : "Read the documents"}
          </button>
        </>
      }
    >
      <fieldset disabled={reading} className="flex flex-col gap-5">
        <div>
          <label htmlFor="borrower" className="mb-1 block font-medium text-slate-900">
            Borrower
          </label>
          <input
            id="borrower"
            autoFocus
            maxLength={128}
            value={borrower}
            onChange={(e) => setBorrower(e.target.value)}
            placeholder="Northern Pine Millwork Ltd."
            className="w-full rounded-md border border-slate-300 px-3 py-2 text-[13px] text-slate-900 outline-none focus-visible:ring-2 focus-visible:ring-blue-500"
          />
        </div>
        <Chosen label="Financial statements" hint="With the last two fiscal years, if you have them." docs={docs.statements} onChoose={() => setPicking("statements")} />
        <Chosen label="Loan agreement and policy" hint="Where the limits come from. You can also add limits yourself later." docs={docs.terms} onChoose={() => setPicking("terms")} />
      </fieldset>
      <p role="status" className="mt-5 leading-5 text-slate-600">
        {reading ? "This takes about half a minute. Every number is then checked against the text it came from." : "Only people who can read all of these documents will be able to open the review."}
      </p>
    </Modal>
  );
}

function Chosen({ label, hint, docs, onChoose }: { label: string; hint: string; docs: string[]; onChoose: () => void }) {
  return (
    <div>
      <div className="mb-1 flex items-center justify-between gap-3">
        <span className="font-medium text-slate-900">{label}</span>
        <button onClick={onChoose} aria-label={`Choose ${label.toLowerCase()}`} className="font-medium text-blue-700 hover:text-blue-900 focus-visible:ring-2 focus-visible:ring-blue-500">
          {docs.length ? "Change" : "Choose"}
        </button>
      </div>
      {docs.length === 0 ? (
        <p className="text-slate-600">{hint}</p>
      ) : (
        <ul className="flex flex-col gap-1">
          {docs.map((d) => (
            <li key={d} className="truncate rounded-md border border-slate-200 bg-slate-50 px-3 py-2 text-slate-800">
              {d}
            </li>
          ))}
        </ul>
      )}
    </div>
  );
}
