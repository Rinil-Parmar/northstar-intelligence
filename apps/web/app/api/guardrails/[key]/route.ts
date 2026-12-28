import { type NextRequest, NextResponse } from "next/server";

import { getSession } from "@/lib/auth";
import { PILLARS } from "@/lib/pillars";

export const dynamic = "force-dynamic";

// Enable or disable a guardrail. Server-enforced RBAC: only a Compliance user (second line of defence)
// may change a control. The signed-in email is passed to Lighthouse as the actor, so the change is
// attributable on the immutable audit log. The browser never reaches Lighthouse directly.
export async function PATCH(req: NextRequest, { params }: { params: Promise<{ key: string }> }) {
  const session = await getSession();
  if (!session) return NextResponse.json({ error: "Not signed in" }, { status: 401 });
  if (!session.roles.includes("Compliance")) {
    return NextResponse.json({ error: "Only Compliance can change guardrails" }, { status: 403 });
  }
  const { key } = await params;
  const body = await req.json().catch(() => ({}));
  const enabled = Boolean(body.enabled);
  const note = typeof body.note === "string" ? body.note : "";
  try {
    const r = await fetch(`${PILLARS.lighthouse}/v1/guardrails/${encodeURIComponent(key)}`, {
      method: "PATCH",
      headers: { "content-type": "application/json" },
      body: JSON.stringify({ enabled, actor: session.email, note }),
      cache: "no-store",
    });
    const data = await r.json().catch(() => ({}));
    return NextResponse.json(data, { status: r.status });
  } catch {
    return NextResponse.json({ error: "Lighthouse is unreachable" }, { status: 502 });
  }
}
