import { type NextRequest, NextResponse } from "next/server";

import { callPillar, PILLARS } from "@/lib/pillars";
import type { TraceStepRow } from "@/lib/types";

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

// Every audit row for one trace_id, merged across pillars and ordered oldest first (the flow order).
export async function GET(_req: NextRequest, { params }: { params: Promise<{ id: string }> }) {
  const { id } = await params;
  const tid = encodeURIComponent(id);
  const [harbour, lighthouse] = await Promise.all([
    rows(`${PILLARS.harbour}/audit?trace_id=${tid}&limit=200`),
    rows(`${PILLARS.lighthouse}/v1/audit?trace_id=${tid}&limit=200`),
  ]);
  const merged = [...harbour, ...lighthouse].sort((a, b) =>
    (a.created_at ?? "").localeCompare(b.created_at ?? ""),
  );
  return NextResponse.json({ trace_id: id, rows: merged });
}
