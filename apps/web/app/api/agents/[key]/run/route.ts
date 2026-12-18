import { type NextRequest, NextResponse } from "next/server";

import { PILLARS } from "@/lib/pillars";

export const dynamic = "force-dynamic";

// Starts an agent run. A flagged decision comes back as status "awaiting_human" with a thread_id.
export async function POST(req: NextRequest, { params }: { params: Promise<{ key: string }> }) {
  const { key } = await params;
  const body = await req.json();
  try {
    const r = await fetch(`${PILLARS.navigator}/v1/agents/${encodeURIComponent(key)}/run`, {
      method: "POST",
      headers: { "content-type": "application/json" },
      body: JSON.stringify(body),
      cache: "no-store",
    });
    const data = await r.json().catch(() => ({}));
    return NextResponse.json(data, { status: r.status });
  } catch {
    return NextResponse.json({ detail: { reasons: ["Navigator service is unreachable"] } }, { status: 502 });
  }
}
