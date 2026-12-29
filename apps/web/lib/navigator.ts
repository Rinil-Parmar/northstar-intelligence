import { NextResponse } from "next/server";

import { callPillar, PILLARS } from "@/lib/pillars";

// Passes a request on to Navigator as the signed-in user, and its answer back.
export async function toNavigator(path: string, method = "GET", body?: unknown): Promise<NextResponse> {
  try {
    const r = await callPillar(`${PILLARS.navigator}${path}`, {
      method,
      ...(body === undefined ? {} : { headers: { "content-type": "application/json" }, body: JSON.stringify(body) }),
    });
    return NextResponse.json(await r.json().catch(() => ({})), { status: r.status });
  } catch {
    return NextResponse.json({ detail: { reasons: ["The Navigator service did not answer. Try again."] } }, { status: 502 });
  }
}
