import { NextResponse } from "next/server";

import { callPillar, PILLARS } from "@/lib/pillars";

export const dynamic = "force-dynamic";

// Lists the Knowledge Agents. Proxies to Navigator; the browser never calls a pillar directly.
export async function GET() {
  try {
    const r = await callPillar(`${PILLARS.navigator}/v1/agents`, { cache: "no-store" });
    const data = await r.json().catch(() => []);
    return NextResponse.json(data, { status: r.status });
  } catch {
    return NextResponse.json({ detail: { reasons: ["Navigator service is unreachable"] } }, { status: 502 });
  }
}
