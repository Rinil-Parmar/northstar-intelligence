"use client";

import { useQueryClient } from "@tanstack/react-query";
import Link from "next/link";
import { type FormEvent, useState } from "react";

import { Modal } from "@/components/Modal";
import { BUTTON } from "@/components/pages/status";
import { useToast } from "@/components/Toast";
import { refreshControls } from "@/lib/queries";
import type { MetricsResponse } from "@/lib/types";

const count = (n: number) => n.toLocaleString("en-CA");

/** "February 1", from a day such as 2027-02-01. */
function resetDay(iso: string): string {
  return new Date(iso).toLocaleDateString([], { month: "long", day: "numeric", timeZone: "UTC" });
}

/** How much of this month's tokens is spent, and for Finance a way to ask for more. */
export function TokenBudget({ metrics, canAsk, waiting }: { metrics: MetricsResponse; canAsk: boolean; waiting: boolean }) {
  const [asking, setAsking] = useState(false);
  const { token_budget: limit, tokens_used: used, tokens_remaining: left, budget_raised: raised } = metrics;
  const gone = limit > 0 && left <= 0;
  const share = Math.min(100, (used / Math.max(limit, 1)) * 100);

  return (
    <div className="rounded-md border border-slate-200 bg-slate-50 p-3">
      <div className="mb-1.5 flex items-center justify-between">
        <span className="text-[11px] font-medium uppercase tracking-[0.4px] text-slate-500">Token budget this month</span>
        <span className="text-[11px] font-semibold text-slate-700 tabular-nums">${metrics.cost_usd.toFixed(4)} spent</span>
      </div>
      {limit > 0 && (
        <div className="h-2 overflow-hidden rounded-full bg-slate-200">
          <div className={`h-full rounded-full ${gone ? "bg-red-600" : metrics.budget_low ? "bg-amber-500" : "bg-blue-500"}`} style={{ width: `${share.toFixed(2)}%` }} />
        </div>
      )}
      <div className="mt-1.5 flex items-center justify-between text-[11px] text-slate-500 tabular-nums">
        <span>
          <span className="font-semibold text-slate-800">{count(used)}</span> tokens used
        </span>
        <span>{limit > 0 ? `${count(left)} of ${count(limit)} left` : "No limit is set"}</span>
      </div>
      {gone ? (
        <div className="mt-2 rounded bg-red-50 px-2 py-1 text-[11px] font-medium text-red-700">
          The budget is used up, so new requests are blocked until it starts again or is raised.
        </div>
      ) : (
        metrics.budget_low && (
          <div className="mt-2 rounded bg-amber-50 px-2 py-1 text-[11px] font-medium text-amber-900">
            {Math.floor(share)}% is used. When it runs out, every AI feature stops.
          </div>
        )
      )}
      <div className="mt-1.5 text-[11px] text-slate-500">
        {limit > 0 && metrics.budget_resets_on && <p>Starts again on {resetDay(metrics.budget_resets_on)}.</p>}
        {raised && (
          <p className="break-words">
            Raised from {count(raised.normal)} for this month. Asked by {raised.asked_by}, approved by {raised.approved_by}.
          </p>
        )}
        {metrics.tokens_total !== undefined && (
          <p>
            Since day one: {count(metrics.tokens_total)} tokens, ${(metrics.cost_usd_total ?? 0).toFixed(4)}.
          </p>
        )}
        {(metrics.rate_limit_per_min ?? 0) > 0 && <p>At most {count(metrics.rate_limit_per_min ?? 0)} requests a minute per agent.</p>}
        {(metrics.rate_limit_per_person ?? 0) > 0 && <p>At most {count(metrics.rate_limit_per_person ?? 0)} a minute per person.</p>}
      </div>
      {limit > 0 &&
        (waiting ? (
          <p className="mt-2 text-[12px] font-medium text-amber-800">A higher budget is waiting for approval.</p>
        ) : (
          canAsk && (
            <button onClick={() => setAsking(true)} className="mt-2 rounded text-[12px] font-medium text-blue-700 hover:text-blue-900 focus-visible:ring-2 focus-visible:ring-blue-500">
              Ask for more this month
            </button>
          )
        ))}
      {asking && <AskDialog metrics={metrics} onClose={() => setAsking(false)} />}
    </div>
  );
}

const FIELD = "w-full rounded-md border border-slate-300 bg-white px-3 py-2 text-[13px] text-slate-900 outline-none focus-visible:ring-2 focus-visible:ring-blue-500";

function AskDialog({ metrics, onClose }: { metrics: MetricsResponse; onClose: () => void }) {
  const { toast } = useToast();
  const qc = useQueryClient();
  const [typed, setTyped] = useState(count(metrics.token_budget * 2));
  const [reason, setReason] = useState("");
  const [busy, setBusy] = useState(false);
  const [problem, setProblem] = useState<string | null>(null);
  const digits = typed.replace(/[\s,]/g, "");
  const tokens = /^\d{1,12}$/.test(digits) ? Number(digits) : null;
  // What a token has cost so far. Unknown until something was spent.
  const price = metrics.tokens_total ? (metrics.cost_usd_total ?? 0) / metrics.tokens_total : null;

  async function send(e: FormEvent) {
    e.preventDefault();
    if (tokens === null || !reason.trim() || busy) return;
    setBusy(true);
    setProblem(null);
    try {
      const r = await fetch("/api/budget", {
        method: "POST",
        headers: { "content-type": "application/json" },
        body: JSON.stringify({ tokens, reason: reason.trim() }),
      });
      if (r.ok) {
        toast("info", "Request sent. Someone in Compliance has to approve it.");
        await refreshControls(qc);
        onClose();
        return;
      }
      const data = await r.json().catch(() => ({}));
      setProblem(data?.detail?.reasons?.[0] ?? "The request was not saved. Try again.");
    } catch {
      setProblem("Could not reach the server. Try again.");
    }
    setBusy(false);
  }

  return (
    <Modal
      title="Ask for more budget this month"
      subtitle="Someone in Compliance has to approve it"
      onClose={onClose}
      footer={
        <>
          <button onClick={onClose} className={BUTTON.plain}>
            Cancel
          </button>
          <button type="submit" form="budget-request" disabled={tokens === null || !reason.trim() || busy} className={BUTTON.main}>
            {busy ? "Sending..." : "Send request"}
          </button>
        </>
      }
    >
      <form id="budget-request" onSubmit={send} className="flex flex-col gap-4">
        <p>
          The limit is {count(metrics.token_budget)} tokens now. A higher one counts until this month ends, and then the normal limit is back. Your name and reason go on the audit log.
        </p>
        <div>
          <label htmlFor="budget-tokens" className="mb-1 block font-medium text-slate-900">
            New limit for this month, in tokens
          </label>
          <input id="budget-tokens" inputMode="numeric" value={typed} onChange={(e) => setTyped(e.target.value)} className={`${FIELD} tabular-nums`} aria-describedby="budget-cost" />
          <p id="budget-cost" className="mt-1 text-[12px] text-slate-500">
            {tokens === null ? "Type a whole number, like 3,000,000." : price ? `Using all of it costs about US$${(tokens * price).toFixed(2)}, at what a token has cost us so far.` : ""}
          </p>
        </div>
        <div>
          <label htmlFor="budget-reason" className="mb-1 block font-medium text-slate-900">
            Why is more needed?
          </label>
          <textarea id="budget-reason" value={reason} onChange={(e) => setReason(e.target.value)} maxLength={500} rows={3} className={`${FIELD} resize-y`} />
        </div>
        {problem && (
          <p role="alert" className="text-red-700">
            {problem}
          </p>
        )}
      </form>
    </Modal>
  );
}

/** Shown on the dashboard, because few people open Lighthouse before the AI stops. */
export function BudgetWarning({ metrics }: { metrics?: MetricsResponse }) {
  if (!metrics?.budget_low) return null;
  const gone = metrics.tokens_remaining <= 0;
  const reset = metrics.budget_resets_on ? resetDay(metrics.budget_resets_on) : "next month";
  return (
    <div role="status" className={`flex flex-wrap items-center gap-x-4 gap-y-1 rounded-lg border px-4 py-3 text-[13px] leading-5 ${gone ? "border-red-200 bg-red-50 text-red-800" : "border-amber-200 bg-amber-50 text-amber-900"}`}>
      <span>
        <b className="font-semibold">{gone ? "The AI budget for this month is used up." : "The AI budget for this month is running low."}</b>{" "}
        {gone ? `AI features are stopped until ${reset}.` : `${count(metrics.tokens_remaining)} of ${count(metrics.token_budget)} tokens are left until ${reset}.`}
      </span>
      <Link href="/lighthouse" className="font-medium">
        Open Lighthouse
      </Link>
    </div>
  );
}
