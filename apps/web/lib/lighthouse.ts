import { NextResponse } from "next/server";

import { callPillar, PILLARS } from "@/lib/pillars";

// Passes a request on to Lighthouse as the signed-in user, and its answer back, byte for byte. The evidence
// file depends on that: one changed byte and its fingerprint no longer matches.
export async function toLighthouse(path: string, method = "GET", body?: unknown): Promise<Response> {
  try {
    const r = await callPillar(`${PILLARS.lighthouse}${path}`, {
      method,
      ...(body === undefined ? {} : { headers: { "content-type": "application/json" }, body: JSON.stringify(body) }),
    });
    const headers = new Headers({ "cache-control": "no-store" });
    for (const name of ["content-type", "content-disposition"]) {
      const value = r.headers.get(name);
      if (value) headers.set(name, value);
    }
    return new Response(await r.arrayBuffer(), { status: r.status, headers });
  } catch {
    return NextResponse.json({ detail: { reasons: ["The Lighthouse service did not answer. Try again."] } }, { status: 502 });
  }
}
