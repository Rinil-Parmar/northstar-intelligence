import { type NextRequest, NextResponse } from "next/server";

import { callPillar, PILLARS } from "@/lib/pillars";

export const dynamic = "force-dynamic";

// Ask for a higher token budget this month. Lighthouse checks that the person is in Finance, and someone in
// Compliance has to approve it before anything changes.
export async function POST(req: NextRequest) {
  const { tokens, reason } = await req.json().catch(() => ({}));
  try {
    const r = await callPillar(`${PILLARS.lighthouse}/v1/budget/requests`, {
      method: "POST",
      headers: { "content-type": "application/json" },
      body: JSON.stringify({ tokens, reason }),
    });
    return NextResponse.json(await r.json().catch(() => ({})), { status: r.status });
  } catch {
    return NextResponse.json({ detail: { reasons: ["Lighthouse service is unreachable"] } }, { status: 502 });
  }
}
