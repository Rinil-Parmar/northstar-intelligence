import { type NextRequest, NextResponse } from "next/server";

import { getSession } from "@/lib/auth";
import { PILLARS } from "@/lib/pillars";

export const dynamic = "force-dynamic";

async function proxy(method: string, id: string, email: string, body?: unknown) {
  const init: RequestInit = {
    method,
    headers: { "content-type": "application/json", "x-ns-user": email },
    cache: "no-store",
  };
  if (body !== undefined) init.body = JSON.stringify(body);
  const r = await fetch(`${PILLARS.navigator}/v1/notebooks/${encodeURIComponent(id)}`, init);
  const data = await r.json().catch(() => ({}));
  return NextResponse.json(data, { status: r.status });
}

export async function GET(_req: NextRequest, { params }: { params: Promise<{ id: string }> }) {
  const session = await getSession();
  if (!session) return NextResponse.json({ error: "unauthorized" }, { status: 401 });
  const { id } = await params;
  try {
    return await proxy("GET", id, session.email);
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
    return await proxy("PATCH", id, session.email, { title: body.title ?? "" });
  } catch {
    return NextResponse.json({ error: "Navigator is unreachable" }, { status: 502 });
  }
}

export async function DELETE(_req: NextRequest, { params }: { params: Promise<{ id: string }> }) {
  const session = await getSession();
  if (!session) return NextResponse.json({ error: "unauthorized" }, { status: 401 });
  const { id } = await params;
  try {
    return await proxy("DELETE", id, session.email);
  } catch {
    return NextResponse.json({ error: "Navigator is unreachable" }, { status: 502 });
  }
}
