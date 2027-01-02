import type { CreditLimit, CreditOutcome, CreditStatus, CreditTrend } from "@/lib/types";

const OUTCOMES: Record<CreditOutcome, { label: string; tone: string }> = {
  pass: { label: "Within limit", tone: "bg-emerald-50 text-emerald-800" },
  close: { label: "Close to limit", tone: "bg-amber-50 text-amber-800" },
  breach: { label: "Broken", tone: "bg-red-50 text-red-700" },
  unknown: { label: "Figures missing", tone: "bg-slate-100 text-slate-700" },
  by_hand: { label: "Check by hand", tone: "bg-slate-100 text-slate-700" },
  unsettled: { label: "Needs a look", tone: "bg-amber-50 text-amber-800" },
};

// The worst news first.
export const OUTCOME_ORDER: CreditOutcome[] = ["breach", "close", "unsettled", "unknown", "by_hand", "pass"];

export function OutcomeTag({ outcome, count }: { outcome: CreditOutcome; count?: number }) {
  const { label, tone } = OUTCOMES[outcome];
  return (
    <span className={`inline-block flex-shrink-0 whitespace-nowrap rounded px-2 py-0.5 text-[11px] font-semibold ${tone}`}>
      {count !== undefined && `${count} `}
      {count === undefined ? label : label.toLowerCase()}
    </span>
  );
}

const TRENDS: Record<CreditTrend, { label: string; tone: string }> = {
  better: { label: "Better", tone: "text-emerald-800" },
  worse: { label: "Worse", tone: "text-red-700" },
  same: { label: "About the same", tone: "text-slate-600" },
};

export function TrendTag({ way }: { way: CreditTrend }) {
  return <span className={`whitespace-nowrap text-[12px] font-semibold ${TRENDS[way].tone}`}>{TRENDS[way].label}</span>;
}

const STATUSES: Record<CreditStatus, { label: string; tone: string }> = {
  new: { label: "Not read yet", tone: "bg-slate-100 text-slate-700" },
  checking: { label: "Being checked", tone: "bg-amber-50 text-amber-800" },
  confirmed: { label: "Confirmed", tone: "bg-emerald-50 text-emerald-800" },
};

export function ReviewStatus({ status }: { status: CreditStatus }) {
  const { label, tone } = STATUSES[status];
  return <span className={`flex-shrink-0 rounded px-2 py-0.5 text-[11px] font-semibold ${tone}`}>{label}</span>;
}

/** A day such as 2027-03-31. Not through new Date(iso), which reads it as UTC and can show the day before. */
export function day(iso: string): string {
  const [y, m, d] = iso.split("-").map(Number);
  return new Date(y, m - 1, d).toLocaleDateString([], { dateStyle: "medium" });
}

/** Dollars the way a statement prints them, with a loss in brackets. */
export function dollars(value: string): string {
  const n = Number(value);
  const text = Math.abs(n).toLocaleString("en-CA", { maximumFractionDigits: 2 });
  return n < 0 ? `(${text})` : text;
}

export function limitText(limit: CreditLimit): string {
  const number = limit.printed ?? limit.value ?? "?";
  return limit.kind === "min" ? `At least ${number}` : `At most ${number}`;
}
