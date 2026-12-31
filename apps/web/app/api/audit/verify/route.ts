import { NextResponse } from "next/server";

import { getSession } from "@/lib/auth";
import { callPillar, PILLARS } from "@/lib/pillars";
import type { AuditCheckResult } from "@/lib/types";

export const dynamic = "force-dynamic";

async function check(url: string): Promise<AuditCheckResult | null> {
  try {
    const r = await callPillar(url);
    return r.ok ? ((await r.json()) as AuditCheckResult) : null;
  } catch {
    return null;
  }
}

// Re-checks every audit log against its seal. Compliance only; each service enforces that itself.
export async function GET() {
  const session = await getSession();
  if (!session?.roles.includes("Compliance")) {
    return NextResponse.json({ error: "Only Compliance can check the audit logs" }, { status: 403 });
  }
  const [lighthouse, harbour, navigator, credit] = await Promise.all([
    check(`${PILLARS.lighthouse}/v1/audit/verify`),
    check(`${PILLARS.harbour}/audit/verify`),
    check(`${PILLARS.navigator}/v1/pages/log/verify`),
    check(`${PILLARS.navigator}/v1/credit-reviews/log/verify`),
  ]);
  return NextResponse.json({ lighthouse, harbour, navigator, credit });
}
