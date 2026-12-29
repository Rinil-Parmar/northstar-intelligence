import { NextResponse } from "next/server";

import { callPillar, PILLARS } from "@/lib/pillars";

export const dynamic = "force-dynamic";

// Agent runs other people started that the signed-in user can sign off.
export async function GET() {
  try {
    const r = await callPillar(`${PILLARS.navigator}/v1/agents/reviews`);
    return NextResponse.json(await r.json().catch(() => ({})), { status: r.status });
  } catch {
    return NextResponse.json({ detail: { reasons: ["Navigator service is unreachable"] } }, { status: 502 });
  }
}
