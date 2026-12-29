import { NextResponse } from "next/server";

import { callPillar, PILLARS } from "@/lib/pillars";

export const dynamic = "force-dynamic";

export async function GET() {
  try {
    const r = await callPillar(`${PILLARS.lighthouse}/v1/registry`, { cache: "no-store" });
    const data = await r.json().catch(() => ({ models: [] }));
    return NextResponse.json(data, { status: r.status });
  } catch {
    return NextResponse.json({ models: [] }, { status: 502 });
  }
}
