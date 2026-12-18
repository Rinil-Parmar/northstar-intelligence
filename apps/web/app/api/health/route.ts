import { NextResponse } from "next/server";

import { PILLARS } from "@/lib/pillars";

export const dynamic = "force-dynamic";

export async function GET() {
  try {
    const r = await fetch(`${PILLARS.lighthouse}/health`, { cache: "no-store" });
    const d = await r.json();
    return NextResponse.json({ status: d.status === "ok" ? "ok" : "degraded" });
  } catch {
    return NextResponse.json({ status: "offline" });
  }
}
