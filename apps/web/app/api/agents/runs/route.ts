import { NextResponse } from "next/server";

import { getSession } from "@/lib/auth";
import { PILLARS } from "@/lib/pillars";

export const dynamic = "force-dynamic";

// Agent-run history, scoped to the signed-in owner. The browser never names its own owner and never
// reaches Navigator directly.
export async function GET() {
  const session = await getSession();
  if (!session) return NextResponse.json({ error: "unauthorized" }, { status: 401 });
  try {
    const r = await fetch(`${PILLARS.navigator}/v1/agents/runs`, {
      headers: { "x-ns-user": session.email },
      cache: "no-store",
    });
    const data = await r.json().catch(() => ({ runs: [], total: 0 }));
    return NextResponse.json(data, { status: r.status });
  } catch {
    return NextResponse.json({ runs: [], total: 0 }, { status: 502 });
  }
}
