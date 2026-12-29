import { type NextRequest, NextResponse } from "next/server";

import { callPillar, PILLARS } from "@/lib/pillars";

export const dynamic = "force-dynamic";

// Ingest a document through Harbour's governed pipeline (quality gates, PII vault, index, audit).
// The server stamps created_at so the browser never has to.
export async function POST(req: NextRequest) {
  const body = await req.json().catch(() => null);
  if (!body || typeof body.id !== "string" || typeof body.content !== "string") {
    return NextResponse.json({ detail: { reasons: ["id and content are required"] } }, { status: 400 });
  }
  const payload = {
    id: body.id,
    source: typeof body.source === "string" && body.source ? body.source : "manual-upload",
    content: body.content,
    created_at: new Date().toISOString(),
    entitlements: Array.isArray(body.entitlements) ? body.entitlements : [],
  };
  try {
    const r = await callPillar(`${PILLARS.harbour}/ingest`, {
      method: "POST",
      headers: { "content-type": "application/json" },
      body: JSON.stringify(payload),
      cache: "no-store",
    });
    const data = await r.json().catch(() => ({}));
    return NextResponse.json(data, { status: r.status });
  } catch {
    return NextResponse.json({ detail: { reasons: ["Harbour service is unreachable"] } }, { status: 502 });
  }
}
