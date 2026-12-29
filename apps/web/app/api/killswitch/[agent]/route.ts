import { type NextRequest, NextResponse } from "next/server";

import { callPillar, PILLARS } from "@/lib/pillars";

export const dynamic = "force-dynamic";

// Live kill-switch state for one agent. Proxies to Lighthouse. (POST trip/reset lives at /api/killswitch.)
export async function GET(_req: NextRequest, { params }: { params: Promise<{ agent: string }> }) {
  const { agent } = await params;
  try {
    const r = await callPillar(`${PILLARS.lighthouse}/v1/killswitch/${encodeURIComponent(agent)}`, {
      cache: "no-store",
    });
    const data = await r.json().catch(() => ({}));
    return NextResponse.json(data, { status: r.status });
  } catch {
    return NextResponse.json({ detail: { reasons: ["Lighthouse service is unreachable"] } }, { status: 502 });
  }
}
