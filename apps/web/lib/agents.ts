import type { ControlChange, GuardrailInfo, ReviewResult } from "@/lib/types";

// The AI workers that ask Lighthouse for answers, by the id each one runs under. Lighthouse owns the full
// inventory; this is for showing a name, and for keeping the stop switch usable if the inventory is down.
export const AGENTS: { agent_id: string; name: string }[] = [
  { agent_id: "credit-memo", name: "Credit Memo" },
  { agent_id: "credit-review", name: "Credit Review" },
  { agent_id: "credit-risk", name: "Credit Risk" },
  { agent_id: "notebook-assistant", name: "Notebook assistant" },
  { agent_id: "policy-expense", name: "Policy & Expense" },
];

const NAMES: Record<string, string> = {
  ...Object.fromEntries(AGENTS.map((a) => [a.agent_id, a.name])),
  "control-plane": "Control change",
};

// Older log rows keep the id they were written with.
export function agentName(id: string): string {
  return NAMES[id] ?? id;
}

export const REVIEW_RESULTS: Record<ReviewResult, string> = {
  fit: "Fit for use",
  fit_with_limits: "Fit for use, with limits",
  not_fit: "Not fit for use",
};

/** What someone asked for, in one line. */
/** "January 2027", from 2027-01. */
function monthName(month: string): string {
  return new Date(`${month}-01T00:00:00Z`).toLocaleDateString([], { month: "long", year: "numeric", timeZone: "UTC" });
}

export function changeText(c: ControlChange, guardrails?: GuardrailInfo[] | null): string {
  if (c.kind === "agent") return `Restart ${agentName(c.target)}`;
  if (c.kind === "review") return `Review of ${agentName(c.target)}: ${c.result ? REVIEW_RESULTS[c.result] : "no result"}`;
  if (c.kind === "budget") return `Raise the token budget for ${monthName(c.target)} to ${(c.tokens ?? 0).toLocaleString("en-CA")}`;
  return `Turn ${c.turn_on ? "on" : "off"} ${guardrails?.find((g) => g.key === c.target)?.name ?? c.target}`;
}
