import { NextResponse } from "next/server";

import { callPillar, PILLARS } from "@/lib/pillars";

export const dynamic = "force-dynamic";

// Control changes waiting for a second person in Compliance.
export async function GET() {
  try {
    const r = await callPillar(`${PILLARS.lighthouse}/v1/changes?limit=50`);
    return NextResponse.json(await r.json().catch(() => ({})), { status: r.status });
  } catch {
    return NextResponse.json({ detail: { reasons: ["Lighthouse service is unreachable"] } }, { status: 502 });
  }
}
