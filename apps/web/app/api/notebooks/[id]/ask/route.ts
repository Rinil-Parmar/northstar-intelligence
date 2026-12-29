import { type NextRequest, NextResponse } from "next/server";

import { getSession } from "@/lib/auth";
import { callPillar, PILLARS } from "@/lib/pillars";

export const dynamic = "force-dynamic";

// Ask within a notebook: Navigator runs the grounded pipeline, streams the checked text, and persists
// both the question and the answer. RBAC roles come from the session, never the browser.
export async function POST(req: NextRequest, { params }: { params: Promise<{ id: string }> }) {
  const session = await getSession();
  if (!session) return NextResponse.json({ detail: { reasons: ["unauthorized"] } }, { status: 401 });
  const { id } = await params;
  const body = await req.json().catch(() => ({}));
  try {
    const r = await callPillar(`${PILLARS.navigator}/v1/notebooks/${encodeURIComponent(id)}/ask/stream`, {
      method: "POST",
      headers: { "content-type": "application/json" },
      body: JSON.stringify({ question: body.question ?? "", roles: session.roles, everywhere: body.everywhere === true }),
      cache: "no-store",
      // When the reader presses Stop, hang up on Navigator too, so the model stops writing.
      signal: req.signal,
    });
    if (!r.ok) return NextResponse.json(await r.json().catch(() => ({})), { status: r.status });
    return new Response(r.body, {
      headers: { "content-type": "text/event-stream", "cache-control": "no-cache, no-transform" },
    });
  } catch {
    return NextResponse.json(
      { detail: { reasons: ["Navigator service is unreachable"] } },
      { status: 502 },
    );
  }
}
