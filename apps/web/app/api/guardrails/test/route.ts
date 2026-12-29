import { type NextRequest, NextResponse } from "next/server";

import { callPillar, PILLARS } from "@/lib/pillars";

export const dynamic = "force-dynamic";

// Run a prompt through Lighthouse's real input scanner so an operator can see how it is judged.
// Session-gated by middleware; the browser never reaches Lighthouse directly.
export async function POST(req: NextRequest) {
  const body = await req.json().catch(() => ({}));
  const prompt = typeof body.prompt === "string" ? body.prompt : "";
  try {
    const r = await callPillar(`${PILLARS.lighthouse}/v1/guardrails/test`, {
      method: "POST",
      headers: { "content-type": "application/json" },
      body: JSON.stringify({ prompt }),
      cache: "no-store",
    });
    const data = await r.json().catch(() => ({}));
    return NextResponse.json(data, { status: r.status });
  } catch {
    return NextResponse.json({ error: "Lighthouse is unreachable" }, { status: 502 });
  }
}
