import { type NextRequest, NextResponse } from "next/server";

import { PILLARS } from "@/lib/pillars";

export const dynamic = "force-dynamic";

export async function POST(req: NextRequest) {
  const body = await req.json();
  try {
    const r = await fetch(`${PILLARS.navigator}/v1/ask`, {
      method: "POST",
      headers: { "content-type": "application/json" },
      body: JSON.stringify(body),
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
