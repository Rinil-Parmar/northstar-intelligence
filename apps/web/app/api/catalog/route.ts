import { type NextRequest, NextResponse } from "next/server";

import { callPillar, PILLARS } from "@/lib/pillars";

export const dynamic = "force-dynamic";

// Harbour catalog: datasets and quality stats. Proxies to Harbour, forwarding limit, offset and
// tag when the view asks for a page (no limit means every dataset, as before).
export async function GET(req: NextRequest) {
  const limit = req.nextUrl.searchParams.get("limit");
  const offset = req.nextUrl.searchParams.get("offset") ?? "0";
  const tag = req.nextUrl.searchParams.get("tag");
  const qs = limit ? `?${new URLSearchParams({ limit, offset, ...(tag ? { tag } : {}) })}` : "";
  try {
    const r = await callPillar(`${PILLARS.harbour}/catalog${qs}`, { cache: "no-store" });
    const data = await r.json().catch(() => ({}));
    return NextResponse.json(data, { status: r.status });
  } catch {
    return NextResponse.json({ detail: { reasons: ["Harbour service is unreachable"] } }, { status: 502 });
  }
}
