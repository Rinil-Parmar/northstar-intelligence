import { NextResponse } from "next/server";

import { callPillar, PILLARS, sameBytes } from "@/lib/pillars";

// Passes a request on to Lighthouse as the signed-in user, and its answer back.
export async function toLighthouse(path: string, method = "GET", body?: unknown): Promise<Response> {
  try {
    const r = await callPillar(`${PILLARS.lighthouse}${path}`, {
      method,
      ...(body === undefined ? {} : { headers: { "content-type": "application/json" }, body: JSON.stringify(body) }),
    });
    return await sameBytes(r);
  } catch {
    return NextResponse.json({ detail: { reasons: ["The Lighthouse service did not answer. Try again."] } }, { status: 502 });
  }
}
