import { type NextRequest, NextResponse } from "next/server";

import { callPillar, PILLARS } from "@/lib/pillars";

export const dynamic = "force-dynamic";

// A page of control-plane audit rows. Proxies to Lighthouse, forwarding limit, offset and the stopped-only filter.
export async function GET(req: NextRequest) {
  const limit = req.nextUrl.searchParams.get("limit") ?? "20";
  const offset = req.nextUrl.searchParams.get("offset") ?? "0";
  const stopped = req.nextUrl.searchParams.get("stopped") === "true";
  const qs = new URLSearchParams({ limit, offset, stopped: String(stopped) });
  try {
    const r = await callPillar(`${PILLARS.lighthouse}/v1/audit?${qs}`, {
      cache: "no-store",
    });
    const data = await r.json().catch(() => ({}));
    return NextResponse.json(data, { status: r.status });
  } catch {
    return NextResponse.json({ detail: { reasons: ["Lighthouse service is unreachable"] } }, { status: 502 });
  }
}
