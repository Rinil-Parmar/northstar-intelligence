import { type NextRequest, NextResponse } from "next/server";

import { PILLARS } from "@/lib/pillars";

export const dynamic = "force-dynamic";

export async function POST(req: NextRequest) {
  const { agent_id, action, reason } = await req.json();
  try {
    const r = await fetch(`${PILLARS.lighthouse}/v1/killswitch/${encodeURIComponent(agent_id)}`, {
      method: "POST",
      headers: { "content-type": "application/json" },
      body: JSON.stringify({ action, reason }),
      cache: "no-store",
    });
    const data = await r.json().catch(() => ({}));
    return NextResponse.json(data, { status: r.status });
  } catch {
    return NextResponse.json({ error: "Lighthouse service is unreachable" }, { status: 502 });
  }
}
