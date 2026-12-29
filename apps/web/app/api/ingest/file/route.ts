import { type NextRequest, NextResponse } from "next/server";

import { callPillar, PILLARS } from "@/lib/pillars";

export const dynamic = "force-dynamic";
export const runtime = "nodejs";

// Ingest an uploaded file through Harbour's governed pipeline. The server stamps created_at and
// forwards the file as multipart; the same quality gates, PII vault, RBAC and audit apply.
export async function POST(req: NextRequest) {
  const form = await req.formData();
  const file = form.get("file");
  const id = form.get("id");
  if (!(file instanceof File) || typeof id !== "string" || !id.trim()) {
    return NextResponse.json({ detail: { reasons: ["id and a file are required"] } }, { status: 400 });
  }

  const out = new FormData();
  out.set("file", file, file.name);
  out.set("id", id.trim());
  out.set("created_at", new Date().toISOString());
  out.set("source", String(form.get("source") || "file-upload"));
  out.set("entitlements", String(form.get("entitlements") ?? ""));

  try {
    const r = await callPillar(`${PILLARS.harbour}/ingest/file`, { method: "POST", body: out, cache: "no-store" });
    const data = await r.json().catch(() => ({}));
    return NextResponse.json(data, { status: r.status });
  } catch {
    return NextResponse.json({ detail: { reasons: ["Harbour service is unreachable"] } }, { status: 502 });
  }
}
