import { type NextRequest, NextResponse } from "next/server";

import { getSession } from "@/lib/auth";
import { PILLARS } from "@/lib/pillars";

export const dynamic = "force-dynamic";

// Resumes a paused run with the human's decision (approve, reject, or override). The decision is
// recorded on the persisted run under the signed-in owner.
export async function POST(req: NextRequest, { params }: { params: Promise<{ key: string }> }) {
  const { key } = await params;
  const session = await getSession();
  if (!session) return NextResponse.json({ error: "unauthorized" }, { status: 401 });
  const body = await req.json();
  try {
    const r = await fetch(`${PILLARS.navigator}/v1/agents/${encodeURIComponent(key)}/resume`, {
      method: "POST",
      headers: { "content-type": "application/json", "x-ns-user": session.email },
      body: JSON.stringify(body),
      cache: "no-store",
    });
    const data = await r.json().catch(() => ({}));
    return NextResponse.json(data, { status: r.status });
  } catch {
    return NextResponse.json({ detail: { reasons: ["Navigator service is unreachable"] } }, { status: 502 });
  }
}
