"use client";

import { useQueryClient } from "@tanstack/react-query";
import Link from "next/link";
import { type ReactNode, useRef, useState } from "react";

import { day } from "@/components/credit/words";
import { Modal } from "@/components/Modal";
import { PAGE_SIZE, Pager } from "@/components/Pager";
import { BUTTON, when } from "@/components/pages/status";
import { PendingChanges } from "@/components/PendingChanges";
import { SkeletonLines } from "@/components/Skeleton";
import { useToast } from "@/components/Toast";
import { REVIEW_RESULTS } from "@/lib/agents";
import { ApiError, queries, reasonOf, refreshControls } from "@/lib/queries";
import type { EvidenceItem, EvidenceReport, ModelTestResult, ReviewResult } from "@/lib/types";
import { useLive } from "@/lib/use-live";

const DAY = 86_400_000;
const FIELD = "rounded-md border border-slate-300 bg-white px-3 py-2 text-[13px] text-slate-900 outline-none focus-visible:ring-2 focus-visible:ring-blue-500";

// The services count whole days in UTC, so "today" here has to be the UTC day too.
const daysAgo = (n: number) => new Date(Date.now() - n * DAY).toISOString().slice(0, 10);

const PERIODS = [
  { days: 30, label: "30 days" },
  { days: 90, label: "90 days" },
  { days: 365, label: "1 year" },
];

// How long a review may count, by risk tier. Lighthouse enforces it; this only sets the date field.
const REVIEW_WITHIN: Record<number, number> = { 1: 365, 2: 730 };

export function Evidence() {
  const qc = useQueryClient();
  const { toast } = useToast();
  const [since, setSince] = useState(() => daysAgo(90));
  const [until, setUntil] = useState(() => daysAgo(0));
  const [making, setMaking] = useState(false);
  const [reviewing, setReviewing] = useState<EvidenceItem | null>(null);
  const { data, isPending, isError, error } = useLive(queries.evidence(since, until));
  const reviews = (useLive(queries.changes()).data?.changes ?? []).filter((c) => c.kind === "review");

  async function download() {
    setMaking(true);
    try {
      const r = await fetch("/api/evidence/file", {
        method: "POST",
        headers: { "content-type": "application/json" },
        body: JSON.stringify({ since, until }),
      });
      if (!r.ok) throw new Error(await reasonOf(r));
      const url = URL.createObjectURL(await r.blob());
      const link = document.createElement("a");
      link.href = url;
      link.download = `northstar-e23-evidence-${since}-to-${until}.html`;
      link.click();
      URL.revokeObjectURL(url);
      toast("success", "The file is made, and its fingerprint is on the sealed log.");
      await refreshControls(qc);
    } catch (e) {
      toast("error", (e instanceof Error && e.message) || "The file could not be made. Try again.");
    } finally {
      setMaking(false);
    }
  }

  return (
    <div className="mx-auto flex w-full max-w-5xl flex-col gap-5 px-4 py-6 sm:px-6">
      <div>
        <h2 className="font-display text-xl font-semibold text-slate-900">Evidence for OSFI E-23</h2>
        <p className="mt-1 max-w-2xl text-[13px] leading-5 text-slate-600">
          Which AI we run, who answers for it, how it was tested and what changed. OSFI is the bank regulator, and its{" "}
          <a href="https://www.osfi-bsif.gc.ca/en/guidance/guidance-library/guideline-e-23-model-risk-management-2027" target="_blank" rel="noreferrer">
            guideline on model risk
          </a>{" "}
          applies from May 1, 2027.
        </p>
      </div>

      <div className="flex flex-wrap items-end gap-3 rounded-lg border border-slate-200 bg-white p-4">
        <label className="text-[12px] text-slate-600">
          First day
          <input type="date" value={since} max={until} onChange={(e) => e.target.value && setSince(e.target.value)} className={`mt-1 block ${FIELD}`} />
        </label>
        <label className="text-[12px] text-slate-600">
          Last day
          <input type="date" value={until} min={since} max={daysAgo(0)} onChange={(e) => e.target.value && setUntil(e.target.value)} className={`mt-1 block ${FIELD}`} />
        </label>
        <div role="group" aria-label="Quick periods" className="flex gap-1">
          {PERIODS.map((p) => (
            <button
              key={p.days}
              aria-pressed={until === daysAgo(0) && since === daysAgo(p.days)}
              onClick={() => {
                setSince(daysAgo(p.days));
                setUntil(daysAgo(0));
              }}
              className="rounded-md border border-slate-200 px-3 py-2 text-[13px] text-slate-700 hover:border-slate-400 focus-visible:ring-2 focus-visible:ring-blue-500 aria-pressed:border-slate-900 aria-pressed:font-medium aria-pressed:text-slate-900"
            >
              {p.label}
            </button>
          ))}
        </div>
        <div className="ml-auto flex flex-wrap gap-2">
          <CheckFile />
          <button onClick={download} disabled={making || !data} className={BUTTON.main}>
            {making ? "Making the file..." : "Download the file"}
          </button>
        </div>
      </div>

      <PendingChanges changes={reviews} total={reviews.length} guardrails={null} canManage onDecided={async () => void (await refreshControls(qc))} />

      {isPending ? (
        <div className="rounded-lg border border-slate-200 bg-white p-4">
          <SkeletonLines rows={6} className="h-12" label="Reading the records of every service" />
        </div>
      ) : isError || !data ? (
        <p role="alert" className="rounded-lg border border-red-200 bg-red-50 px-4 py-3 text-[13px] text-red-700">
          {(error instanceof ApiError && error.reason) || "Could not collect the evidence. Is the Lighthouse service running?"}
        </p>
      ) : (
        <Report e={data} onReview={setReviewing} />
      )}

      {reviewing && <ReviewDialog item={reviewing} onClose={() => setReviewing(null)} />}
    </div>
  );
}

function Report({ e, onReview }: { e: EvidenceReport; onReview: (i: EvidenceItem) => void }) {
  const about = [...new Set(e.gaps.map((g) => g.about))];
  return (
    <>
      <Section title="What is missing" count={e.gaps.length} note="The file starts with this list, so nobody has to go looking for it.">
        {about.length === 0 ? (
          <p className="px-5 pb-5 text-[13px] text-emerald-800">Nothing that we can see.</p>
        ) : (
          <ul className="divide-y divide-slate-100 border-t border-slate-100">
            {about.map((name) => (
              <li key={name} className="grid gap-x-6 gap-y-1 px-5 py-3 text-[13px] sm:grid-cols-[180px_minmax(0,1fr)]">
                <span className="font-medium text-slate-900">{e.items.find((i) => i.id === name)?.name ?? name}</span>
                <ul className="flex flex-col gap-1 text-slate-700">
                  {e.gaps.filter((g) => g.about === name).map((g) => (
                    <li key={g.text}>{g.text}</li>
                  ))}
                </ul>
              </li>
            ))}
          </ul>
        )}
      </Section>

      <Section title="Models and agents" count={e.items.length} note="As they are now. Requests are for the period.">
        <ul className="divide-y divide-slate-100 border-t border-slate-100">
          {e.items.map((i) => (
            <Item key={i.id} i={i} onReview={() => onReview(i)} />
          ))}
        </ul>
      </Section>

      <Section title="Are the records intact?" note="Every record of each log was read just now.">
        <ul className="divide-y divide-slate-100 border-t border-slate-100">
          {e.logs.map((x) => (
            <li key={x.name} className="flex flex-wrap justify-between gap-x-6 gap-y-1 px-5 py-2.5 text-[13px]">
              <span className="text-slate-900">{x.name}</span>
              {x.intact ? (
                <span className="text-emerald-800">Intact, {x.records.toLocaleString("en-US")} records</span>
              ) : (
                <span className="font-medium text-red-700">Tampered with. {x.problem}</span>
              )}
            </li>
          ))}
        </ul>
      </Section>

      {e.counts.length > 0 && (
        <Section title="What people decided, and what was refused" note="Counts only. The file names no client, document or page.">
          <dl className="divide-y divide-slate-100 border-t border-slate-100 text-[13px]">
            {e.counts.map((c) => (
              <div key={c.label} className="flex justify-between gap-6 px-5 py-2.5">
                <dt className="text-slate-700">{c.label}</dt>
                <dd className="tabular-nums text-slate-900">{c.count.toLocaleString("en-US")}</dd>
              </div>
            ))}
          </dl>
        </Section>
      )}

      <Changes key={`${e.since} ${e.until}`} e={e} />

      <Section title="What this does not show">
        <ul className="list-disc px-5 pb-5 pl-9 text-[13px] leading-5 text-slate-700">
          {e.not_shown.map((x) => (
            <li key={x} className="mt-1">{x}</li>
          ))}
        </ul>
      </Section>
    </>
  );
}

function Section({ title, count, note, children }: { title: string; count?: number; note?: string; children: ReactNode }) {
  return (
    <section className="overflow-hidden rounded-lg border border-slate-200 bg-white">
      <div className="px-5 py-3.5">
        <h3 className="text-[14px] font-semibold text-slate-900">
          {title}
          {count !== undefined && <span className="ml-2 font-normal tabular-nums text-slate-500">{count}</span>}
        </h3>
        {note && <p className="mt-0.5 text-[12px] text-slate-500">{note}</p>}
      </div>
      {children}
    </section>
  );
}

const REVIEW_STATE = { current: "", outdated: "Review outdated", overdue: "Review overdue", altered: "Review does not count" };

function Item({ i, onReview }: { i: EvidenceItem; onReview: () => void }) {
  const signed = i.review?.state === "current";
  return (
    <li className="px-5 py-4 text-[13px]">
      <div className="flex flex-wrap items-start justify-between gap-3">
        <div className="min-w-0 flex-1 basis-64">
          <span className="text-[14px] font-medium text-slate-900">{i.name}</span>
          <span className="ml-2 text-[12px] text-slate-500">
            {i.kind === "agent" ? "Agent" : "Model"}, risk tier {i.risk_tier}
          </span>
          <p className="mt-0.5 leading-5 text-slate-600">{i.purpose}</p>
          <p className="mt-1.5 flex flex-wrap gap-x-4 gap-y-1 text-[12px]">
            {i.stopped && <span className="font-medium text-red-700">Stopped</span>}
            {signed && i.review ? (
              <span className={i.review.result === "not_fit" ? "font-medium text-red-700" : "text-emerald-800"}>
                {REVIEW_RESULTS[i.review.result]}, next review by {day(i.review.next_review)}
              </span>
            ) : (
              <span className="font-medium text-amber-800">{i.review ? REVIEW_STATE[i.review.state] : "Not reviewed"}</span>
            )}
            <TestSummary tests={i.tests} />
            <span className="text-slate-500">
              {(i.use.requests > 0 || !i.not_counted) &&
                `${i.use.requests.toLocaleString("en-US")} requests, ${i.use.stopped.toLocaleString("en-US")} refused. `}
              {i.not_counted}
            </span>
          </p>
        </div>
        <button onClick={onReview} disabled={i.review_waiting} className={BUTTON.plain}>
          {i.review_waiting ? "Waiting for approval" : "Write a review"}
        </button>
      </div>
      <details className="mt-2">
        <summary className="w-fit cursor-pointer rounded text-[12px] font-medium text-blue-700 focus-visible:ring-2 focus-visible:ring-blue-500">Everything we know about it</summary>
        <dl className="mt-3 grid gap-x-6 gap-y-2 sm:grid-cols-[150px_minmax(0,1fr)]">
          <Fact label="Owner">{i.owner}</Fact>
          <Fact label="Developer">{i.developer}</Fact>
          <Fact label="Origin">{i.origin}</Fact>
          <Fact label="Version">{i.version}</Fact>
          <Fact label="Live since">{i.live_since ? day(i.live_since) : "Not live. It runs on a test setup only."}</Fact>
          <Fact label="Depends on">{i.depends_on?.join(", ")}</Fact>
          <Fact label="Data it uses">{i.data_sources}</Fact>
          <Fact label="Approved uses">{i.approved_uses}</Fact>
          <Fact label="Known limits">{i.limitations && i.limitations.map((x) => <p key={x}>{x}</p>)}</Fact>
          {i.review && (
            <Fact label="Last review">
              <p>{REVIEW_RESULTS[i.review.result]}</p>
              <p>{i.review.findings}</p>
              <p className="text-slate-500">
                Reviewed by {i.review.reviewed_by}, approved by {i.review.approved_by}
                {i.review.at && `, ${when(i.review.at)}`}
              </p>
            </Fact>
          )}
          {i.tests.map((t) => (
            <Fact key={t.name} label={t.name}>
              {t.scores.map((s) => (
                <p key={s.label}>
                  {s.label}: {s.value}
                </p>
              ))}
              <p className="text-slate-500">
                {t.at ? when(t.at) : "Not on the sealed log"}, code {t.code_version}
              </p>
            </Fact>
          ))}
        </dl>
      </details>
    </li>
  );
}

function TestSummary({ tests }: { tests: ModelTestResult[] }) {
  if (tests.length === 0) return <span className="font-medium text-amber-800">No saved test</span>;
  if (tests.some((t) => t.altered)) return <span className="font-medium text-red-700">Test result does not count</span>;
  if (tests.some((t) => !t.passed)) return <span className="font-medium text-red-700">Did not pass its last test</span>;
  return <span className="text-emerald-800">Passed its last test</span>;
}

function Fact({ label, children }: { label: string; children: ReactNode }) {
  return (
    <>
      <dt className="text-slate-500">{label}</dt>
      <dd className="mb-1 min-w-0 leading-5 text-slate-800 [overflow-wrap:anywhere]">{children || <span className="font-medium text-amber-800">Not known</span>}</dd>
    </>
  );
}

function Changes({ e }: { e: EvidenceReport }) {
  const [page, setPage] = useState(1);
  return (
    <Section title="What was changed, and by whom" count={e.changes_total} note="From the sealed log, newest first.">
      {e.changes.length === 0 ? (
        <p className="px-5 pb-5 text-[13px] text-slate-600">Nothing was changed in this period.</p>
      ) : (
        <>
          <ul className="divide-y divide-slate-100 border-t border-slate-100">
            {e.changes.slice((page - 1) * PAGE_SIZE, page * PAGE_SIZE).map((c) => (
              <li key={`${c.at} ${c.what}`} className="grid gap-x-6 gap-y-1 px-5 py-2.5 text-[13px] sm:grid-cols-[180px_minmax(0,1fr)]">
                <span className="text-slate-500">{when(c.at)}</span>
                <span className="text-slate-800 [overflow-wrap:anywhere]">{c.what}</span>
              </li>
            ))}
          </ul>
          <div className="px-5 pb-4">
            <Pager label="Changes" page={page} total={e.changes.length} onPage={setPage} />
          </div>
        </>
      )}
    </Section>
  );
}

function ReviewDialog({ item, onClose }: { item: EvidenceItem; onClose: () => void }) {
  const qc = useQueryClient();
  const { toast } = useToast();
  const longest = REVIEW_WITHIN[item.risk_tier] ?? 1095;
  const [result, setResult] = useState<ReviewResult | "">("");
  const [findings, setFindings] = useState("");
  const [next, setNext] = useState(() => daysAgo(-longest));
  const [sending, setSending] = useState(false);

  async function send() {
    setSending(true);
    try {
      const r = await fetch("/api/evidence/reviews", {
        method: "POST",
        headers: { "content-type": "application/json" },
        body: JSON.stringify({ target: item.id, result, findings, next_review: next }),
      });
      if (!r.ok) throw new Error(await reasonOf(r));
      toast("info", "Review sent. Someone else in Compliance has to approve it.");
      await refreshControls(qc);
      onClose();
    } catch (e) {
      toast("error", (e instanceof Error && e.message) || "The review was not saved. Try again.");
      setSending(false);
    }
  }

  return (
    <Modal
      title={`Review of ${item.name}`}
      onClose={onClose}
      footer={
        <>
          <button onClick={onClose} className={BUTTON.plain}>
            Cancel
          </button>
          <button onClick={send} disabled={sending || !result || !findings.trim() || !next} className={BUTTON.main}>
            Send for approval
          </button>
        </>
      }
    >
      <p>
        Read its limits and test results first. The review counts once a second person approves it, and only for the
        version it was written for.
      </p>
      <fieldset className="mt-4">
        <legend className="mb-1 font-medium text-slate-900">Is it fit for what it is used for?</legend>
        {(Object.keys(REVIEW_RESULTS) as ReviewResult[]).map((key) => (
          <label key={key} className="flex items-center gap-2 py-1 text-slate-800">
            <input type="radio" name="review-result" checked={result === key} onChange={() => setResult(key)} />
            {REVIEW_RESULTS[key]}
          </label>
        ))}
      </fieldset>
      {result === "not_fit" && <p className="mt-1 text-red-700">This does not stop it. Use the emergency stop in Lighthouse for that.</p>}
      <label htmlFor="review-findings" className="mb-1 mt-4 block font-medium text-slate-900">
        What did you check, and what did you find?
      </label>
      <textarea id="review-findings" rows={4} maxLength={2000} value={findings} onChange={(e) => setFindings(e.target.value)} className={`w-full ${FIELD}`} />
      <label htmlFor="review-next" className="mb-1 mt-4 block font-medium text-slate-900">
        Review it again by
      </label>
      <input id="review-next" type="date" value={next} min={daysAgo(-1)} max={daysAgo(-longest)} onChange={(e) => setNext(e.target.value)} className={FIELD} />
      <p className="mt-1 text-[12px] text-slate-500">
        Risk tier {item.risk_tier} can wait {longest} days at most.
      </p>
    </Modal>
  );
}

// The file never leaves this computer: the browser works out its fingerprint and only sends that.
function CheckFile() {
  const picker = useRef<HTMLInputElement>(null);
  const [answer, setAnswer] = useState<{ ok: boolean; text: string } | null>(null);

  async function check(file: File) {
    try {
      const digest = new Uint8Array(await crypto.subtle.digest("SHA-256", await file.arrayBuffer()));
      const mark = [...digest].map((b) => b.toString(16).padStart(2, "0")).join("");
      const r = await fetch(`/api/evidence/file/${mark}`, { cache: "no-store" });
      if (!r.ok) throw new Error(await reasonOf(r));
      const found = (await r.json()) as { known: boolean; what?: string; at?: string };
      setAnswer(
        found.known && found.at
          ? { ok: true, text: `This is exactly the file we made: ${found.what}, on ${when(found.at)}.` }
          : { ok: false, text: "We did not make this file, or it was changed after we made it. Do not rely on it." },
      );
    } catch (e) {
      setAnswer({ ok: false, text: (e instanceof Error && e.message) || "The file could not be checked. Try again." });
    }
  }

  return (
    <>
      <input
        ref={picker}
        type="file"
        accept=".html,text/html"
        aria-label="Evidence file to check"
        className="hidden"
        onChange={(e) => {
          const file = e.target.files?.[0];
          e.target.value = ""; // so the same file can be picked again
          if (file) void check(file);
        }}
      />
      <button onClick={() => picker.current?.click()} className={BUTTON.plain}>
        Check a file
      </button>
      {answer && (
        <Modal
          title={answer.ok ? "The file is genuine" : "The file is not confirmed"}
          tone={answer.ok ? "default" : "danger"}
          onClose={() => setAnswer(null)}
          footer={
            <button onClick={() => setAnswer(null)} className={BUTTON.main}>
              Close
            </button>
          }
        >
          <p>{answer.text}</p>
        </Modal>
      )}
    </>
  );
}

export function EvidenceRefused() {
  return (
    <div className="mx-auto max-w-md px-6 py-20 text-center">
      <p className="text-sm leading-6 text-slate-700">Only Compliance can see the evidence for OSFI E-23.</p>
      <Link href="/lighthouse" className="mt-3 inline-block text-[13px] font-medium">
        Back to Lighthouse
      </Link>
    </div>
  );
}
