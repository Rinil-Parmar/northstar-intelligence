import { type NextRequest, NextResponse } from "next/server";

import { getRoles, getSession } from "@/lib/auth";
import { PILLARS } from "@/lib/pillars";

export const dynamic = "force-dynamic";

// Starts an agent run. A flagged decision comes back as status "awaiting_human" with a thread_id.
// The run is persisted under the signed-in owner, so roles and owner both come from the session.
export async function POST(req: NextRequest, { params }: { params: Promise<{ key: string }> }) {
  const { key } = await params;
  const session = await getSession();
  if (!session) return NextResponse.json({ error: "unauthorized" }, { status: 401 });
  const body = await req.json().catch(() => ({}));
  // RBAC is server-enforced: roles come from the signed-in session, never from the browser.
  const payload = { ...body, roles: await getRoles() };
  try {
    const r = await fetch(`${PILLARS.navigator}/v1/agents/${encodeURIComponent(key)}/run`, {
      method: "POST",
      headers: { "content-type": "application/json", "x-ns-user": session.email },
      body: JSON.stringify(payload),
      cache: "no-store",
    });
    const data = await r.json().catch(() => ({}));
    return NextResponse.json(data, { status: r.status });
  } catch {
    return NextResponse.json({ detail: { reasons: ["Navigator service is unreachable"] } }, { status: 502 });
  }
}
