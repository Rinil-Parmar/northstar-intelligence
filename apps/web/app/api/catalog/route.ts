import { NextResponse } from "next/server";

import { PILLARS } from "@/lib/pillars";

export const dynamic = "force-dynamic";

// Harbour catalog: datasets and quality stats. Proxies to Harbour.
export async function GET() {
  try {
    const r = await fetch(`${PILLARS.harbour}/catalog`, { cache: "no-store" });
    const data = await r.json().catch(() => ({}));
    return NextResponse.json(data, { status: r.status });
  } catch {
    return NextResponse.json({ detail: { reasons: ["Harbour service is unreachable"] } }, { status: 502 });
  }
}
