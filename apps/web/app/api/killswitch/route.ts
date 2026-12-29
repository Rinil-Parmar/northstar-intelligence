import { type NextRequest, NextResponse } from "next/server";

import { getSession } from "@/lib/auth";
import { PILLARS } from "@/lib/pillars";

export const dynamic = "force-dynamic";

// Stop or restart an agent. Only Compliance may use it, and the signed-in email goes to Lighthouse as the
// actor, so every change on the audit log has a name.
export async function POST(req: NextRequest) {
  const session = await getSession();
  if (!session) return NextResponse.json({ error: "Not signed in" }, { status: 401 });
  if (!session.roles.includes("Compliance")) {
    return NextResponse.json({ error: "Only Compliance can use the kill switch" }, { status: 403 });
  }
  const { agent_id, action, reason } = await req.json().catch(() => ({}));
  if (typeof agent_id !== "string" || !agent_id.trim()) {
    return NextResponse.json({ error: "agent_id is required" }, { status: 400 });
  }
  try {
    const r = await fetch(`${PILLARS.lighthouse}/v1/killswitch/${encodeURIComponent(agent_id.trim())}`, {
      method: "POST",
      headers: { "content-type": "application/json" },
      body: JSON.stringify({ action, reason, actor: session.email }),
      cache: "no-store",
    });
    const data = await r.json().catch(() => ({}));
    return NextResponse.json(data, { status: r.status });
  } catch {
    return NextResponse.json({ error: "Lighthouse service is unreachable" }, { status: 502 });
  }
}
