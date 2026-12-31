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
