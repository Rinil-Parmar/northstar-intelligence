import { type NextRequest, NextResponse } from "next/server";

import { getSession } from "@/lib/auth";
import { PILLARS } from "@/lib/pillars";

export const dynamic = "force-dynamic";

// Notebooks are user-scoped. The owner is the signed-in session's email, sent to Navigator as a
// trusted header; the browser never names its own owner and never reaches Navigator directly.
export async function GET() {
  const session = await getSession();
  if (!session) return NextResponse.json({ error: "unauthorized" }, { status: 401 });
  try {
    const r = await fetch(`${PILLARS.navigator}/v1/notebooks`, {
      headers: { "x-ns-user": session.email },
      cache: "no-store",
    });
    const data = await r.json().catch(() => []);
    return NextResponse.json(data, { status: r.status });
  } catch {
    return NextResponse.json([], { status: 502 });
  }
}

export async function POST(req: NextRequest) {
  const session = await getSession();
  if (!session) return NextResponse.json({ error: "unauthorized" }, { status: 401 });
  const body = await req.json().catch(() => ({}));
  try {
    const r = await fetch(`${PILLARS.navigator}/v1/notebooks`, {
      method: "POST",
      headers: { "content-type": "application/json", "x-ns-user": session.email },
      body: JSON.stringify({ title: body.title ?? "Untitled notebook" }),
      cache: "no-store",
    });
    const data = await r.json().catch(() => ({}));
    return NextResponse.json(data, { status: r.status });
  } catch {
    return NextResponse.json({ error: "Navigator is unreachable" }, { status: 502 });
  }
}
