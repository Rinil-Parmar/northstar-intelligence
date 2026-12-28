import { type NextRequest, NextResponse } from "next/server";

import { getSession } from "@/lib/auth";
import { PILLARS } from "@/lib/pillars";

export const dynamic = "force-dynamic";

// Agent-run history, scoped to the signed-in owner. The browser never names its own owner and never
// reaches Navigator directly.
export async function GET(req: NextRequest) {
  const session = await getSession();
  if (!session) return NextResponse.json({ error: "unauthorized" }, { status: 401 });
  const qs = new URLSearchParams({
    limit: req.nextUrl.searchParams.get("limit") ?? "10",
    offset: req.nextUrl.searchParams.get("offset") ?? "0",
  });
  try {
    const r = await fetch(`${PILLARS.navigator}/v1/agents/runs?${qs}`, {
      headers: { "x-ns-user": session.email },
      cache: "no-store",
    });
    const data = await r.json().catch(() => ({ runs: [], total: 0 }));
    return NextResponse.json(data, { status: r.status });
  } catch {
    return NextResponse.json({ runs: [], total: 0 }, { status: 502 });
  }
}
