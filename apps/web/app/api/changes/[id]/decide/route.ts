import { type NextRequest, NextResponse } from "next/server";

import { callPillar, PILLARS } from "@/lib/pillars";

export const dynamic = "force-dynamic";

// Approve or turn down a control change. Lighthouse checks that the person is in Compliance and is not the
// one who asked for it.
export async function POST(req: NextRequest, { params }: { params: Promise<{ id: string }> }) {
  const { id } = await params;
  const { action } = await req.json().catch(() => ({}));
  try {
    const r = await callPillar(`${PILLARS.lighthouse}/v1/changes/${encodeURIComponent(id)}/decide`, {
      method: "POST",
      headers: { "content-type": "application/json" },
      body: JSON.stringify({ action }),
    });
    return NextResponse.json(await r.json().catch(() => ({})), { status: r.status });
  } catch {
    return NextResponse.json({ detail: { reasons: ["Lighthouse service is unreachable"] } }, { status: 502 });
  }
}
