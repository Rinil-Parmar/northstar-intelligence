import { NextResponse } from "next/server";

import { callPillar, PILLARS } from "@/lib/pillars";

export const dynamic = "force-dynamic";

// The Lighthouse agent inventory: registered agents plus any unregistered ids seen in the audit log.
// Session-gated by middleware; the browser never reaches Lighthouse directly.
export async function GET() {
  try {
    const r = await callPillar(`${PILLARS.lighthouse}/v1/agents`, { cache: "no-store" });
    const data = await r.json().catch(() => ({ agents: [], unregistered: [] }));
    return NextResponse.json(data, { status: r.status });
  } catch {
    return NextResponse.json({ agents: [], unregistered: [] }, { status: 502 });
  }
}
