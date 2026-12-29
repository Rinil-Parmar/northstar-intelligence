import { type NextRequest, NextResponse } from "next/server";

import { callPillar, PILLARS } from "@/lib/pillars";

export const dynamic = "force-dynamic";

// A document's governed view: masked chunks + PII token metadata (no plaintext). Session-gated by
// middleware. The browser never reaches Harbour directly.
export async function GET(_req: NextRequest, { params }: { params: Promise<{ id: string }> }) {
  const { id } = await params;
  try {
    const r = await callPillar(`${PILLARS.harbour}/document/${encodeURIComponent(id)}`, { cache: "no-store" });
    const data = await r.json().catch(() => ({}));
    return NextResponse.json(data, { status: r.status });
  } catch {
    return NextResponse.json({ detail: "Harbour service is unreachable" }, { status: 502 });
  }
}
