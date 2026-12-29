import { NextResponse } from "next/server";

import { callPillar, PILLARS } from "@/lib/pillars";
import type { TraceStepRow, TraceSummary } from "@/lib/types";

export const dynamic = "force-dynamic";

async function rows(url: string): Promise<TraceStepRow[]> {
  try {
    const r = await callPillar(url, { cache: "no-store" });
    if (!r.ok) return [];
    const data = await r.json();
    return (data.entries ?? []) as TraceStepRow[];
  } catch {
    return [];
  }
}

function summarize(trace_id: string, group: TraceStepRow[]): TraceSummary {
  const pillars = [...new Set(group.map((r) => r.pillar))];
  const decisions = [...new Set(group.map((r) => r.policy_decision))];
  const hasLighthouse = group.some((r) => r.pillar === "lighthouse");
  const hasRetrieve = group.some((r) => r.policy_decision === "retrieve");
  const hasAccess = group.some((r) => r.policy_decision === "reveal" || r.policy_decision === "denied");
  const kind: TraceSummary["kind"] = hasLighthouse ? "ask" : hasRetrieve ? "retrieve" : hasAccess ? "access" : "ingest";
  const sorted = [...group].sort((a, b) => (a.created_at ?? "").localeCompare(b.created_at ?? ""));
  const last = sorted[sorted.length - 1];
  // The decision that matters: the Lighthouse outcome for an ask, otherwise the last recorded one.
  const outcome = hasLighthouse
    ? group.filter((r) => r.pillar === "lighthouse").at(-1)?.policy_decision
    : last?.policy_decision;
  return {
    trace_id,
    kind,
    pillars,
    decisions,
    final_decision: outcome ?? "unknown",
    steps: group.length,
    last_at: last?.created_at ?? null,
  };
}

// Recent traces, merged across both pillars by trace_id. The browser never calls a pillar directly.
export async function GET() {
  const [harbour, lighthouse] = await Promise.all([
    rows(`${PILLARS.harbour}/audit?limit=150`),
    rows(`${PILLARS.lighthouse}/v1/audit?limit=150`),
  ]);
  const byTrace = new Map<string, TraceStepRow[]>();
  for (const row of [...harbour, ...lighthouse]) {
    if (!row.trace_id) continue;
    const g = byTrace.get(row.trace_id) ?? [];
    g.push(row);
    byTrace.set(row.trace_id, g);
  }
  const traces = [...byTrace.entries()]
    .map(([id, group]) => summarize(id, group))
    .sort((a, b) => (b.last_at ?? "").localeCompare(a.last_at ?? ""))
    .slice(0, 30);
  return NextResponse.json({ traces });
}
