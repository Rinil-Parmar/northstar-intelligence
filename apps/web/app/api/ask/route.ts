import { type NextRequest, NextResponse } from "next/server";

import { getRoles } from "@/lib/auth";
import { callPillar, PILLARS } from "@/lib/pillars";

export const dynamic = "force-dynamic";

export async function POST(req: NextRequest) {
  const body = await req.json().catch(() => ({}));
  // RBAC is server-enforced: roles come from the signed-in session, never from the browser.
  const payload = { ...body, roles: await getRoles() };
  try {
    const r = await callPillar(`${PILLARS.navigator}/v1/ask`, {
      method: "POST",
      headers: { "content-type": "application/json" },
      body: JSON.stringify(payload),
      cache: "no-store",
    });
    const data = await r.json().catch(() => ({}));
    return NextResponse.json(data, { status: r.status });
  } catch {
    return NextResponse.json(
      { detail: { reasons: ["Navigator service is unreachable"] } },
      { status: 502 },
    );
  }
}
