import { NextResponse } from "next/server";

import { callPillar, PILLARS } from "@/lib/pillars";

export const dynamic = "force-dynamic";

// Token-economics metrics aggregated from the Lighthouse audit log.
export async function GET() {
  try {
    const r = await callPillar(`${PILLARS.lighthouse}/v1/metrics`, { cache: "no-store" });
    const data = await r.json().catch(() => ({}));
    return NextResponse.json(data, { status: r.status });
  } catch {
    return NextResponse.json({ detail: { reasons: ["Lighthouse service is unreachable"] } }, { status: 502 });
  }
}
