import { type NextRequest, NextResponse } from "next/server";

import { getSession } from "@/lib/auth";
import { PILLARS } from "@/lib/pillars";

export const dynamic = "force-dynamic";

// One persisted agent run, scoped to the signed-in owner. Used to open an approval straight from the
// dashboard. The browser never names its own owner and never reaches Navigator directly.
export async function GET(_req: NextRequest, { params }: { params: Promise<{ id: string }> }) {
  const session = await getSession();
  if (!session) return NextResponse.json({ error: "unauthorized" }, { status: 401 });
  const { id } = await params;
  try {
    const r = await fetch(`${PILLARS.navigator}/v1/agents/runs/${encodeURIComponent(id)}`, {
      headers: { "x-ns-user": session.email },
      cache: "no-store",
    });
    const data = await r.json().catch(() => ({}));
    return NextResponse.json(data, { status: r.status });
  } catch {
    return NextResponse.json({ detail: { reasons: ["Navigator service is unreachable"] } }, { status: 502 });
  }
}
