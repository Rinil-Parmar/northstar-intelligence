import { type NextRequest, NextResponse } from "next/server";

import { getRoles } from "@/lib/auth";
import { PILLARS } from "@/lib/pillars";

export const dynamic = "force-dynamic";

// Reveal one vaulted PII value. The caller's roles come from the session, and the required roles are
// the document's own entitlements, read server-side so the browser cannot forge them. The token must
// actually belong to the named document. Harbour decrypts only when the two role sets intersect.
export async function POST(req: NextRequest) {
  const body = await req.json().catch(() => ({}));
  const token = typeof body.token === "string" ? body.token : "";
  const docId = typeof body.doc_id === "string" ? body.doc_id : "";
  if (!token || !docId) {
    return NextResponse.json({ error: "token and doc_id are required" }, { status: 400 });
  }

  const roles = await getRoles();

  try {
    const docRes = await fetch(`${PILLARS.harbour}/document/${encodeURIComponent(docId)}`, { cache: "no-store" });
    if (!docRes.ok) {
      return NextResponse.json({ error: "document not found" }, { status: 404 });
    }
    const doc = await docRes.json();
    const requiredRoles: string[] = Array.isArray(doc?.entitlements) ? doc.entitlements : [];
    const tokenInDoc = Array.isArray(doc?.pii) && doc.pii.some((p: { token?: string }) => p?.token === token);
    if (!tokenInDoc) {
      return NextResponse.json({ error: "token does not belong to this document" }, { status: 400 });
    }

    const r = await fetch(`${PILLARS.harbour}/detokenize`, {
      method: "POST",
      headers: { "content-type": "application/json" },
      body: JSON.stringify({ token, roles, required_roles: requiredRoles }),
      cache: "no-store",
    });
    const data = await r.json().catch(() => ({}));
    return NextResponse.json(data, { status: r.status });
  } catch {
    return NextResponse.json({ error: "Harbour service is unreachable" }, { status: 502 });
  }
}
