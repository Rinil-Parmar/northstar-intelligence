import { type NextRequest, NextResponse } from "next/server";

import { callPillar, PILLARS } from "@/lib/pillars";

export const dynamic = "force-dynamic";

// Reveal one vaulted PII value. Harbour decides: it checks the signed-in user against the document the
// value was vaulted for, and records who asked and why.
export async function POST(req: NextRequest) {
  const { token, doc_id, reason } = await req.json().catch(() => ({}));
  try {
    const r = await callPillar(`${PILLARS.harbour}/detokenize`, {
      method: "POST",
      headers: { "content-type": "application/json" },
      body: JSON.stringify({ token, doc_id, reason }),
    });
    const data = await r.json().catch(() => ({}));
    return NextResponse.json(data, { status: r.status });
  } catch {
    return NextResponse.json({ error: "Harbour service is unreachable" }, { status: 502 });
  }
}
