import type { PageEvent, PageStatus } from "@/lib/types";

const LOOK: Record<PageStatus, { label: string; tone: string }> = {
  draft: { label: "Draft", tone: "bg-slate-100 text-slate-700" },
  in_review: { label: "In review", tone: "bg-amber-50 text-amber-800" },
  approved: { label: "Approved", tone: "bg-emerald-50 text-emerald-800" },
};

export function StatusTag({ status, returned = false }: { status: PageStatus; returned?: boolean }) {
  const { label, tone } = returned ? { label: "Sent back", tone: "bg-red-50 text-red-700" } : LOOK[status];
  return <span className={`flex-shrink-0 rounded px-2 py-0.5 text-[11px] font-semibold ${tone}`}>{label}</span>;
}

export const EVENT_WORDS: Record<PageEvent["event"], string> = {
  created: "Started",
  drafted: "Drafted by the AI",
  submitted: "Sent for review",
  withdrawn: "Taken back",
  returned: "Sent back",
  approved: "Approved",
  discarded: "Draft deleted",
};

export function when(iso: string): string {
  return new Date(iso).toLocaleString([], { dateStyle: "medium", timeStyle: "short" });
}

export const BUTTON = {
  main: "rounded-md bg-blue-600 px-3.5 py-2 text-[13px] font-semibold text-white hover:bg-blue-800 focus-visible:ring-2 focus-visible:ring-blue-500 focus-visible:ring-offset-1 disabled:opacity-40",
  plain:
    "rounded-md border border-slate-200 bg-white px-3.5 py-2 text-[13px] font-medium text-slate-700 hover:bg-slate-50 focus-visible:ring-2 focus-visible:ring-blue-500 disabled:opacity-40",
  danger:
    "rounded-md bg-red-600 px-3.5 py-2 text-[13px] font-semibold text-white hover:bg-red-700 focus-visible:ring-2 focus-visible:ring-red-500 disabled:opacity-40",
};
