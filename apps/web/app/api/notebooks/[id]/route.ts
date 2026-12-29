import { type NextRequest, NextResponse } from "next/server";

import { getSession } from "@/lib/auth";
import { callPillar, PILLARS } from "@/lib/pillars";

export const dynamic = "force-dynamic";

async function proxy(method: string, id: string, body?: unknown) {
  const init: RequestInit = {
    method,
    headers: { "content-type": "application/json" },
    cache: "no-store",
  };
  if (body !== undefined) init.body = JSON.stringify(body);
  const r = await callPillar(`${PILLARS.navigator}/v1/notebooks/${encodeURIComponent(id)}`, init);
  const data = await r.json().catch(() => ({}));
  return NextResponse.json(data, { status: r.status });
}

export async function GET(_req: NextRequest, { params }: { params: Promise<{ id: string }> }) {
  const session = await getSession();
  if (!session) return NextResponse.json({ error: "unauthorized" }, { status: 401 });
  const { id } = await params;
  try {
    return await proxy("GET", id);
  } catch {
    return NextResponse.json({ error: "Navigator is unreachable" }, { status: 502 });
  }
}

export async function PATCH(req: NextRequest, { params }: { params: Promise<{ id: string }> }) {
  const session = await getSession();
  if (!session) return NextResponse.json({ error: "unauthorized" }, { status: 401 });
  const { id } = await params;
  const body = await req.json().catch(() => ({}));
  try {
    // Only what was sent changes. doc_ids sent as null means every document again.
    return await proxy("PATCH", id, {
      ...("title" in body ? { title: body.title } : {}),
      ...("doc_ids" in body ? { doc_ids: body.doc_ids } : {}),
    });
  } catch {
    return NextResponse.json({ error: "Navigator is unreachable" }, { status: 502 });
  }
}

export async function DELETE(_req: NextRequest, { params }: { params: Promise<{ id: string }> }) {
  const session = await getSession();
  if (!session) return NextResponse.json({ error: "unauthorized" }, { status: 401 });
  const { id } = await params;
  try {
    return await proxy("DELETE", id);
  } catch {
    return NextResponse.json({ error: "Navigator is unreachable" }, { status: 502 });
  }
}
