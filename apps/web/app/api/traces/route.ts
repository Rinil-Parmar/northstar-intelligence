import { type NextRequest, NextResponse } from "next/server";

import { callPillar, PILLARS } from "@/lib/pillars";
import type { TracesResponse, TraceSummary } from "@/lib/types";

export const dynamic = "force-dynamic";

const NEWEST = 500; // the most each service returns

interface PillarTrace {
  trace_id: string;
  steps: number;
  last_at: string;
  decisions: string[]; // in order
}

async function newest(url: string): Promise<PillarTrace[] | null> {
  try {
    const r = await callPillar(`${url}?limit=${NEWEST}`);
    return r.ok ? ((await r.json()).traces as PillarTrace[]) : null;
  } catch {
    return null;
  }
}

const PASSED = ["allow", "retrieve", "reveal", "policy-change"];

function summarize(trace_id: string, harbour?: PillarTrace, lighthouse?: PillarTrace): TraceSummary {
  const has = (t: PillarTrace | undefined, ...names: string[]) => t?.decisions.some((d) => names.includes(d));
  const both = [harbour, lighthouse].filter((t) => t !== undefined);
  return {
    trace_id,
    kind: has(lighthouse, "policy-change")
      ? "control"
      : lighthouse
        ? "ask"
        : has(harbour, "retrieve")
          ? "retrieve"
          : has(harbour, "reveal", "denied")
            ? "access"
            : "ingest",
    pillars: [...(harbour ? ["harbour"] : []), ...(lighthouse ? ["lighthouse"] : [])],
    decisions: [...new Set(both.flatMap((t) => t.decisions))],
    // The decision that matters: the Lighthouse outcome for a question, otherwise the last one recorded.
    final_decision: (lighthouse ?? harbour)?.decisions.at(-1) ?? "unknown",
    steps: both.reduce((n, t) => n + t.steps, 0),
    last_at: both.map((t) => t.last_at).sort().at(-1) ?? null,
  };
}

// One page of recent requests, merged across both services by trace_id. show is "all", "stopped" or a kind.
export async function GET(req: NextRequest) {
  const read = (name: string, fallback: number) => {
    const n = Number(req.nextUrl.searchParams.get(name) ?? fallback);
    return Number.isInteger(n) && n >= 0 ? n : fallback;
  };
  const show = req.nextUrl.searchParams.get("show") ?? "all";
  const offset = read("offset", 0);
  const limit = Math.min(read("limit", 10), 50);

  const [harbour, lighthouse] = await Promise.all([
    newest(`${PILLARS.harbour}/audit/traces`),
    newest(`${PILLARS.lighthouse}/v1/audit/traces`),
  ]);
  if (!harbour && !lighthouse) {
    return NextResponse.json({ detail: { reasons: ["Harbour and Lighthouse did not answer"] } }, { status: 502 });
  }
  // Past the end of a full list, a request could be missing its other half, so stop where the shorter one does.
  const full = [harbour, lighthouse].filter((list) => list?.length === NEWEST);
  const oldest = full.map((list) => list?.at(-1)?.last_at ?? "").sort().at(-1) ?? "";
  const byId = (list: PillarTrace[] | null) => new Map((list ?? []).map((t) => [t.trace_id, t]));
  const h = byId(harbour);
  const l = byId(lighthouse);
  const found = [...new Set([...h.keys(), ...l.keys()])]
    .filter((id) => id !== "audit-seal") // written when the services set up the log, not by a request
    .map((id) => summarize(id, h.get(id), l.get(id)))
    .filter((t) => (t.last_at ?? "") >= oldest)
    .filter((t) => show === "all" || (show === "stopped" ? !PASSED.includes(t.final_decision) : t.kind === show))
    .sort((a, b) => (b.last_at ?? "").localeCompare(a.last_at ?? ""));
  return NextResponse.json({
    traces: found.slice(offset, offset + limit),
    total: found.length,
    more: full.length > 0,
    missing: [...(harbour ? [] : ["Harbour"]), ...(lighthouse ? [] : ["Lighthouse"])],
  } satisfies TracesResponse);
}
