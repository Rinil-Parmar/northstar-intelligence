import { type NextRequest, NextResponse } from "next/server";

import { callPillar, PILLARS } from "@/lib/pillars";

export const dynamic = "force-dynamic";

// The documents this user may read, by name. Harbour decides which, from the signed identity.
export async function GET(req: NextRequest) {
  const q = req.nextUrl.searchParams.get("q") ?? "";
  try {
    const r = await callPillar(`${PILLARS.harbour}/documents?${new URLSearchParams({ q })}`);
    return NextResponse.json(await r.json().catch(() => ({})), { status: r.status });
  } catch {
    return NextResponse.json({ detail: { reasons: ["Harbour service is unreachable"] } }, { status: 502 });
  }
}
